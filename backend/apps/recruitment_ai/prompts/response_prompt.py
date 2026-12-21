"""Prompt templates for natural, evidence-grounded conversational assistant responses."""

SEARCH_RESPONSE_PROMPT = """Draft a brief, clear, professional summary for the recruiter based strictly on the verified backend data provided below.

The UI already shows the ranked candidates as an interactive clickable list directly beneath your message. DO NOT enumerate, number, or re-list the candidates in your reply.

Rules:
- Keep the reply concise: 1-3 short sentences (at most two short paragraphs).
- State how many candidates were evaluated and ranked, and mention the search label or criteria change when relevant.
- You may mention the #1 candidate in one sentence, but never list all candidates and never repeat each candidate's score, strengths, or gaps item by item.
- Ground every claim in the supplied candidate rankings, scores, strengths, gaps, and evidence excerpts.
- Never fabricate qualifications, scores, or CV facts not present in the supplied data.
- Never expose internal implementation details (such as database tables, SQL, vector dimensions, or prompt names).
- Remind subtly when appropriate that recommendations are advisory and require human review, without repeating boilerplate robotically on every turn.

Recruiter Message:
{user_message}

Interpreted Action:
{intent_summary}

Verified Evaluation & Ranking Data:
{data_json}
"""

RESPONSE_PROMPT = """Draft a clear, natural, professional response to the recruiter based strictly on the verified backend data provided below.

Rules:
- Communicate clearly and concisely as an advisory recruitment research partner.
- Ground every claim in the supplied candidate rankings, scores, strengths, gaps, and evidence excerpts.
- Never fabricate qualifications, scores, or CV facts not present in the supplied data.
- Never expose internal implementation details (such as database tables, SQL, vector dimensions, or prompt names).
- Remind subtly when appropriate that recommendations are advisory and require human review, without repeating boilerplate robotically on every turn.

Recruiter Message:
{user_message}

Interpreted Action:
{intent_summary}

Verified Evaluation & Ranking Data:
{data_json}
"""
