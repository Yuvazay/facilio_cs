# Facilio customer story agent

Brief in (`.docx` or `.md`). Two-page story PDF and web page copy out. No manual edits.

## Run it (3 lines)

```powershell
.\setup.ps1                                   # once: venv, deps, .env, tests (macOS/Linux: ./setup.sh)
# put your free Gemini key in .env (GEMINI_API_KEY=...), or set MODEL_PROVIDER=ollama
.\.venv\Scripts\streamlit run app.py          # dashboard: upload brief -> download PDF and web copy
```

CLI instead of the dashboard:

```powershell
.\.venv\Scripts\python -m src.cli --brief briefs\customer.docx --customer "Metro Maintenance" --region ANZ
```

Docker: `docker compose up --build`, then open http://localhost:8501.

## What happens

```
brief -> intake (facts, tags) -> research (3-4 sourced facts) -> generate (story.json)
      -> check (11 rules, one regeneration) -> render (story.pdf + webcopy.md)
```

Everything lands in `output/<customer>/`: `intake.json`, `research.json`, `story.json`,
`check_report.json`, `story.pdf`, `webcopy.md`, `run_log.json` (time per stage).
Re-run one stage with `--stage intake|research|generate|render`.

If the checks fail twice, the run stops and nothing is rendered. Fix the skill
(`skills/customer-story/`), never the output.

## Settings (`.env`)

| Key | Default | Notes |
|---|---|---|
| `MODEL_PROVIDER` | `gemini` | `ollama` keeps briefs on this machine |
| `MODEL` | per provider | `gemini-3.5-flash` / `qwen2.5:7b` (`gemini-3.5-flash-lite` also works) |
| `GEMINI_API_KEY` | | free at https://aistudio.google.com/apikey |
| `SEARCH_PROVIDER` | `ddgs` | `ddgs`, `tavily`, `fetch`, `pasted` |
| `TAVILY_API_KEY` | | optional backup search |
| `MAX_REGENERATIONS` | `1` | |

Research notes (dashboard box or `--notes file.md`): one fact per line with its source URL and date.
Lines without a URL are dropped.

## Confidentiality

- `briefs/`, `output/`, `.env` and `*.docx` are gitignored. Check `git status` before committing.
- Searches send only the public customer name and public topics, never brief text.
- Do not run a real brief on a hosted model without approval. Use `MODEL_PROVIDER=ollama` for that.

## Tests

`.\.venv\Scripts\python -m pytest -q`. A stand-in model runs the whole pipeline on
`tests/fake_brief.md`, so tests need no key or network.
