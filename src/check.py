"""Stage 4: rule checks from SKILL.md step 6. Returns a list of failures; empty = pass.

Each failure starts with its check number, e.g. "[3] ...", so the writer can fix it
on the one allowed regeneration.
"""

from __future__ import annotations

import re

from .schemas import CheckReport, Intake, Story
from .skill import FOOTER_NOTE, known_customers, voice
from .textutil import content_words, numbers, numbers_with_words, sentences

LABELS = {"PLANNED": "planned", "TARGET": "target", "ESTIMATE": "customer estimate"}
# What counts as carrying the label. "Harbour estimates 30%" is as clear as "(customer estimate)".
LABEL_RE = {
    "PLANNED": re.compile(r"\bplan(ned|s)?\b", re.I),
    "TARGET": re.compile(r"\btarget(s|ed)?\b", re.I),
    "ESTIMATE": re.compile(r"\bestimat(e|es|ed)\b", re.I),
}
OVERCLAIM = re.compile(
    r"\b(all|every|fully|entirely|completely|everything)\b|\b\w+ (systems?|tools?) (to|into) one\b",
    re.I,
)
FULL_ROLLOUT = re.compile(
    r"\b(runs|running|deployed|rolled out|live across|live on|migrated|moved|operates)\b"
    # "420 buildings on Facilio" (found in a live run). "moving 420 buildings onto" stays allowed.
    r"|\b\d[\d,]*\+?\s+(?:\w+\s+)?(?:buildings|sites|properties|locations)\s+(?:on|in|across|using|use)\b",
    re.I,
)
BEFORE_OVERLAP = 0.5
DUPLICATE_OVERLAP = 0.6
SHARED_REF_OVERLAP = 0.4


def rollout_planned(intake: Intake) -> bool:
    """True when the brief has planned rollout facts, i.e. not every building is live."""
    return any(f.tag == "PLANNED" and re.search(r"\b(rollout|roll out|tranches?|remaining|buildings?|sites?)\b",
                                                f.text, re.I)
               for f in intake.facts)


def published(story: Story, include_research: bool = True) -> list[tuple[str, str]]:
    """(field path, text) for every string that reaches the PDF or web copy."""
    out: list[tuple[str, str]] = []
    for k in ("headline", "subhead", "meta_title", "meta_description", "cta_heading",
              "rollout", "closing_line", "footer_note"):
        v = getattr(story, k)
        if v:
            out.append((k, v))
    for i, x in enumerate(story.stat_strip):
        out += [(f"stat_strip[{i}].value", x.value), (f"stat_strip[{i}].label", x.label)]
    for i, r in enumerate(story.before_after):
        out += [(f"before_after[{i}].{f}", getattr(r, f)) for f in ("row", "before", "after")
                if getattr(r, f)]
    for i, t in enumerate(story.timeline):
        out += [(f"timeline[{i}].when", t.when), (f"timeline[{i}].what", t.what)]
    for i, a in enumerate(story.agents):
        out += [(f"agents[{i}].{f}", getattr(a, f))
                for f in ("name", "status_date", "before", "after", "scale") if getattr(a, f)]
    if include_research:
        out += [(f"research[{i}]", r.fact) for i, r in enumerate(story.research)]
    return out


def _items_with_refs(story: Story) -> list[tuple[str, str, list[str], str]]:
    """(path, joined text, refs, declared tag) for every item that carries refs."""
    rows = []
    for i, x in enumerate(story.stat_strip):
        rows.append((f"stat_strip[{i}]", f"{x.value} {x.label}", x.refs, x.tag))
    for i, r in enumerate(story.before_after):
        rows.append((f"before_after[{i}]", f"{r.before} {r.after}", r.refs + r.before_refs, r.tag))
    for i, t in enumerate(story.timeline):
        rows.append((f"timeline[{i}]", f"{t.when} {t.what}", t.refs, ""))
    for i, a in enumerate(story.agents):
        rows.append((f"agents[{i}]", f"{a.before} {a.after} {a.scale}", a.refs + a.before_refs,
                     a.tag))
    return rows


def run(story: Story, intake: Intake, web_text: str | None = None,
        pdf_text: str | None = None) -> list[str]:
    v = voice()
    fails: list[str] = []
    texts = published(story)
    own = published(story, include_research=False)
    facts = intake.by_id()

    # 1. Banned words and phrases; "!" anywhere; "?" in the body.
    for path, t in own:
        low = t.lower()
        for w in v.banned_words:
            if re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", low):
                fails.append(f"[1] Banned word '{w}' in {path}.")
        for p in v.banned_phrases:
            if p in low:
                fails.append(f"[1] Banned phrase '{p}' in {path}.")
        if "!" in t:
            fails.append(f"[1] Exclamation mark in {path}.")
        if "?" in t and path not in ("cta_heading", "meta_title", "meta_description"):
            fails.append(f"[1] Question in the body at {path}.")

    # 2. Sentences over 14 words; stat labels over 8.
    for path, t in own:
        if path.startswith("meta_") or path.endswith((".when", ".value", ".status_date")):
            continue
        if path.startswith("stat_strip") and path.endswith(".label"):
            if len(t.split()) > 8:
                fails.append(f"[2] Stat label over 8 words at {path}: '{t}'.")
            continue
        for sent in sentences(t):
            if len(sent.split()) > 14:
                fails.append(f"[2] Sentence over 14 words at {path}: '{sent}'.")

    # 3. Every number traceable to a usable brief fact or a research fact.
    allowed: set[str] = set()
    for f in intake.facts:
        if f.usable:
            allowed |= numbers_with_words(f.text)
    for r in story.research:
        allowed |= numbers(r.fact)
    for path, t in texts:
        for n in sorted(numbers(t) - allowed):
            fails.append(f"[3] Number '{n}' at {path} is not in a usable brief fact or research.")
    for path, _, refs, _ in _items_with_refs(story):
        for r in refs:
            if r not in facts:
                fails.append(f"[3] {path} cites unknown fact id '{r}'.")
            elif not facts[r].usable:
                fails.append(f"[3] {path} cites {r}, a {facts[r].tag} fact that must be cut.")

    # 4. Plans, targets and estimates carry their labels.
    for i, x in enumerate(story.stat_strip):
        ref_tags = {facts[r].tag for r in x.refs if r in facts}
        if x.tag.upper() not in ("CONTRACT", "MEASURED") or ref_tags - {"CONTRACT", "MEASURED"}:
            fails.append(f"[4] stat_strip[{i}] '{x.value}' must be a CONTRACT or MEASURED fact.")
    needs_footer = False
    for path, text, refs, tag in _items_with_refs(story):
        if path.startswith("stat_strip"):
            continue
        tags = {facts[r].tag for r in refs if r in facts} | ({tag.upper()} if tag else set())
        # A PLANNED agent shows a "PLANNED" badge in both outputs: that is its label.
        badge = f"{story.agents[int(path[7:-1])].status} " if path.startswith("agents[") else ""
        for t in tags & LABELS.keys():
            needs_footer = needs_footer or t in ("PLANNED", "TARGET")
            if not LABEL_RE[t].search(badge + text):
                fails.append(f"[4] {path} uses a {t} fact without the label '{LABELS[t]}'.")
    for i, a in enumerate(story.agents):
        body = f"{a.after} {a.scale}".lower()
        if "target" in body and a.status != "LIVE" and "not yet measured" not in body:
            fails.append(f"[4] agents[{i}] states a target without 'Not yet measured.'.")
        cited = {facts[r].tag for r in a.refs + a.before_refs if r in facts}
        if re.search(r"\btarget\b", body) and "TARGET" not in cited:
            fails.append(f"[3] agents[{i}] writes a target, but cites no TARGET fact. Say what the agent "
                         "does instead, starting 'Planned:'.")
        needs_footer = needs_footer or a.status == "PLANNED"
    words = " ".join(t for _, t in own).lower()
    needs_footer = needs_footer or bool(re.search(r"\b(planned|target)\b", words))
    if needs_footer and story.footer_note != FOOTER_NOTE:
        fails.append("[4] Plans or targets appear but the plan/target footer note is missing.")

    # 5. Other customers.
    for name in {*intake.other_customers, *known_customers()}:
        if name.lower() == story.customer.lower():
            continue
        for path, t in texts:
            if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", t, re.I):
                fails.append(f"[5] Another customer '{name}' is named at {path}.")

    # 6. Quotes need an approved QUOTED fact.
    approved = any(f.tag == "QUOTED" and f.approved for f in intake.facts)
    for path, t in own:
        if re.search(r"[\"“”]", t) and not approved:
            fails.append(f"[6] Quote marks at {path}, but no quote in the brief is approved.")

    # 7. Overclaim in the lead copy (rule 9).
    if m := OVERCLAIM.search(story.headline):
        fails.append(f"[7] Headline overclaims with '{m.group(0)}': '{story.headline}'.")
    if rollout_planned(intake):
        for f in ("headline", "subhead", "meta_title", "meta_description"):
            text = getattr(story, f)
            if m := FULL_ROLLOUT.search(text):
                if f == "headline":
                    fix = ("Rewrite it without the total building count. Lead with speed or proof, "
                           "e.g. 'Live 5 months after signature.'")
                else:
                    fix = "Say they are moving it onto Facilio, and how many buildings are live now."
                fails.append(f"[7] {f} '{text}' claims the whole portfolio is live ('{m.group(0)}') "
                             f"but the rollout is planned. {fix}")

    # 8. Every 'before' is stated in the brief.
    befores = [(f"before_after[{i}]", r.before, r.before_refs)
               for i, r in enumerate(story.before_after) if r.before]
    befores += [(f"agents[{i}]", a.before, a.before_refs)
                for i, a in enumerate(story.agents) if a.before]
    for path, before, refs in befores:
        good = [facts[r] for r in refs if r in facts and facts[r].usable]
        if not good:
            fails.append(f"[8] {path}.before has no usable source fact in before_refs. "
                         "Make the row after-only.")
            continue
        mine = content_words(before)
        src = set().union(*(content_words(f.text) for f in good))
        overlap = len(mine & src) / max(len(mine), 1)
        if overlap < BEFORE_OVERLAP:
            fails.append(f"[8] {path}.before is not stated in {', '.join(refs)} "
                         f"({overlap:.0%} word overlap). Make the row after-only.")

    # 9. Product limits, bugs, internal problems.
    for path, t in own:
        low = t.lower()
        for term in v.limit_terms:
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", low):
                fails.append(f"[9] Product limit or internal problem '{term}' at {path}.")

    # 10. Research.
    sourced = [r for r in story.research if r.source_url and r.source_date]
    if len(sourced) < 3 and not story.research_missing:
        fails.append(f"[10] Only {len(sourced)} sourced research facts and RESEARCH MISSING "
                     "is not flagged.")

    # 11. PDF and web copy carry the same numbers.
    if web_text is not None and pdf_text is not None:
        # Page numbers are the only numbers a renderer adds. Meta lines are web-only by design.
        body = "\n".join(ln for ln in web_text.splitlines() if not ln.startswith("**Meta"))
        web, pdf = numbers(body) - {"1", "2"}, numbers(pdf_text) - {"1", "2"}
        if web - pdf or pdf - web:
            fails.append(f"[11] PDF and web copy differ. Web only: {sorted(web - pdf)}. "
                         f"PDF only: {sorted(pdf - web)}.")

    # Shape (SKILL.md step 5).
    if len(story.stat_strip) != 4:
        fails.append(f"[shape] stat_strip needs exactly 4 items, has {len(story.stat_strip)}.")
    if not 3 <= len(story.before_after) <= 5:
        fails.append(f"[shape] before_after needs 3 to 5 rows, has {len(story.before_after)}.")
    if not 5 <= len(story.timeline) <= 7:
        fails.append(f"[shape] timeline needs 5 to 7 steps, has {len(story.timeline)}.")
    if len(story.meta_title) >= 60:
        fails.append(f"[shape] meta_title is {len(story.meta_title)} characters; must be under 60.")
    if len(story.meta_description) >= 155:
        fails.append(f"[shape] meta_description is {len(story.meta_description)} characters; "
                     "must be under 155.")
    rows = story.before_after

    def stems(text: str) -> set[str]:
        return {w[:-1] if w.endswith("s") and len(w) > 3 else w for w in content_words(text)}

    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = stems(rows[i].after), stems(rows[j].after)
            overlap = len(a & b) / min(len(a), len(b)) if a and b else 0.0
            # Rows may cite the same brief sentence for different parts of it (e.g. one list of
            # integrations), so a shared source only counts together with real word overlap.
            shared_refs = bool(set(rows[i].refs) & set(rows[j].refs))
            if overlap >= DUPLICATE_OVERLAP or (shared_refs and overlap >= SHARED_REF_OVERLAP):
                fails.append(f"[shape] before_after[{i}] and [{j}] say the same thing "
                             f"('{rows[i].after}' / '{rows[j].after}'). One subject per row.")
    for f in ("headline", "subhead", "meta_title", "meta_description"):
        if not getattr(story, f).strip():
            fails.append(f"[shape] {f} is empty.")
    return fails


def report(fails: list[str], attempts: int) -> CheckReport:
    return CheckReport(passed=not fails, failures=fails, attempts=attempts)
