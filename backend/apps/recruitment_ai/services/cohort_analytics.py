"""Workspace-level CV cohort aggregation using vector chunks (CVChunk) and LLM normalization."""

import json
import logging
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from django.db import connection

from apps.candidates.models import CandidateProfile
from apps.documents.models import Document, ProcessingStatus
from apps.embeddings.models import CVChunk
from apps.processing.models import CVContent
from apps.recruitment_ai.prompts import PROMPT_VERSION, render_prompt
from apps.recruitment_ai.prompts.cohort_extraction_prompt import (
    COHORT_EXTRACTION_PROMPT,
    COHORT_NORMALIZATION_PROMPT,
)
from apps.recruitment_ai.services.candidate_evaluator import (
    strip_irrelevant_biographical_lines,
)
from apps.recruitment_ai.services.gemini_client import GeminiClientService
from apps.recruitment_ai.utils import estimate_years_from_text
from apps.workspaces.models import RecruitmentWorkspace

logger = logging.getLogger(__name__)

DEGREE_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("PhD / Doctorate", re.compile(r"\b(?:ph\.?\s*d\.?|doctorate|d\.?\s*phil|doctor\s+of)\b", re.I), "Doctor of Philosophy"),
    ("Master's / MBA", re.compile(r"\bm\.?\s*b\.?\s*a\.?|mba\b", re.I), "Master of Business Administration"),
    ("Master's / MBA", re.compile(r"\bm\.?\s*sc\.?|msc\b", re.I), "Master of Science"),
    ("Master's / MBA", re.compile(r"\bm\.?\s*a\.?\b", re.I), "Master of Arts"),
    ("Master's / MBA", re.compile(r"\bm\.?\s*ed\.?\b", re.I), "Master of Education"),
    ("Master's / MBA", re.compile(r"\bm\.?\s*tech\b", re.I), "Master of Technology"),
    ("Master's / MBA", re.compile(r"\bmph\b", re.I), "Master of Public Health"),
    ("Master's / MBA", re.compile(r"\bll\.?\s*m\b", re.I), "Master of Laws"),
    ("Master's / MBA", re.compile(r"\bmss\b", re.I), "Master of Social Science"),
    ("Master's / MBA", re.compile(r"\bmaster(?:'s|s)?\b", re.I), "Master's Degree"),
    ("Bachelor's", re.compile(r"\bb\.?\s*b\.?\s*a\.?|bba\b", re.I), "Bachelor of Business Administration"),
    ("Bachelor's", re.compile(r"\bb\.?\s*sc\.?|bsc\b", re.I), "Bachelor of Science"),
    ("Bachelor's", re.compile(r"\bb\.?\s*eng\b", re.I), "Bachelor of Engineering"),
    ("Bachelor's", re.compile(r"\bb\.?\s*tech\b", re.I), "Bachelor of Technology"),
    ("Bachelor's", re.compile(r"\bb\.?\s*a\.?\b", re.I), "Bachelor of Arts"),
    ("Bachelor's", re.compile(r"\bbss\b", re.I), "Bachelor of Social Science"),
    ("Bachelor's", re.compile(r"\bb\.?\s*com\b", re.I), "Bachelor of Commerce"),
    ("Bachelor's", re.compile(r"\bbachelor(?:'s|s)?|honours|hons\b", re.I), "Bachelor's Degree"),
    ("Diploma / Certificate", re.compile(r"\bpost[\s-]?graduate\s+diploma|pgd\b", re.I), "Postgraduate Diploma"),
    ("Diploma / Certificate", re.compile(r"\bdiploma\b", re.I), "Diploma"),
    ("Diploma / Certificate", re.compile(r"\bcertificate\b", re.I), "Professional Certificate"),
]

FULL_DEGREE_ABBREV_MAP: dict[str, str] = {
    "phd": "Doctor of Philosophy",
    "ph.d": "Doctor of Philosophy",
    "mba": "Master of Business Administration",
    "msc": "Master of Science",
    "m.sc": "Master of Science",
    "ma": "Master of Arts",
    "m.a": "Master of Arts",
    "med": "Master of Education",
    "m.ed": "Master of Education",
    "mph": "Master of Public Health",
    "llm": "Master of Laws",
    "mss": "Master of Social Science",
    "bba": "Bachelor of Business Administration",
    "bsc": "Bachelor of Science",
    "b.sc": "Bachelor of Science",
    "ba": "Bachelor of Arts",
    "b.a": "Bachelor of Arts",
    "beng": "Bachelor of Engineering",
    "btech": "Bachelor of Technology",
    "bcom": "Bachelor of Commerce",
    "bss": "Bachelor of Social Science",
    "pgd": "Postgraduate Diploma",
}

INSTITUTION_RE = re.compile(
    r"\b(?:university|college|institute|school\s+of|polytechnic|academy|varsity|"
    r"buet|du|nsu|bracu|brac\s+university|aiub|ewu|iub|sust|kuet|ruet|cuet|iba|mit|stanford|harvard|oxford|cambridge)\b",
    re.I,
)

FULL_DEGREE_WITH_SUBJECT_RE = re.compile(
    r"\b(ph\.?\s*d\.?|doctorate|m\.?\s*sc\.?|msc|m\.?\s*a\.?|mba|master(?:'s|s)?\s+(?:of\s+[A-Za-z&/\s]+)?|b\.?\s*sc\.?|bsc|b\.?\s*a\.?|bba|bachelor(?:'s|s)?\s+(?:of\s+[A-Za-z&/\s]+)?|post[\s-]?graduate\s+diploma|pgd|diploma|mss|bss)\s+(?:in|of)\s+([A-Za-z&/\s]{3,55})",
    re.I,
)

ORG_SPLIT_RE = re.compile(r"\s*[|@•–—]\s*|\s+at\s+", re.I)
STRIP_TRAILING_DATES_RE = re.compile(
    r"\s*(?:\(?|\|)?\s*(?:19\d{2}|20\d{2}|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec).*$",
    re.I,
)
ROLE_HINT_RE = re.compile(
    r"\b(?:manager|engineer|developer|officer|director|coordinator|lead|specialist|"
    r"analyst|consultant|executive|associate|intern|assistant|architect|head|supervisor|trainer|teacher|lecturer)\b",
    re.I,
)


def _expand_degree_name(raw_prefix: str, subject: str = "") -> str:
    cleaned_prefix = re.sub(r"[.\s]+", "", (raw_prefix or "").lower())
    base = FULL_DEGREE_ABBREV_MAP.get(cleaned_prefix)
    if not base:
        for _, pat, full_name in DEGREE_PATTERNS:
            if pat.search(raw_prefix or ""):
                base = full_name
                break
    if not base:
        base = (raw_prefix or "").strip().title()
    clean_subj = re.split(r"[,|;\n(]|from\b|at\b", subject or "", maxsplit=1)[0].strip(" .,-")
    if clean_subj and len(clean_subj) >= 3 and clean_subj.lower() not in base.lower():
        return f"{base} in {clean_subj.title()}"
    return base


def _extract_section_blocks(markdown_text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = "General"
    sections[current] = []
    for raw_line in (markdown_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("## "):
            current = line[3:].strip()
            sections.setdefault(current, [])
            continue
        if line.startswith("# "):
            continue
        sections.setdefault(current, []).append(line)
    return sections


def _clean_entity_name(raw: str) -> str:
    text = STRIP_TRAILING_DATES_RE.sub("", raw or "").strip(" ,;:-•*")
    text = re.sub(r"\s{2,}", " ", text).strip()
    if len(text) < 2 or len(text) > 90:
        return ""
    if text.isdigit():
        return ""
    return text


def extract_heuristic_cohort_profile(
    markdown_text: str,
    doc_hash: str = "",
    fallback_years: float | None = None,
) -> dict[str, Any]:
    """Deterministically parse full degree names, fields, alma maters, organizations, and experience."""
    cleaned = strip_irrelevant_biographical_lines(markdown_text or "")
    sections = _extract_section_blocks(cleaned)

    edu_lines: list[str] = []
    exp_lines: list[str] = []
    for sec_name, lines in sections.items():
        low = sec_name.lower()
        if any(k in low for k in ("educat", "academ", "qualif", "degree", "training")):
            edu_lines.extend(lines)
        elif any(k in low for k in ("experien", "employ", "career", "work", "history")):
            exp_lines.extend(lines)

    edu_corpus = "\n".join(edu_lines) if edu_lines else cleaned

    highest_level = "Unspecified"
    found_degrees: list[str] = []
    fields_of_study: list[str] = []

    for m in FULL_DEGREE_WITH_SUBJECT_RE.finditer(edu_corpus):
        full_deg = _expand_degree_name(m.group(1), m.group(2))
        if full_deg and full_deg not in found_degrees:
            found_degrees.append(full_deg)
        subj = re.split(r"[,|;\n(]|from\b|at\b", m.group(2), maxsplit=1)[0].strip(" .,-")
        if 3 <= len(subj) <= 50:
            titled = subj.title()
            if titled not in fields_of_study:
                fields_of_study.append(titled)

    for level_label, pattern, full_title in DEGREE_PATTERNS:
        if pattern.search(edu_corpus):
            if highest_level == "Unspecified":
                highest_level = level_label
            if not any(full_title.lower() in d.lower() for d in found_degrees):
                found_degrees.append(full_title)

    alma_maters: list[str] = []
    for line in edu_lines or cleaned.splitlines():
        if not INSTITUTION_RE.search(line):
            continue
        segments = re.split(r"\s*[|•;]\s*|,\s*(?=[A-Z])", line.lstrip("-*# "))
        for seg in segments:
            if INSTITUTION_RE.search(seg):
                cand = _clean_entity_name(seg)
                if cand and cand not in alma_maters:
                    alma_maters.append(cand)

    organizations: list[str] = []
    for line in exp_lines:
        stripped = line.lstrip("-* ")
        if line.startswith("### "):
            header = line[4:].strip()
            parts = ORG_SPLIT_RE.split(header)
            if len(parts) >= 2:
                org_cand = _clean_entity_name(parts[1] if ROLE_HINT_RE.search(parts[0]) else parts[0])
                if org_cand and not ROLE_HINT_RE.fullmatch(org_cand) and org_cand not in organizations:
                    organizations.append(org_cand)
            continue
        if "|" in stripped or " at " in stripped.lower() or "organization:" in stripped.lower() or "company:" in stripped.lower():
            if ":" in stripped and stripped.split(":", 1)[0].lower() in ("company", "organization", "employer"):
                org_cand = _clean_entity_name(stripped.split(":", 1)[1])
                if org_cand and org_cand not in organizations:
                    organizations.append(org_cand)
                continue
            parts = ORG_SPLIT_RE.split(stripped)
            if len(parts) >= 2:
                candidate_seg = parts[1] if ROLE_HINT_RE.search(parts[0]) else parts[0]
                if not INSTITUTION_RE.search(candidate_seg) and not ROLE_HINT_RE.search(candidate_seg):
                    org_cand = _clean_entity_name(candidate_seg)
                    if org_cand and org_cand not in organizations:
                        organizations.append(org_cand)

    years = (
        fallback_years
        if fallback_years is not None
        else estimate_years_from_text(cleaned)
    )

    return {
        "highest_degree_level": highest_level,
        "degrees": found_degrees[:6],
        "fields_of_study": fields_of_study[:6],
        "alma_maters": alma_maters[:6],
        "organizations": organizations[:8],
        "years_of_experience": years,
        "ai_enriched": False,
        "doc_hash": doc_hash,
    }


def _to_ranked_mix(counter: Counter[str], total_candidates: int, limit: int = 10) -> list[dict[str, Any]]:
    denom = max(total_candidates, 1)
    rows: list[dict[str, Any]] = []
    for label, count in counter.most_common(limit):
        rows.append(
            {
                "label": label,
                "count": count,
                "percentage": round((count / denom) * 100.0, 1),
            }
        )
    return rows


def _build_chunk_text_for_document(chunks: list[CVChunk], fallback_md: str) -> tuple[str, int]:
    """Assemble prioritized CVChunk vector data (Education/Experience/Summary first)."""
    if not chunks:
        return strip_irrelevant_biographical_lines(fallback_md), 0

    priority_keywords = ("educat", "academ", "experien", "employ", "summary", "certif", "qualif")
    prioritized = sorted(
        chunks,
        key=lambda c: (
            0 if any(k in (c.section_name or "").lower() for k in priority_keywords) else 1,
            c.chunk_index,
        ),
    )
    parts: list[str] = []
    total_len = 0
    for ch in prioritized:
        text = strip_irrelevant_biographical_lines(ch.content or "")
        if not text:
            continue
        block = f"[{ch.section_name or 'Section'}]\n{text}"
        if total_len + len(block) > 7500 and parts:
            break
        parts.append(block)
        total_len += len(block)
    return "\n\n".join(parts), len(chunks)


class CohortAnalyticsService:
    """Aggregates and normalizes candidate CV cohort metadata from CVChunk vector data."""

    @classmethod
    def extract_with_ai(
        cls,
        candidate_name: str,
        chunks_text: str,
        doc_hash: str = "",
        fallback_years: float | None = None,
    ) -> dict[str, Any]:
        heuristic = extract_heuristic_cohort_profile(
            markdown_text=chunks_text,
            doc_hash=doc_hash,
            fallback_years=fallback_years,
        )
        if not GeminiClientService.is_configured():
            return heuristic

        prompt = render_prompt(
            COHORT_EXTRACTION_PROMPT,
            candidate_name=candidate_name,
            cv_chunks_text=(chunks_text or "No CV chunks available.")[:7500],
        )
        res = GeminiClientService.generate_json(prompt, temperature=0.05)
        parsed = res.parsed_json if isinstance(res.parsed_json, dict) else None
        if not parsed:
            return heuristic

        valid_levels = {
            "PhD / Doctorate",
            "Master's / MBA",
            "Bachelor's",
            "Diploma / Certificate",
            "Unspecified",
        }
        level = str(parsed.get("highest_degree_level") or heuristic["highest_degree_level"]).strip()
        if level not in valid_levels:
            level = heuristic["highest_degree_level"]

        def _clean_list(raw_val: Any, fallback: list[str], cap: int) -> list[str]:
            if not isinstance(raw_val, list):
                return fallback
            out: list[str] = []
            for item in raw_val:
                val = str(item or "").strip()
                if val and val not in out:
                    out.append(val[:110])
                if len(out) >= cap:
                    break
            return out or fallback

        raw_years = parsed.get("years_of_experience")
        try:
            years_val = round(float(raw_years), 1) if raw_years is not None else heuristic["years_of_experience"]
        except (TypeError, ValueError):
            years_val = heuristic["years_of_experience"]

        return {
            "highest_degree_level": level,
            "degrees": _clean_list(parsed.get("degrees"), heuristic["degrees"], 6),
            "fields_of_study": _clean_list(parsed.get("fields_of_study"), heuristic["fields_of_study"], 6),
            "alma_maters": _clean_list(parsed.get("alma_maters"), heuristic["alma_maters"], 6),
            "organizations": _clean_list(parsed.get("organizations"), heuristic["organizations"], 8),
            "years_of_experience": years_val,
            "ai_enriched": True,
            "model_name": res.model_name or GeminiClientService.get_model_name(),
            "prompt_version": PROMPT_VERSION,
            "doc_hash": doc_hash,
        }

    @classmethod
    def _normalize_cohort_aliases_with_ai(
        cls,
        workspace: RecruitmentWorkspace,
        unique_candidates: int,
        raw_degrees: list[str],
        raw_fields: list[str],
        raw_alma_maters: list[str],
        raw_organizations: list[str],
    ) -> dict[str, Any]:
        if not GeminiClientService.is_configured() or unique_candidates == 0:
            return {}
        prompt = render_prompt(
            COHORT_NORMALIZATION_PROMPT,
            job_title=workspace.job_title,
            unique_candidates=unique_candidates,
            raw_degrees_json=json.dumps(raw_degrees[:60]),
            raw_fields_json=json.dumps(raw_fields[:60]),
            raw_alma_maters_json=json.dumps(raw_alma_maters[:60]),
            raw_organizations_json=json.dumps(raw_organizations[:60]),
        )
        res = GeminiClientService.generate_json(prompt, temperature=0.05)
        return res.parsed_json if isinstance(res.parsed_json, dict) else {}

    @classmethod
    def get_workspace_summary(
        cls,
        workspace: RecruitmentWorkspace,
        enrich_with_ai: bool = False,
    ) -> dict[str, Any]:
        all_docs = Document.objects.filter(workspace=workspace, is_deleted=False)
        total_cvs = all_docs.count()
        completed_docs = list(
            all_docs.filter(processing_status=ProcessingStatus.COMPLETED)
            .select_related("candidate")
            .order_by("-uploaded_at")
        )
        processed_cvs = len(completed_docs)

        # Deduplicate per candidate within the workspace (latest completed CV wins)
        docs_by_key: dict[str, Document] = {}
        for doc in completed_docs:
            key = str(doc.candidate_id) if doc.candidate_id else f"doc:{doc.id}"
            if key not in docs_by_key:
                docs_by_key[key] = doc

        target_docs = list(docs_by_key.values())
        candidate_ids = [d.candidate_id for d in target_docs if d.candidate_id]
        doc_ids = [d.id for d in target_docs]

        latest_profiles: dict[str, CandidateProfile] = {}
        for prof in (
            CandidateProfile.objects.filter(candidate_id__in=candidate_ids)
            .order_by("candidate_id", "-updated_at")
        ):
            cid = str(prof.candidate_id)
            if cid not in latest_profiles:
                latest_profiles[cid] = prof

        chunks_by_doc: dict[str, list[CVChunk]] = {}
        total_chunks_count = 0
        for chunk in CVChunk.objects.filter(document_id__in=doc_ids).order_by("document_id", "chunk_index"):
            chunks_by_doc.setdefault(str(chunk.document_id), []).append(chunk)
            total_chunks_count += 1

        cv_contents: dict[str, CVContent] = {}
        for content in CVContent.objects.filter(document_id__in=doc_ids).order_by("-created_at"):
            did = str(content.document_id)
            if did not in cv_contents:
                cv_contents[did] = content

        profiles_map: dict[str, dict[str, Any]] = {}
        needs_extraction: list[tuple[Document, CandidateProfile | None, str]] = []

        for doc in target_docs:
            prof = latest_profiles.get(str(doc.candidate_id)) if doc.candidate_id else None
            meta = dict(prof.extracted_metadata or {}) if prof else {}
            cached_cohort = meta.get("cohort_profile")
            cache_valid = (
                isinstance(cached_cohort, dict)
                and cached_cohort.get("doc_hash") == (doc.file_hash or "")
                and (not enrich_with_ai or cached_cohort.get("ai_enriched") is True)
            )
            if cache_valid:
                profiles_map[str(doc.id)] = cached_cohort
            else:
                fallback_md = (
                    cv_contents[str(doc.id)].markdown_content
                    if str(doc.id) in cv_contents
                    else ""
                )
                chunk_text, _ = _build_chunk_text_for_document(
                    chunks_by_doc.get(str(doc.id), []),
                    fallback_md,
                )
                needs_extraction.append((doc, prof, chunk_text))

        if needs_extraction:
            def _process_one(item: tuple[Document, CandidateProfile | None, str]) -> tuple[Document, CandidateProfile | None, dict[str, Any]]:
                doc, prof, chunk_text = item
                fallback_years = (
                    float(prof.total_experience)
                    if prof and prof.total_experience is not None
                    else None
                )
                cand_name = doc.candidate.full_name if doc.candidate else doc.original_filename
                if enrich_with_ai and GeminiClientService.is_configured():
                    extracted = cls.extract_with_ai(
                        candidate_name=cand_name,
                        chunks_text=chunk_text,
                        doc_hash=doc.file_hash or "",
                        fallback_years=fallback_years,
                    )
                else:
                    extracted = extract_heuristic_cohort_profile(
                        markdown_text=chunk_text,
                        doc_hash=doc.file_hash or "",
                        fallback_years=fallback_years,
                    )
                return doc, prof, extracted

            if enrich_with_ai and connection.vendor == "postgresql" and len(needs_extraction) > 1:
                with ThreadPoolExecutor(max_workers=4) as pool:
                    results = list(pool.map(_process_one, needs_extraction))
            else:
                results = [_process_one(item) for item in needs_extraction]

            for doc, prof, extracted in results:
                profiles_map[str(doc.id)] = extracted
                if prof:
                    meta = dict(prof.extracted_metadata or {})
                    meta["cohort_profile"] = extracted
                    prof.extracted_metadata = meta
                    prof.save(update_fields=["extracted_metadata", "updated_at"])

        # Collect raw distinct labels across all candidates for Stage-2 alias merging
        raw_degrees_set: set[str] = set()
        raw_fields_set: set[str] = set()
        raw_alma_set: set[str] = set()
        raw_orgs_set: set[str] = set()
        for doc in target_docs:
            data = profiles_map.get(str(doc.id), {})
            raw_degrees_set.update(str(d).strip() for d in (data.get("degrees") or []) if str(d).strip())
            raw_fields_set.update(str(f).strip() for f in (data.get("fields_of_study") or []) if str(f).strip())
            raw_alma_set.update(str(a).strip() for a in (data.get("alma_maters") or []) if str(a).strip())
            raw_orgs_set.update(str(o).strip() for o in (data.get("organizations") or []) if str(o).strip())

        unique_candidates = len(target_docs)
        alias_data = (
            cls._normalize_cohort_aliases_with_ai(
                workspace=workspace,
                unique_candidates=unique_candidates,
                raw_degrees=sorted(raw_degrees_set),
                raw_fields=sorted(raw_fields_set),
                raw_alma_maters=sorted(raw_alma_set),
                raw_organizations=sorted(raw_orgs_set),
            )
            if enrich_with_ai
            else {}
        )

        degree_aliases = {str(k).lower(): str(v).strip() for k, v in (alias_data.get("degree_aliases") or {}).items() if v}
        field_aliases = {str(k).lower(): str(v).strip() for k, v in (alias_data.get("field_aliases") or {}).items() if v}
        alma_aliases = {str(k).lower(): str(v).strip() for k, v in (alias_data.get("alma_mater_aliases") or {}).items() if v}
        org_aliases = {str(k).lower(): str(v).strip() for k, v in (alias_data.get("organization_aliases") or {}).items() if v}

        full_degree_counter: Counter[str] = Counter()
        degree_level_counter: Counter[str] = Counter()
        qual_counter: Counter[str] = Counter()
        org_counter: Counter[str] = Counter()
        alma_counter: Counter[str] = Counter()
        exp_values: list[float] = []
        ai_enriched_count = 0

        for doc in target_docs:
            data = profiles_map.get(str(doc.id), {})
            if data.get("ai_enriched"):
                ai_enriched_count += 1

            deg_level = data.get("highest_degree_level") or "Unspecified"
            degree_level_counter[deg_level] += 1

            seen_degs: set[str] = set()
            doc_degrees = data.get("degrees") or []
            if not doc_degrees:
                full_degree_counter["Unspecified"] += 1
            else:
                for d in doc_degrees:
                    raw = str(d).strip()
                    if not raw:
                        continue
                    canonical = degree_aliases.get(raw.lower(), raw)
                    if canonical.lower() not in seen_degs:
                        seen_degs.add(canonical.lower())
                        full_degree_counter[canonical] += 1

            seen_fields: set[str] = set()
            for f in data.get("fields_of_study") or []:
                raw = str(f).strip()
                if not raw:
                    continue
                canonical = field_aliases.get(raw.lower(), raw)
                if canonical.lower() not in seen_fields:
                    seen_fields.add(canonical.lower())
                    qual_counter[canonical] += 1

            seen_orgs: set[str] = set()
            for org in data.get("organizations") or []:
                raw = str(org).strip()
                if not raw:
                    continue
                canonical = org_aliases.get(raw.lower(), raw)
                if canonical.lower() not in seen_orgs:
                    seen_orgs.add(canonical.lower())
                    org_counter[canonical] += 1

            seen_alma: set[str] = set()
            for inst in data.get("alma_maters") or []:
                raw = str(inst).strip()
                if not raw:
                    continue
                canonical = alma_aliases.get(raw.lower(), raw)
                if canonical.lower() not in seen_alma:
                    seen_alma.add(canonical.lower())
                    alma_counter[canonical] += 1

            yrs = data.get("years_of_experience")
            if isinstance(yrs, (int, float)) and yrs >= 0:
                exp_values.append(float(yrs))

        avg_exp = round(sum(exp_values) / len(exp_values), 1) if exp_values else None

        degree_mix = _to_ranked_mix(full_degree_counter, unique_candidates, limit=12)
        degree_level_mix = _to_ranked_mix(degree_level_counter, unique_candidates, limit=6)
        qualification_mix = _to_ranked_mix(qual_counter, unique_candidates, limit=10)
        organization_mix = _to_ranked_mix(org_counter, unique_candidates, limit=10)
        alma_mater_mix = _to_ranked_mix(alma_counter, unique_candidates, limit=10)

        ai_narrative = str(alias_data.get("cohort_narrative") or "").strip()
        if ai_narrative:
            summary_narrative = ai_narrative
        elif unique_candidates == 0:
            summary_narrative = (
                "No processed candidate CVs are available in this workspace yet. "
                "Upload and process CVs in CV Collection to generate cohort analytics."
            )
        else:
            summary_parts = [
                f"{unique_candidates} unique candidate(s) across {processed_cvs} processed CV(s) ({total_chunks_count} vector chunks)"
            ]
            if avg_exp is not None:
                summary_parts.append(f"averaging {avg_exp} years of experience")
            if degree_mix:
                top_deg = degree_mix[0]
                summary_parts.append(
                    f"led by {top_deg['label']} ({top_deg['count']} candidate(s), {top_deg['percentage']}%)"
                )
            if organization_mix:
                summary_parts.append(
                    f"with top employer representation from {organization_mix[0]['label']}"
                )
            if alma_mater_mix:
                summary_parts.append(
                    f"and alumni notably from {alma_mater_mix[0]['label']}"
                )
            summary_narrative = ", ".join(summary_parts) + "."

        return {
            "workspace_id": str(workspace.id),
            "workspace_name": workspace.workspace_name,
            "job_title": workspace.job_title,
            "total_cvs": total_cvs,
            "processed_cvs": processed_cvs,
            "unique_candidates": unique_candidates,
            "vector_chunks_analyzed": total_chunks_count,
            "ai_enriched_count": ai_enriched_count,
            "ai_configured": GeminiClientService.is_configured(),
            "avg_experience_years": avg_exp,
            "unique_organizations_count": len(org_counter),
            "unique_alma_maters_count": len(alma_counter),
            "degree_mix": degree_mix,
            "degree_level_mix": degree_level_mix,
            "qualification_mix": qualification_mix,
            "organization_mix": organization_mix,
            "alma_mater_mix": alma_mater_mix,
            "summary_narrative": summary_narrative,
        }
