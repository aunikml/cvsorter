"""Natural-language response generator grounded strictly in evaluated ranking data."""

import json
from typing import Any

from apps.recruitment_ai.models import RankedCandidate, SearchResultSet
from apps.recruitment_ai.prompts import render_prompt
from apps.recruitment_ai.prompts.response_prompt import (
    RESPONSE_PROMPT,
    SEARCH_RESPONSE_PROMPT,
)
from apps.recruitment_ai.services.gemini_client import GeminiClientService


class ResponseGeneratorService:
    """Generates transparent, non-robotic assistant responses from verified backend data."""

    @classmethod
    def generate_search_response(
        cls,
        user_message: str,
        intent_info: dict[str, Any],
        result_set: SearchResultSet,
    ) -> tuple[str, dict[str, Any]]:
        ranked = list(
            RankedCandidate.objects.filter(result_set=result_set)
            .select_related("candidate", "source_document")
            .order_by("rank")
        )

        payload = {
            "search_label": result_set.label,
            "search_type": result_set.search_type,
            "result_limit": result_set.result_limit,
            "total_candidates_evaluated": result_set.total_candidates_evaluated,
            "criteria": result_set.criteria_snapshot,
            "top_candidates": [
                {
                    "rank": r.rank,
                    "candidate_name": r.candidate.full_name,
                    "overall_score": float(r.overall_score),
                    "strengths": r.strengths[:3],
                    "gaps": r.gaps[:2],
                    "evidence_count": len(r.evidence or []),
                }
                for r in ranked
            ],
        }

        if not ranked:
            return (
                f"No processed CVs matched the criteria in this workspace yet ({result_set.label}). "
                "Please ensure candidate CVs have finished processing in CV Collection.",
                {},
            )

        prompt = render_prompt(
            SEARCH_RESPONSE_PROMPT,
            user_message=user_message,
            intent_summary=f"{intent_info.get('intent')} ({result_set.label})",
            data_json=json.dumps(payload, indent=2),
        )
        call_res = GeminiClientService.generate_text(prompt)
        if call_res.text:
            return call_res.text, call_res.usage_dict

        # Concise deterministic fallback: the interactive candidate list is rendered
        # by the UI, so the prose must not duplicate it.
        return (
            f"I evaluated **{result_set.total_candidates_evaluated}** candidate(s) for "
            f"**{result_set.label}** and ranked the top **{len(ranked)}** "
            f"(limit: {result_set.result_limit}). Use the interactive list below to open "
            "any candidate's CV and JD fit, compare candidates, or ask follow-up questions.",
            {},
        )

    @classmethod
    def generate_comparison_response(
        cls,
        user_message: str,
        candidates_data: list[dict[str, Any]],
    ) -> tuple[str, dict[str, Any]]:
        if not candidates_data:
            return (
                "There are no ranked candidates in the active result set to compare yet. "
                "Run a search first (for example: 'Show me the best 10 candidates for this position').",
                {},
            )

        prompt = render_prompt(
            RESPONSE_PROMPT,
            user_message=user_message,
            intent_summary=f"CANDIDATE_COMPARISON ({len(candidates_data)} candidates)",
            data_json=json.dumps({"compared_candidates": candidates_data}, indent=2),
        )
        call_res = GeminiClientService.generate_text(prompt)
        if call_res.text:
            return call_res.text, call_res.usage_dict

        lines = [f"Comparison of **{len(candidates_data)}** candidate(s):", ""]
        for c in candidates_data:
            strengths = "; ".join(c.get("strengths") or []) or "See detailed breakdown"
            gaps = "; ".join(c.get("gaps") or []) or "No major gaps flagged"
            lines.append(
                f"- **#{c.get('rank', '-')} {c['candidate_name']} ({c['overall_score']}/100)** — Strengths: {strengths}. Gaps/Verification: {gaps}."
            )
        return "\n".join(lines), {}

    @classmethod
    def generate_explanation_or_qa_response(
        cls,
        user_message: str,
        intent_name: str,
        context_data: dict[str, Any],
    ) -> tuple[str, dict[str, Any]]:
        prompt = render_prompt(
            RESPONSE_PROMPT,
            user_message=user_message,
            intent_summary=intent_name,
            data_json=json.dumps(context_data, indent=2),
        )
        call_res = GeminiClientService.generate_text(prompt)
        if call_res.text:
            return call_res.text, call_res.usage_dict

        candidates = context_data.get("candidates") or []
        if candidates:
            top = candidates[0]
            return (
                f"Based on the active evaluation ({context_data.get('result_label', 'JD Ranking')}), "
                f"**#{top['rank']} {top['candidate_name']}** leads at **{top['overall_score']}/100**. "
                f"Key gaps noted across the top candidates include: "
                f"{'; '.join(top.get('gaps') or ['Review criterion breakdown for details'])}.",
                {},
            )
        return (
            "I can help analyze this workspace's Job Description, rank candidates, compare top matches, "
            "or explain criterion evidence. Ask me to show the top 10 candidates whenever you're ready.",
            {},
        )
