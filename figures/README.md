# Figures

The manuscript's [Figure 1](agent_workbench/fig1_performance/output/fig1_performance.pdf) and [Figure 2](agent_workbench/fig2_interface/output/fig2_interface.pdf) are in [agent_workbench/](agent_workbench/README.md), and Supplementary Figs. 1-3 are in [agent_workbench_supplement/figS1_tokens/](agent_workbench_supplement/figS1_tokens/), [agent_workbench_supplement/figS2_token_development/](agent_workbench_supplement/figS2_token_development/) and [agent_workbench_supplement/figS3_replicates/](agent_workbench_supplement/figS3_replicates/). The standalone `sfig_*` folders are superseded figures from older cohorts, kept for provenance only.
They are built by `analysis/build_agent_workbench_figures.py` and `analysis/build_agent_workbench_supplement.py`, each with legends, CSV and Excel source data, and editable SVG and 450-dpi PNG exports.

The other folders are not in the current paper: `sfig_token_main_runs` and `sfig_token_optimization` document an earlier results edition, and `sfig_accuracy_by_model` shows accuracy by model for all four benchmarks.

Every figure is generated from code, never pasted in as an image.
A standalone figure has its own folder:

```text
figures/figN_short_name/
├── make_figure.py      # reads data/ and analysis/ outputs, writes the files below
├── figN_short_name.pdf
├── figN_short_name.png
└── source_data.csv     # the exact values plotted
```

Start from `_template/make_figure.py`.
Register every figure in `figures.csv` and mark it `main` or `supplementary` from the start, because journals cap main-text display items.
Use consistent model names and a colorblind-safe palette across all figures.
