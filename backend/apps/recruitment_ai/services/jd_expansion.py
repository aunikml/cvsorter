"""AI-powered Job Description expansion service for Recruitment Workspaces."""

from __future__ import annotations

import logging

from apps.recruitment_ai.prompts import render_prompt
from apps.recruitment_ai.prompts.jd_expansion_prompt import JD_EXPANSION_PROMPT
from apps.recruitment_ai.services.gemini_client import GeminiClientService

logger = logging.getLogger(__name__)

MIN_EXPANDED_LENGTH = 80


class JDExpansionService:
    """Expands a raw job description into a richer, sorter-friendly version."""

    @staticmethod
    def build_prompt(workspace) -> str:
        return render_prompt(
            JD_EXPANSION_PROMPT,
            workspace_name=(workspace.workspace_name or "").strip(),
            job_title=(workspace.job_title or "").strip(),
            department=(workspace.department or "").strip(),
            workspace_description=(workspace.description or "").strip()
            or "No additional workspace notes provided.",
            job_description=(workspace.job_description or "").strip(),
        )

    @staticmethod
    def deterministic_fallback(workspace) -> str:
        """Structured, non-fabricated expansion used when Gemini is unavailable."""
        raw_jd = (workspace.job_description or "").strip()
        notes = (workspace.description or "").strip()
        role_line = (
            f"{workspace.workspace_name} is recruiting a {workspace.job_title} "
            f"for the {workspace.department} team."
        )
        if notes:
            role_line = f"{role_line} {notes}"
        lines = [
            f"# {workspace.job_title} — {workspace.department}",
            "",
            "## Role Overview",
            role_line,
            "",
            "## Key Responsibilities",
            raw_jd or "Responsibilities will be confirmed with the hiring team.",
            "",
            "## Essential Qualifications & Experience",
            f"- Relevant professional experience aligned with the {workspace.job_title} role in {workspace.department}.",
            "- Demonstrated ability to deliver the responsibilities described in the job description above.",
            "",
            "## Technical & Functional Competencies",
            "- Role-relevant technical and functional skills evidenced in the job description and CV.",
            "- Practical problem-solving and delivery capability in a comparable role context.",
            "",
            "## Leadership & Stakeholder Management",
            "- Collaboration with internal and external stakeholders to deliver results.",
            "",
            "## Desirable Qualifications",
            "- Additional directly relevant certifications, training, or domain exposure.",
            "- Prior experience in a comparable role, sector, or operating environment.",
            "",
            "## Screening & Evaluation Focus",
            f"- Depth and recency of experience relevant to {workspace.job_title}.",
            "- Concrete evidence of responsibilities and outcomes from the job description.",
            "- Relevant education, qualifications, and certifications.",
            "- Gaps or claims that require verification during interview.",
        ]
        return "\n".join(lines).strip()

    @classmethod
    def expand(cls, workspace, *, save: bool = True) -> str:
        """Generate (or fall back to) an expanded JD and optionally persist it."""
        raw_jd = (workspace.job_description or "").strip()
        if not raw_jd:
            return ""

        expanded = ""
        if GeminiClientService.is_configured():
            try:
                call_res = GeminiClientService.generate_text(
                    cls.build_prompt(workspace),
                    temperature=0.2,
                )
                candidate = (call_res.text or "").strip()
                if (
                    candidate
                    and not call_res.used_fallback
                    and len(candidate) >= MIN_EXPANDED_LENGTH
                ):
                    expanded = candidate
            except Exception as exc:  # noqa: BLE001 - fall back gracefully
                logger.warning("AI JD expansion failed for workspace=%s: %s", workspace.id, exc)

        if not expanded:
            expanded = cls.deterministic_fallback(workspace)

        if save:
            workspace.expanded_job_description = expanded
            workspace.save(update_fields=["expanded_job_description", "updated_at"])
        return expanded
