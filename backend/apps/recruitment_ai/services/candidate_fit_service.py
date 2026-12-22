"""Interactive Candidate CV + LLM JD-Fit briefing and candidate-scoped Q&A service."""

import logging
import re
from typing import Any

from apps.candidates.models import Candidate, CandidateProfile
from apps.documents.models import Document, ProcessingStatus
from apps.processing.models import CVContent
from apps.recruitment_ai.models import CandidateFitCache, RankedCandidate
from apps.recruitment_ai.prompts import PROMPT_VERSION, render_prompt
from apps.recruitment_ai.prompts.candidate_fit_prompt import (
    CANDIDATE_JD_FIT_PROMPT,
    CANDIDATE_QA_PROMPT,
)
from apps.recruitment_ai.services.candidate_evaluator import (
    strip_irrelevant_biographical_lines,
)
from apps.recruitment_ai.services.gemini_client import GeminiClientService
from apps.recruitment_ai.services.jd_analyzer import JDAnalyzerService
from apps.workspaces.models import RecruitmentWorkspace

logger = logging.getLogger(__name__)


def parse_cv_sections(markdown_text: str) -> list[dict[str, Any]]:
    """Split already-cleaned CV Markdown into structured interactive sections for the UI reader."""
    sections: list[dict[str, Any]] = []
    current_title = "Overview"
    current_lines: list[str] = []

    def _flush():
        nonlocal current_lines
        body = "\n".join(current_lines).strip()
        if body:
            sections.append(
                {
                    "id": re.sub(r"[^a-z0-9]+", "-", current_title.lower()).strip("-") or "section",
                    "title": current_title,
                    "content": body,
                }
            )
        current_lines = []

    for line in (markdown_text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            _flush()
            current_title = stripped[3:].strip()
        elif stripped.startswith("# "):
            # Skip top-level name banner since the dialog header displays candidate name
            continue
        else:
            current_lines.append(line)
    _flush()
    return sections


class CandidateFitService:
    """Provides interactive CV sections, cached LLM JD-fit analysis, and candidate Q&A."""

    @classmethod
    def resolve_candidate_document(
        cls,
        candidate: Candidate,
        workspace: RecruitmentWorkspace,
        result_set_id: str | None = None,
    ) -> tuple[Document | None, RankedCandidate | None]:
        ranked_qs = RankedCandidate.objects.filter(
            candidate=candidate,
            result_set__workspace=workspace,
        ).select_related("source_document", "result_set")
        if result_set_id:
            ranked_qs = ranked_qs.filter(result_set_id=result_set_id)
        ranked = ranked_qs.order_by("-result_set__created_at").first()

        doc = ranked.source_document if ranked and ranked.source_document else None
        if doc is None or doc.is_deleted:
            doc = (
                Document.objects.filter(
                    candidate=candidate,
                    workspace=workspace,
                    is_deleted=False,
                    processing_status=ProcessingStatus.COMPLETED,
                )
                .order_by("-uploaded_at")
                .first()
            )
        if doc is None:
            doc = (
                Document.objects.filter(
                    candidate=candidate,
                    workspace=workspace,
                    is_deleted=False,
                )
                .order_by("-uploaded_at")
                .first()
            )
        return doc, ranked

    @classmethod
    def get_markdown_for_document(cls, candidate: Candidate, doc: Document | None) -> str:
        if doc:
            content = CVContent.objects.filter(document=doc).order_by("-created_at").first()
            if content and (content.markdown_content or content.extracted_text):
                return content.markdown_content or content.extracted_text
        return candidate.professional_summary or ""

    @classmethod
    def get_or_generate_jd_fit(
        cls,
        candidate: Candidate,
        workspace: RecruitmentWorkspace,
        result_set_id: str | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        doc, ranked = cls.resolve_candidate_document(candidate, workspace, result_set_id)
        raw_md = cls.get_markdown_for_document(candidate, doc)
        cleaned_md = strip_irrelevant_biographical_lines(raw_md)
        cv_sections = parse_cv_sections(cleaned_md)

        jd_analysis = JDAnalyzerService.get_or_analyze(workspace)
        jd_hash = jd_analysis.jd_hash
        doc_hash = doc.file_hash if doc else ""

        profile = (
            CandidateProfile.objects.filter(candidate=candidate)
            .order_by("-updated_at")
            .first()
        )
        cohort_meta = (
            (profile.extracted_metadata or {}).get("cohort_profile", {})
            if profile
            else {}
        )

        cached_row = CandidateFitCache.objects.filter(
            workspace=workspace,
            candidate=candidate,
            jd_hash=jd_hash,
        ).first()

        fit_payload: dict[str, Any] | None = None
        token_usage: dict[str, Any] = {}
        model_name = GeminiClientService.get_model_name()

        if (
            not force
            and cached_row
            and cached_row.fit_payload
            and (not doc_hash or cached_row.document_hash == doc_hash)
        ):
            fit_payload = cached_row.fit_payload
            token_usage = cached_row.token_usage or {}
            model_name = cached_row.model_name or model_name
        else:
            fit_payload, token_usage, model_name = cls._generate_fit_narrative(
                candidate=candidate,
                workspace=workspace,
                cleaned_md=cleaned_md,
                cv_sections=cv_sections,
                ranked=ranked,
                cohort_meta=cohort_meta,
            )
            CandidateFitCache.objects.update_or_create(
                workspace=workspace,
                candidate=candidate,
                jd_hash=jd_hash,
                defaults={
                    "source_document": doc,
                    "document_hash": doc_hash,
                    "fit_payload": fit_payload,
                    "model_name": model_name,
                    "prompt_version": PROMPT_VERSION,
                    "token_usage": token_usage,
                },
            )

        return {
            "candidate": {
                "id": str(candidate.id),
                "full_name": candidate.full_name,
                "email": candidate.email,
                "phone": candidate.phone,
                "location": candidate.location,
                "status": candidate.status,
                "cohort_profile": cohort_meta,
            },
            "workspace": {
                "id": str(workspace.id),
                "workspace_name": workspace.workspace_name,
                "job_title": workspace.job_title,
                "department": workspace.department,
            },
            "ranking": (
                {
                    "rank": ranked.rank,
                    "overall_score": float(ranked.overall_score),
                    "strengths": ranked.strengths or [],
                    "gaps": ranked.gaps or [],
                    "estimated_experience_years": ranked.estimated_experience_years,
                    "relevant_qualifications": ranked.relevant_qualifications,
                    "result_set_id": str(ranked.result_set_id),
                    "result_set_label": ranked.result_set.label,
                }
                if ranked
                else None
            ),
            "source_document": (
                {
                    "id": str(doc.id),
                    "original_filename": doc.original_filename,
                    "file_type": doc.file_type,
                }
                if doc
                else None
            ),
            "cv_sections": cv_sections,
            "markdown_content": cleaned_md,
            "fit_analysis": fit_payload,
            "model_name": model_name,
            "token_usage": token_usage,
        }

    @classmethod
    def _generate_fit_narrative(
        cls,
        candidate: Candidate,
        workspace: RecruitmentWorkspace,
        cleaned_md: str,
        cv_sections: list[dict[str, Any]],
        ranked: RankedCandidate | None,
        cohort_meta: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any], str]:
        jd_text = (
            workspace.effective_job_description
            or f"{workspace.job_title} ({workspace.department}). {workspace.description}".strip()
        )
        prompt = render_prompt(
            CANDIDATE_JD_FIT_PROMPT,
            job_title=workspace.job_title,
            department=workspace.department,
            jd_text=jd_text[:3000],
            candidate_name=candidate.full_name,
            cv_markdown=(cleaned_md or "No extracted CV text available.")[:10000],
        )

        call_res = GeminiClientService.generate_json(prompt, temperature=0.15)
        parsed = call_res.parsed_json if isinstance(call_res.parsed_json, dict) else None

        if parsed and isinstance(parsed.get("experience_fit"), dict) and isinstance(parsed.get("education_fit"), dict):
            exp_fit = parsed["experience_fit"]
            edu_fit = parsed["education_fit"]
            normalized = {
                "fit_headline": str(parsed.get("fit_headline") or "").strip()
                or f"Alignment review for {candidate.full_name} against {workspace.job_title}.",
                "experience_fit": {
                    "summary": str(exp_fit.get("summary") or "").strip(),
                    "matching_roles": list(exp_fit.get("matching_roles") or [])[:6],
                    "experience_gaps": [str(g) for g in (exp_fit.get("experience_gaps") or [])[:5]],
                },
                "education_fit": {
                    "summary": str(edu_fit.get("summary") or "").strip(),
                    "matching_credentials": list(edu_fit.get("matching_credentials") or [])[:5],
                    "education_gaps": [str(g) for g in (edu_fit.get("education_gaps") or [])[:4]],
                },
                "interview_focus": [str(q) for q in (parsed.get("interview_focus") or [])[:5]],
                "highlighted_terms": [str(t) for t in (parsed.get("highlighted_terms") or [])[:12]],
            }
            return normalized, call_res.usage_dict, call_res.model_name

        # Grounded deterministic fallback when Gemini is offline or unconfigured
        orgs = cohort_meta.get("organizations") or []
        alma_maters = cohort_meta.get("alma_maters") or []
        degrees = cohort_meta.get("degrees") or []
        yrs = (
            ranked.estimated_experience_years
            if ranked and ranked.estimated_experience_years is not None
            else cohort_meta.get("years_of_experience")
        )

        exp_section = next(
            (s for s in cv_sections if "experien" in s["title"].lower() or "employ" in s["title"].lower()),
            None,
        )
        edu_section = next(
            (s for s in cv_sections if "educat" in s["title"].lower() or "academ" in s["title"].lower()),
            None,
        )

        jd_words = [
            w for w in re.findall(r"[A-Za-z]{4,}", jd_text.lower())
            if w not in {"with", "that", "this", "from", "will", "have", "role", "position", "work"}
        ]
        unique_terms: list[str] = []
        low_cv = cleaned_md.lower()
        for w in jd_words:
            if w in low_cv and w not in unique_terms:
                unique_terms.append(w)
            if len(unique_terms) >= 8:
                break

        fallback_payload = {
            "fit_headline": (
                f"{candidate.full_name} brings "
                + (f"~{yrs} years of experience " if yrs is not None else "documented background ")
                + f"relevant to {workspace.job_title}."
            ),
            "experience_fit": {
                "summary": (
                    f"CV records experience across {', '.join(orgs[:3])}. "
                    if orgs
                    else "Professional experience section extracted from the CV. "
                )
                + (
                    "; ".join((ranked.strengths or [])[:2])
                    if ranked and ranked.strengths
                    else "Review matching experience details directly in the interactive CV pane."
                ),
                "matching_roles": (
                    [
                        {
                            "role_or_org": orgs[0] if orgs else exp_section["title"],
                            "duration": f"{yrs} yrs" if yrs is not None else "See CV",
                            "jd_alignment": f"Relevant background aligned with {workspace.job_title}.",
                            "cv_quote": exp_section["content"].splitlines()[0][:180]
                            if exp_section
                            else "",
                            "cv_section": exp_section["title"] if exp_section else "Professional Experience",
                        }
                    ]
                    if (orgs or exp_section)
                    else []
                ),
                "experience_gaps": list((ranked.gaps or [])[:3]) if ranked else [],
            },
            "education_fit": {
                "summary": (
                    f"Academic profile lists {', '.join(degrees[:3])}"
                    + (f" from {', '.join(alma_maters[:2])}" if alma_maters else "")
                    + "."
                    if (degrees or alma_maters)
                    else "Review formal degrees and certifications in the Education section of the CV."
                ),
                "matching_credentials": (
                    [
                        {
                            "credential": ", ".join(degrees[:2]) or "Academic Qualification",
                            "institution": ", ".join(alma_maters[:2]) or "See CV",
                            "jd_alignment": f"Supports qualification baseline for {workspace.job_title}.",
                            "cv_quote": edu_section["content"].splitlines()[0][:180]
                            if edu_section
                            else "",
                            "cv_section": edu_section["title"] if edu_section else "Education",
                        }
                    ]
                    if (degrees or alma_maters or edu_section)
                    else []
                ),
                "education_gaps": [],
            },
            "interview_focus": [
                f"Ask {candidate.full_name} to walk through their most relevant outcomes for {workspace.job_title}.",
            ],
            "highlighted_terms": unique_terms,
        }
        return fallback_payload, {}, "deterministic-fallback"

    @classmethod
    def ask_candidate_question(
        cls,
        candidate: Candidate,
        workspace: RecruitmentWorkspace,
        question: str,
        history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        doc, _ = cls.resolve_candidate_document(candidate, workspace)
        cleaned_md = strip_irrelevant_biographical_lines(
            cls.get_markdown_for_document(candidate, doc)
        )
        jd_text = (
            workspace.effective_job_description
            or f"{workspace.job_title} ({workspace.department}). {workspace.description}".strip()
        )

        hist_lines: list[str] = []
        for turn in (history or [])[-6:]:
            role = turn.get("role", "user")
            content = str(turn.get("content", "")).strip()
            if content:
                hist_lines.append(f"{role.upper()}: {content[:500]}")

        prompt = render_prompt(
            CANDIDATE_QA_PROMPT,
            job_title=workspace.job_title,
            jd_text=jd_text[:2500],
            candidate_name=candidate.full_name,
            cv_markdown=(cleaned_md or "No extracted CV text.")[:9000],
            chat_history="\n".join(hist_lines) or "None",
            question=question.strip(),
        )
        res = GeminiClientService.generate_text(prompt, temperature=0.2)
        if res.text:
            return {
                "answer": res.text,
                "model_name": res.model_name,
                "token_usage": res.usage_dict,
            }

        # Keyword search fallback across CV lines
        q_tokens = [w for w in re.findall(r"[a-z0-9]+", question.lower()) if len(w) > 3]
        matching_lines: list[str] = []
        for line in cleaned_md.splitlines():
            low = line.lower()
            if q_tokens and any(tok in low for tok in q_tokens):
                matching_lines.append(line.strip())
            if len(matching_lines) >= 4:
                break

        if matching_lines:
            answer = (
                f"From {candidate.full_name}'s CV, relevant excerpts matching your question include:\n"
                + "\n".join(f"- {ln}" for ln in matching_lines)
            )
        else:
            answer = (
                f"{candidate.full_name}'s CV does not explicitly mention details matching that question. "
                "Consider verifying this directly during the interview."
            )
        return {
            "answer": answer,
            "model_name": "deterministic-fallback",
            "token_usage": {},
        }
