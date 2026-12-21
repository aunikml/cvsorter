"""Prompt template for structured Job Description analysis and criterion weight proposal."""

JD_ANALYSIS_PROMPT = """Analyze the following Recruitment Workspace Job Description and extract a structured evaluation framework.

Return valid JSON strictly matching this schema:
{
  "position_title": "string",
  "department": "string",
  "role_summary": "string",
  "key_responsibilities": ["string"],
  "essential_qualifications": ["string"],
  "desirable_qualifications": ["string"],
  "required_professional_experience": "string",
  "required_sector_experience": ["string"],
  "technical_competencies": ["string"],
  "functional_competencies": ["string"],
  "leadership_requirements": ["string"],
  "management_requirements": ["string"],
  "additional_competencies": ["string"],
  "evaluation_criteria": [
    {
      "criterion": "string",
      "weight": 25,
      "importance": "essential | important | desirable",
      "evidence_required": true,
      "description": "short description of what evidence counts"
    }
  ]
}

Rules:
- The weights in evaluation_criteria MUST be positive integers that sum to EXACTLY 100.
- Propose 4 to 7 distinct, non-overlapping evaluation criteria tailored specifically to this Job Description.
- Do not fabricate requirements that are not supported by the workspace title, department, or Job Description.
- If the Job Description text is brief, clearly note essential vs desirable criteria based on what is stated.

Workspace Metadata:
- Workspace Name: {workspace_name}
- Job Title: {job_title}
- Department: {department}

Job Description:
{job_description}
"""
