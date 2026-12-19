# Figure 2

Rebuild from the repository root with `python analysis/build_brief_figures.py`.

The assembled figure is 180 by 140 mm. `output/fig2_benchmark` is supplied as
vector PDF, editable SVG and 450 dpi PNG. The four panels are exported in the
same formats under `output/panels/`, at their assembled physical sizes.

- a summarizes the benchmark design and attempt counts.
- b shows accuracy and available confidence intervals. Each benchmark has an
  explicitly labelled focused axis range. No estimate or interval is cropped.
- c shows the classified BixBench failures and retrospective history inspection.
- d shows counts of correct attempts and reference-based correctness summaries.

Dark blue circles identify Galaxy and light blue squares identify custom code
in panel b. In panel d, colour identifies condition and shape identifies the
summary metric. Open symbols use reference grades, not a tested selection
method. WorkflowBench correctness weights tasks equally, unlike the unweighted
distribution of output and model groups.

`dataset/source_data.csv` contains all plotted numeric values. The workbook has
separate design, score, classification and repeated-attempt tables. The builder
checks every plotted metric against previous source tables before exporting.
The manuscript caption is the source for `legend.md`.

Restyled with Cortex Code, model `openai-gpt-6-astra`.
