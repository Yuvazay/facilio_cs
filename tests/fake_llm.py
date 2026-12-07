"""A stand-in model for tests. Answers the three prompt types the app sends.

It behaves like a good model on tests/fake_brief.md, so the pipeline, checks and
renderers can be tested end to end without a key or network.
"""

from __future__ import annotations

import json
import re

from src.skill import CTA_EMAIL

TAG_RULES = [
    ("first discovery call", "MEASURED"),
    ("ran maintenance on Fixly", "MEASURED"),
    ("Kestrel", "UNTAGGED"),
    ("5-year contract", "CONTRACT"),
    ("450+ sites", "DISCUSSION"),
    ("Build sprint ran", "MEASURED"),
    ("Go-live was", "MEASURED"),
    ("Approvals now run", "MEASURED"),
    ("Xero and Azure AD", "MEASURED"),
    ("Contract renewals", "MEASURED"),
    ("quarterly tranches", "PLANNED"),
    ("target is 95%", "TARGET"),
    ("had a bug", "MEASURED"),
    ("Invoice Checker signed", "CONTRACT"),
    ("AP staff keyed", "MEASURED"),
    ("estimates 30%", "ESTIMATE"),
    ("Target: 70%", "TARGET"),
    ("Not yet measured", "TARGET"),
    ("Wellington", "DISCUSSION"),
    ("ops lead said", "QUOTED"),
]


FACT_LINE = re.compile(r"^(f\d{3})(?: \[([A-Z]+)(?:, approved)?\])? (.*)$")


def _facts(prompt: str) -> list[dict]:
    """Parse the compact fact lines the app sends: 'f007 [CONTRACT] text' or 'f007 text'."""
    out = []
    for ln in prompt.splitlines():
        if m := FACT_LINE.match(ln):
            out.append({"id": m.group(1), "tag": m.group(2), "text": m.group(3)})
    return out


def _id(facts: list[dict], needle: str) -> str:
    for f in facts:
        if needle in f["text"]:
            return f["id"]
    raise KeyError(needle)


def tag_answer(prompt: str) -> dict:
    facts = _facts(prompt)
    tags = {f["id"]: next((t for needle, t in TAG_RULES if needle in f["text"]), "UNTAGGED")
            for f in facts}
    return {
        "tags": tags,
        "approved_quotes": [],
        "conflicts": [{"a": f"{_id(facts, '5-year contract')}: 420 buildings",
                       "b": f"{_id(facts, '450+ sites')}: 450+ sites",
                       "used": "420 buildings"}],
        "other_customers": ["Kestrel Estates"],
    }


def story_answer(prompt: str) -> dict:
    f = _facts(prompt)
    i = lambda needle: _id(f, needle)  # noqa: E731
    return {
        "headline": "Live 5 months after signature.",
        "subhead": "Harbour Property Group is moving its New Zealand portfolio onto Facilio CMMS.",
        "meta_title": "Harbour Property Group: live 5 months after signature",
        "meta_description": "Harbour is moving 420 buildings onto Facilio CMMS. "
                            "Contract signed June 2025. First buildings live 5 months later.",
        "cta_heading": CTA_EMAIL,
        "stat_strip": [
            {"value": "5 years", "label": "Contract. Whole managed portfolio.",
             "tag": "CONTRACT", "refs": [i("5-year contract")]},
            {"value": "420", "label": "Buildings. About 90 clients.", "tag": "CONTRACT",
             "refs": [i("5-year contract")]},
            {"value": "10 weeks", "label": "Build sprint. 9 modules. 2 integrations.",
             "tag": "MEASURED", "refs": [i("Build sprint ran")]},
            {"value": "5 months", "label": "Signature to go-live.", "tag": "MEASURED",
             "refs": [i("Go-live was")]},
        ],
        "before_after": [
            {"row": "Systems",
             "before": "Fixly for work orders. Vendor invoices by email and spreadsheets.",
             "after": "One CMMS. Xero and Azure AD connected.", "tag": "MEASURED",
             "before_refs": [i("ran maintenance on Fixly")], "refs": [i("Xero and Azure AD")]},
            {"row": "Approvals", "before": "", "after": "One approval queue for every building.",
             "tag": "MEASURED", "before_refs": [], "refs": [i("Approvals now run")]},
            {"row": "Contract renewals", "before": "", "after": "Reminders at 60 and 30 days.",
             "tag": "MEASURED", "before_refs": [], "refs": [i("Contract renewals")]},
        ],
        "timeline": [
            {"when": "Mar 2025", "what": "First discovery call.", "refs": [i("discovery call")]},
            {"when": "Jun 2025", "what": "Contract signed.", "refs": [i("5-year contract")]},
            {"when": "Jul to Sep 2025", "what": "Build sprint.", "refs": [i("Build sprint ran")]},
            {"when": "3 Nov 2025", "what": "Go-live. 12 Auckland buildings first.",
             "refs": [i("Go-live was")]},
            {"when": "Feb 2026", "what": "Invoice Checker signed.",
             "refs": [i("Invoice Checker signed")]},
        ],
        "agents": [
            {"name": "Invoice Checker", "status": "SIGNED", "status_date": "Feb 2026",
             "before": "AP staff keyed every invoice by hand. "
                       "About 30% had errors (customer estimate).",
             "after": "Target: 70% of invoices straight-through. Not yet measured.",
             "scale": "", "tag": "TARGET",
             "before_refs": [i("AP staff keyed"), i("estimates 30%")],
             "refs": [i("Invoice Checker signed"), i("Target: 70%")]},
        ],
        "rollout": "First 12 Auckland buildings live 3 Nov 2025. "
                   "Remaining buildings planned in quarterly tranches through 2026.",
        "closing_line": "Live in 5 months. Approvals in one queue.",
        "cut_log": [
            {"fact": "Prior rollout for another customer", "reason": "Rule 5: other customer."},
            {"fact": "Vendor portal upload issue in October", "reason": "Rule 8: internal problem."},
            {"fact": "Ops lead quote", "reason": "Rule 6: not approved."},
            {"fact": "Wellington energy pilot", "reason": "In discussion, not signed."},
            {"fact": "95% on-time maintenance target", "reason": "Target; cut for space."},
        ],
        "conflicts": [{"a": "420 buildings", "b": "450+ sites", "used": "420 buildings"}],
    }


def research_answer(prompt: str) -> dict:
    return {"facts": []}


def respond(prompt: str, _settings=None) -> str:
    if prompt.startswith("TASK: TAG FACTS"):
        return json.dumps(tag_answer(prompt))
    if prompt.startswith("TASK: WRITE STORY"):
        return "```json\n" + json.dumps(story_answer(prompt)) + "\n```"
    if prompt.startswith("TASK: EXTRACT RESEARCH"):
        return json.dumps(research_answer(prompt))
    if prompt.startswith("TASK: REPAIR STORY"):
        return json.dumps({"patches": {}})  # a model that fixes nothing
    raise AssertionError(f"Unexpected prompt: {prompt[:60]!r}")


def failing_story_then_good():
    """First story breaks rule 9 and rule 8; the regeneration fixes both."""
    calls = {"n": 0}

    def respond_(prompt: str, _settings=None) -> str:
        if prompt.startswith("TASK: WRITE STORY"):
            calls["n"] += 1
            data = story_answer(prompt)
            data["headline"] = "Every system to one."
            data["closing_line"] = "One bug fixed."
            return json.dumps(data)
        if prompt.startswith("TASK: REPAIR STORY"):
            calls["n"] += 1
            assert "[7]" in prompt and "[9]" in prompt, "failures not fed back"
            # Only the failing fields come back; everything else must be kept from the draft.
            return json.dumps({"patches": {"headline": "Live 5 months after signature.",
                                           "closing_line": "Live in 5 months. Approvals in one queue."}})
        return respond(prompt)

    return respond_, calls


def no_number_word(text: str) -> bool:
    return not re.search(r"\d", text)
