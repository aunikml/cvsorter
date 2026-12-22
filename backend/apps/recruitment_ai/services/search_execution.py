"""Shared search-session criteria resolution and candidate evaluation pipeline."""

from __future__ import annotations

from typing import Any

from apps.recruitment_ai.models import SearchResultSet, SearchSession
from apps.recruitment_ai.services.candidate_evaluator import CandidateEvaluatorService
from apps.recruitment_ai.services.candidate_retriever import CandidateRetrieverService
from apps.recruitment_ai.services.jd_analyzer import (
    JDAnalyzerService,
    normalize_criteria_weights,
)
from apps.recruitment_ai.services.ranking_engine import RankingEngineService
from apps.recruitment_ai.utils import clamp_result_limit


def build_criteria_with_additions(
    base_criteria: list[dict[str, Any]],
    additional_criteria: list[str],
) -> list[dict[str, Any]]:
    """
    Preserve the original JD evaluation framework as the baseline while blending
    explicit additional recruiter criteria so total weights always equal 100.
    """
    if not additional_criteria:
        return normalize_criteria_weights(base_criteria)

    combined = [dict(c) for c in base_criteria]
    for added in additional_criteria:
        cleaned = added.strip()
        if not cleaned:
            continue
        combined.append(
            {
                "criterion": f"Additional focus: {cleaned}"[:120],
                "weight": 25,
                "importance": "important",
                "evidence_required": True,
                "description": f"Recruiter-requested criterion: {cleaned}",
            }
        )
    return normalize_criteria_weights(combined)


class SearchExecutionService:
    """Single execution path for conversational, limit-update, and rerun searches."""

    @staticmethod
    def resolve_criteria(
        session: SearchSession,
        jd_analysis=None,
    ) -> list[dict[str, Any]]:
        jd_analysis = jd_analysis or JDAnalyzerService.get_or_analyze(session.workspace)
        return session.criteria_snapshot or build_criteria_with_additions(
            jd_analysis.evaluation_criteria,
            session.additional_criteria,
        )

    @staticmethod
    def build_session_label(session: SearchSession, limit: int) -> str:
        if session.additional_criteria:
            return f"JD + {', '.join(session.additional_criteria)} (Top {limit})"
        return f"JD Baseline Ranking (Top {limit})"

    @classmethod
    def execute(
        cls,
        *,
        session: SearchSession,
        criteria: list[dict[str, Any]],
        jd_context: str,
        search_type: str,
        label: str,
    ) -> tuple[SearchResultSet, dict[str, Any]]:
        """Retrieve the workspace pool, evaluate it against criteria, and persist the ranking."""
        workspace = session.workspace
        limit = clamp_result_limit(session.result_limit)

        pool = CandidateRetrieverService.retrieve(
            workspace=workspace,
            query_text=jd_context,
            additional_criteria=session.additional_criteria,
        )

        # Evaluate enough candidates to honor the requested limit (with a buffer for
        # experience filters when one is active).
        eval_target = max(limit + 5, 15)
        if session.min_experience_years is not None:
            eval_target = max(limit + 20, 35)
        eval_target = min(len(pool), eval_target)

        evaluations, usage = CandidateEvaluatorService.evaluate_pool(
            workspace=workspace,
            retrieved_pool=pool[:eval_target],
            criteria=criteria,
            jd_context=jd_context,
        )
        result_set = RankingEngineService.rank_and_persist(
            workspace=workspace,
            conversation=session.conversation,
            search_session=session,
            criteria=criteria,
            evaluations=evaluations,
            result_limit=limit,
            search_type=search_type,
            label=label,
            min_experience_years=session.min_experience_years,
            token_usage=usage,
        )
        return result_set, usage

    @classmethod
    def execute_session(
        cls,
        session: SearchSession,
        *,
        jd_analysis=None,
        criteria: list[dict[str, Any]] | None = None,
    ) -> SearchResultSet:
        """Re-run an existing session using its stored criteria and result limit."""
        jd_analysis = jd_analysis or JDAnalyzerService.get_or_analyze(session.workspace)
        effective_criteria = criteria or cls.resolve_criteria(session, jd_analysis)
        limit = clamp_result_limit(session.result_limit)
        jd_context = session.base_jd or session.workspace.effective_job_description
        result_set, _usage = cls.execute(
            session=session,
            criteria=effective_criteria,
            jd_context=jd_context,
            search_type=session.search_mode,
            label=cls.build_session_label(session, limit),
        )
        return result_set
