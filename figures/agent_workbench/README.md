# Main figures

Figures 1 and 2 of the manuscript (`manuscript/results.qmd`).

- [Figure 1](fig1_performance/output/fig1_performance.pdf): Galaxy-MCP, study design and accuracy on the three benchmarks ([legend](fig1_performance/legend.md)).
- [Figure 2](fig2_interface/output/fig2_interface.pdf): imaging outputs, BixBench failure classification with history-identifiable errors, repeated-attempt distributions beside the correctness metrics, and proposed history-based validation drawn from three verified public Galaxy histories ([legend](fig2_interface/legend.md)). The token-development panel is Supplementary Fig. 2, built by `analysis/build_agent_workbench_supplement.py`.
- Shared artwork specification (palette, fonts, line widths, panel labels) is in `plot_style.py`; both builders import it.
- Each figure has a 180-mm PDF, an editable-text SVG and a 450-dpi PNG in `output/`, and CSV source tables plus one Excel workbook in `dataset/`. Each workbook starts with a `read_me` sheet giving endpoints, units and uncertainty.
- `sources/` holds the archived inputs that are not in `data/site/`, with their provenance in `sources/sources_manifest.csv`.
- `inputs.csv` fingerprints every input; `verification.json` records the checks the build ran.
- `design_reference/` holds the slide images that fixed the layout of Figure 2c and Supplementary Fig. 2.

## Rebuild

From the repository root, run `python analysis/build_agent_workbench_figures.py`, then `python analysis/verify_agent_workbench_package.py --rebuild` to check figures, supplement and source data together.
Requires the repository Python packages plus numpy, openpyxl, beautifulsoup4 and pymupdf.

## Interpretation limits

WorkflowBench is the multi-step `iwc/long-chain` cohort, with equal task weights.
Error bars are condition-score bootstrap intervals, not paired-difference intervals; official CompBioBench scores have none.
The BixBench audit has 45 classified and 4 unresolved cases, labelled by one reviewer.
Majority and any-attempt correctness use the ground truth.
Token-stage accuracy uses each stage's historical scoring; compact-reply accuracy is unavailable.
No statistical equivalence or controlled ablation is claimed.

## Discrepancies with the December 2026 lab-meeting slides

Values follow the frozen exports, not the slides.
The slides give 3.67x for DeepSeek V4 Pro at the MCP stage; the frozen BixBench totals give 3.30x (pooled Galaxy total / pooled direct-code total, released DeepSeek V4 Pro via Codex), and 3.67x could not be reproduced from the exports.
The slides pair a `bix-16-q1` history screenshot with the `bix-52-q7` header example; these are different cases, and Figure 2d instead uses verified histories of `bix-28-q3`.
Older token figures (BixBench 4.2x, CompBioBench 2.7x, IWC 0.92x) come from earlier cohorts, including the IWC workflow-generation experiment, and are not used.
CompBioBench repeated-attempt distributions are not shown because official item-level grades are unavailable.

Generated with Cortex Code, model claude-opus-5-5; automated checks are not visual or author sign-off.
