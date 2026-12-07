"""Run the stages in order. Each stage reads and writes plain JSON in output/<slug>/,
so any stage can be re-run alone. Shared by the CLI and the dashboard."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import check, generate, intake, llm, render_pdf, render_web, research
from .config import Settings
from .llm import ModelError
from .schemas import CheckReport, Intake, Research, Story
from .textutil import slugify

log = logging.getLogger(__name__)

STAGES = ("intake", "research", "generate", "render")
Progress = Callable[[str, str], None]  # (stage, message)


@dataclass
class Inputs:
    customer: str
    brief: Path | None = None
    region: str = ""
    context: str = ""
    notes: Path | None = None
    urls: list[str] = field(default_factory=list)
    fresh: bool = False  # ignore cached intake/research and call the model again

    @property
    def slug(self) -> str:
        return slugify(self.customer)


@dataclass
class Result:
    out_dir: Path
    timings: dict[str, float] = field(default_factory=dict)
    tokens: dict[str, dict[str, int]] = field(default_factory=dict)
    story: Story | None = None
    report: CheckReport | None = None
    research: Research | None = None
    intake: Intake | None = None
    files: list[Path] = field(default_factory=list)
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and bool(self.report and self.report.passed)

    def summary(self) -> list[str]:
        """The 6-line report from SKILL.md step 8."""
        total = sum(self.timings.values())
        files = ", ".join(str(f) for f in self.files) or "none"
        lines = [f"1. Files: {files}"]
        s = self.story
        lines.append(f"2. Headline: {s.headline if s else '(no story)'}")
        lines.append(f"3. Facts cut: {len(s.cut_log) if s else 0}. "
                     f"Conflicts resolved: {len(s.conflicts) if s else 0}.")
        r = self.research
        used = s.research if s else (r.facts if r else [])
        if used:
            srcs = "; ".join(f.source_url for f in used)
            lines.append(f"4. Research facts: {len(used)} ({srcs})")
        else:
            lines.append("4. Research facts: 0")
        flags = []
        if (s.research_missing if s else (r and r.research_missing)):
            flags.append("RESEARCH MISSING")
        if self.report and not self.report.passed:
            flags.append(f"CHECK FAILED ({len(self.report.failures)} failures)")
        if self.error:
            flags.append(f"ERROR: {self.error}")
        lines.append(f"5. Flags: {', '.join(flags) or 'none'}")
        per = ", ".join(f"{k} {v:.1f}s" for k, v in self.timings.items())
        tok = sum(t["input"] + t["output"] + t["thinking"] for t in self.tokens.values())
        calls = sum(t["calls"] for t in self.tokens.values())
        lines.append(f"6. Time: {total:.1f}s ({per}). Model: {calls} calls, {tok:,} tokens.")
        return lines


def _write(path: Path, model) -> None:
    path.write_text(model.model_dump_json(indent=2), encoding="utf-8")


def _load(path: Path, cls):
    if not path.exists():
        raise FileNotFoundError(f"{path.name} not found. Run the earlier stage first.")
    return cls.model_validate_json(path.read_text(encoding="utf-8"))


def _key(*parts: str | bytes) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else p.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()[:16]


def _cached(path: Path, cls, key: str):
    """The saved stage output if it was made from the same inputs, else None."""
    if not path.exists():
        return None
    try:
        obj = cls.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return obj if obj.cache_key == key else None


def run(inp: Inputs, s: Settings, stages: tuple[str, ...] = STAGES,
        progress: Progress | None = None) -> Result:
    say = progress or (lambda stage, msg: log.info("[%s] %s", stage, msg))
    out = s.output_dir / inp.slug
    out.mkdir(parents=True, exist_ok=True)
    res = Result(out_dir=out)
    paths = {k: out / f"{k}.json" for k in ("intake", "research", "story", "check_report")}
    log_path = out / "run_log.json"

    def timed(stage: str, fn):
        t0 = time.perf_counter()
        llm.reset_usage()
        say(stage, "started")
        try:
            return fn()
        finally:
            res.timings[stage] = round(time.perf_counter() - t0, 2)
            res.tokens[stage] = dict(llm.usage)
            u = llm.usage
            total = u["input"] + u["output"] + u["thinking"]
            used = f", {u['calls']} model calls, {total:,} tokens" if u["calls"] else ""
            say(stage, f"done in {res.timings[stage]:.1f}s{used}")

    try:
        if "intake" in stages:
            if not inp.brief:
                raise ValueError("A brief file is needed for the intake stage.")
            key = _key(inp.brief.read_bytes(), inp.customer, inp.context,
                       intake.tag_prompt([], inp.customer, inp.context), s.model)
            cached = None if inp.fresh else _cached(paths["intake"], Intake, key)
            if cached:
                res.intake = cached
                say("intake", "brief unchanged: reused saved tags, no model call")
            else:
                res.intake = timed("intake", lambda: intake.run(inp.brief, inp.customer,
                                                                inp.context, s))
                res.intake.cache_key = key
            _write(paths["intake"], res.intake)
            n_cut = sum(not f.usable for f in res.intake.facts)
            say("intake", f"{len(res.intake.facts)} facts, {n_cut} unusable, "
                          f"{len(res.intake.conflicts)} conflicts")
        elif {"generate", "render"} & set(stages):
            res.intake = _load(paths["intake"], Intake)

        if "research" in stages:
            notes = inp.notes.read_bytes() if inp.notes and inp.notes.exists() else b""
            key = _key(inp.customer, notes, ",".join(inp.urls), s.search_provider, s.model)
            cached = None if inp.fresh else _cached(paths["research"], Research, key)
            if cached and not cached.research_missing:
                res.research = cached
                say("research", "same customer and notes: reused saved research, no model call")
            else:
                res.research = timed("research", lambda: research.run(inp.customer, s, inp.notes,
                                                                      inp.urls))
                res.research.cache_key = key
            _write(paths["research"], res.research)
            say("research", f"{len(res.research.facts)} sourced facts"
                            + (" (RESEARCH MISSING)" if res.research.research_missing else ""))
        elif "generate" in stages:
            res.research = _load(paths["research"], Research)
        if not {"generate", "render"} & set(stages):
            return res

        if {"generate", "render"} & set(stages):
            # A failed run must never leave last run's files looking current.
            for stale in ("story.pdf", "webcopy.md"):
                (out / stale).unlink(missing_ok=True)

        if "generate" in stages:
            story_key = _key(res.intake.cache_key, res.research.cache_key, inp.customer, inp.region,
                             inp.context, generate.writer_skill(), s.model)
            saved = None if inp.fresh else _cached(paths["story"], Story, story_key)

            def gen_and_check() -> tuple[Story, CheckReport]:
                failures: list[str] | None = None
                story = saved
                attempts = 0
                if saved is not None:
                    failures = check.run(saved, res.intake)
                    say("generate", "inputs unchanged: continuing from the saved draft"
                        + (f" ({len(failures)} lines to repair)" if failures else " (already passes)"))
                    if not failures:
                        return saved, check.report([], 0)
                for attempt in range(1, s.max_regenerations + 2):
                    attempts = attempt
                    if story is None:
                        story = generate.run(res.intake, res.research, inp.customer, inp.region,
                                             inp.context, s)
                    else:
                        # Fix only the failing lines; a full rewrite tends to break lines that passed.
                        say("generate", f"repairing {len(failures or [])} failing lines")
                        story = generate.repair(story, failures or [], res.intake, res.research,
                                                inp.customer, inp.region, s)
                    failures = check.run(story, res.intake)
                    if not failures:
                        break
                return story, check.report(failures or [], attempts)

            res.story, res.report = timed("generate", gen_and_check)
            res.story.cache_key = story_key
            _write(paths["story"], res.story)
            _write(paths["check_report"], res.report)
            if not res.report.passed:
                say("check", "FAILED. Stopping before render. Fix the skill or brief, re-run.")
                return res
        else:  # render alone: re-check the saved story first
            res.story = _load(paths["story"], Story)
            if paths["research"].exists():
                res.research = _load(paths["research"], Research)
            res.report = check.report(check.run(res.story, res.intake), 1)
            _write(paths["check_report"], res.report)

        if "render" in stages:
            if not res.report.passed:
                say("render", "skipped: checks failed")
                return res

            def do_render() -> None:
                pdf_text = render_pdf.render(res.story, out / "story.pdf")
                web_text = render_web.render(res.story, out / "webcopy.md")
                parity = check.run(res.story, res.intake, web_text, pdf_text)
                res.report = check.report(parity, res.report.attempts)
                _write(paths["check_report"], res.report)

            timed("render", do_render)
            res.files = [out / "story.pdf", out / "webcopy.md"]
    except (FileNotFoundError, ValueError, ModelError, render_pdf.RenderOverflow) as e:
        # Expected, user-fixable problems: a clear message, no traceback.
        log.error("Run stopped: %s", e)
        res.error = str(e)
    except Exception as e:
        log.exception("Run failed")
        res.error = f"{type(e).__name__}: {e}"
    finally:
        log_path.write_text(json.dumps({
            "customer": inp.customer, "stages": list(stages), "timings_s": res.timings,
            "total_s": round(sum(res.timings.values()), 2), "tokens": res.tokens, "model_provider": s.model_provider,
            "model": s.model, "search_provider": s.search_provider,
            "passed": res.ok, "error": res.error,
        }, indent=2), encoding="utf-8")
    return res
