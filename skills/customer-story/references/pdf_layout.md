# PDF layout

A4 portrait. 2 pages exactly. Text-first. Built by `src/render_pdf.py`.

- Body text 10 pt minimum. Small text (labels, footer) 8 pt minimum.
- If a page overflows, the render fails. Text is never shrunk below the minimum. Shorten the story (fix the skill), re-run.

## Page 1

1. Label: `CUSTOMER STORY · <CUSTOMER> <REGION>`. "RESEARCH MISSING" above it when flagged.
2. Headline. Large, bold.
3. Subhead. One sentence.
4. Stat strip. 4 columns. Value large, label small under it.
5. Before/after table. Columns: row, Before, After. Empty before cell = after only.
6. Timeline. 5 to 7 columns, date over event.
7. Research footer line: the research facts, one line block.

## Page 2

1. "AGENTS ON TOP OF THE CMMS". One card per agent: name, status badge (SIGNED / PLANNED / LIVE plus date), Before, After, Scale.
2. Rollout.
3. Closing line.

## Footer (both pages)

Left: `Facilio · <customer> customer story`. Right: the plan/target note (when present) and page number.
