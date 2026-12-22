"""Prompt template for expanding a recruiter's raw job description for AI CV sorting."""

JD_EXPANSION_PROMPT = """You are an expert recruitment analyst helping an AI CV-sorting engine understand a role.

Rewrite and expand the recruiter's raw Job Description into a clear, structured, comprehensive Job Description in Markdown that an AI sorter can use to evaluate candidates consistently.

Use ONLY the information provided below. Do NOT invent specific facts such as exact years of experience, named employers, degrees, certifications, or tools that are not stated or strongly implied by the role title, department, notes, or original description.
Where the original description is brief, elaborate professionally on the implied duties and competencies in general terms. If an important detail is genuinely unknown, phrase it as general guidance or "Preferred / To be confirmed" rather than inventing a hard requirement.

Return Markdown with these sections:
1. # Role Overview
2. ## Key Responsibilities
3. ## Essential Qualifications & Experience
4. ## Technical & Functional Competencies
5. ## Leadership & Stakeholder Management (include only if relevant)
6. ## Desirable Qualifications
7. ## Screening & Evaluation Focus (what evidence in CVs should be prioritized)

Keep it concrete, role-specific, and under roughly 900 words. Preserve the original intent, seniority, and domain. Do not include any preamble or commentary outside the Markdown document.

Workspace Name: {workspace_name}
Job Title: {job_title}
Department: {department}
Workspace Notes: {workspace_description}

Original Job Description:
{job_description}
"""
