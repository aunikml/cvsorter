"""Conversational Intent Interpreter classifying natural-language recruiter messages."""

import json
import re
from typing import Any

from apps.recruitment_ai.models import (
    ConversationMessage,
    JDAnalysis,
    RecruitmentConversation,
    SearchMode,
    SearchSession,
)
from apps.recruitment_ai.prompts import render_prompt
from apps.recruitment_ai.prompts.intent_prompt import INTENT_PROMPT
from apps.recruitment_ai.services.gemini_client import GeminiClientService
# Re-exported here for backwards-compatible imports.
from apps.recruitment_ai.utils import (  # noqa: F401
    WORD_NUMBERS,
    clamp_result_limit,
    parse_number_token,
)

VALID_INTENTS = {
    "INITIAL_CANDIDATE_SEARCH",
    "ADDITIONAL_CRITERION_SEARCH",
    "MODIFY_SEARCH_CRITERIA",
    "REMOVE_SEARCH_CRITERIA",
    "CHANGE_RESULT_LIMIT",
    "CANDIDATE_COMPARISON",
    "CANDIDATE_EXPLANATION",
    "CANDIDATE_DETAILS",
    "REFINE_RANKING",
    "REPEAT_SEARCH",
    "RESET_SEARCH",
    "GENERAL_RECRUITMENT_QUESTION",
}


def _intent_payload(
    intent: str,
    *,
    criterion: str | None = None,
    min_experience_years: float | None = None,
    reference: str = "ACTIVE_JOB_DESCRIPTION",
    result_limit: int = 10,
    candidate_references: list[Any] | None = None,
    preserve_context: bool = True,
    create_separate_result_set: bool = False,
    needs_clarification: bool = False,
    clarification_question: str | None = None,
    reasoning: str = "",
) -> dict[str, Any]:
    return {
        "intent": intent,
        "criterion": criterion,
        "min_experience_years": min_experience_years,
        "reference": reference,
        "result_limit": result_limit,
        "candidate_references": list(candidate_references or []),
        "preserve_context": preserve_context,
        "create_separate_result_set": create_separate_result_set,
        "needs_clarification": needs_clarification,
        "clarification_question": clarification_question,
        "reasoning": reasoning,
    }


class IntentInterpreterService:
    """Interprets recruiter instructions using compact workspace and session context."""

    @classmethod
    def interpret(
        cls,
        user_message: str,
        conversation: RecruitmentConversation,
        jd_analysis: JDAnalysis,
        active_session: SearchSession | None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """
        Return (validated_intent_dict, token_usage_dict).
        """
        current_limit = active_session.result_limit if active_session else 10
        additional_criteria = active_session.additional_criteria if active_session else []
        search_mode = active_session.search_mode if active_session else SearchMode.INITIAL_JD

        recent_msgs = list(
            ConversationMessage.objects.filter(conversation=conversation)
            .order_by("-created_at")[:6]
        )
        recent_msgs.reverse()
        recent_lines = "\n".join(
            f"- {m.role.upper()}: {m.content[:260]}" for m in recent_msgs
        ) or "None yet."

        active_candidates_summary = "None yet."
        if conversation.active_result_set:
            top_rows = list(
                conversation.active_result_set.ranked_candidates.select_related(
                    "candidate"
                ).order_by("rank")[:10]
            )
            if top_rows:
                active_candidates_summary = "; ".join(
                    f"#{r.rank} {r.candidate.full_name} ({r.overall_score}/100)"
                    for r in top_rows
                )

        jd_summary = (
            jd_analysis.analyzed_data.get("role_summary")
            or jd_analysis.raw_jd_snapshot[:400]
        )

        prompt = render_prompt(
            INTENT_PROMPT,
            workspace_name=conversation.workspace.workspace_name,
            job_title=conversation.workspace.job_title,
            department=conversation.workspace.department,
            jd_summary=jd_summary,
            search_mode=search_mode,
            additional_criteria=json.dumps(additional_criteria),
            current_limit=current_limit,
            active_candidates=active_candidates_summary,
            recent_messages=recent_lines,
            user_message=user_message,
        )

        call_res = GeminiClientService.generate_json(prompt)
        parsed = call_res.parsed_json if isinstance(call_res.parsed_json, dict) else None

        if parsed and parsed.get("intent") in VALID_INTENTS:
            validated = cls._validate_intent_payload(parsed, current_limit)
            return validated, call_res.usage_dict

        fallback = cls._deterministic_fallback(
            user_message=user_message,
            current_limit=current_limit,
            has_active_result=bool(conversation.active_result_set),
        )
        return fallback, {}

    @staticmethod
    def _validate_intent_payload(raw: dict[str, Any], current_limit: int) -> dict[str, Any]:
        intent = raw.get("intent", "INITIAL_CANDIDATE_SEARCH")
        if intent not in VALID_INTENTS:
            intent = "GENERAL_RECRUITMENT_QUESTION"

        limit = clamp_result_limit(raw.get("result_limit"), fallback=current_limit)

        min_exp = raw.get("min_experience_years")
        if min_exp is not None:
            try:
                min_exp = float(min_exp)
            except (TypeError, ValueError):
                min_exp = None

        return _intent_payload(
            intent,
            criterion=(str(raw.get("criterion")).strip() if raw.get("criterion") else None),
            min_experience_years=min_exp,
            reference=raw.get("reference") or "ACTIVE_JOB_DESCRIPTION",
            result_limit=limit,
            candidate_references=list(raw.get("candidate_references") or []),
            preserve_context=bool(raw.get("preserve_context", True)),
            create_separate_result_set=bool(raw.get("create_separate_result_set", False)),
            needs_clarification=bool(raw.get("needs_clarification", False)),
            clarification_question=raw.get("clarification_question"),
            reasoning=str(raw.get("reasoning") or ""),
        )

    @staticmethod
    def _deterministic_fallback(
        user_message: str,
        current_limit: int,
        has_active_result: bool,
    ) -> dict[str, Any]:
        text = (user_message or "").strip()
        lower = text.lower()

        # Extract numeric result limit if requested (10..30)
        limit_match = re.search(
            r"\b(?:top|best|show(?:\s+me)?|limit(?:\s+to)?)\s*(\d+)\b",
            lower,
        )
        if not limit_match:
            limit_match = re.search(r"\b(\d+)\s+instead\b", lower)
        extracted_limit = (
            clamp_result_limit(limit_match.group(1), fallback=current_limit)
            if limit_match
            else current_limit
        )

        # Experience constraint (supports both digits '5' and number words 'five')
        word_alt = "|".join(WORD_NUMBERS.keys())
        exp_match = re.search(
            rf"(?:at\s+least|minimum|min|>=?)\s*(\d+|{word_alt})\s*(?:years?|yrs?)",
            lower,
        )
        min_exp = parse_number_token(exp_match.group(1)) if exp_match else None

        if any(p in lower for p in ("start a new search", "reset search", "original jd", "go back to the original")):
            return _intent_payload(
                "RESET_SEARCH",
                result_limit=10,
                create_separate_result_set=True,
                reasoning="Resetting to original JD baseline ranking.",
            )

        if any(p in lower for p in ("remove", "drop", "without the")) and any(
            w in lower for w in ("criterion", "criteria", "requirement", "sales", "filter")
        ):
            criterion = re.sub(
                r".*\b(?:remove|drop)\s+(?:the\s+)?", "", lower
            ).replace("requirement", "").replace("criterion", "").strip(" .")
            return _intent_payload(
                "REMOVE_SEARCH_CRITERIA",
                criterion=criterion or None,
                result_limit=current_limit,
                create_separate_result_set=True,
                reasoning="Removing added search criterion.",
            )

        if "compare" in lower and has_active_result:
            return _intent_payload(
                "CANDIDATE_COMPARISON",
                reference="ACTIVE_RESULT_SET",
                result_limit=current_limit,
                candidate_references=[text],
                reasoning="Comparing ranked candidates from active result set.",
            )

        if (
            any(p in lower for p in ("why", "missing", "gaps", "ranked higher", "explain"))
            and has_active_result
        ):
            return _intent_payload(
                "CANDIDATE_EXPLANATION",
                reference="ACTIVE_RESULT_SET",
                result_limit=current_limit,
                candidate_references=[text],
                reasoning="Explaining rankings or candidate gaps from active result set.",
            )

        if limit_match and has_active_result and any(
            w in lower for w in ("instead", "expand", "show me")
        ) and not any(w in lower for w in ("sales", "prioritize", "also", "as well", "position")):
            return _intent_payload(
                "CHANGE_RESULT_LIMIT",
                reference="ACTIVE_RESULT_SET",
                result_limit=extracted_limit,
                reasoning=f"Updating result limit to {extracted_limit}.",
            )

        if min_exp is not None or "only include" in lower:
            return _intent_payload(
                "REFINE_RANKING",
                criterion=text if min_exp is None else f"at least {int(min_exp)} years experience",
                min_experience_years=min_exp,
                reference="ACTIVE_RESULT_SET",
                result_limit=extracted_limit,
                create_separate_result_set=True,
                reasoning="Refining active ranking with experience/filter constraint.",
            )

        if any(p in lower for p in ("as well", "also", "prioritize", "additional", "with ")) and has_active_result:
            return _intent_payload(
                "ADDITIONAL_CRITERION_SEARCH",
                criterion=text,
                min_experience_years=min_exp,
                result_limit=extracted_limit,
                create_separate_result_set=True,
                reasoning="Adding secondary criterion while keeping JD baseline.",
            )

        if any(w in lower for w in ("best", "top", "find", "sort", "rank", "show", "candidates", "cvs")):
            return _intent_payload(
                "INITIAL_CANDIDATE_SEARCH",
                min_experience_years=min_exp,
                result_limit=extracted_limit,
                create_separate_result_set=True,
                reasoning="Searching and ranking candidates against active JD.",
            )

        return _intent_payload(
            "GENERAL_RECRUITMENT_QUESTION",
            result_limit=current_limit,
            reasoning="Answering general recruitment question in workspace context.",
        )
