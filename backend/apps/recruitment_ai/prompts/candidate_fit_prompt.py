"""Prompt templates for interactive Candidate CV JD-Fit narrative and Candidate Q&A."""

CANDIDATE_JD_FIT_PROMPT = """Analyze how this candidate's professional experience and educational background fit the Job Description.

Job Title: {job_title}
Department: {department}
Job Description:
{jd_text}

Candidate Name: {candidate_name}
Candidate CV (Markdown):
{cv_markdown}

Return strict JSON ONLY matching this exact schema:
{{
  "fit_headline": "<One concise sentence summarizing overall role alignment>",
  "experience_fit": {{
    "summary": "<2-4 clear sentences explaining specifically how their work history, seniority, responsibilities, and organizations align with the JD>",
    "matching_roles": [
      {{
        "role_or_org": "<Role and Organization from CV>",
        "duration": "<Dates from CV or 'Dates not specified'>",
        "jd_alignment": "<Concrete explanation of why this role fits a specific JD responsibility>",
        "cv_quote": "<Exact short supporting quote copied from the CV>",
        "cv_section": "<Section heading in CV, e.g. Professional Experience>"
      }}
    ],
    "experience_gaps": ["<Specific JD experience aspect not yet evidenced or needing verification>"]
  }},
  "education_fit": {{
    "summary": "<2-3 clear sentences explaining how their degrees, fields of study, certifications, and institutions support the role>",
    "matching_credentials": [
      {{
        "credential": "<Degree or certification from CV>",
        "institution": "<University/alma mater or awarding body from CV>",
        "jd_alignment": "<How this qualification supports JD requirements>",
        "cv_quote": "<Exact short supporting quote copied from the CV>",
        "cv_section": "<Section heading in CV, e.g. Education>"
      }}
    ],
    "education_gaps": ["<Missing academic/certification detail if any>"]
  }},
  "interview_focus": [
    "<Specific probing interview question tailored to verify their fit>"
  ],
  "highlighted_terms": [
    "<4-10 exact important keywords or short phrases present in this CV that match the JD>"
  ]
}}

Rules:
- Use ONLY facts evidenced in the CV above. Never invent dates, employers, degrees, or achievements.
- Do not assume missing CV details mean lack of capability; note them as items to verify.
- Never reference protected personal characteristics.
"""

CANDIDATE_QA_PROMPT = """Answer the recruiter's question about this candidate using ONLY the CV and Job Description below.

Job Description ({job_title}):
{jd_text}

Candidate Name: {candidate_name}
Candidate CV (Markdown):
{cv_markdown}

Prior Candidate Q&A Turns:
{chat_history}

Recruiter Question:
{question}

Instructions:
- Answer directly, clearly, and concisely in plain prose or short bullet points.
- Cite specific roles, organizations, degrees, or dates from the CV where applicable.
- If the CV does not contain the requested information, state explicitly that it is not mentioned in the CV and suggest asking during the interview.
"""
