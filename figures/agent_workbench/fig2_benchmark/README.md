# Figure 2

Run `python analysis/build_brief_figures.py` in the manuscript repository.
The 180 × 150 mm figure and five panels are exported as vector PDF, editable SVG
and 450 dpi PNG. The design uses the same model symbols as Figure 1. Navy
identifies Galaxy and dark orange identifies custom code. Labels identify
both conditions even in grayscale.

- **a** shows how the 3,780 attempts were allocated. Three models ran WorkflowBench.
- **b** is a table of pooled scores, the Galaxy minus custom code difference
  and its 95% bootstrap interval, one row per benchmark. The model-level plot
  is in `output/detail/`.
- **c** uses two equal-width bars to compare composition within classified
  failures. Unclassified attempts are retained in the data.
- **d** compares three histories for the same question. Gold marks the extra
  PhyKIT run, the answer it supplied and the grade.
- **e** uses unweighted group counts on the left and reference-based scores
  on the right. WorkflowBench scores give each task equal weight. The best
  whole run is defined only for WorkflowBench.

The builder checks pooled score intervals against the archived estimates,
recalculates the ten omission estimates and verifies the two header counts.
The omission estimates and header counts are not plotted. They support the
Results text and are labelled `text` in the panel column.
`dataset/source_data.csv` identifies each table in its measure column.
The workbook separates these tables into worksheets. The Figure 2 caption in
`manuscript/results.qmd` supplies `legend.md`.

Figure redesign and checks by Codex (GPT-6) using the existing manuscript builder.
Source-data labels and packaging finished with Claude Code (claude-opus-5-5).
