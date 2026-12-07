# CLAUDE.md: Facilio customer story agent

Living file. Read it fully at the start of every session. Update **Status**, **Decisions log** and **Time log** at the end of every session.

Last updated: 7 Dec 2026.

---

## 1. Why this project exists

Facilio runs an "Agentic Marketer" screening assessment. Two tasks:

- **Task 1.** Build the CBRE customer story from a confidential brief plus public research. Deliver (a) one customer story PDF and (b) matching web page copy for `facilio.com/customers/cbre`, written for a facilities director on a phone.
- **Task 2.** Automate at least half of the Task 1 effort. Late in the 4 to 5 hour on-site block, Facilio hands over a second customer (for example Metro Maintenance) with a short brief in the same shape as the CBRE notes. It runs through this build. The raw output is submitted with **no manual edits**.

Automation levels (higher is better, only if it works):

1. Reusable skill or prompt file that takes a brief and produces the Task 1 copy.
2. Workflow that also does public research on the account.
3. Mini app in own GitHub repo. Input: customer name, context, status, ICP. Output: finished story PDF.

**Target: level 3 (dashboard), with level 1 and 2 as the working core.** Build the CLI first. Streamlit goes on top.

## 2. How it is judged (yes/no, no partial credit)

| Question | Yes means | No means |
|---|---|---|
| Picked the right story | Leads with brief facts that matter to a buyer, drops noise, adds public research not in the brief | Retells the brief in order, or generic AI copy |
| Built the machine | Second customer ran in half the Task 1 time or less, no manual edits, usable | Took about as long as CBRE, or needed a human to be usable |
| Would ship it | A Facilio sales rep sends it tomorrow without a rewrite | Reads like generic AI marketing copy |

Every design decision is checked against these three questions. If a feature does not help one of them, do not build it.

## 3. Voice and quality bar

Source: the Facilio enterprise account deck (reference for format, voice, bar).

- Fragments over sentences.
- Before and after stat pairs.
- No marketing adjectives.
- Written for a facilities director reading on a phone.
- The skill is **choosing what to lead with and cutting noise**. Not retelling the brief.

The full rules live in `skills/customer-story/SKILL.md`. That file is the single source of truth for voice, banned words, fact tags and checks. Do not duplicate them in code. Load them from the skill.

## 4. Hard rules (never break)

1. **Never commit briefs, outputs or keys.** `.gitignore` covers `briefs/`, `output/`, `.env`, `*.docx`, `*.pdf` outputs. Check `git status` before every commit.
2. **Never hand-edit output.** If the output is wrong, fix the skill or the code and re-run. This is the whole point of Task 2.
3. **Never invent numbers, dates, names or tools.**
4. **Never write a target, plan or estimate as a result.**
5. **Never name another customer** in a customer's story.
6. **No quote** unless the brief marks it approved.
7. **No inferred "before" claims.** If the brief or a public source does not say what the old state was, the row is "after only".
8. **No product limits, bugs or internal problems** in published copy. Cut them.
9. **Never send brief text to a search tool.** Queries use only the public customer name and public topics.
10. **Ask the hiring manager before sending a real brief to any hosted model.** Free Gemini data may be used to improve Google products. Local Qwen via Ollama stays on the laptop.
11. **Ask before adding scope.** Short answers, mobile-friendly.

## 5. Working style with the user

- Short answers. Mobile-friendly. Lead with the answer.
- Ask before adding scope. One question at a time.
- Do not claim something works unless it was run. Say "not tested" when true.
- Do not rewrite finished files unprompted. Make the smallest change that fixes the problem.
- When a fix is needed in output, fix the skill, not the output.

## 6. Architecture

```
brief.docx / brief.md
        |
   [1] intake.py       read file, split into facts, tag each fact
        |
   [2] research.py     free search -> 3 to 4 sourced facts (or pasted notes)
        |
   [3] generate.py     skill + tagged facts + research -> story.json
        |
   [4] check.py        rule checks; regenerate once on failure
        |
   +----+----------------+
   |                     |
[5] render_pdf.py   [6] render_web.py
 story.pdf           webcopy.md
        |
   [7] cli.py / app.py   orchestrate, show cut log, report
```

All stages pass data as plain JSON files in `output/<slug>/`. Any stage can be re-run alone.

### Repo layout

```
skills/customer-story/
  SKILL.md                    behaviour, rules, JSON schema
  references/
    voice.md                  voice rules, banned words
    cbre_tone_example.md      tone only, not facts
    pdf_layout.md             page 1 and page 2 layout spec
src/
  config.py                   load .env, defaults (only place model/provider defaults live)
  skill.py                    loads SKILL.md, voice.md lists, tone example, known customers
  schemas.py                  pydantic contracts: intake, research, story, check report
  llm.py                      gemini | ollama, JSON parsing, retries
  textutil.py                 numbers, sentences, content words, slugs
  intake.py
  research.py
  generate.py
  check.py
  render_pdf.py
  render_web.py
  pipeline.py                 runs stages, timing, run_log.json (shared by CLI and app)
  cli.py
app.py                        Streamlit dashboard
config/
  known_customers.example.txt copy to known_customers.txt (gitignored)
tests/
  fake_brief.md               test brief (section 13)
  fake_research_notes.md      pasted research for tests
  fake_llm.py                 stand-in model: tests run with no key or network
  test_*.py                   checks (one per check), pipeline, render, research, intake, app
briefs/                       gitignored
output/                       gitignored
.env.example                  committed, no values
.gitignore
requirements.txt              pinned
requirements-dev.txt          + pytest, ruff
setup.ps1 / setup.sh          one-command setup: venv, deps, .env, tests
Dockerfile, docker-compose.yml
.github/workflows/ci.yml      ruff + pytest on push
README.md                     3-line run note
CLAUDE.md                     this file
```

## 7. Stack

- Python 3.11+
- `python-docx`: read the Word brief
- `reportlab`: build the PDF
- `streamlit`: dashboard
- `requests`: fetch company pages
- `ddgs`: free web search (formerly `duckduckgo-search`)
- `tavily-python`: optional backup search
- `google-genai`: Gemini calls
- `python-dotenv`: load `.env`
- `pydantic`: validate `story.json`

Keep dependencies small. Pin versions in `requirements.txt` once it runs.

## 8. Configuration

`.env` (never committed). `.env.example` is committed with empty values.

```
MODEL_PROVIDER=gemini            # gemini | ollama
MODEL=gemini-2.5-flash           # one-line swap
GEMINI_API_KEY=
OLLAMA_URL=http://localhost:11434
SEARCH_PROVIDER=ddgs             # ddgs | tavily | fetch | pasted
TAVILY_API_KEY=
MAX_REGENERATIONS=1
OUTPUT_DIR=output
```

Rule: no model name or provider is hard-coded anywhere except `config.py` defaults.

### Keys: what is needed

- **Gemini key:** required (free, from Google AI Studio). Without it the model call does not run, unless using Ollama.
- **Tavily key:** optional backup. Free signup. Get it before the on-site day.
- **ddgs, fetch, pasted:** no key.

## 9. Module specs

### 9.1 `intake.py`

- Input: path to `.docx` or `.md`.
- `.docx`: read paragraphs and tables with `python-docx`, keep headings as section labels. Convert tables to `label: value` lines.
- Output `intake.json`: list of `{id, text, section, tag, confidence}`.
- Tags: `CONTRACT`, `MEASURED`, `PLANNED`, `TARGET`, `QUOTED`, `ESTIMATE`, `DISCUSSION`, `UNTAGGED`.
- Tagging is done by the model with the skill's tag table. The rule of thumb:
  - Signed, in contract -> CONTRACT.
  - Observed, with a source in the brief -> MEASURED.
  - Scheduled, not done -> PLANNED.
  - Goal -> TARGET.
  - Customer's own estimate -> ESTIMATE.
  - A person's words -> QUOTED (needs approval flag).
  - Talk, not signed -> DISCUSSION.
- `UNTAGGED` facts are cut and logged.
- Detect conflicts: same quantity with two values (see section 12). Output `conflicts[]`.

### 9.2 `research.py`

- Input: customer name, region, optional ICP notes.
- Provider chosen by `SEARCH_PROVIDER`. Fallback order: `ddgs` -> `tavily` -> `pasted`.
- Provider behaviour:
  - `ddgs`: free, no key. Can rate-limit. Retry once after a short wait, then fall through.
  - `tavily`: free monthly credits, needs key. Cleaner text. Check current limits on their site.
  - `fetch`: pull the company's own investor, press or about page with `requests`. Best for revenue, headcount, countries.
  - `gemini_grounding`: only if the plain Gemini call works first. Reported to work on 2.5 models and not on 3.x free keys. Test before relying on it. Not in the default order.
  - `pasted`: read `research_notes.md` or the dashboard box.
- Queries (public only):
  1. `<customer> company overview revenue`
  2. `<customer> facilities management segment`
  3. `<customer> countries employees`
  4. `<customer> technology AI facilities`
- Output `research.json`: `[{fact, source_url, source_date, query}]`. 3 to 4 kept.
- Source ranking: customer's own pages (annual report, investor page, press release) > trade press > other.
- Drop any fact without a source URL.
- Store snippets only. No full pages in the repo.
- If all providers fail: write `[]` and set `research_missing: true`. Never fill from memory.

### 9.3 `generate.py`

- Input: `intake.json`, `research.json`, `SKILL.md`, optional context (ICP, status).
- Builds one prompt: skill text + tagged facts + research + schema.
- Calls the model, asks for **JSON only**. Strip code fences before parsing.
- Validates with pydantic against the schema in `SKILL.md`.
- Output: `story.json` (includes `cut_log` and `conflicts`).
- On a JSON parse failure: retry once with the parse error appended. Then stop and report.
- Plain JSON call first. Do not use search grounding in this step.

### 9.4 `check.py`

Runs on `story.json` and rendered text. Returns `{passed, failures[]}`.

| # | Check | How |
|---|---|---|
| 1 | Banned words | Regex over every string field. List is in `references/voice.md`. |
| 2 | Long lines | Over 14 words. Stat labels over 8. |
| 3 | Untraceable numbers | Every number must appear in `intake.json` or `research.json`. |
| 4 | Unlabelled plans | PLANNED, TARGET, ESTIMATE facts need "planned", "target" or "(customer estimate)". |
| 5 | Other customer names | Check against `config/known_customers.txt` and the brief's own named third parties. |
| 6 | Unapproved quotes | Any QUOTED fact without `approved: true`. |
| 7 | Headline contradiction | Headline claim vs facts. For example "all replaced" when the brief says some systems stay. |
| 8 | Untraceable "before" | Each `before` must map to an intake fact or a research fact. |
| 9 | Product limits | Terms like "capped", "limit", "workaround", "blocked", "bug". Flag for review. |
| 10 | Research present | At least 3 sourced items, or `research_missing` flagged. |
| 11 | PDF/web parity | Same numbers and dates in both. |

On failure: regenerate once with the failure list appended to the prompt. Second failure: stop, print failures, do not patch by hand.

### 9.5 `render_pdf.py`

- `reportlab`, A4, 2 pages. Reuse the CBRE layout.
- Minimum body text 10 pt. Small text must not go below 8 pt.
- **Page 1:** label `CUSTOMER STORY · <customer> <region>`, headline, subhead, 4-stat strip, before/after table, timeline, research footer line.
- **Page 2:** agents (status badge, before, after, scale), rollout, closing line.
- Footer on both pages: `Facilio · <customer> customer story` and the plan/target note when any PLANNED or TARGET fact appears.
- Draw from `story.json` only. No text is written in the renderer.
- Overflow: if a section overflows the page, fail loudly. Do not shrink text below the minimum.

### 9.6 `render_web.py`

- Output `webcopy.md`.
- Meta title under 60 characters. Meta description under 155.
- Order: H1 (headline) -> stat strip as four lines -> `[Book a demo]` -> Where they started -> Where they are -> How fast (table) -> Agents on top -> About `<customer>` (research facts) -> closing CTA -> plan/target footnote.
- Same numbers and dates as the PDF. Different framing is fine. Different facts are not.
- No "hard parts" section.

### 9.7 `cli.py`

```
python -m src.cli --brief briefs/customer.docx --customer "Name" \
  [--region ANZ] [--context "text"] [--notes research_notes.md]
```

Steps: intake -> research -> generate -> check -> render. Prints the 6-line report from `SKILL.md` step 8. Records elapsed time per stage into `output/<slug>/run_log.json`.

### 9.8 `app.py` (Streamlit)

- Inputs: upload brief, customer name, region, context box, optional research notes box.
- Sidebar: model and search provider (read from `.env`, display only).
- Button: Generate.
- Shows: progress per stage, cut log, conflict log, check result.
- Downloads: story PDF, web copy.
- Warning banner: "Briefs are confidential. Do not run on a hosted model without approval."
- No data is saved outside `output/`.

## 10. Data contract: `story.json`

Defined in `SKILL.md` step 5. Fields: `customer`, `region`, `slug`, `headline`, `subhead`, `stat_strip[4]`, `before_after[3..5]`, `timeline[5..7]`, `agents[]`, `rollout`, `closing_line`, `research[]`, `footer_note`, `cut_log[]`, `conflicts[]`.

If the schema changes, change it in `SKILL.md` first, then in `generate.py` and both renderers. One place first.

## 11. Output files (per run)

```
output/<slug>/
  intake.json
  research.json
  story.json
  check_report.json
  story.pdf
  webcopy.md
  run_log.json
```

The second-customer submission uses `story.pdf` and `webcopy.md` exactly as produced.

## 12. Known quirks from the CBRE brief (learn from these)

- Brief says both "start of Aug 2025" signing and "under 9 months" to go-live. Output uses "about 9 months".
- Brief says "1,800+ sites" and "1,600 buildings". Output uses 1,600 buildings. Safer, more specific number. Log the conflict.
- Headline "Five systems to one" overclaimed. The brief names four tools plus email and spreadsheets, and MRI and Rapid Global stay integrated. Fixed in the skill (rule 9 of the skill).
- Hard-parts card exposed product limits and internal problems. Removed. Skill rule 8.
- "Rule lived in people's heads" (contract expiry, quote approval) and "quotes and paperwork by email" were inferred. Removed. Skill rule 7.
- Research was thin. Skill now requires 3 to 4 sourced facts.

The checker must catch each of these automatically.

## 13. Test plan

### Fake brief (`tests/fake_brief.md`)

Contains, on purpose:

1. A signed fact (CONTRACT).
2. A target (TARGET).
3. An unsigned deal (DISCUSSION).
4. An unapproved quote (QUOTED, no approval).
5. Another customer's name.
6. Two conflicting figures.
7. An internal problem or product limit.
8. An inferred "before" with no source.

### Expected result

- Signed fact leads.
- Target labelled "target".
- Deal, quote, other customer name, internal problem in the cut log only.
- Conflict resolved with "about" and logged.
- "Before" row becomes after-only.
- Check passes with no manual edits.

### Unit tests

- `check.py`: one test per check (11), each with a failing and a passing input.
- `render_pdf.py`: renders in under 5 seconds, exactly 2 pages.
- `research.py`: provider falls through in order; returns `research_missing` when all fail.

### Before the on-site day

- [ ] `ddgs` returns results for "CBRE facilities management".
- [ ] Gemini plain JSON call works.
- [ ] Ollama Qwen works offline (privacy fallback).
- [ ] Full run on the fake brief passes.
- [ ] Full run on the CBRE brief matches the Task 1 files.
- [ ] Laptop charged. Keys in `.env`. Repo private.

## 14. Definition of done

The build is done when all are true:

- Fake brief runs end to end with no manual edits and passes all 11 checks.
- CBRE brief run produces a PDF and web copy the user would be happy to submit.
- A cold run takes under half the Task 1 time. Measured, not guessed.
- Dashboard works from upload to download.
- Nothing confidential is in git.
- 3-line run note written in `README.md`.

## 15. Build checklist (in order)

- [x] 1. Skill folder and references
- [x] 2. `config.py` and `.env.example`
- [x] 3. Intake script (docx and md, fact tags)
- [ ] 4. Model call returning valid JSON (code done and tested with a stand-in model; live Gemini/Ollama call not tested)
- [x] 5. `research.py` with `ddgs` first (live search not tested: no network in the build sandbox)
- [x] 6. `check.py`
- [x] 7. `render_pdf.py` (reuse CBRE layout)
- [x] 8. `render_web.py`
- [x] 9. `cli.py` with timing
- [x] 10. Test on fake brief (stand-in model)
- [x] 11. Streamlit dashboard
- [ ] 12. Real second-customer run, raw output saved untouched

## 16. Status

**Task 1** (final version reviewed, 4 fixes pending):

1. Headline "Five systems to one" overclaims. Change it.
2. Remove the "Hard parts in migration" card from PDF and web copy.
3. Public research too thin. Add 2 to 3 sourced facts on CBRE FM structure (Global Workplace Solutions, 110+ countries, local in-city FM, own tech such as Ellis AI and fmPilot). Source or drop "segment created in 2025". Make web copy match the PDF.
4. Remove inferred "before" claims.

Also consider: restore the Hong Kong signing (Sept 2026), put the 95%+ contract finding in the stat strip, check whether the NSW tranche (planned 28 Oct 2026) went live, increase small text size, make the Contract Validator "after" text fragments.

Verified public facts: CBRE 2025 revenue $40.6B, 155,000+ people, FM in 110+ countries, four segments including Building Operations & Experience.

**Task 2 (7 Dec 2026):** Built. CLI, dashboard, Docker, CI, setup scripts. 57 tests pass, ruff clean.

- Tested: every stage end to end on `tests/fake_brief.md` with a stand-in model; each of the 11 checks with a failing and a passing input; one regeneration then stop; PDF is 2 pages in under 5 s and fails loudly on overflow; dashboard upload-to-download (AppTest); `setup.ps1` on Windows.
- Live Gemini (`gemini-3.5-flash`) on the fake brief: passed all checks on attempt 1, 2 pages, no edits. Three live runs found three gaps, each fixed in the skill and checker, not the output: subhead/meta overclaiming the whole portfolio as live; duplicate before/after rows; estimates in `scale` instead of `before`. 61 tests pass.
- Docker image builds and passes its health check.
- Not tested: Ollama, live `ddgs`/`tavily` search (no network in the build sandbox), the real CBRE brief (needs hiring-manager approval for a hosted model).

## 17. Decisions log

- Dashboard wanted: upload Word brief, get story PDF and web copy. CLI first, Streamlit on top.
- Python, python-docx, reportlab.
- Free-tier model first. Gemini free key (Flash, Flash-Lite). Model is a one-line `.env` setting.
- Default model is `gemini-3.5-flash`: `gemini-2.5-flash` returns 404 for new keys (checked 7 Dec 2026). `gemini-3.5-flash-lite` also works.
- Qwen API is new-user credits, not a standing free tier. DeepSeek is cheap, not reliably free. Qwen via Ollama is the local, private option.
- Search is a swappable free provider. `ddgs` default, `tavily` backup, `fetch` for hard facts, `pasted` last.
- One skill folder shared by agent tools and the dashboard prompt. Skills use the open Agent Skills format (SKILL.md plus references/), also supported by Gemini CLI.
- Fixes found in Task 1 become skill rules, not output edits.
- Intake splits the brief into sentences in code and keeps them verbatim; the model only tags them. Every number in the story is then traceable word for word (check 3).
- The writer cites fact ids (`refs`, `before_refs`). Check 4 reads the tags of cited facts, so a mis-tagged item cannot dodge its label. Check 8 needs a cited, usable fact with at least 50% word overlap.
- The app, not the model, fills `research`, `research_missing`, `footer_note`, `customer`, `slug`. Research URLs can never be invented by the writer.
- Research facts whose numbers are not in their snippet, or that use a banned word, are dropped at the research stage.
- Check 9 fails (not just flags), so a limit term triggers the one regeneration.
- PDF text below 10 pt body / 8 pt small is never used; overflow fails the render.
- A failed check deletes the previous run's `story.pdf` and `webcopy.md`, so stale files are never mistaken for new output.

## 18. Open questions for the hiring manager

- Are the briefs kept private and deleted after the interview?
- Is it allowed to send a real brief to a hosted free-tier model (Gemini)? If not, use Ollama.
- Can the repo stay private until after review?
- Is internet access available on the day for search?

## 19. Submission (one email to HR and hiring manager)

1. CBRE story PDF.
2. The build: repo link, skill and prompt file, 3-line run note.
3. Raw second-customer output, unedited.
4. Time spent on each task.

Do not attach the briefs. Do not make the repo public with briefs in it.

## 20. Time log

| Task | Start | End | Total |
|---|---|---|---|
| Task 1 | | | |
| Task 2 build | | | |
| Task 2 run on second customer | | | |

Record times as they happen. Task 2 run time is compared to Task 1 time for the "half or less" test.

## 21. Glossary

- **Brief:** confidential account notes from Facilio. Raw, not a story.
- **Cut log:** list of dropped facts with a reason. Not published.
- **Fact tag:** label for how solid a fact is (CONTRACT, MEASURED, PLANNED, TARGET, QUOTED, ESTIMATE, DISCUSSION).
- **Lead / support / cut:** the sort applied to every fact.
- **Tranche:** a batch of buildings going live together.
- **CMMS:** computerised maintenance management system. What Facilio sells.
- **FM:** facilities manager.
