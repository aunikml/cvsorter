"""Deterministic scoring and ranking engine with strict weight validation."""

from decimal import Decimal
from typing import Any

from apps.recruitment_ai.models import (
    RankedCandidate,
    RecruitmentConversation,
    SearchResultSet,
    SearchSession,
)
from apps.recruitment_ai.utils import clamp_result_limit
from apps.workspaces.models import RecruitmentWorkspace


class RankingValidationError(Exception):
    """Raised when evaluation criteria weights do not sum to 100."""


class RankingEngineService:
    """Computes deterministic weighted overall scores and persists SearchResultSet."""

    @staticmethod
    def validate_weights(criteria: list[dict[str, Any]]) -> None:
        if not criteria:
            raise RankingValidationError("Evaluation criteria list cannot be empty.")
        total = sum(int(c.get("weight", 0)) for c in criteria)
        if total != 100:
            raise RankingValidationError(
                f"Evaluation criteria weights must total 100 (currently {total})."
            )

    @staticmethod
    def compute_overall_score(criterion_scores: list[dict[str, Any]]) -> float:
        total = 0.0
        for crit in criterion_scores:
            score = float(crit.get("score", 0.0))
            weight = float(crit.get("weight", 0.0))
            total += (score * weight) / 100.0
        return round(total, 2)

    @classmethod
    def rank_and_persist(
        cls,
        workspace: RecruitmentWorkspace,
        conversation: RecruitmentConversation,
        search_session: SearchSession,
        criteria: list[dict[str, Any]],
        evaluations: list[dict[str, Any]],
        result_limit: int = 10,
        search_type: str = "jd_baseline",
        label: str = "JD Baseline Ranking",
        min_experience_years: float | None = None,
        token_usage: dict[str, Any] | None = None,
    ) -> SearchResultSet:
        cls.validate_weights(criteria)

        scored_entries: list[dict[str, Any]] = []
        seen_candidates: set[str] = set()

        for ev in evaluations:
            cid = str(ev["candidate_id"])
            if cid in seen_candidates:
                continue

            if min_experience_years is not None:
                exp_val = ev.get("estimated_experience_years")
                if exp_val is not None and float(exp_val) < float(min_experience_years):
                    continue

            seen_candidates.add(cid)
            crit_scores = ev.get("criteria") or []
            overall = cls.compute_overall_score(crit_scores)
            high_conf_count = sum(
                1 for c in crit_scores if c.get("confidence") == "high"
            )
            evidence_count = len(ev.get("evidence") or [])
            confidence_ratio = (
                high_conf_count / len(crit_scores) if crit_scores else 0.0
            )

            scored_entries.append(
                {
                    "eval": ev,
                    "overall_score": overall,
                    "high_conf_count": high_conf_count,
                    "evidence_count": evidence_count,
                    "confidence_ratio": round(confidence_ratio, 3),
                    "retrieval_score": float(ev.get("retrieval_score", 0.0)),
                    "candidate_name": str(ev.get("candidate_name") or "").lower(),
                }
            )

        # Deterministic sort + consistent tie-breaking policy
        scored_entries.sort(
            key=lambda x: (
                -x["overall_score"],
                -x["high_conf_count"],
                -x["evidence_count"],
                -x["retrieval_score"],
                x["candidate_name"],
            )
        )

        capped_limit = clamp_result_limit(result_limit)
        top_entries = scored_entries[:capped_limit]

        result_set = SearchResultSet.objects.create(
            workspace=workspace,
            conversation=conversation,
            search_session=search_session,
            search_type=search_type,
            label=label[:255],
            criteria_snapshot=criteria,
            total_candidates_evaluated=len(scored_entries),
            result_limit=capped_limit,
            token_usage=token_usage or {},
        )

        ranked_objects: list[RankedCandidate] = []
        for rank_idx, entry in enumerate(top_entries, start=1):
            ev = entry["eval"]
            ranked_objects.append(
                RankedCandidate(
                    result_set=result_set,
                    candidate_id=ev["candidate_id"],
                    source_document_id=ev.get("source_document_id"),
                    rank=rank_idx,
                    overall_score=Decimal(f"{entry['overall_score']:.2f}"),
                    criterion_scores=ev.get("criteria") or [],
                    evidence=ev.get("evidence") or [],
                    strengths=ev.get("strengths") or [],
                    gaps=ev.get("gaps") or [],
                    verification_required=ev.get("verification_required") or [],
                    relevant_qualifications=ev.get("relevant_qualifications") or "",
                    estimated_experience_years=ev.get("estimated_experience_years"),
                    confidence_score=entry["confidence_ratio"],
                    retrieval_score=entry["retrieval_score"],
                )
            )

        if ranked_objects:
            RankedCandidate.objects.bulk_create(ranked_objects)

        search_session.result_set_id = result_set.id
        search_session.result_limit = capped_limit
        search_session.criteria_snapshot = criteria
        search_session.save(
            update_fields=["result_set_id", "result_limit", "criteria_snapshot", "updated_at"]
        )

        conversation.active_result_set = result_set
        conversation.save(update_fields=["active_result_set", "updated_at"])

        return result_set
