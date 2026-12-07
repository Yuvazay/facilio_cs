from __future__ import annotations

import json

import docx
import pytest

from src import intake, llm
from src.textutil import sentences


def test_md_sections_and_labels(brief):
    facts = intake.split_facts(intake.read_brief(brief))
    contract = next(f for f in facts if "5-year contract" in f.text)
    assert contract.section == "How it started / What was signed"
    assert all(f.id.startswith("f") and len(f.id) == 4 for f in facts)
    # Facts keep the brief's words exactly.
    assert contract.text == ("A 5-year contract covering 420 buildings and about 90 clients, "
                             "signed in June 2025.")


def test_docx_paragraphs_and_tables(tmp_path):
    d = docx.Document()
    d.add_heading("What was signed", level=2)
    d.add_paragraph("A 10-year contract. First buildings live in May.")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Buildings", "1,600"
    t.cell(1, 0).text, t.cell(1, 1).text = "Clients", "about 600"
    path = tmp_path / "brief.docx"
    d.save(path)
    facts = intake.split_facts(intake.read_brief(path))
    texts = [f.text for f in facts]
    assert texts == ["A 10-year contract.", "First buildings live in May.",
                     "Buildings: 1,600", "Clients: about 600"]
    assert {f.section for f in facts} == {"What was signed"}


def test_sentence_split_keeps_decimals_and_abbreviations():
    assert sentences("Built in 2.5 months, e.g. Brisbane. Live 5 May.") == [
        "Built in 2.5 months, e.g. Brisbane.", "Live 5 May."]


def test_unsupported_file_type(tmp_path):
    p = tmp_path / "brief.pdf"
    p.write_bytes(b"%PDF")
    with pytest.raises(ValueError, match="Unsupported"):
        intake.read_brief(p)


def test_tagging_is_defensive(monkeypatch, settings, brief):
    facts = intake.split_facts(intake.read_brief(brief))

    def model(prompt, _s=None):
        return json.dumps({"facts": [
            {"id": facts[0].id, "tag": "made-up"},
            {"id": facts[1].id, "tag": "MEASURED", "approved": True, "confidence": "x"},
        ], "other_customers": ["Kestrel Estates", "Harbour Property Group"]})

    monkeypatch.setattr(llm, "complete", model)
    res = intake.tag_facts(facts, "Harbour Property Group", "", settings)
    assert res.facts[0].tag == "UNTAGGED"
    assert res.facts[1].tag == "MEASURED" and not res.facts[1].approved  # only QUOTED
    assert res.facts[1].confidence == 0.0
    assert all(f.tag == "UNTAGGED" for f in res.facts[2:])  # missing ids
    assert res.other_customers == ["Kestrel Estates"]


def test_sentence_split_after_closing_quote():
    # Found when expanding the Harbour brief: two quotes merged into one fact.
    assert sentences('He said "use it." The lead said "no."') == ['He said "use it."', 'The lead said "no."']
