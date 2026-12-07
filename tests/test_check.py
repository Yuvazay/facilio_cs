"""One test per check in SKILL.md step 6: a failing input and the passing baseline."""

from __future__ import annotations

import pytest

from src import check
from src.schemas import Story


@pytest.fixture
def base(good_run):
    return good_run.story, good_run.intake


def _fails(story: Story, intake, **kw) -> list[str]:
    return check.run(story, intake, **kw)


def _numbers(fails: list[str]) -> set[str]:
    return {f.split("]")[0] + "]" for f in fails}


def _edit(story: Story, fn) -> Story:
    s = story.model_copy(deep=True)
    fn(s)
    return s


def test_baseline_passes(base):
    story, intake = base
    assert _fails(story, intake) == []


@pytest.mark.parametrize("mutate, expected", [
    # 1 banned words, "!" and "?"
    (lambda s: setattr(s, "headline", "A seamless go-live."), "[1]"),
    (lambda s: setattr(s, "closing_line", "Live in 5 months!"), "[1]"),
    (lambda s: setattr(s, "rollout", "Why wait?"), "[1]"),
    # 2 long sentences and stat labels
    (lambda s: setattr(s, "subhead", " ".join(["word"] * 15) + "."), "[2]"),
    (lambda s: setattr(s.stat_strip[1], "label", "one two three four five six seven eight nine"),
     "[2]"),
    # 3 untraceable numbers and cut facts cited
    (lambda s: setattr(s, "closing_line", "Live in 7 months."), "[3]"),
    # 4 missing labels
    (lambda s: setattr(s.agents[0], "after", "70% of invoices straight-through. Not yet measured."),
     "[4]"),
    (lambda s: setattr(s.stat_strip[0], "tag", "PLANNED"), "[4]"),
    (lambda s: setattr(s, "footer_note", ""), "[4]"),
    (lambda s: setattr(s.agents[0], "after", "Target: 70% of invoices straight-through."), "[4]"),
    # 5 another customer
    (lambda s: setattr(s, "subhead", "Same playbook as Kestrel Estates."), "[5]"),
    # 6 unapproved quote
    (lambda s: setattr(s, "closing_line", "\"Vendors use it.\""), "[6]"),
    # 7 headline overclaim
    (lambda s: setattr(s, "headline", "Every system to one."), "[7]"),
    (lambda s: setattr(s, "headline", "Four systems to one."), "[7]"),
    # Found in the first live run: 12 of 420 buildings live, subhead said "runs 420".
    (lambda s: setattr(s, "subhead", "Harbour Property Group runs 420 buildings on Facilio."), "[7]"),
    (lambda s: setattr(s, "meta_description", "Harbour deployed Facilio across 420 buildings."), "[7]"),
    # Found in the third live run, same overclaim in other words.
    (lambda s: setattr(s, "headline", "5 months to first go-live. 420 buildings on Facilio CMMS."), "[7]"),
    # 8 inferred before
    (lambda s: setattr(s.before_after[1], "before", "Approvals sat in inboxes."), "[8]"),
    # 9 product limits
    (lambda s: setattr(s.before_after[0], "after", "One CMMS. Upload bug fixed."), "[9]"),
    (lambda s: setattr(s, "closing_line", "Templates capped per region."), "[9]"),
    # 10 research
    (lambda s: (setattr(s, "research", []), setattr(s, "research_missing", False)), "[10]"),
    # shape
    (lambda s: setattr(s, "stat_strip", s.stat_strip[:3]), "[shape]"),
    (lambda s: setattr(s, "meta_title", "x" * 60), "[shape]"),
    # Found in the second live run: two rows both about the approval queue (exact live wording).
    (lambda s: (setattr(s.before_after[0], "after", "One approval queue. Xero and Azure AD connected."),
                setattr(s.before_after[0], "refs", s.before_after[1].refs + s.before_after[0].refs),
                setattr(s.before_after[1], "after", "Approvals run through one queue for every building.")),
     "[shape]"),
])
def test_each_check_fails(base, mutate, expected):
    story, intake = base
    fails = _fails(_edit(story, mutate), intake)
    assert expected in _numbers(fails), fails


def test_3_cited_discussion_fact_fails(base):
    story, intake = base
    pilot = next(f.id for f in intake.facts if "Wellington" in f.text)
    s = _edit(story, lambda s: s.timeline[0].refs.append(pilot))
    assert any(f.startswith("[3]") and pilot in f for f in _fails(s, intake))


def test_8_before_must_overlap_its_source(base):
    story, intake = base
    unrelated = next(f.id for f in intake.facts if "Xero" in f.text)

    def bad(s):
        s.before_after[1].before = "Approvals sat in inboxes for weeks."
        s.before_after[1].before_refs = [unrelated]

    assert "[8]" in _numbers(_fails(_edit(story, bad), intake))


def test_10_research_missing_flag_passes(base):
    story, intake = base
    s = _edit(story, lambda s: (setattr(s, "research", []), setattr(s, "research_missing", True)))
    assert "[10]" not in _numbers(_fails(s, intake))


def test_11_parity(base):
    story, intake = base
    assert _fails(story, intake, web_text="420 buildings, 5 months",
                  pdf_text="420 buildings, 5 months\nFacilio 1 2") == []
    fails = _fails(story, intake, web_text="420 buildings", pdf_text="450 buildings")
    assert "[11]" in _numbers(fails)


def test_11_meta_lines_are_web_only(base):
    story, intake = base
    web = "**Meta description:** 99 things\n420 buildings"
    assert _fails(story, intake, web_text=web, pdf_text="420 buildings") == []


def test_voice_lists_load_from_the_skill():
    from src.skill import voice

    v = voice()
    assert "seamless" in v.banned_words and "capped" in v.limit_terms
    assert "we are proud" in v.banned_phrases


def test_4_estimate_label_accepts_customer_wording(base):
    story, intake = base
    s = _edit(story, lambda s: setattr(s.agents[0], "before",
                                       "AP staff keyed every invoice by hand. Harbour estimates 30% had errors."))
    assert "[4]" not in _numbers(_fails(s, intake))
    s = _edit(story, lambda s: setattr(s.agents[0], "before",
                                       "AP staff keyed every invoice by hand. 30% had errors."))
    assert "[4]" in _numbers(_fails(s, intake))


def test_7_moving_onto_is_allowed(base):
    story, intake = base
    s = _edit(story, lambda s: setattr(s, "subhead", "Harbour is moving 420 buildings onto Facilio CMMS."))
    assert "[7]" not in _numbers(_fails(s, intake))


def test_4_planned_badge_counts_as_label(base):
    story, intake = base
    planned = next(f.id for f in intake.facts if f.tag == "PLANNED")

    def add_planned_agent(s):
        s.agents.append(s.agents[0].model_copy(update={
            "name": "Compliance Agent", "status": "PLANNED", "status_date": "", "tag": "PLANNED",
            "before": "", "before_refs": [], "after": "Checks contractor insurance.", "refs": [planned]}))

    fails = _fails(_edit(story, add_planned_agent), intake)
    assert not any("agents[1]" in f for f in fails), fails


def test_3_invented_target_fails(base):
    story, intake = base
    signed = next(f.id for f in intake.facts if "Invoice Checker signed" in f.text)
    s = _edit(story, lambda s: (setattr(s.agents[0], "after", "Target: not yet measured."),
                                setattr(s.agents[0], "refs", [signed])))
    assert any(f.startswith("[3]") and "cites no TARGET" in f for f in _fails(s, intake))


def test_7_headline_message_says_what_to_write(base):
    story, intake = base
    s = _edit(story, lambda s: setattr(s, "headline", "420 buildings on Facilio CMMS."))
    msg = next(f for f in _fails(s, intake) if f.startswith("[7] headline"))
    assert "without the total building count" in msg and "Live 5 months" in msg


def test_shape_rows_citing_one_sentence_are_not_duplicates(base):
    # False alarm found in a live run: two integrations from one brief sentence, different rows.
    story, intake = base

    def two_integrations(s):
        s.before_after[0].after = "One CMMS. Procurement replaces Vendorly. ComplyHub connected."
        s.before_after[1].after = "Xero connected with automated purchase orders and invoicing."
        s.before_after[1].refs = list(s.before_after[0].refs)

    fails = _fails(_edit(story, two_integrations), intake)
    assert not any("say the same thing" in f for f in fails), fails


def test_3_spelled_out_brief_numbers_count(base):
    # False alarm found in a live run: the brief spelled the numbers out.
    story, intake = base
    renewals = next(f for f in intake.facts if "Contract renewals" in f.text)
    intake2 = intake.model_copy(deep=True)
    next(f for f in intake2.facts if f.id == renewals.id).text = "Reminders at sixty and thirty days."
    s = _edit(story, lambda s: setattr(s.before_after[2], "after", "Reminders at 60 and 30 days."))
    assert not any(f.startswith("[3]") for f in _fails(s, intake2))
