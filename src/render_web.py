"""Stage 6: story.json -> webcopy.md for facilio.com/customers/<slug>. Written for a phone."""

from __future__ import annotations

from pathlib import Path

from .schemas import Story
from .skill import CTA_DEFAULT


def render_text(s: Story) -> str:
    L: list[str] = [f"# facilio.com/customers/{s.slug} — page copy", ""]
    if s.research_missing:
        L += ["**RESEARCH MISSING**", ""]
    L += [f"**Meta title:** {s.meta_title}  ", f"**Meta description:** {s.meta_description}",
          "", "---", "", f"## {s.headline}", "", s.subhead, ""]
    L += [f"**{x.value}** · {x.label}  " for x in s.stat_strip]
    L += ["", "[Book a demo]", "", "---", ""]

    befores = [r for r in s.before_after if r.before]
    if befores:
        L += ["## Where they started", ""]
        L += [f"- **{r.row}:** {r.before}" for r in befores]
        L.append("")
    L += ["## Where they are", ""]
    L += [f"- **{r.row}:** {r.after}" for r in s.before_after]
    L += ["", "## How fast", "", "| When | What |", "|---|---|"]
    L += [f"| {t.when} | {t.what} |" for t in s.timeline]
    if s.rollout:
        L += ["", s.rollout]
    L.append("")

    if s.agents:
        L += ["## Agents on top", ""]
        for a in s.agents:
            badge = f"{a.status.lower()} {a.status_date}".strip()
            L += [f"**{a.name}** · {badge}", ""]
            for lab, text in (("Before", a.before), ("After", a.after), ("Scale", a.scale)):
                if text:
                    L.append(f"- {lab}: {text}")
            L.append("")

    if s.research:
        L += [f"## About {s.customer}", ""]
        L += [f"- {r.fact}" for r in s.research]
        L.append("")

    if s.closing_line:
        L += [f"**{s.closing_line}**", ""]
    heading = s.cta_heading or CTA_DEFAULT
    L += [f"## {heading}", ""]
    if s.cta_heading:
        L += [CTA_DEFAULT, ""]
    L += ["[Book a demo]", ""]
    if s.footer_note:
        L += [f"*{s.footer_note}*", ""]
    return "\n".join(L)


def render(story: Story, path: Path) -> str:
    text = render_text(story)
    path.write_text(text, encoding="utf-8")
    return text
