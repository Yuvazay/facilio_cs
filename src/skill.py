"""Load the skill files. Rules live in the skill, not in code."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .config import KNOWN_CUSTOMERS, SKILL_DIR

FOOTER_NOTE = "User numbers, targets and rollout dates are plans, not live results."
CTA_EMAIL = "Running a portfolio on email and spreadsheets?"
CTA_DEFAULT = "See how it would run on yours."


@dataclass(frozen=True)
class Voice:
    banned_words: tuple[str, ...]
    banned_phrases: tuple[str, ...]
    limit_terms: tuple[str, ...]


def _list_under(text: str, heading: str) -> tuple[str, ...]:
    m = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        raise ValueError(f"voice.md has no '## {heading}' section")
    return tuple(ln[2:].strip().lower() for ln in m.group(1).splitlines() if ln.startswith("- "))


@lru_cache(maxsize=4)
def skill_text(skill_dir: Path = SKILL_DIR) -> str:
    return (skill_dir / "SKILL.md").read_text(encoding="utf-8")


def skill_section(heading_prefix: str, skill_dir: Path = SKILL_DIR) -> str:
    """Return one '## ...' section of SKILL.md, e.g. 'Step 1'."""
    text = skill_text(skill_dir)
    m = re.search(rf"^## {re.escape(heading_prefix)}.*?(?=^## |\Z)", text, re.M | re.S)
    if not m:
        raise ValueError(f"SKILL.md has no section starting '## {heading_prefix}'")
    return m.group(0).strip()


@lru_cache(maxsize=4)
def voice(skill_dir: Path = SKILL_DIR) -> Voice:
    text = (skill_dir / "references" / "voice.md").read_text(encoding="utf-8")
    return Voice(
        banned_words=_list_under(text, "Banned words"),
        banned_phrases=_list_under(text, "Banned phrases"),
        limit_terms=_list_under(text, "Limit terms"),
    )


def tone_example(skill_dir: Path = SKILL_DIR) -> str:
    return (skill_dir / "references" / "cbre_tone_example.md").read_text(encoding="utf-8")


def known_customers(path: Path = KNOWN_CUSTOMERS) -> list[str]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]
