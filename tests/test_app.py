"""Dashboard tests with AppTest: in-process, no browser, stand-in model."""

from __future__ import annotations

from conftest import ROOT
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")


def _env(monkeypatch, tmp_path, key: str):
    monkeypatch.setenv("MODEL_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", key)
    monkeypatch.setenv("SEARCH_PROVIDER", "pasted")
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))


def test_setup_problem_disables_generate(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path, "")
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("GEMINI_API_KEY" in e.value for e in at.error)
    assert at.button[0].disabled


def test_upload_to_download(monkeypatch, tmp_path, fake_model, brief, notes):
    _env(monkeypatch, tmp_path, "test")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    at.file_uploader[0].upload("brief.md", brief.read_bytes())
    at.text_input[0].set_value("Harbour Property Group")
    at.text_input[1].set_value("NZ")
    at.text_area[1].set_value(notes.read_text(encoding="utf-8"))
    at.form_submit_button[0].click().run()
    assert not at.exception
    assert [s.value for s in at.success] == ["All checks passed after 1 attempt(s)."]
    labels = [b.label for b in at.get("download_button")]
    assert labels == ["Download story PDF", "Download web copy"]
    out = tmp_path / "output" / "harbour-property-group"
    assert (out / "story.pdf").exists() and (out / "brief.md").exists()
