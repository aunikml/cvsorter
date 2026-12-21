"""Text normalization, structured Markdown conversion, and lossless CV section partitioning."""

import re
from dataclasses import dataclass, field

SECTION_ALIASES: dict[str, str] = {
    "summary": "Professional Summary",
    "professional summary": "Professional Summary",
    "profile": "Professional Summary",
    "executive summary": "Professional Summary",
    "objective": "Professional Summary",
    "career objective": "Professional Summary",
    "about me": "Professional Summary",
    "experience": "Professional Experience",
    "work experience": "Professional Experience",
    "professional experience": "Professional Experience",
    "employment history": "Professional Experience",
    "career history": "Professional Experience",
    "work history": "Professional Experience",
    "education": "Education",
    "educational qualification": "Education",
    "educational qualifications": "Education",
    "academic qualification": "Education",
    "academic qualifications": "Education",
    "academic background": "Education",
    "qualifications": "Education",
    "skills": "Technical Skills",
    "technical skills": "Technical Skills",
    "computer skill": "Technical Skills",
    "computer skills": "Technical Skills",
    "core competencies": "Technical Skills",
    "technologies": "Technical Skills",
    "certifications": "Certifications",
    "certificates": "Certifications",
    "licenses": "Certifications",
    "projects": "Projects",
    "key projects": "Projects",
    "languages": "Other Relevant Information",
    "language skill": "Other Relevant Information",
    "publications": "Other Relevant Information",
    "awards": "Other Relevant Information",
    "volunteer": "Other Relevant Information",
    "interests": "Other Relevant Information",
    "personal profile": "Other Relevant Information",
    "personal profiles": "Other Relevant Information",
    "personal information": "Other Relevant Information",
    "extra curriculum": "Other Relevant Information",
    "extracurricular activities": "Other Relevant Information",
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)?\d{3,4}[\s.-]?\d{3,4}")
BULLET_RE = re.compile(r"^[•●▪▫◦‣⁃\-*\uf076\uf0b7\uf0d8]+\s*")
PAGE_MARKER_RE = re.compile(r"^\(?page\s+\d+(?:\s+of\s+\d+)?\)?$", re.IGNORECASE)
GENERIC_CV_TITLES = {
    "curriculum vitae",
    "resume",
    "cv",
    "of",
    "biodata",
    "bio-data",
    "bio data",
}


@dataclass
class ParsedCV:
    cleaned_text: str
    markdown_content: str
    sections: dict[str, str] = field(default_factory=dict)
    full_name: str = ""
    email: str | None = None
    phone: str = ""
    summary: str = ""
    skills: list[str] = field(default_factory=list)
    education_entries: list[str] = field(default_factory=list)
    experience_entries: list[str] = field(default_factory=list)
    certification_entries: list[str] = field(default_factory=list)


def normalize_text(raw_text: str) -> str:
    """Clean control characters, normalize bullets, and collapse excessive whitespace."""
    if not raw_text:
        return ""

    text = raw_text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    normalized_lines: list[str] = []
    blank_streak = 0
    for line in lines:
        if not line:
            blank_streak += 1
            if blank_streak <= 1:
                normalized_lines.append("")
        else:
            blank_streak = 0
            normalized_lines.append(line)
    return "\n".join(normalized_lines).strip()


def _detect_heading(line: str) -> str | None:
    stripped = line.strip().rstrip(":").lower()
    if len(stripped) > 50:
        return None
    return SECTION_ALIASES.get(stripped)


def _detect_inline_heading(line: str) -> tuple[str, str] | None:
    """Detect headings that share a line with their first value (e.g. 'Computer Skill : ...')."""
    lower = line.strip().lower()
    for alias, section in sorted(SECTION_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if lower.startswith(alias):
            rest = line.strip()[len(alias) :].lstrip()
            if not rest:
                return section, ""
            if rest.startswith(":"):
                return section, rest[1:].strip()
            if rest.startswith("(") or line.strip()[len(alias) :].startswith(" "):
                # Only treat as inline heading when followed by separator/parenthesis
                if alias in ("experience", "skills", "education", "summary", "objective"):
                    return section, rest
    return None


def _extract_candidate_name(lines: list[str]) -> str:
    for line in lines[:12]:
        candidate_line = line.strip()
        if not candidate_line:
            continue
        lower = candidate_line.lower().rstrip(":")
        if lower in GENERIC_CV_TITLES or PAGE_MARKER_RE.match(candidate_line):
            continue
        if any(tok in lower for tok in ("e-mail", "email", "cell", "phone", "mobile", "http", "www.")):
            continue
        if EMAIL_RE.search(candidate_line):
            continue
        if _detect_heading(candidate_line):
            continue
        words = candidate_line.split()
        if 1 <= len(words) <= 6 and len(candidate_line) <= 65:
            return candidate_line
    return ""


def convert_to_markdown(raw_text: str, fallback_name: str = "Candidate") -> ParsedCV:
    """
    Convert extracted CV text into clean Markdown while preserving all original
    information without inventing missing facts or dropping unmatched text.
    """
    cleaned = normalize_text(raw_text)
    if not cleaned:
        return ParsedCV(
            cleaned_text="",
            markdown_content=f"# {fallback_name}\n\n_No extractable text found._",
            sections={"Other Relevant Information": ""},
            full_name=fallback_name,
        )

    lines = cleaned.split("\n")
    email_match = EMAIL_RE.search(cleaned)
    phone_match = PHONE_RE.search(cleaned[:600])
    inferred_name = _extract_candidate_name(lines) or fallback_name

    sections: dict[str, list[str]] = {}
    current_section = "Other Relevant Information"
    sections[current_section] = []

    for line in lines:
        if not line:
            if sections[current_section] and sections[current_section][-1] != "":
                sections[current_section].append("")
            continue
        if PAGE_MARKER_RE.match(line.strip()):
            continue
        heading = _detect_heading(line)
        if heading:
            current_section = heading
            sections.setdefault(current_section, [])
            continue
        inline_match = _detect_inline_heading(line)
        if inline_match:
            current_section, remainder = inline_match
            sections.setdefault(current_section, [])
            if remainder:
                formatted = BULLET_RE.sub("- ", remainder) if BULLET_RE.match(remainder) else remainder
                sections[current_section].append(formatted)
            continue
        formatted = BULLET_RE.sub("- ", line) if BULLET_RE.match(line) else line
        sections[current_section].append(formatted)

    ordered_headings = [
        "Professional Summary",
        "Education",
        "Professional Experience",
        "Technical Skills",
        "Projects",
        "Certifications",
        "Other Relevant Information",
    ]

    md_parts: list[str] = [f"# {inferred_name}", ""]
    section_texts: dict[str, str] = {}

    # Preserve canonical section order while retaining every non-empty section
    all_sections = list(ordered_headings) + [
        s for s in sections.keys() if s not in ordered_headings
    ]
    for section_name in all_sections:
        section_lines = sections.get(section_name, [])
        body = "\n".join(section_lines).strip()
        if not body:
            continue
        section_texts[section_name] = body
        md_parts.append(f"## {section_name}")
        md_parts.append("")
        md_parts.append(body)
        md_parts.append("")

    markdown_content = "\n".join(md_parts).strip()

    skills_raw = section_texts.get("Technical Skills", "")
    skills = [
        s.strip(" -•\t")
        for s in re.split(r"[,|\n;/]+", skills_raw)
        if 1 < len(s.strip(" -•\t")) <= 50
    ][:50]

    def _non_empty_lines(text: str) -> list[str]:
        return [ln.lstrip("- ").strip() for ln in text.split("\n") if ln.strip()][:30]

    return ParsedCV(
        cleaned_text=cleaned,
        markdown_content=markdown_content,
        sections=section_texts,
        full_name=inferred_name,
        email=email_match.group(0) if email_match else None,
        phone=phone_match.group(0).strip() if phone_match else "",
        summary=section_texts.get("Professional Summary", "")[:1000],
        skills=skills,
        education_entries=_non_empty_lines(section_texts.get("Education", "")),
        experience_entries=_non_empty_lines(
            section_texts.get("Professional Experience", "")
        ),
        certification_entries=_non_empty_lines(section_texts.get("Certifications", "")),
    )
