from __future__ import annotations

import json
from dataclasses import replace

from src import llm, research
from src.research import SearchUnavailable, Snippet


def test_pasted_notes(notes):
    facts = research.read_pasted(notes)
    assert len(facts) == 3  # the line without a URL is dropped
    assert facts[0].source_url == "https://www.harbourproperty.example/annual-report-2025"
    assert facts[0].source_date == "2025-08-20"
    assert "Source" not in facts[0].fact and "http" not in facts[0].fact


def test_all_providers_fail_sets_research_missing(monkeypatch, settings):
    s = replace(settings, search_provider="ddgs", tavily_api_key="")

    def down(q, s):
        raise SearchUnavailable("ddgs: rate limited")

    monkeypatch.setattr(research, "search_ddgs", down)
    res = research.run("Harbour Property Group", s)
    assert res.facts == [] and res.research_missing
    assert res.providers_tried == ["ddgs", "tavily"]


def test_falls_through_to_tavily_and_keeps_only_sourced_numbers(monkeypatch, settings):
    s = replace(settings, search_provider="ddgs", tavily_api_key="k")
    queries: list[str] = []

    def down(q, s):
        raise SearchUnavailable("ddgs down")

    def tavily(q, s):
        queries.append(q)
        return [Snippet("https://www.harbourproperty.example/ir", "IR",
                        "Revenue was NZ$310M in FY2025 across 14 cities.", "2025-08-20", q)]

    def model(prompt, _s=None):
        return json.dumps({"facts": [
            {"snippet": "s1", "fact": "NZ$310M revenue in FY2025."},
            {"snippet": "s2", "fact": "Operates in 14 cities."},
            {"snippet": "s3", "fact": "A leading owner across 14 cities."},  # banned word
            {"snippet": "s4", "fact": "Employs 9,000 people."},  # number not in snippet
        ]})

    monkeypatch.setattr(research, "search_ddgs", down)
    monkeypatch.setattr(research, "search_tavily", tavily)
    monkeypatch.setattr(llm, "complete", model)
    res = research.run("Harbour Property Group", s)
    texts = [f.fact for f in res.facts]
    assert "NZ$310M revenue in FY2025." in texts and "Operates in 14 cities." in texts
    assert not any("9,000" in t or "leading" in t for t in texts)
    assert res.research_missing  # only 2 sourced facts
    assert all(f.source_url.startswith("https://") and f.source_date for f in res.facts)
    # Privacy: queries are the customer name plus public topics only.
    assert queries == [q.format(c="Harbour Property Group") for q in research.QUERIES]


def test_rank_prefers_own_site_then_press():
    c = "CBRE"
    assert research.rank_url("https://ir.cbre.com/x", c) == 0
    assert research.rank_url("https://www.businesswire.com/x", c) == 1
    assert research.rank_url("https://randomblog.example/x", c) == 2


def test_pasted_only_never_searches(monkeypatch, settings, notes):
    def boom(q, s):
        raise AssertionError("searched")

    monkeypatch.setattr(research, "search_ddgs", boom)
    res = research.run("Harbour Property Group", settings, notes=notes)
    assert len(res.facts) == 3 and not res.research_missing


def test_pasted_notes_keep_the_users_order(tmp_path, settings):
    notes = tmp_path / "notes.md"
    notes.write_text("Revenue was $40.6B. (https://www.businesswire.com/a, 12 Feb 2026)\n"
                     "Hired a director. (https://www.cbre.com.au/b, 26 Feb 2026)\n"
                     "Has 140,000 staff. (https://ir.cbre.com/c, 1 Mar 2026)\n", encoding="utf-8")
    res = research.run("CBRE", settings, notes=notes)
    assert [f.fact.split()[0] for f in res.facts] == ["Revenue", "Hired", "Has"]


def test_listed_pages_are_fetched_even_when_notes_are_enough(monkeypatch, settings, notes):
    fetched = []

    def fake_fetch(urls, customer, s):
        fetched.extend(urls)
        return [Snippet(urls[0], "IR", "Revenue was NZ$310M in FY2025.", "2025-08-20", "fetch")]

    monkeypatch.setattr(research, "fetch_pages", fake_fetch)
    monkeypatch.setattr(llm, "complete",
                        lambda p, s=None: json.dumps({"facts": [{"snippet": "s1", "fact": "NZ$310M revenue."}]}))
    res = research.run("Harbour Property Group", settings, notes=notes, urls=["https://ir.example/x"])
    assert fetched == ["https://ir.example/x"]
    assert res.providers_tried == ["pasted", "fetch"]  # no web search: notes plus page were enough
    assert res.facts[0].query == "pasted"  # the user's notes still come first


def test_listed_pages_fetched_with_pasted_provider(monkeypatch, settings):
    calls = []
    monkeypatch.setattr(research, "fetch_pages", lambda u, c, s: calls.append(u) or [])
    research.run("Harbour Property Group", settings, urls=["https://ir.example/x"])
    assert calls == [["https://ir.example/x"]]
