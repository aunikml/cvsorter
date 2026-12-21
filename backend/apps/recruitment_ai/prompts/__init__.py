"""Versioned prompt templates and safe placeholder rendering for Recruitment AI."""

PROMPT_VERSION = "v1.0"


def render_prompt(template: str, **kwargs: object) -> str:
    """Safely substitute `{key}` placeholders without colliding with JSON braces."""
    rendered = template
    for key, value in kwargs.items():
        rendered = rendered.replace("{" + key + "}", str(value))
    return rendered
