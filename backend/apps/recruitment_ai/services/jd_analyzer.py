"""Job Description Analyzer service with SHA-256 caching and weight normalization."""

import hashlib
import logging
import re
from typing import Any

from apps.recruitment_ai.models import JDAnalysis
from apps.recruitment_ai.prompts import PROMPT_VERSION, render_prompt
from apps.recruitment_ai.prompts.jd_analysis_prompt import JD_ANALYSIS_PROMPT
from apps.recruitment_ai.services.gemini_client import GeminiClientService
from apps.workspaces.models import RecruitmentWorkspace

logger = logging.getLogger(__name__)


def normalize_criteria_weights(criteria: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Validate and normalize evaluation criteria weights so positive integer
    weights sum to EXACTLY 100.
    """
    if not criteria:
        return [
            {
                "criterion": "Relevant professional experience",
                "weight": 35,
                "importance": "essential",
                "evidence_required": True,
                "description": "Direct and progressive experience aligned with the role.",
            },
            {
                "criterion": "Technical and functional competencies",
                "weight": 30,
                "importance": "essential",
                "evidence_required": True,
                "description": "Demonstrated skills, tools, and operational capabilities.",
            },
            {
                "criterion": "Education and qualifications",
                "weight": 20,
                "importance": "essential",
                "evidence_required": True,
                "description": "Relevant academic degrees and professional certifications.",
            },
            {
                "criterion": "Leadership and stakeholder management",
                "weight": 15,
                "importance": "important",
                "evidence_required": True,
                "description": "Team coordination, communication, and delivery ownership.",
            },
        ]

    cleaned: list[dict[str, Any]] = []
    raw_weights: list[float] = []
    for item in criteria:
        name = str(item.get("criterion") or item.get("name") or "").strip()
        if not name:
            continue
        try:
            w = max(1.0, float(item.get("weight", 10)))
        except (TypeError, ValueError):
            w = 10.0
        importance = str(item.get("importance") or "important").lower()
        if importance not in ("essential", "important", "desirable"):
            importance = "important"
        cleaned.append(
            {
                "criterion": name[:120],
                "weight": int(round(w)),
                "importance": importance,
                "evidence_required": bool(item.get("evidence_required", True)),
                "description": str(item.get("description") or "").strip()[:300],
            }
        )
        raw_weights.append(w)

    if not cleaned:
        return normalize_criteria_weights([])

    total_raw = sum(raw_weights) or len(cleaned)
    scaled = [max(1, int(round((w / total_raw) * 100))) for w in raw_weights]
    diff = 100 - sum(scaled)
    # Adjust largest weight(s) to guarantee exact sum of 100
    order = sorted(range(len(scaled)), key=lambda i: scaled[i], reverse=True)
    idx = 0
    while diff != 0:
        pos = order[idx % len(order)]
        if diff > 0:
            scaled[pos] += 1
            diff -= 1
        elif scaled[pos] > 1:
            scaled[pos] -= 1
            diff += 1
        idx += 1

    for i, item in enumerate(cleaned):
        item["weight"] = scaled[i]

    return cleaned


class JDAnalyzerService:
    """Extracts structured evaluation frameworks from workspace Job Descriptions."""

    @staticmethod
    def compute_jd_hash(workspace: RecruitmentWorkspace) -> str:
        payload = "\n".join(
            [
                (workspace.job_title or "").strip(),
                (workspace.department or "").strip(),
                (workspace.job_description or "").strip(),
            ]
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @classmethod
    def get_or_analyze(
        cls,
        workspace: RecruitmentWorkspace,
        force: bool = False,
    ) -> JDAnalysis:
        """
        Return cached JDAnalysis if workspace JD is unchanged; otherwise run
        Gemini Flash analysis (or deterministic fallback if API key is unset).
        """
        jd_hash = cls.compute_jd_hash(workspace)
        if not force:
            cached = (
                JDAnalysis.objects.filter(
                    workspace=workspace,
                    jd_hash=jd_hash,
                    is_active=True,
                )
                .order_by("-updated_at")
                .first()
            )
            if cached:
                return cached

        jd_text = (workspace.job_description or "").strip() or (
            f"Position: {workspace.job_title}\n"
            f"Department: {workspace.department}\n"
            f"Overview: {workspace.description or workspace.workspace_name}"
        )

        prompt = render_prompt(
            JD_ANALYSIS_PROMPT,
            workspace_name=workspace.workspace_name,
            job_title=workspace.job_title,
            department=workspace.department,
            job_description=jd_text,
        )

        result = GeminiClientService.generate_json(prompt)
        parsed = result.parsed_json if isinstance(result.parsed_json, dict) else None

        if parsed:
            criteria = normalize_criteria_weights(parsed.get("evaluation_criteria") or [])
            analyzed_data = {
                "position_title": parsed.get("position_title") or workspace.job_title,
                "department": parsed.get("department") or workspace.department,
                "role_summary": parsed.get("role_summary") or "",
                "key_responsibilities": parsed.get("key_responsibilities") or [],
                "essential_qualifications": parsed.get("essential_qualifications") or [],
                "desirable_qualifications": parsed.get("desirable_qualifications") or [],
                "required_professional_experience": parsed.get(
                    "required_professional_experience"
                )
                or "",
                "required_sector_experience": parsed.get("required_sector_experience") or [],
                "technical_competencies": parsed.get("technical_competencies") or [],
                "functional_competencies": parsed.get("functional_competencies") or [],
                "leadership_requirements": parsed.get("leadership_requirements") or [],
                "management_requirements": parsed.get("management_requirements") or [],
                "additional_competencies": parsed.get("additional_competencies") or [],
            }
            model_used = result.model_name
            token_usage = result.usage_dict
        else:
            analyzed_data, criteria = cls._deterministic_fallback(workspace, jd_text)
            model_used = "deterministic-fallback"
            token_usage = {}

        JDAnalysis.objects.filter(workspace=workspace, is_active=True).update(
            is_active=False
        )
        return JDAnalysis.objects.create(
            workspace=workspace,
            jd_hash=jd_hash,
            raw_jd_snapshot=jd_text,
            analyzed_data=analyzed_data,
            evaluation_criteria=criteria,
            model_name=model_used,
            prompt_version=PROMPT_VERSION,
            token_usage=token_usage,
            is_active=True,
        )

    @staticmethod
    def _deterministic_fallback(
        workspace: RecruitmentWorkspace,
        jd_text: str,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        lines = [ln.strip("-• ").strip() for ln in jd_text.splitlines() if ln.strip()]
        exp_match = re.search(r"(\d+)\+?\s*(?:years?|yrs?)", jd_text, re.IGNORECASE)
        req_exp = f"{exp_match.group(1)}+ years" if exp_match else "Relevant role experience"

        analyzed = {
            "position_title": workspace.job_title,
            "department": workspace.department,
            "role_summary": lines[0] if lines else f"{workspace.job_title} in {workspace.department}",
            "key_responsibilities": lines[:6],
            "essential_qualifications": [],
            "desirable_qualifications": [],
            "required_professional_experience": req_exp,
            "required_sector_experience": [workspace.department],
            "technical_competencies": [],
            "functional_competencies": [],
            "leadership_requirements": [],
            "management_requirements": [],
            "additional_competencies": [],
        }
        criteria = normalize_criteria_weights(
            [
                {
                    "criterion": "Relevant professional experience",
                    "weight": 30,
                    "importance": "essential",
                    "evidence_required": True,
                    "description": f"Experience aligned with {workspace.job_title} ({req_exp}).",
                },
                {
                    "criterion": "Technical and functional competencies",
                    "weight": 25,
                    "importance": "essential",
                    "evidence_required": True,
                    "description": "Core functional skills stated in the Job Description.",
                },
                {
                    "criterion": "Sector and domain experience",
                    "weight": 20,
                    "importance": "important",
                    "evidence_required": True,
                    "description": f"Background in {workspace.department} or related sector.",
                },
                {
                    "criterion": "Education and qualifications",
                    "weight": 15,
                    "importance": "essential",
                    "evidence_required": True,
                    "description": "Academic degrees and certifications.",
                },
                {
                    "criterion": "Leadership and communication",
                    "weight": 10,
                    "importance": "important",
                    "evidence_required": True,
                    "description": "Team leadership, coordination, and stakeholder skills.",
                },
            ]
        )
        return analyzed, criteria
