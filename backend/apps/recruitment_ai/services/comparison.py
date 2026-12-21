"""Shared payload builder for side-by-side candidate comparisons."""

from __future__ import annotations

from typing import Any, Iterable

from apps.recruitment_ai.models import RankedCandidate


def build_comparison_payload(
    ranked_rows: Iterable[RankedCandidate],
    *,
    include_source_filename: bool = False,
) -> list[dict[str, Any]]:
    """Serialize ranked candidates into the comparison payload consumed by the bot UI."""
    payload: list[dict[str, Any]] = []
    for row in ranked_rows:
        item = {
            "candidate_id": str(row.candidate_id),
            "candidate_name": row.candidate.full_name,
            "rank": row.rank,
            "overall_score": float(row.overall_score),
            "estimated_experience_years": row.estimated_experience_years,
            "relevant_qualifications": row.relevant_qualifications,
            "criterion_scores": row.criterion_scores,
            "strengths": row.strengths,
            "gaps": row.gaps,
            "verification_required": row.verification_required,
        }
        if include_source_filename:
            item["source_filename"] = (
                row.source_document.original_filename if row.source_document else ""
            )
        payload.append(item)
    return payload
