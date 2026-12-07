"""Streamlit dashboard: upload a brief, get the story PDF and web copy.

Run: streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.config import load_settings
from src.pipeline import Inputs, run
from src.textutil import slugify

st.set_page_config(page_title="Facilio customer story", page_icon=":material/description:")

settings = load_settings()
st.session_state.setdefault("result", None)

with st.sidebar:
    st.subheader("Settings")
    st.caption("Read from `.env`. Edit that file and restart to change them.")
    st.markdown(f"**Model:** {settings.model_provider} / `{settings.model}`")
    st.markdown(f"**Search:** {settings.search_provider}")
    st.markdown(f"**Regenerations on failed check:** {settings.max_regenerations}")
    st.markdown(f"**Output folder:** `{settings.output_dir}`")

st.title("Customer story")
st.caption("Brief in. Two-page story PDF and web page copy out. No manual edits.")

st.warning("Do not run a real brief on a hosted model without approval. "
           "Set MODEL_PROVIDER=ollama in .env to keep it on this machine.",
           title="Briefs are confidential", icon=":material/lock:")

problems = settings.problems()
if problems:
    st.error("\n".join(f"- {p}" for p in problems), title="Setup needed",
             icon=":material/error:")

with st.form("inputs"):
    brief = st.file_uploader("Customer brief", type=["docx", "md"])
    customer = st.text_input("Customer name", placeholder="e.g. CBRE")
    region = st.text_input("Region", placeholder="e.g. ANZ")
    context = st.text_area("Context", placeholder="ICP, status with Facilio, anything else",
                           height=90)
    with st.expander("Research options"):
        notes = st.text_area("Research notes",
                             placeholder="One fact per line, each with its source URL and date",
                             height=110)
        urls = st.text_area("Public pages to fetch", placeholder="One URL per line", height=70)
    submitted = st.form_submit_button("Generate", type="primary",
                                      icon=":material/play_arrow:", disabled=bool(problems))

if submitted:
    if not brief or not customer.strip():
        st.error("Upload a brief and enter the customer name.", icon=":material/error:")
    else:
        slug = slugify(customer)
        out = settings.output_dir / slug
        out.mkdir(parents=True, exist_ok=True)
        brief_path = out / f"brief{Path(brief.name).suffix.lower()}"
        brief_path.write_bytes(brief.getvalue())
        notes_path = out / "research_notes.md"
        if notes.strip():
            notes_path.write_text(notes, encoding="utf-8")
        elif notes_path.exists() and not urls.strip():
            st.info("Research notes box was empty: using the notes saved for this customer last time.",
                    icon=":material/history:")
        else:
            notes_path = None
        inp = Inputs(customer=customer.strip(), brief=brief_path, region=region.strip(),
                     context=context.strip(), notes=notes_path,
                     urls=[u.strip() for u in urls.splitlines() if u.strip()])
        with st.status("Generating the story", expanded=True) as status:
            result = run(inp, settings, progress=lambda stage, msg: st.write(f"**{stage}:** {msg}"))
            label = "Story ready" if result.ok else "Run stopped"
            status.update(label=label, state="complete" if result.ok else "error",
                          expanded=not result.ok)
        st.session_state.result = result

result = st.session_state.result
if result is not None:
    story, report = result.story, result.report
    if result.error:
        st.error(result.error, title="The run failed", icon=":material/error:")
    elif report and report.passed:
        st.success(f"All checks passed after {report.attempts} attempt(s).",
                   title="Checks passed", icon=":material/check_circle:")
    elif report:
        st.error("\n".join(f"- {f}" for f in report.failures),
                 title=f"Checks failed after {report.attempts} attempt(s). Nothing was rendered.",
                 icon=":material/error:")

    pdf, web = result.out_dir / "story.pdf", result.out_dir / "webcopy.md"
    if result.ok and pdf.exists() and web.exists():
        with st.container(horizontal=True):
            st.download_button("Download story PDF", pdf.read_bytes(), "story.pdf",
                               mime="application/pdf", type="primary",
                               icon=":material/picture_as_pdf:")
            st.download_button("Download web copy", web.read_text(encoding="utf-8"),
                               "webcopy.md", mime="text/markdown", icon=":material/article:")

    st.subheader("Run report")
    st.code("\n".join(result.summary()), language=None, wrap_lines=True)

    if story:
        st.subheader("Headline")
        st.markdown(f"### {story.headline}")
        st.caption(story.subhead)

        st.subheader(f"Cut log ({len(story.cut_log)})")
        if story.cut_log:
            st.dataframe([c.model_dump() for c in story.cut_log], hide_index=True,
                         alt="Facts dropped from the story, each with the reason")
        st.subheader(f"Conflicts ({len(story.conflicts)})")
        if story.conflicts:
            st.dataframe([c.model_dump() for c in story.conflicts], hide_index=True,
                         alt="Conflicting figures in the brief and the figure used")

    if result.research and result.research.facts:
        st.subheader("Research")
        st.dataframe([f.model_dump() for f in result.research.facts], hide_index=True,
                     alt="Public research facts with their sources")

    if web.exists() and result.ok:
        with st.expander("Web copy preview"):
            st.markdown(web.read_text(encoding="utf-8"))
