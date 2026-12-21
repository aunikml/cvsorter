"""Prompt template for classifying natural-language recruiter messages into structured intents."""

INTENT_PROMPT = """Interpret the recruiter's message using the active workspace, Job Description, current search session, and conversation context.

Supported intents (choose EXACTLY ONE):
- INITIAL_CANDIDATE_SEARCH: First or fresh search against the Job Description.
- ADDITIONAL_CRITERION_SEARCH: Recruiter asks to ALSO search/prioritize an extra criterion (e.g., "sales as well", "prioritize international development", "at least 5 years experience") while preserving the JD baseline.
- MODIFY_SEARCH_CRITERIA: Recruiter adjusts weights or modifies active criteria.
- REMOVE_SEARCH_CRITERIA: Recruiter removes an added criterion (e.g., "remove the sales requirement").
- CHANGE_RESULT_LIMIT: Recruiter changes how many candidates to show (e.g., "show me 20 instead", "top 30", "back to 10"). Allowed range: 10 to 30.
- CANDIDATE_COMPARISON: Recruiter asks to compare ranked candidates (e.g., "compare the top five", "compare candidate A and B").
- CANDIDATE_EXPLANATION: Recruiter asks why a candidate ranked higher or about missing qualifications/gaps across top candidates.
- CANDIDATE_DETAILS: Recruiter asks about a specific candidate's background or evidence.
- REFINE_RANKING: Recruiter refines/filters the active candidate ranking (e.g., "only include candidates with >= 5 years experience").
- REPEAT_SEARCH: Recruiter asks to rerun the current search.
- RESET_SEARCH: Recruiter asks to go back to the original JD ranking or start a fresh search.
- GENERAL_RECRUITMENT_QUESTION: General question about the JD, criteria, or recruitment strategy that does not require re-searching.

Return valid JSON strictly matching this schema:
{
  "intent": "ONE_OF_THE_INTENTS_ABOVE",
  "criterion": "string or null (the added/modified/removed criterion, e.g., 'sales experience')",
  "min_experience_years": "number or null (if recruiter explicitly requested a minimum years filter)",
  "reference": "ACTIVE_JOB_DESCRIPTION | ACTIVE_RESULT_SET | NEW_SEARCH",
  "result_limit": 10,
  "candidate_references": ["optional candidate names or rank numbers mentioned, e.g. 'top 5', 'Rank 1'"],
  "preserve_context": true,
  "create_separate_result_set": false,
  "needs_clarification": false,
  "clarification_question": null,
  "reasoning": "brief 1-sentence explanation"
}

Rules:
- Clamp result_limit between 10 and 30. If the user does not specify a limit, preserve the current result_limit ({current_limit}), or default to 10.
- For ADDITIONAL_CRITERION_SEARCH, set preserve_context=true and create_separate_result_set=true.
- For RESET_SEARCH when user says "go back to original JD ranking" or "start a new search", set create_separate_result_set=true.
- Set needs_clarification=true ONLY when the request is genuinely ambiguous and cannot be safely resolved.

Context:
- Workspace: {workspace_name} ({job_title} / {department})
- Active JD Summary: {jd_summary}
- Active Search Mode: {search_mode}
- Active Additional Criteria: {additional_criteria}
- Active Result Limit: {current_limit}
- Top Ranked Candidates in Active Result Set: {active_candidates}
- Recent Conversation Messages:
{recent_messages}

Recruiter Message:
{user_message}
"""
