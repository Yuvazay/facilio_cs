"""Command line entry point.

python -m src.cli --brief briefs/customer.docx --customer "Name" [--region ANZ]
                  [--context "text"] [--notes research_notes.md] [--stage all]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import load_settings
from .pipeline import STAGES, Inputs, run


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.cli",
                                 description="Brief in, Facilio customer story PDF and web copy out.")
    ap.add_argument("--brief", type=Path, help="customer brief, .docx or .md")
    ap.add_argument("--customer", required=True, help="public customer name, e.g. 'CBRE'")
    ap.add_argument("--region", default="", help="e.g. ANZ")
    ap.add_argument("--context", default="", help="ICP, status with Facilio, anything else")
    ap.add_argument("--notes", type=Path, help="research notes: one fact per line, with its URL")
    ap.add_argument("--url", action="append", default=[], help="public page to fetch (repeatable)")
    ap.add_argument("--stage", choices=("all", *STAGES), default="all",
                    help="run one stage alone; earlier stages' JSON must exist")
    ap.add_argument("--fresh", action="store_true",
                    help="ignore saved intake/research and call the model again")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    s = load_settings()
    problems = s.problems()
    needs_model = a.stage in ("all", "intake", "research", "generate")
    if problems and needs_model:
        print("Setup needed:\n- " + "\n- ".join(problems), file=sys.stderr)
        return 2
    if a.stage in ("all", "intake") and (not a.brief or not a.brief.exists()):
        print(f"Brief not found: {a.brief}", file=sys.stderr)
        return 2

    stages = STAGES if a.stage == "all" else (a.stage,)
    inp = Inputs(customer=a.customer, brief=a.brief, region=a.region, context=a.context,
                 notes=a.notes, urls=a.url, fresh=a.fresh)
    print(f"Model: {s.model_provider}/{s.model}. Search: {s.search_provider}. "
          f"Output: {s.output_dir / inp.slug}")
    res = run(inp, s, stages, progress=lambda st, msg: print(f"  [{st}] {msg}"))
    print()
    print("\n".join(res.summary()))
    if res.report and not res.report.passed:
        print("\nCheck failures:")
        print("\n".join(f"  {f}" for f in res.report.failures))
    if res.story and res.story.cut_log:
        print(f"\nCut log ({len(res.story.cut_log)}):")
        print("\n".join(f"  - {c.fact} -> {c.reason}" for c in res.story.cut_log))
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main())
