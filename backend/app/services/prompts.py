"""Prompt template loader for editable Markdown prompts."""

from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"


def load_prompt(name: str) -> str:
    """Load a Markdown prompt template by filename (without .md suffix)."""
    path = PROMPTS_DIR / f"{name}.md"
    return path.read_text(encoding="utf-8")


def render_prompt(name: str, **kwargs: object) -> str:
    """Load and format a prompt template."""
    template = load_prompt(name)
    return template.format(**kwargs)
