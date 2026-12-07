"""Stage 1: read the brief, split it into numbered facts, have the model tag each one.

Fact text is kept verbatim from the brief. The model only assigns tags, so every
number in the story can be traced back to the brief word for word.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .config import Settings
from .llm import complete_json
from .schemas import TAGS, Conflict, Fact, Intake
from .skill import skill_section
from .textutil import sentences


@dataclass
class Block:
    section: str
    text: str
    keep_whole: bool = False  # table rows: "label: value"


def _md_blocks(text: str) -> list[Block]:
    blocks: list[Block] = []
    section = ""
    para: list[str] = []

    def flush() -> None:
        if para:
            blocks.append(Block(section, " ".join(para)))
            para.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            flush()
            continue
        if m := re.match(r"^#{1,6}\s+(.*)", line):
            flush()
            section = m.group(1).strip()
            continue
        if re.match(r"^\|?\s*:?-{3,}", line):  # table separator row
            continue
        if line.startswith("|"):
            flush()
            cells = [c.strip() for c in line.strip("|").split("|")]
            cells = [c for c in cells if c]
            if len(cells) >= 2:
                blocks.append(Block(section, f"{cells[0]}: {' '.join(cells[1:])}", True))
            elif cells:
                blocks.append(Block(section, cells[0], True))
            continue
        if m := re.match(r"^(?:[-*+]|\d+[.)])\s+(.*)", line):
            flush()
            blocks.append(Block(section, m.group(1).strip()))
            continue
        para.append(line)
    flush()
    return blocks


def _docx_blocks(path: Path) -> list[Block]:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = docx.Document(str(path))
    blocks: list[Block] = []
    section = ""
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, doc)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name or "").lower() if p.style is not None else ""
            if style.startswith("heading") or style == "title":
                section = text
            else:
                blocks.append(Block(section, text))
        elif tag == "tbl":
            table = Table(child, doc)
            for row in table.rows:
                cells: list[str] = []
                for c in row.cells:
                    t = c.text.strip()
                    if t and (not cells or cells[-1] != t):  # merged cells repeat
                        cells.append(t)
                if len(cells) >= 2:
                    blocks.append(Block(section, f"{cells[0]}: {' '.join(cells[1:])}", True))
                elif cells:
                    blocks.append(Block(section, cells[0], True))
    return blocks


def read_brief(path: Path) -> list[Block]:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _docx_blocks(path)
    if suffix in (".md", ".markdown", ".txt"):
        return _md_blocks(path.read_text(encoding="utf-8", errors="replace"))
    raise ValueError(f"Unsupported brief type '{suffix}'. Use .docx or .md.")


def split_facts(blocks: list[Block]) -> list[Fact]:
    """One fact per sentence (or table row). Short lead-in lines become sub-section labels."""
    facts: list[Fact] = []
    label = ""
    last_section = None
    for b in blocks:
        if b.section != last_section:
            label, last_section = "", b.section
        if not b.keep_whole and b.text.endswith(":") and len(b.text.split()) <= 8:
            label = b.text.rstrip(":").strip()
            continue
        section = f"{b.section} / {label}" if label else b.section
        parts = [b.text] if b.keep_whole else sentences(b.text)
        for s in parts:
            facts.append(Fact(id=f"f{len(facts) + 1:03d}", text=s, section=section))
    return facts


def fact_lines(facts: list[Fact], with_tags: bool = False) -> str:
    """Compact listing grouped by section: 'f007 [CONTRACT] text'. Far fewer tokens than JSON."""
    out: list[str] = []
    section = None
    for f in facts:
        if f.section != section:
            section = f.section
            out.append(f"\n## {section or 'Intro'}")
        tag = f" [{f.tag}{', approved' if f.approved else ''}]" if with_tags else ""
        out.append(f"{f.id}{tag} {f.text}")
    return "\n".join(out).strip()


def tag_prompt(facts: list[Fact], customer: str, context: str) -> str:
    return f"""TASK: TAG FACTS

You are tagging facts from a confidential customer brief for a Facilio customer story.
Customer: {customer}
Context from the user: {context or "none"}

Rules (from the skill):
{skill_section("Step 1")}

Facts (id, then text, grouped by brief section):
{fact_lines(facts)}

Return JSON only, in this compact shape:
{{
  "tags": {{"f001": "CONTRACT", "f002": "UNTAGGED"}},
  "approved_quotes": ["<ids of QUOTED facts the brief marks approved for publication>"],
  "conflicts": [{{"a": "<fact id>: <figure>", "b": "<fact id>: <figure>", "used": "<safer figure, with 'about'>"}}],
  "other_customers": ["<company named in the brief that is not {customer} and not a software tool>"]
}}
Tag every id exactly once. Allowed tags: {", ".join(TAGS)}.
"""


def tag_facts(facts: list[Fact], customer: str, context: str, s: Settings) -> Intake:
    data = complete_json(tag_prompt(facts, customer, context), s)
    data = data if isinstance(data, dict) else {}
    tags: dict[str, dict] = {}
    if isinstance(data.get("tags"), dict):  # compact format
        approved = set(data.get("approved_quotes") or [])
        tags = {k: {"tag": v, "approved": k in approved} for k, v in data["tags"].items()}
    for item in data.get("facts", []) or []:  # older list format, still accepted
        if isinstance(item, dict) and item.get("id"):
            tags[item["id"]] = item
    tagged: list[Fact] = []
    for f in facts:
        t = tags.get(f.id, {})
        tag = str(t.get("tag", "UNTAGGED")).upper()
        if tag not in TAGS:
            tag = "UNTAGGED"
        try:
            conf = float(t.get("confidence", 0) or 0)
        except (TypeError, ValueError):
            conf = 0.0
        approved = bool(t.get("approved")) and tag == "QUOTED"
        tagged.append(f.model_copy(update={"tag": tag, "confidence": conf, "approved": approved}))
    conflicts = [
        Conflict(**c) for c in data.get("conflicts", []) if isinstance(c, dict) and c.get("a")
    ]
    others = [
        str(n).strip() for n in data.get("other_customers", [])
        if str(n).strip() and str(n).strip().lower() != customer.lower()
    ]
    return Intake(source="", facts=tagged, conflicts=conflicts, other_customers=others)


def run(brief: Path, customer: str, context: str, s: Settings) -> Intake:
    facts = split_facts(read_brief(brief))
    if not facts:
        raise ValueError(f"No text found in {brief.name}.")
    intake = tag_facts(facts, customer, context, s)
    return intake.model_copy(update={"source": brief.name})
