"""Prompt templates for vector-chunk CV cohort extraction and cross-cohort normalization."""

COHORT_EXTRACTION_PROMPT = """Extract accurate, full-name structured cohort metadata from the candidate's CV vector chunks below.

Candidate Name: {candidate_name}

CV Vector Chunks:
{cv_chunks_text}

Return strict JSON ONLY with this exact schema:
{{
  "highest_degree_level": "PhD / Doctorate" | "Master's / MBA" | "Bachelor's" | "Diploma / Certificate" | "Unspecified",
  "degrees": ["<FULL official degree name(s), e.g. Master of Science in Computer Science, Master of Business Administration, Bachelor of Science in Electrical Engineering>"],
  "fields_of_study": ["<Concise normalized academic discipline(s), e.g. Computer Science, Business Administration, Education>"],
  "alma_maters": ["<FULL official university or college name(s) without abbreviations or dates, e.g. University of Dhaka, BRAC University>"],
  "organizations": ["<Normalized employer / organization name(s) without job titles or dates>"],
  "years_of_experience": <number or null>
}}

Critical Rules:
- Expand abbreviated degrees to their FULL official names using your knowledge (for example: "M.Sc. in CS" -> "Master of Science in Computer Science", "MBA" -> "Master of Business Administration", "B.Sc." -> "Bachelor of Science", "BBA" -> "Bachelor of Business Administration", "B.A." -> "Bachelor of Arts").
- Expand well-known university abbreviations to full official names (for example: "DU" -> "University of Dhaka", "BRACU" -> "BRAC University", "NSU" -> "North South University", "BUET" -> "Bangladesh University of Engineering and Technology", "IBA, DU" -> "Institute of Business Administration, University of Dhaka").
- Only list degrees, institutions, and organizations actually evidenced in the CV chunks above. Never invent credentials.
- Never include protected demographic traits (age, gender, religion, marital status, parents' names).
"""

COHORT_NORMALIZATION_PROMPT = """Normalize and merge alias variants across this workspace's CV cohort so counts are exact.

Job Title: {job_title}
Total Unique Candidates: {unique_candidates}

Raw Unique Labels Found:
- Degrees: {raw_degrees_json}
- Fields of Study: {raw_fields_json}
- Alma Maters: {raw_alma_maters_json}
- Organizations: {raw_organizations_json}

Return strict JSON ONLY with this exact schema:
{{
  "degree_aliases": {{"<raw_label>": "<canonical FULL degree name>"}},
  "field_aliases": {{"<raw_label>": "<canonical discipline name>"}},
  "alma_mater_aliases": {{"<raw_label>": "<canonical FULL university name>"}},
  "organization_aliases": {{"<raw_label>": "<canonical organization name>"}},
  "cohort_narrative": "<2-3 concise sentences summarizing candidate pool size, average experience, dominant full degrees, top organizations, and notable alma maters>"
}}

Rules:
- Only map variants that clearly refer to the same degree, field, university, or employer.
- Ensure every canonical degree name is written in full (no raw abbreviations like "MSc", "BSc", "MBA", "BA").
"""
