from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TESTS))

import fake_llm  # noqa: E402

from src import llm  # noqa: E402
from src.config import Settings  # noqa: E402


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return replace(Settings(), gemini_api_key="test", output_dir=tmp_path / "output",
                   search_provider="pasted")


@pytest.fixture
def fake_model(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(llm, "complete", fake_llm.respond)
    return fake_llm


@pytest.fixture
def brief() -> Path:
    return TESTS / "fake_brief.md"


@pytest.fixture
def notes() -> Path:
    return TESTS / "fake_research_notes.md"


@pytest.fixture
def good_run(fake_model, settings, brief, notes):
    """A full pipeline run on the fake brief with the stand-in model."""
    from src.pipeline import Inputs, run

    inp = Inputs(customer="Harbour Property Group", brief=brief, region="NZ", notes=notes)
    return run(inp, settings)
