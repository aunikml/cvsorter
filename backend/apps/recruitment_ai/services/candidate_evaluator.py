"""Evidence-based Candidate Evaluation Engine using Gemini Flash with caching and bias filtering."""

import hashlib
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from django.db import connection

from apps.recruitment_ai.models import CandidateEvaluationCache
from apps.recruitment_ai.prompts import PROMPT_VERSION, render_prompt
from apps.recruitment_ai.prompts.candidate_evaluation_prompt import (
    CANDIDATE_EVALUATION_PROMPT,
)
from apps.recruitment_ai.services.candidate_retriever import RetrievedCandidate
from apps.recruitment_ai.services.gemini_client import GeminiClientService
from apps.recruitment_ai.utils import estimate_years_from_text, extract_terms
from apps.workspaces.models import RecruitmentWorkspace

logger = logging.getLogger(__name__)

EVALUATION_EXTRA_STOPWORDS = frozenset({"relevant", "additional"})

VALID_ASSESSMENTS = {
    "Strong evidence",
    "Moderate evidence",
    "Limited evidence",
    "Not found",
    "Requires verification",
}

PII_CLUTTER_LINE_RE = re.compile(
    r"^(?:\d+\.\s*)?(?:father'?s?\s*name|mother'?s?\s*name|religion|marital\s*status|"
    r"nationality|height|weight|blood\s*group|national\s*id|nid|passport|date\s*of\s*birth|"
    r"dob|gender|sex)\b",
    re.IGNORECASE,
)


def strip_irrelevant_biographical_lines(markdown_text: str) -> str:
    """Remove protected or irrelevant personal biographical lines prior to AI evaluation."""
    kept: list[str] = []
    for line in (markdown_text or "").splitlines():
        if PII_CLUTTER_LINE_RE.match(line.strip()):
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def compute_criteria_hash(criteria: list[dict[str, Any]]) -> str:
    canonical = json.dumps(criteria, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _normalize_assessment(raw_assessment: str, score: float) -> str:
    cleaned = (raw_assessment or "").strip()
    for valid in VALID_ASSESSMENTS:
        if cleaned.lower() == valid.lower():
            return valid
    if score >= 80:
        return "Strong evidence"
    if score >= 55:
        return "Moderate evidence"
    if score >= 30:
        return "Limited evidence"
    return "Not found"


class CandidateEvaluatorService:
    """Evaluates retrieved candidates against weighted JD criteria with persistent caching."""

    @classmethod
    def evaluate_pool(
        cls,
        workspace: RecruitmentWorkspace,
        retrieved_pool: list[RetrievedCandidate],
        criteria: list[dict[str, Any]],
        jd_context: str,
        force: bool = False,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """
        Evaluate candidates in `retrieved_pool` against `criteria`, reusing cached
        evaluations wherever `(workspace, candidate, criteria_hash, document_hash)` matches.

        Returns:
            tuple: (list of evaluation dicts, aggregated token_usage dict)
        """
        criteria_hash = compute_criteria_hash(criteria)
        evaluations: list[dict[str, Any]] = []
        uncached: list[RetrievedCandidate] = []

        existing_caches = {
            str(c.candidate_id): c
            for c in CandidateEvaluationCache.objects.filter(
                workspace=workspace,
                criteria_hash=criteria_hash,
                candidate_id__in=[r.candidate.id for r in retrieved_pool],
            )
        }

        for item in retrieved_pool:
            cid = str(item.candidate.id)
            doc_hash = item.source_document.file_hash if item.source_document else ""
            cached = existing_caches.get(cid)
            if (
                not force
                and cached
                and (not doc_hash or cached.document_hash == doc_hash)
                and cached.evaluation_payload
            ):
                payload = dict(cached.evaluation_payload)
                payload["retrieval_score"] = item.retrieval_score
                payload["cached"] = True
                evaluations.append(payload)
            else:
                uncached.append(item)

        total_prompt_tokens = 0
        total_output_tokens = 0
        total_cost = 0.0

        def _evaluate_one(item: RetrievedCandidate) -> tuple[RetrievedCandidate, dict[str, Any], dict[str, Any], str]:
            eval_dict, usage, model_used = cls._evaluate_single_candidate(
                item=item,
                criteria=criteria,
                jd_context=jd_context,
            )
            return item, eval_dict, usage, model_used

        fresh_results: list[tuple[RetrievedCandidate, dict[str, Any], dict[str, Any], str]] = []
        if uncached:
            if connection.vendor == "postgresql" and len(uncached) > 1:
                with ThreadPoolExecutor(max_workers=4) as pool:
                    fresh_results = list(pool.map(_evaluate_one, uncached))
            else:
                fresh_results = [_evaluate_one(item) for item in uncached]

        for item, eval_dict, usage, model_used in fresh_results:
            total_prompt_tokens += int(usage.get("prompt_tokens", 0) or 0)
            total_output_tokens += int(usage.get("output_tokens", 0) or 0)
            total_cost += float(usage.get("estimated_cost_usd", 0.0) or 0.0)

            CandidateEvaluationCache.objects.update_or_create(
                workspace=workspace,
                candidate=item.candidate,
                criteria_hash=criteria_hash,
                defaults={
                    "source_document": item.source_document,
                    "document_hash": item.source_document.file_hash if item.source_document else "",
                    "evaluation_payload": eval_dict,
                    "model_name": model_used,
                    "prompt_version": PROMPT_VERSION,
                    "token_usage": usage,
                },
            )
            eval_copy = dict(eval_dict)
            eval_copy["retrieval_score"] = item.retrieval_score
            eval_copy["cached"] = False
            evaluations.append(eval_copy)

        usage_summary = {
            "model_name": GeminiClientService.get_model_name(),
            "prompt_version": PROMPT_VERSION,
            "prompt_tokens": total_prompt_tokens,
            "output_tokens": total_output_tokens,
            "total_tokens": total_prompt_tokens + total_output_tokens,
            "estimated_cost_usd": round(total_cost, 6),
            "cache_hits": len(evaluations) - len(fresh_results),
            "fresh_evaluations": len(fresh_results),
        }
        return evaluations, usage_summary

    @classmethod
    def _evaluate_single_candidate(
        cls,
        item: RetrievedCandidate,
        criteria: list[dict[str, Any]],
        jd_context: str,
    ) -> tuple[dict[str, Any], dict[str, Any], str]:
        cleaned_md = strip_irrelevant_biographical_lines(item.markdown_content)
        if not cleaned_md:
            cleaned_md = item.candidate.professional_summary or "No extractable CV text."

        prompt = render_prompt(
            CANDIDATE_EVALUATION_PROMPT,
            candidate_id=str(item.candidate.id),
            source_document_id=str(item.source_document.id),
            criteria_json=json.dumps(criteria, indent=2),
            jd_context=jd_context[:2000],
            candidate_name=item.candidate.full_name,
            cv_markdown=cleaned_md[:9000],
        )

        call_res = GeminiClientService.generate_json(prompt)
        parsed = call_res.parsed_json if isinstance(call_res.parsed_json, dict) else None

        if parsed and isinstance(parsed.get("criteria"), list):
            normalized = cls._normalize_evaluation(
                parsed=parsed,
                item=item,
                criteria=criteria,
            )
            return normalized, call_res.usage_dict, call_res.model_name

        fallback = cls._deterministic_evaluate(item=item, criteria=criteria, cleaned_md=cleaned_md)
        return fallback, {}, "deterministic-fallback"

    @staticmethod
    def _normalize_evaluation(
        parsed: dict[str, Any],
        item: RetrievedCandidate,
        criteria: list[dict[str, Any]],
    ) -> dict[str, Any]:
        raw_by_name = {
            str(c.get("name") or c.get("criterion") or "").strip().lower(): c
            for c in (parsed.get("criteria") or [])
            if isinstance(c, dict)
        }

        normalized_criteria: list[dict[str, Any]] = []
        all_evidence: list[dict[str, Any]] = []

        for expected in criteria:
            cname = expected["criterion"]
            cweight = int(expected["weight"])
            matched = raw_by_name.get(cname.lower(), {})

            try:
                score = max(0.0, min(100.0, float(matched.get("score", 0))))
            except (TypeError, ValueError):
                score = 0.0

            confidence = str(matched.get("confidence") or "low").lower()
            if confidence not in ("high", "medium", "low"):
                confidence = "medium" if score >= 50 else "low"

            assessment = _normalize_assessment(
                str(matched.get("assessment") or ""),
                score,
            )

            ev_list = []
            for ev in matched.get("evidence") or []:
                if isinstance(ev, dict) and ev.get("text"):
                    ev_entry = {
                        "text": str(ev["text"])[:400],
                        "source_document_id": str(
                            ev.get("source_document_id") or item.source_document.id
                        ),
                        "section": str(ev.get("section") or "CV Content")[:100],
                        "page": ev.get("page") or 1,
                        "criterion": cname,
                    }
                    ev_list.append(ev_entry)
                    all_evidence.append(ev_entry)

            normalized_criteria.append(
                {
                    "name": cname,
                    "weight": cweight,
                    "score": round(score, 2),
                    "evidence": ev_list,
                    "context": str(matched.get("context") or "")[:300],
                    "confidence": confidence,
                    "assessment": assessment,
                    "missing_info": matched.get("missing_info"),
                }
            )

        try:
            exp_years = (
                float(parsed.get("estimated_experience_years"))
                if parsed.get("estimated_experience_years") is not None
                else None
            )
        except (TypeError, ValueError):
            exp_years = None

        return {
            "candidate_id": str(item.candidate.id),
            "candidate_name": item.candidate.full_name,
            "source_document_id": str(item.source_document.id),
            "source_filename": item.source_document.original_filename,
            "criteria": normalized_criteria,
            "evidence": all_evidence,
            "strengths": [str(s) for s in (parsed.get("strengths") or [])][:6],
            "gaps": [str(g) for g in (parsed.get("gaps") or [])][:6],
            "verification_required": [
                str(v) for v in (parsed.get("verification_required") or [])
            ][:6],
            "estimated_experience_years": exp_years,
            "relevant_qualifications": str(
                parsed.get("relevant_qualifications")
                or ("; ".join(item.education[:2]) if item.education else "")
            )[:400],
        }

    @staticmethod
    def _deterministic_evaluate(
        item: RetrievedCandidate,
        criteria: list[dict[str, Any]],
        cleaned_md: str,
    ) -> dict[str, Any]:
        lower_md = cleaned_md.lower()
        criteria_out: list[dict[str, Any]] = []
        all_evidence: list[dict[str, Any]] = []
        strengths: list[str] = []
        gaps: list[str] = []

        # Estimate experience from explicit mentions or year ranges for deterministic fallback
        exp_years = estimate_years_from_text(cleaned_md)

        for crit in criteria:
            cname = crit["criterion"]
            cweight = int(crit["weight"])
            keywords = extract_terms(
                cname,
                min_length=3,
                extra_stopwords=EVALUATION_EXTRA_STOPWORDS,
            )
            # Add description keywords too
            desc_words = extract_terms(
                crit.get("description") or "",
                min_length=4,
                limit=6,
                extra_stopwords=EVALUATION_EXTRA_STOPWORDS,
            )
            check_words = list(dict.fromkeys(keywords + desc_words))

            matched_lines: list[str] = []
            for ln in cleaned_md.splitlines():
                ln_s = ln.strip()
                if len(ln_s) > 12 and any(w in ln_s.lower() for w in check_words):
                    matched_lines.append(ln_s)
                    if len(matched_lines) >= 2:
                        break

            base = item.retrieval_score * 65.0
            match_bonus = min(35.0, len(matched_lines) * 18.0)
            score = round(min(95.0, max(15.0, base + match_bonus)), 2)

            if matched_lines:
                assessment = "Strong evidence" if score >= 75 else "Moderate evidence"
                confidence = "medium"
                ev_list = [
                    {
                        "text": snippet[:300],
                        "source_document_id": str(item.source_document.id),
                        "section": "Extracted CV",
                        "page": 1,
                        "criterion": cname,
                    }
                    for snippet in matched_lines
                ]
                all_evidence.extend(ev_list)
                strengths.append(f"{cname}: {matched_lines[0][:120]}")
            else:
                score = round(min(40.0, max(10.0, item.retrieval_score * 40.0)), 2)
                assessment = "Not found"
                confidence = "low"
                ev_list = []
                gaps.append(f"Limited or no direct CV evidence found for '{cname}'.")

            criteria_out.append(
                {
                    "name": cname,
                    "weight": cweight,
                    "score": score,
                    "evidence": ev_list,
                    "context": matched_lines[0][:200] if matched_lines else "",
                    "confidence": confidence,
                    "assessment": assessment,
                    "missing_info": None if matched_lines else f"Verify '{cname}' during screening.",
                }
            )

        return {
            "candidate_id": str(item.candidate.id),
            "candidate_name": item.candidate.full_name,
            "source_document_id": str(item.source_document.id),
            "source_filename": item.source_document.original_filename,
            "criteria": criteria_out,
            "evidence": all_evidence,
            "strengths": strengths[:5],
            "gaps": gaps[:5],
            "verification_required": [g for g in gaps[:3]],
            "estimated_experience_years": exp_years,
            "relevant_qualifications": "; ".join(item.education[:2]) if item.education else "",
        }
