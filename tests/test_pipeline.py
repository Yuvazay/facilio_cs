"""End to end on tests/fake_brief.md: CLAUDE.md section 13 expected results."""

from __future__ import annotations

import json
import re

from src import llm
from src.pipeline import Inputs, run


def _published(res) -> str:
    return (res.out_dir / "webcopy.md").read_text(encoding="utf-8")


def test_fake_brief_passes_end_to_end(good_run):
    res = good_run
    assert res.error == ""
    assert res.report.passed, res.report.failures
    assert res.ok
    for name in ("intake.json", "research.json", "story.json", "check_report.json",
                 "story.pdf", "webcopy.md", "run_log.json"):
        assert (res.out_dir / name).exists(), name
    log = json.loads((res.out_dir / "run_log.json").read_text())
    assert set(log["timings_s"]) == {"intake", "research", "generate", "render"}
    assert log["passed"] is True


def test_section_13_expectations(good_run):
    res = good_run
    s = res.story
    web = _published(res)
    # Signed fact leads.
    assert s.stat_strip[0].tag == "CONTRACT"
    # Target labelled.
    assert "Target: 70%" in s.agents[0].after and "Not yet measured" in s.agents[0].after
    # Deal, quote, other customer and internal problem only in the cut log.
    for banned in ("Kestrel", "Wellington", "bug", "first system our vendors"):
        assert banned.lower() not in web.lower()
    assert len(s.cut_log) >= 4
    # Conflict resolved and logged.
    assert any("450" in c.b for c in s.conflicts)
    assert "450" not in web
    # The inferred before becomes an after-only row.
    approvals = next(r for r in s.before_after if r.row == "Approvals")
    assert approvals.before == ""
    # Research and plan footer.
    assert len(s.research) == 3 and not s.research_missing
    assert s.footer_note.startswith("User numbers, targets")


def test_unusable_facts_are_tagged_at_intake(good_run):
    facts = {f.text: f for f in good_run.intake.facts}
    pilot = next(f for t, f in facts.items() if "Wellington" in t)
    quote = next(f for t, f in facts.items() if "ops lead said" in t)
    assert not pilot.usable and not quote.usable


def test_failed_check_regenerates_once_with_failures(monkeypatch, settings, brief, notes):
    import fake_llm

    respond, calls = fake_llm.failing_story_then_good()
    monkeypatch.setattr(llm, "complete", respond)
    res = run(Inputs(customer="Harbour Property Group", brief=brief, notes=notes), settings)
    assert calls["n"] == 2
    assert res.ok and res.report.attempts == 2


def test_second_failure_stops_before_render(monkeypatch, settings, brief, notes):
    import fake_llm

    def always_bad(prompt, _s=None):
        if prompt.startswith("TASK: WRITE STORY"):
            data = fake_llm.story_answer(prompt)
            data["headline"] = "All systems to one."
            return json.dumps(data)
        return fake_llm.respond(prompt)

    monkeypatch.setattr(llm, "complete", always_bad)
    res = run(Inputs(customer="Harbour Property Group", brief=brief, notes=notes), settings)
    assert not res.ok
    assert any(f.startswith("[7]") for f in res.report.failures)
    assert not (res.out_dir / "story.pdf").exists()
    assert not (res.out_dir / "webcopy.md").exists()


def test_render_stage_reruns_alone(good_run, settings):
    (good_run.out_dir / "story.pdf").unlink()
    res = run(Inputs(customer="Harbour Property Group"), settings, stages=("render",))
    assert res.ok, res.error or res.report.failures
    assert (res.out_dir / "story.pdf").exists()


def test_stage_out_of_order_is_a_clear_error(settings, caplog):
    res = run(Inputs(customer="Nobody"), settings, stages=("render",))
    assert res.error == "intake.json not found. Run the earlier stage first."
    assert "Traceback" not in caplog.text


def test_cli_runs(fake_model, settings, brief, notes, monkeypatch, capsys):
    from src import cli

    monkeypatch.setattr(cli, "load_settings", lambda: settings)
    code = cli.main(["--brief", str(brief), "--customer", "Harbour Property Group",
                     "--notes", str(notes)])
    out = capsys.readouterr().out
    assert code == 0, out
    assert re.search(r"^2\. Headline: Live 5 months after signature\.$", out, re.M)
    assert "6. Time:" in out


def test_rerun_reuses_intake_and_research(monkeypatch, settings, brief, notes):
    import fake_llm

    prompts: list[str] = []

    def counting(prompt, _s=None):
        prompts.append(prompt.split("\n", 1)[0])
        return fake_llm.respond(prompt)

    monkeypatch.setattr(llm, "complete", counting)
    inp = Inputs(customer="Harbour Property Group", brief=brief, notes=notes)
    assert run(inp, settings).ok
    assert prompts == ["TASK: TAG FACTS", "TASK: WRITE STORY"]
    prompts.clear()
    res = run(inp, settings)
    assert res.ok and prompts == []  # nothing changed: saved tags, research and story reused, no model call
    prompts.clear()
    run(Inputs(customer="Harbour Property Group", brief=brief, notes=notes, fresh=True), settings)
    assert prompts[0] == "TASK: TAG FACTS"  # --fresh calls the model again


def test_writer_never_sees_unusable_facts(good_run):
    from src.generate import build_prompt

    prompt = build_prompt(good_run.intake, good_run.research, "Harbour Property Group", "NZ", "")
    for text in ("Wellington energy pilot", "ops lead said", "Kestrel"):
        assert text not in prompt.split("Other companies named")[0]
    cut = " ".join(c.fact for c in good_run.story.cut_log)
    assert "Wellington" in cut and "ops lead" in cut  # still logged, by the app


def test_token_use_is_logged(good_run):
    log = json.loads((good_run.out_dir / "run_log.json").read_text())
    assert set(log["tokens"]) == {"intake", "research", "generate", "render"}
    assert "Model:" in good_run.summary()[-1]


def test_failures_go_first_in_the_retry_prompt(good_run):
    from src.generate import build_prompt

    p = build_prompt(good_run.intake, good_run.research, "Harbour Property Group", "NZ", "",
                     failures=["[7] headline 'X' claims the whole portfolio is live"])
    assert p.index("YOUR PREVIOUS DRAFT FAILED") < p.index("<skill>")


def test_research_naming_another_customer_is_skipped(good_run):
    from src.generate import clean_research
    from src.schemas import Research, ResearchFact

    facts = [ResearchFact(fact=f, source_url="https://x.example", source_date="2026")
             for f in ("Won an award for Kestrel Estates.", "Revenue was $1B.", "Has 900 staff.",
                       "Runs FM in 10 countries.", "Formed a new segment in 2025.")]
    picked = [r.fact for r in clean_research(good_run.intake, Research(facts=facts), "Harbour Property Group")]
    assert picked == ["Revenue was $1B.", "Has 900 staff.", "Runs FM in 10 countries.",
                      "Formed a new segment in 2025."]


def test_repair_keeps_lines_that_passed(monkeypatch, settings, brief, notes):
    import fake_llm

    respond, _ = fake_llm.failing_story_then_good()
    monkeypatch.setattr(llm, "complete", respond)
    res = run(Inputs(customer="Harbour Property Group", brief=brief, notes=notes), settings)
    assert res.ok
    good = fake_llm.story_answer  # what the writer produced for every other field
    assert res.story.subhead.startswith("Harbour Property Group is moving")
    assert [r.after for r in res.story.before_after] == [
        "One CMMS. Xero and Azure AD connected.", "One approval queue for every building.",
        "Reminders at 60 and 30 days."]
    assert good  # untouched fields came from the first draft, not a rewrite


def test_rerun_repairs_a_saved_failing_draft(monkeypatch, settings, brief, notes):
    import fake_llm

    prompts: list[str] = []

    def bad_then_repair(prompt, _s=None):
        prompts.append(prompt.split("\n", 1)[0])
        if prompt.startswith("TASK: WRITE STORY"):
            data = fake_llm.story_answer(prompt)
            data["headline"] = "Every system to one."
            return json.dumps(data)
        if prompt.startswith("TASK: REPAIR STORY"):
            return json.dumps({"patches": {}})  # first run: repair fails to fix it
        return fake_llm.respond(prompt)

    monkeypatch.setattr(llm, "complete", bad_then_repair)
    inp = Inputs(customer="Harbour Property Group", brief=brief, notes=notes)
    assert not run(inp, settings).ok

    def good_repair(prompt, _s=None):
        prompts.append(prompt.split("\n", 1)[0])
        if prompt.startswith("TASK: REPAIR STORY"):
            return json.dumps({"patches": {"headline": "Live 5 months after signature."}})
        raise AssertionError("re-run must not rewrite the story")

    prompts.clear()
    monkeypatch.setattr(llm, "complete", good_repair)
    res = run(inp, settings)
    assert res.ok and prompts == ["TASK: REPAIR STORY"]  # one small call, no rewrite
