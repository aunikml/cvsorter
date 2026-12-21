"""Orchestrates multi-turn recruitment conversations, intent routing, and result sets."""

import logging
from typing import Any

from apps.recruitment_ai.models import (
    ConversationMessage,
    MessageRole,
    RankedCandidate,
    RecruitmentConversation,
    SearchMode,
    SearchResultSet,
    SearchSession,
)
from apps.recruitment_ai.prompts import PROMPT_VERSION
from apps.recruitment_ai.services.comparison import build_comparison_payload
from apps.recruitment_ai.services.gemini_client import GeminiClientService
from apps.recruitment_ai.services.intent_interpreter import IntentInterpreterService
from apps.recruitment_ai.services.jd_analyzer import (
    JDAnalyzerService,
    normalize_criteria_weights,
)
from apps.recruitment_ai.services.response_generator import ResponseGeneratorService
from apps.recruitment_ai.services.search_execution import (
    SearchExecutionService,
    build_criteria_with_additions,
)
from apps.recruitment_ai.utils import clamp_result_limit, parse_top_count

logger = logging.getLogger(__name__)


def _merge_usage(*usages: dict[str, Any]) -> dict[str, Any]:
    prompt_t = sum(int(u.get("prompt_tokens", 0) or 0) for u in usages if u)
    out_t = sum(int(u.get("output_tokens", 0) or 0) for u in usages if u)
    cost = sum(float(u.get("estimated_cost_usd", 0.0) or 0.0) for u in usages if u)
    return {
        "model_name": GeminiClientService.get_model_name(),
        "prompt_version": PROMPT_VERSION,
        "prompt_tokens": prompt_t,
        "output_tokens": out_t,
        "total_tokens": prompt_t + out_t,
        "estimated_cost_usd": round(cost, 6),
    }


class ConversationManagerService:
    """Executes conversational recruitment turns and persists state cleanly."""

    @classmethod
    def handle_user_message(
        cls,
        conversation: RecruitmentConversation,
        user_message: str,
        explicit_limit: int | None = None,
    ) -> dict[str, Any]:
        workspace = conversation.workspace
        jd_analysis = JDAnalyzerService.get_or_analyze(workspace)
        active_session = conversation.search_sessions.order_by("-created_at").first()

        # Persist user message first
        user_msg_obj = ConversationMessage.objects.create(
            conversation=conversation,
            role=MessageRole.USER,
            content=user_message,
        )

        intent_data, intent_usage = IntentInterpreterService.interpret(
            user_message=user_message,
            conversation=conversation,
            jd_analysis=jd_analysis,
            active_session=active_session,
        )
        if explicit_limit is not None:
            intent_data["result_limit"] = clamp_result_limit(explicit_limit)

        user_msg_obj.structured_intent = intent_data
        user_msg_obj.token_usage = intent_usage
        user_msg_obj.save(update_fields=["structured_intent", "token_usage"])

        # Handle genuine ambiguity
        if intent_data.get("needs_clarification") and intent_data.get(
            "clarification_question"
        ):
            assistant_msg = ConversationMessage.objects.create(
                conversation=conversation,
                role=MessageRole.ASSISTANT,
                content=intent_data["clarification_question"],
                structured_intent=intent_data,
                token_usage=intent_usage,
                model_name=GeminiClientService.get_model_name(),
                prompt_version=PROMPT_VERSION,
            )
            return {
                "user_message": user_msg_obj,
                "assistant_message": assistant_msg,
                "intent": intent_data,
                "result_set": conversation.active_result_set,
                "comparison": None,
            }

        intent = intent_data["intent"]

        if intent == "CANDIDATE_COMPARISON":
            comp_data, reply_text, resp_usage = cls._handle_comparison(
                conversation=conversation,
                user_message=user_message,
                intent_data=intent_data,
            )
            assistant_msg = ConversationMessage.objects.create(
                conversation=conversation,
                role=MessageRole.ASSISTANT,
                content=reply_text,
                structured_intent=intent_data,
                token_usage=_merge_usage(intent_usage, resp_usage),
                model_name=GeminiClientService.get_model_name(),
                prompt_version=PROMPT_VERSION,
            )
            return {
                "user_message": user_msg_obj,
                "assistant_message": assistant_msg,
                "intent": intent_data,
                "result_set": conversation.active_result_set,
                "comparison": comp_data,
            }

        if intent in ("CANDIDATE_EXPLANATION", "CANDIDATE_DETAILS", "GENERAL_RECRUITMENT_QUESTION"):
            reply_text, resp_usage = cls._handle_explanation_or_qa(
                conversation=conversation,
                jd_analysis=jd_analysis,
                user_message=user_message,
                intent_name=intent,
            )
            assistant_msg = ConversationMessage.objects.create(
                conversation=conversation,
                role=MessageRole.ASSISTANT,
                content=reply_text,
                structured_intent=intent_data,
                token_usage=_merge_usage(intent_usage, resp_usage),
                model_name=GeminiClientService.get_model_name(),
                prompt_version=PROMPT_VERSION,
            )
            return {
                "user_message": user_msg_obj,
                "assistant_message": assistant_msg,
                "intent": intent_data,
                "result_set": conversation.active_result_set,
                "comparison": None,
            }

        # Search / Ranking / Limit / Criteria modification intents
        base_criteria = normalize_criteria_weights(jd_analysis.evaluation_criteria or [])
        result_set, eval_usage = cls._execute_search_intent(
            conversation=conversation,
            base_criteria=base_criteria,
            jd_context=jd_analysis.raw_jd_snapshot,
            active_session=active_session,
            intent_data=intent_data,
        )

        reply_text, resp_usage = ResponseGeneratorService.generate_search_response(
            user_message=user_message,
            intent_info=intent_data,
            result_set=result_set,
        )
        # Link this assistant turn to the result set it produced so the UI can render
        # the inline result block (clickable candidates) directly in the conversation.
        assistant_intent = {
            **intent_data,
            "result_set_id": str(result_set.id),
            "result_set_label": result_set.label,
        }
        assistant_msg = ConversationMessage.objects.create(
            conversation=conversation,
            role=MessageRole.ASSISTANT,
            content=reply_text,
            structured_intent=assistant_intent,
            token_usage=_merge_usage(intent_usage, eval_usage, resp_usage),
            model_name=GeminiClientService.get_model_name(),
            prompt_version=PROMPT_VERSION,
        )
        return {
            "user_message": user_msg_obj,
            "assistant_message": assistant_msg,
            "intent": intent_data,
            "result_set": result_set,
            "comparison": None,
        }

    @classmethod
    def _execute_search_intent(
        cls,
        conversation: RecruitmentConversation,
        base_criteria: list[dict[str, Any]],
        jd_context: str,
        active_session: SearchSession | None,
        intent_data: dict[str, Any],
    ) -> tuple[SearchResultSet, dict[str, Any]]:
        workspace = conversation.workspace
        intent = intent_data["intent"]
        limit = clamp_result_limit(
            intent_data.get("result_limit"),
            fallback=active_session.result_limit if active_session else 10,
        )

        additional_criteria = list(active_session.additional_criteria) if active_session else []
        excluded_criteria = list(active_session.excluded_criteria) if active_session else []
        min_exp = active_session.min_experience_years if active_session else None
        search_mode = SearchMode.INITIAL_JD
        search_type = "jd_baseline"
        label = "JD Baseline Ranking"

        if intent == "RESET_SEARCH":
            additional_criteria = []
            excluded_criteria = []
            min_exp = None
            search_mode = SearchMode.INITIAL_JD
            search_type = "jd_baseline"
            label = "JD Baseline Ranking"

        elif intent == "ADDITIONAL_CRITERION_SEARCH":
            criterion = (intent_data.get("criterion") or "").strip()
            if criterion and criterion not in additional_criteria:
                additional_criteria.append(criterion)
            if intent_data.get("min_experience_years") is not None:
                min_exp = intent_data["min_experience_years"]
            search_mode = SearchMode.ADDITIONAL_CRITERION
            search_type = "additional_criterion"
            label = f"JD + {', '.join(additional_criteria)}"

        elif intent == "REMOVE_SEARCH_CRITERIA":
            to_remove = (intent_data.get("criterion") or "").strip().lower()
            if to_remove:
                additional_criteria = [
                    c
                    for c in additional_criteria
                    if to_remove not in c.lower() and c.lower() not in to_remove
                ]
                excluded_criteria.append(to_remove)
            else:
                additional_criteria = []
            search_mode = (
                SearchMode.ADDITIONAL_CRITERION
                if additional_criteria
                else SearchMode.INITIAL_JD
            )
            search_type = "additional_criterion" if additional_criteria else "jd_baseline"
            label = (
                f"JD + {', '.join(additional_criteria)}"
                if additional_criteria
                else "JD Baseline Ranking"
            )

        elif intent == "REFINE_RANKING":
            if intent_data.get("min_experience_years") is not None:
                min_exp = intent_data["min_experience_years"]
            elif intent_data.get("criterion"):
                additional_criteria.append(intent_data["criterion"])
            search_mode = SearchMode.REFINED
            search_type = "refined_ranking"
            label = (
                f"Refined (>= {int(min_exp)} yrs)"
                if min_exp is not None
                else f"Refined: {', '.join(additional_criteria)}"
            )

        elif intent == "CHANGE_RESULT_LIMIT":
            if active_session:
                search_mode = active_session.search_mode
            search_type = "additional_criterion" if additional_criteria else "jd_baseline"
            label = (
                f"JD + {', '.join(additional_criteria)} (Top {limit})"
                if additional_criteria
                else f"JD Baseline Ranking (Top {limit})"
            )

        elif intent == "MODIFY_SEARCH_CRITERIA":
            criterion = (intent_data.get("criterion") or "").strip()
            if criterion:
                additional_criteria = [criterion]
            search_mode = SearchMode.MODIFIED_CRITERIA
            search_type = "modified_criteria"
            label = f"Modified Criteria: {', '.join(additional_criteria) or 'Custom'}"

        elif intent == "REPEAT_SEARCH" and active_session:
            search_mode = active_session.search_mode
            search_type = "additional_criterion" if additional_criteria else "jd_baseline"
            label = f"Re-run: {search_type}"

        effective_criteria = build_criteria_with_additions(
            base_criteria=base_criteria,
            additional_criteria=additional_criteria,
        )

        # Reuse or create SearchSession
        if intent == "CHANGE_RESULT_LIMIT" and active_session:
            session = active_session
            session.result_limit = limit
            session.save(update_fields=["result_limit", "updated_at"])
        else:
            session = SearchSession.objects.create(
                conversation=conversation,
                workspace=workspace,
                base_jd=jd_context,
                search_mode=search_mode,
                additional_criteria=additional_criteria,
                excluded_criteria=excluded_criteria,
                criteria_snapshot=effective_criteria,
                min_experience_years=min_exp,
                result_limit=limit,
            )

        return SearchExecutionService.execute(
            session=session,
            criteria=effective_criteria,
            jd_context=jd_context,
            search_type=search_type,
            label=label,
        )

    @classmethod
    def _handle_comparison(
        cls,
        conversation: RecruitmentConversation,
        user_message: str,
        intent_data: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], str, dict[str, Any]]:
        active_rs = conversation.active_result_set
        if not active_rs:
            return (
                [],
                "No active ranked result set exists yet. Ask me to rank candidates for this position first.",
                {},
            )

        # Parse count such as "top five" or "top 3"
        count = parse_top_count(user_message, default=4)
        ranked_rows = list(
            RankedCandidate.objects.filter(result_set=active_rs)
            .select_related("candidate", "source_document")
            .order_by("rank")[:count]
        )

        comparison_payload = build_comparison_payload(
            ranked_rows,
            include_source_filename=False,
        )
        reply_text, usage = ResponseGeneratorService.generate_comparison_response(
            user_message=user_message,
            candidates_data=comparison_payload,
        )
        return comparison_payload, reply_text, usage

    @classmethod
    def _handle_explanation_or_qa(
        cls,
        conversation: RecruitmentConversation,
        jd_analysis,
        user_message: str,
        intent_name: str,
    ) -> tuple[str, dict[str, Any]]:
        active_rs = conversation.active_result_set
        candidates_ctx: list[dict[str, Any]] = []
        if active_rs:
            for r in (
                RankedCandidate.objects.filter(result_set=active_rs)
                .select_related("candidate")
                .order_by("rank")[:10]
            ):
                candidates_ctx.append(
                    {
                        "rank": r.rank,
                        "candidate_id": str(r.candidate_id),
                        "candidate_name": r.candidate.full_name,
                        "overall_score": float(r.overall_score),
                        "criterion_scores": r.criterion_scores,
                        "strengths": r.strengths,
                        "gaps": r.gaps,
                        "verification_required": r.verification_required,
                        "evidence": r.evidence[:4],
                    }
                )

        context_data = {
            "workspace": conversation.workspace.workspace_name,
            "job_title": conversation.workspace.job_title,
            "jd_analysis": jd_analysis.analyzed_data,
            "evaluation_criteria": jd_analysis.evaluation_criteria,
            "result_label": active_rs.label if active_rs else None,
            "candidates": candidates_ctx,
        }
        return ResponseGeneratorService.generate_explanation_or_qa_response(
            user_message=user_message,
            intent_name=intent_name,
            context_data=context_data,
        )
