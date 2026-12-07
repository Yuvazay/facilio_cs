"""Stage 3: skill + tagged facts + research -> story.json."""

from __future__ import annotations

import json
import re

from pydantic import ValidationError

from .config import Settings
from .intake import fact_lines
from .llm import ModelError, complete_json
from .research import MAX_FACTS, MIN_FACTS
from .schemas import CutItem, Intake, Research, Story, StoryDraft
from .skill import CTA_EMAIL, FOOTER_NOTE, known_customers, skill_section, tone_example, voice
from .textutil import slugify

PLAN_TAGS = ("PLANNED", "TARGET", "ESTIMATE")
# Only the skill sections the writer needs. Step 1 (tagging) and steps 6 to 8 are run by code.
WRITER_SECTIONS = ("Hard rules", "Step 2", "Step 4", "Step 5")


def writer_skill() -> str:
    v = voice()
    return "\n\n".join(skill_section(s) for s in WRITER_SECTIONS) + (
        f"\n\nBanned words: {', '.join(v.banned_words)}."
        f"\nNever write these (rule 8): {', '.join(v.limit_terms)}."
    )


def clean_research(intake: Intake, research: Research, customer: str) -> list:
    """Up to 4 research facts, skipping any that name another customer (rule 5)."""
    others = [n.lower() for n in {*intake.other_customers, *known_customers()} if n.lower() != customer.lower()]
    return [r for r in research.facts if not any(o in r.fact.lower() for o in others)][:MAX_FACTS]


def build_prompt(intake: Intake, research: Research, customer: str, region: str,
                 context: str, failures: list[str] | None = None) -> str:
    usable = [f for f in intake.facts if f.usable]
    res = "\n".join(f"- {r.fact}" for r in clean_research(intake, research, customer)) or "- none"
    conflicts = "\n".join(f"- {c.a} vs {c.b} -> use {c.used}" for c in intake.conflicts) or "- none"
    others = ", ".join(intake.other_customers) or "none"
    fix = ""
    if failures:
        # Failures go first: at the end of a long prompt the model ignored them (found in a live run).
        fix = ("YOUR PREVIOUS DRAFT FAILED THESE CHECKS. Fix every one before anything else. "
               "Rewrite or cut each item named; never weaken a label. Keep everything else.\n"
               + "\n".join(f"- {x}" for x in failures) + "\n\n")
    return f"""TASK: WRITE STORY

{fix}Follow this skill exactly.

<skill>
{writer_skill()}
</skill>

<tone_example>
{tone_example()}
</tone_example>

Customer: {customer}
Region: {region or "not given"}
Context from the user (ICP, status with Facilio): {context or "none"}

Usable facts from the brief: id [tag] text. Unsigned, background and unapproved facts were
already removed by the app and logged as cut; list in cut_log only the facts here you drop.
{fact_lines(usable, with_tags=True)}

Conflicts found at intake:
{conflicts}

Other companies named in the brief. Never name them: {others}

Public research facts (the app adds these to the footer and About section; you may use their numbers):
{res}

Return the story JSON from Step 5 only. No prose, no code fences.
"""


def finalize(draft: StoryDraft, intake: Intake, research: Research,
             customer: str, region: str) -> Story:
    """Fill the fields the app owns. Deterministic, from the skill's rules."""
    facts = intake.by_id()
    tags = {facts[r].tag for item in [*draft.stat_strip, *draft.before_after, *draft.timeline,
                                      *draft.agents] for r in item.refs if r in facts}
    tags |= {i.tag.upper() for i in [*draft.before_after, *draft.agents] if i.tag}
    planned = bool(tags & set(PLAN_TAGS)) or any(a.status == "PLANNED" for a in draft.agents)
    planned = planned or "planned" in draft.rollout.lower()
    cta = draft.cta_heading if draft.cta_heading.strip() == CTA_EMAIL else ""
    # The writer restates intake conflicts in plain words; fall back to intake's list.
    conflicts = list(draft.conflicts) or list(intake.conflicts)
    # Facts the writer never saw are cut by rule; log them so the cut log stays complete.
    auto_cut = [CutItem(fact=f.text[:100], reason=f"{f.tag}: never published"
                        if f.tag != "QUOTED" else "Rule 6: quote not approved")
                for f in intake.facts if not f.usable and f.tag != "UNTAGGED"]
    clean = clean_research(intake, research, customer)
    return Story(
        **draft.model_dump(exclude={"cta_heading", "conflicts", "cut_log"}),
        cut_log=[*draft.cut_log, *auto_cut],
        cta_heading=cta,
        conflicts=conflicts,
        customer=customer,
        region=region,
        slug=slugify(customer),
        research=clean,
        research_missing=len(clean) < MIN_FACTS,
        footer_note=FOOTER_NOTE if planned else "",
    )


def run(intake: Intake, research: Research, customer: str, region: str, context: str,
        s: Settings, failures: list[str] | None = None) -> Story:
    prompt = build_prompt(intake, research, customer, region, context, failures)
    data = complete_json(prompt, s)
    try:
        draft = StoryDraft.model_validate(data)
    except ValidationError as e:
        data = complete_json(f"{prompt}\n\nYour last JSON did not match the schema:\n{e}\n"
                             "Return corrected JSON only.", s)
        try:
            draft = StoryDraft.model_validate(data)
        except ValidationError as e2:
            raise ModelError(f"Story JSON failed the schema twice: {e2}") from e2
    return finalize(draft, intake, research, customer, region)


PATH_RE = re.compile(r"\b((?:stat_strip|before_after|timeline|agents)\[\d+\](?:\.\w+)?|headline|subhead|"
                     r"meta_title|meta_description|cta_heading|rollout|closing_line)\b")


def _set(data: dict, path: str, value) -> None:
    """Set data['before_after'][0]['before'] from 'before_after[0].before'."""
    m = re.fullmatch(r"(\w+)(?:\[(\d+)\])?(?:\.(\w+))?", path)
    if not m:
        raise KeyError(path)
    key, idx, field = m.group(1), m.group(2), m.group(3)
    if idx is None:
        data[key] = value
    elif field is None:
        data[key][int(idx)] = value
    else:
        data[key][int(idx)][field] = value


def repair_prompt(story: Story, failures: list[str], intake: Intake) -> str:
    draft = story.model_dump(include=set(StoryDraft.model_fields) - {"cut_log", "conflicts"})
    usable = [f for f in intake.facts if f.usable]
    return f"""TASK: REPAIR STORY

A story draft failed some checks. Fix ONLY the fields named in the failures. Leave every other field alone.

Failures:
{chr(10).join(f"- {x}" for x in failures)}

Rules for every field you rewrite:
- Every sentence 14 words or fewer. Prefer fragments: "Fixly for work orders. Vendorly for procurement."
  Never chain a list with commas into one long sentence: split it into short fragments.
- A planned, target or estimated figure keeps its label:
  "2,500 vendor technicians planned." "Target: ..." "(customer estimate)".
- Use only numbers from the facts below. Never add a new claim.
- To drop an unsupported "before", set it to "" and its before_refs to [].

Current draft:
{json.dumps(draft, ensure_ascii=False)}

Usable facts: id [tag] text
{fact_lines(usable, with_tags=True)}

Return JSON only: {{"patches": {{"<field path, e.g. before_after[0].before>": <new value>}}}}
Include refs or before_refs paths only if you change what an item is built from.
"""


def repair(story: Story, failures: list[str], intake: Intake, research: Research,
           customer: str, region: str, s: Settings) -> Story:
    """Ask the model to rewrite only the failing fields; keep the rest of the draft as it is."""
    data = complete_json(repair_prompt(story, failures, intake), s)
    patches = data.get("patches", {}) if isinstance(data, dict) else {}
    draft = story.model_dump(include=set(StoryDraft.model_fields))
    for path, value in patches.items():
        try:
            _set(draft, path, value)
        except (KeyError, IndexError, TypeError, ValueError):
            continue  # an unusable patch is ignored; the checks will report what is still wrong
    try:
        fixed = StoryDraft.model_validate(draft)
    except ValidationError as e:
        raise ModelError(f"Repaired story failed the schema: {e}") from e
    return finalize(fixed, intake, research, customer, region)
