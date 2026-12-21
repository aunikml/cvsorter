"""Prompt template for evidence-based CV evaluation against weighted JD criteria."""

CANDIDATE_EVALUATION_PROMPT = """Evaluate the candidate's CV against the provided evaluation criteria.

Return valid JSON strictly matching this schema:
{
  "candidate_id": "{candidate_id}",
  "criteria": [
    {
      "name": "exact criterion name from the input list",
      "weight": 25,
      "score": 0,
      "evidence": [
        {
          "text": "exact quote or concise factual excerpt from the CV",
          "source_document_id": "{source_document_id}",
          "section": "section name from the CV Markdown",
          "page": 1
        }
      ],
      "context": "relevant employment or education context",
      "confidence": "high | medium | low",
      "assessment": "Strong evidence | Moderate evidence | Limited evidence | Not found | Requires verification",
      "missing_info": "string or null"
    }
  ],
  "strengths": ["factual strength grounded in CV"],
  "gaps": ["factual gap or missing detail"],
  "verification_required": ["specific item requiring interview/reference verification"],
  "estimated_experience_years": 0.0,
  "relevant_qualifications": "concise summary of degrees/certifications found"
}

Strict Evaluation Rules:
1. Evaluate EVERY criterion provided in Evaluation Criteria using its EXACT "name" and "weight".
2. Base scores (0-100) strictly on evidence present in the CV text.
3. Never invent qualifications, work experience, skills, achievements, or employment dates.
4. Distinguish between directly demonstrated experience and inferred relevance.
5. Do NOT interpret missing information as proof that the candidate lacks a capability — mark assessment as "Not found" or "Requires verification".
6. Ignore protected personal attributes or irrelevant biographical fields (age, gender, religion, marital status, height, weight, parents' names, nationality).
7. Assessment scale guidance:
   - Strong evidence: 80-100
   - Moderate evidence: 55-79
   - Limited evidence: 30-54
   - Requires verification: 25-60 (partially indicated, needs confirmation)
   - Not found: 0-20 (no direct evidence in CV)

Evaluation Criteria:
{criteria_json}

Job Description Context:
{jd_context}

Candidate Name: {candidate_name}
Source Document ID: {source_document_id}
Candidate CV (Markdown, personal biographical clutter stripped):
{cv_markdown}
"""
