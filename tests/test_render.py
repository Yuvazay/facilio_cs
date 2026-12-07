from __future__ import annotations

import re
import time

import pytest

from src import render_pdf, render_web
from src.schemas import Agent


def _pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page(?!s)", pdf))


def test_pdf_is_two_pages_and_fast(good_run, tmp_path):
    t0 = time.perf_counter()
    text = render_pdf.render(good_run.story, tmp_path / "s.pdf")
    assert time.perf_counter() - t0 < 5
    assert _pages((tmp_path / "s.pdf").read_bytes()) == 2
    assert good_run.story.headline in text


def test_pdf_overflow_fails_loudly(good_run, tmp_path):
    s = good_run.story.model_copy(deep=True)
    long = "Agent checks each contract against the rules. " * 12
    s.agents = [Agent(name=f"Agent {i}", status="PLANNED", before=long, after=long, scale=long)
                for i in range(6)]
    with pytest.raises(render_pdf.RenderOverflow, match="Page 2"):
        render_pdf.render(s, tmp_path / "s.pdf")


def test_web_copy_order_and_meta(good_run):
    md = render_web.render_text(good_run.story)
    order = ["**Meta title:**", "## Live 5 months", "[Book a demo]", "## Where they started",
             "## Where they are", "## How fast", "## Agents on top",
             "## About Harbour Property Group", "## Running a portfolio", "*User numbers"]
    positions = [md.index(x) for x in order]
    assert positions == sorted(positions)
    assert "Hard parts" not in md


def test_research_missing_is_flagged_in_both(good_run, tmp_path):
    s = good_run.story.model_copy(update={"research": [], "research_missing": True})
    assert "RESEARCH MISSING" in render_web.render_text(s)
    assert "RESEARCH MISSING" in render_pdf.render(s, tmp_path / "s.pdf")


def test_default_cta_when_brief_does_not_support_email(good_run):
    s = good_run.story.model_copy(update={"cta_heading": ""})
    md = render_web.render_text(s)
    assert "## See how it would run on yours." in md
    assert "Running a portfolio" not in md


def test_web_rows_keep_their_subject(good_run):
    md = render_web.render_text(good_run.story)
    assert "- **Approvals:** " in md and "- **Systems:** Fixly" in md
