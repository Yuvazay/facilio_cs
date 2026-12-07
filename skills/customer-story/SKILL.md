---
name: customer-story
description: Turns a confidential customer brief (raw account notes) plus public research into a Facilio customer story. Produces one JSON file that renders to a 2-page PDF and matching web page copy for facilio.com/customers/<customer>. Use whenever the user gives a customer brief, account notes, or a customer name and asks for a customer story, case study, success story, or customer web page, even if they do not say "skill".
---

# Customer story skill

Input: a customer brief (docx or md), optional context (ICP, status with Facilio).
Output: `story.json` -> `story.pdf` (2 pages) + `webcopy.md`. Same facts in both.

Reader: a facilities director, on a phone, deciding whether Facilio could run their portfolio.
Bar: a Facilio sales rep sends it tomorrow with no rewrite.

This file is read by the app at run time (`src/skill.py`). Voice rules and banned words live in `references/voice.md`. Layout lives in `references/pdf_layout.md`. Tone example: `references/cbre_tone_example.md`.

## Hard rules

1. Never commit briefs, keys or outputs to a public repo.
2. Never hand-edit output. Fix this skill, re-run.
3. Never invent a number, date, name or tool.
4. Never write a target, plan or estimate as a result. A planned count says so: "2,500 vendor technicians planned."
5. Never name another customer.
6. No quote unless the brief marks it approved. Else drop it.
7. Never state a "before" the brief or a public source does not state. No inferred pain.
8. Never expose product limits, bugs or internal problems (workarounds, caps, blocked users, sync issues). They are cut, not softened.
9. Never overclaim in the headline, subhead or meta copy. If the brief says some systems stay, do not say "all replaced" or "N systems to one". If only some buildings are live, never say the customer "runs", "operates", "deployed", "rolled out", "moved", "migrated" or is "live across" the portfolio, and never write "<N> buildings on Facilio". Say they are "moving" it onto Facilio, and say how many buildings are live now.

## Step 1. Intake: tag every fact

The brief is split into numbered facts (`f001`, `f002`, ...). Tag each fact with one tag:

| Tag | Meaning | May be written as a result? |
|---|---|---|
| CONTRACT | Signed, in the contract | Yes |
| MEASURED | Observed, with a source in the brief | Yes |
| PLANNED | Scheduled, not done | No. Label "planned" |
| TARGET | Goal | No. Label "target" |
| ESTIMATE | Customer's own estimate | Label "(customer estimate)" |
| QUOTED | A person's words | Only if approved |
| DISCUSSION | Talk, not signed | Never |
| UNTAGGED | Background, framing, noise, or not a fact | Never |

Untagged = cut. Unsigned deal = cut. A dated event that already happened (a go-live, a signing, a workshop) is MEASURED. A QUOTED fact is `approved: true` only if the brief says it is approved for publication.

Conflicting figures (e.g. "1,800 sites" vs "1,600 buildings"; "under 9 months" vs "about 9 months"): use the safer, more specific figure, say "about", and list the conflict. Never pick the bigger number.

Also list `other_customers`: every company the brief names that is not the customer and not a tool or vendor product (for example another Facilio customer). They must never appear in the story.

## Step 2. Sort: lead / support / cut

- **Lead** (3 to 5 facts): what a buyer acts on. Scale (buildings, clients, contract length). Speed (signature to go-live, build time). One replaced-systems fact. One proof that the platform handles the customer's own rules.
- **Support**: timeline, integrations, rollout, agents.
- **Cut**: internal politics, workarounds, product limits, pricing, who said what, other business units still in talks, anything untraceable.

Write a cut log: every dropped fact with a one-line reason. It is shown to the user. It is not published.

Lead with what is true and measurable. If the strongest proof is a finding (e.g. "95%+ of sampled contracts had problems"), it may go in the stat strip.

## Step 3. Public research (3 to 4 sourced facts)

Done by `src/research.py`, not by the writer. The writer never adds research facts of its own.

Find:
- Who they are: revenue, headcount, countries. Latest full year.
- How they run facilities: business unit or segment, geographies, in-house vs outsourced, local teams.
- Their own tech or AI products for facilities.
- Tools they run today (only if public).

Rules:
- Queries use only the public customer name and public topics. Never brief text.
- Prefer the customer's annual report, investor page, press release. Then trade press.
- Every fact keeps its source URL and date. No source = drop it.
- Every number in a research fact must appear in the source snippet.
- One-line footer on PDF page 1. Short "About" section on the web page.
- If nothing is found: no research facts, `research_missing: true`, "RESEARCH MISSING" flagged at the top of both outputs. Never fill from memory.

## Step 4. Voice

Full rules and the banned word list: `references/voice.md`. In short:

- Fragments over sentences. "One CMMS." not "They now use a single CMMS."
- Before/after pairs. Same row, same subject.
- Numbers with units, up front. "2.5 months" then the label.
- Present tense for what is live. "Planned" or "target" for the rest.
- Short. Every sentence 14 words or fewer. Stat labels 8 words or fewer. Never chain a list with commas into one sentence: "Fixly for work orders. Vendorly for procurement." not "Fixly for work orders, Vendorly for procurement, ..."
- Plain nouns: building, vendor, work order, contract, portal.
- No marketing adjectives. No exclamation marks. No questions in the body.

## Step 5. Write the JSON

Return JSON only. No prose, no code fences.

```json
{
  "headline": "", "subhead": "",
  "meta_title": "", "meta_description": "", "cta_heading": "",
  "stat_strip": [{"value": "", "label": "", "tag": "", "refs": ["f001"]}],
  "before_after": [{"row": "", "before": "", "after": "", "tag": "", "before_refs": [], "refs": []}],
  "timeline": [{"when": "", "what": "", "refs": []}],
  "agents": [{"name": "", "status": "SIGNED|PLANNED|LIVE", "status_date": "", "before": "", "after": "", "scale": "", "tag": "", "before_refs": [], "refs": []}],
  "rollout": "",
  "closing_line": "",
  "cut_log": [{"fact": "", "reason": ""}],
  "conflicts": [{"a": "", "b": "", "used": ""}]
}
```

The app fills `customer`, `region`, `slug`, `research`, `research_missing` and `footer_note` itself.

Rules per field:
- `headline`: one claim a buyer remembers. Two short fragments max. Must pass rule 9. While the rollout is planned, never put the total building or site count in the headline: lead with speed or proof ("Live 5 months after signature."). The total belongs in the subhead as "moving <N> buildings onto".
- `subhead`: one sentence. Who, what, on which platform. While rollout is planned: "<Customer> is moving <scope> onto Facilio CMMS." Must pass rule 9.
- `meta_title`: under 60 characters. `meta_description`: under 155 characters. Both must pass rule 9. While rollout is planned, follow this shape: "<Customer> is moving <N> buildings onto Facilio CMMS. First <M> buildings live <time> after signature."
- `cta_heading`: "Running a portfolio on email and spreadsheets?" only if the brief says they ran on email and spreadsheets. Else "".
- `stat_strip`: exactly 4. Each is a CONTRACT or MEASURED fact. `value` is the number with its unit ("10 years", "1,600", "~9 months"). Write the number exactly as the brief states it. Use "~" or "about" only when the brief itself says "about", "under", "around" or "+", or when it resolves a conflict. Strongest proof first or last.
- `before_after`: 3 to 5 rows. Systems, vendors, one or two customer-specific rules. `before` only if a fact states the old state; put that fact's id in `before_refs`. Else `before` is "" and the row is "After" only. `tag` is the weakest tag used in the row. Every row covers a different subject: never state the same fact in two rows.
- `timeline`: 5 to 7 dated steps, oldest first. Month and year ("Aug 2025", "Apr to May 2025"). Include later signings tagged CONTRACT.
- `agents`: only products in the brief. `status` SIGNED, PLANNED or LIVE. `status_date` like "Sept 2026" or "". Targets start "Target:" and are followed by "Not yet measured." Customer estimates end "(customer estimate)" or say "<Customer> estimates". `before` needs `before_refs`, like `before_after`. `before` is the old state, including any figure about it (an error rate, a rejection rate). `scale` is volume only (documents, buildings, users, time to build); leave it "" if the brief gives none. For a PLANNED agent, `after` says what it will do, starting "Planned:". Write "Target:" only when a TARGET fact for that agent is cited in `refs`.
- `rollout`: two short sentences. What is live now, then what is planned, with the word "planned". Never list every tranche date: name the next one at most ("Next: Wellington, Feb 2026, planned."), or say "in tranches through 2026".
- `closing_line`: one or two fragments. A proof, not a slogan.
- `refs`: the fact ids each item is built from. Every number you write must appear in a referenced fact or a research fact.
- `cut_log`: every lead-worthy fact you dropped, with the reason (rule number where one applies).
- `conflicts`: every conflicting pair from intake, with the figure used.

## Step 6. Check

`src/check.py` runs these. Any failure triggers one regeneration with the failure list appended. A second failure stops the run. Nobody patches the output by hand.

1. A banned word or phrase appears (list in `references/voice.md`), or "!" or "?" in the body.
2. A sentence is over 14 words, or a stat label over 8.
3. A number in the output has no match in a usable brief fact or a research fact.
4. A PLANNED, TARGET or ESTIMATE item lacks its label, a stat is not CONTRACT or MEASURED, a target lacks "Not yet measured.", or the plan footer is missing.
5. Another customer's name appears (`other_customers` from intake plus `config/known_customers.txt`).
6. Quote marks appear without an approved QUOTED fact.
7. The headline, subhead or meta copy overclaims (rule 9).
8. A `before` has no `before_refs`, cites a cut fact, or shares too few words with the facts it cites (rule 7).
9. Product limits or workarounds appear (rule 8).
10. `research` has fewer than 3 sourced items and `research_missing` is not set.
11. PDF and web copy differ on any number or date.

Plus shape: 4 stats, 3 to 5 before/after rows, 5 to 7 timeline steps, meta lengths, no two before/after rows saying the same thing.

## Step 7. Render

`src/render_pdf.py` and `src/render_web.py`. Layout: `references/pdf_layout.md`. Both draw from `story.json` only. No text is written in a renderer.

## Step 8. Report to the user

Return, in this order, 6 lines max:
1. Files made.
2. Headline used.
3. Number of facts cut. Number of conflicts resolved.
4. Research facts added (count, with sources).
5. Anything flagged (RESEARCH MISSING, failed check).
6. Time taken.

## Worked pattern (CBRE ANZ, for tone only. Do not reuse the facts.)

See `references/cbre_tone_example.md`.

## Test brief

`tests/fake_brief.md` has: a signed fact, a target, an unsigned deal, an unapproved quote, another customer's name, two conflicting figures, an internal problem, and an inferred "before". Expected: signed fact leads; target labelled; deal, quote, other name and internal problem in the cut log only; conflict resolved with "about"; the inferred before becomes an after-only row.
