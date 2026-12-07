from __future__ import annotations

from dataclasses import replace

import pytest

from src import llm
from src.config import Settings, load_settings


@pytest.mark.parametrize("raw", ['{"a": 1}', '```json\n{"a": 1}\n```', 'Here you go: {"a": 1}'])
def test_strip_fences(raw):
    assert llm.strip_fences(raw) == '{"a": 1}'


def test_complete_json_retries_once_then_fails(monkeypatch):
    calls = []

    def bad(prompt, s):
        calls.append(prompt)
        return "not json"

    monkeypatch.setattr(llm, "complete", bad)
    with pytest.raises(llm.ModelError, match="invalid JSON twice"):
        llm.complete_json("p", Settings())
    assert len(calls) == 2 and "not valid JSON" in calls[1]


def test_unknown_provider():
    with pytest.raises(llm.ModelError, match="Unknown"):
        llm.complete("p", replace(Settings(), model_provider="other"))


def test_settings_problems_and_model_default(monkeypatch, tmp_path):
    for k in ("MODEL_PROVIDER", "MODEL", "GEMINI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MODEL_PROVIDER", "ollama")
    s = load_settings(tmp_path / "missing.env")
    assert s.model == "qwen2.5:7b" and s.problems() == []
    monkeypatch.setenv("MODEL_PROVIDER", "gemini")
    s = load_settings(tmp_path / "missing.env")
    assert s.model == "gemini-3.5-flash"
    assert any("GEMINI_API_KEY" in p for p in s.problems())


QUOTA = "429 RESOURCE_EXHAUSTED. You exceeded your current quota, please check your plan."


def _fake_gemini(monkeypatch, exhausted: set[str]):
    calls: list[str] = []

    def call(prompt, s):
        calls.append(s.model)
        if s.model in exhausted:
            raise RuntimeError(QUOTA)
        return '{"ok": true}'

    monkeypatch.setattr(llm, "_gemini", call)
    monkeypatch.setattr(llm, "_exhausted", {})
    monkeypatch.setattr(llm, "_busy", {})
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)  # no real waiting in tests
    return calls


def test_quota_exhausted_switches_to_fallback_without_retrying(monkeypatch):
    calls = _fake_gemini(monkeypatch, {"main"})
    s = replace(Settings(), model="main", fallback_model="lite")
    assert llm.complete_json("p", s) == {"ok": True}
    assert calls == ["main", "lite"]  # no 5 s retries on a quota error
    # The exhausted model is skipped on the next call.
    llm.complete("p", s)
    assert calls == ["main", "lite", "lite"]


def test_quota_exhausted_on_both_models_gives_clear_error(monkeypatch):
    _fake_gemini(monkeypatch, {"main", "lite"})
    s = replace(Settings(), model="main", fallback_model="lite")
    with pytest.raises(llm.ModelError, match="main: out of quota; lite: out of quota"):
        llm.complete("p", s)


def test_quota_exhausted_without_fallback(monkeypatch):
    _fake_gemini(monkeypatch, {"main"})
    with pytest.raises(llm.ModelError, match="Set FALLBACK_MODEL"):
        llm.complete("p", replace(Settings(), model="main", fallback_model=""))


BUSY = "503 UNAVAILABLE. This model is currently experiencing high demand."


def test_overloaded_model_switches_to_the_next(monkeypatch):
    calls: list[str] = []

    def call(prompt, s):
        calls.append(s.model)
        if s.model == "lite":
            raise RuntimeError(BUSY)
        return '{"ok": true}'

    monkeypatch.setattr(llm, "_gemini", call)
    monkeypatch.setattr(llm, "_exhausted", {"main": llm.time.time()})
    monkeypatch.setattr(llm, "_busy", {})
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    s = replace(Settings(), model="main", fallback_model="lite, lite2")
    assert llm.complete_json("p", s) == {"ok": True}
    assert calls == ["lite"] * (len(llm.RETRY_WAITS_S) + 1) + ["lite2"]


def test_all_models_overloaded_gives_clear_error(monkeypatch):
    monkeypatch.setattr(llm, "_gemini", lambda p, s: (_ for _ in ()).throw(RuntimeError(BUSY)))
    monkeypatch.setattr(llm, "_exhausted", {})
    monkeypatch.setattr(llm, "_busy", {})
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    with pytest.raises(llm.ModelError, match="main: overloaded; lite: overloaded.*try again in a few minutes"):
        llm.complete("p", replace(Settings(), model="main", fallback_model="lite"))


def test_default_fallbacks_are_a_list():
    assert llm.model_chain(Settings()) == ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
