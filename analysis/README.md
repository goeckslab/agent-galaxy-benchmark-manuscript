# Analysis

Code that turns benchmark runs and traces into the numbers and tables used in the paper.

## Manuscript figures and supplement

These scripts rebuild Figures 1 and 2, Supplementary Figs. 1-3 and the supplementary tables offline from `data/site/` and the archived inputs in `figures/agent_workbench/sources/`.

- `build_agent_workbench_figures.py` computes and checks every plotted value, then draws Figures 1 and 2 into `figures/agent_workbench/`.
- `build_agent_workbench_supplement.py` writes Supplementary Figs. 1-3, Supplementary Tables 1 and 2, Supplementary Note 1 and the supplementary information PDF into `supplement/agent_workbench/`.
- `verify_agent_workbench_package.py --rebuild` rebuilds both, confirms the rebuild is deterministic and independently rechecks scores, intervals, audit counts, workbooks, artwork and three ground-truth spot checks.
- `verify_outline_claims.py` holds the bootstrap used for every interval and writes the reference values in `data/outline_verification/`.
- `benchmark_records.py` reads `data/site/` through `site_data.py`, the shared loader, and adds the per-run fields the figures need.
- `check_workflow_output.py` compares the agent's and the curated workflow's yeast DESeq2 tables; `check_bixbench_header.py` recounts the header example in Supplementary Note 1 from public Galaxy histories.
- `extract_agent_workbench_references.py` extracts the design-reference slide images from the authors' deck.
- `build_results_manifest.py` writes `data/results_manifest.csv`, one row per primary run.

## Data access and shared analyses

- `fetch_traces.py` downloads traces from the Hugging Face dataset into `traces/` (git-ignored).
- `fetch_site_data.py` copies the results website's machine-readable data (per-run results, scores and token use for every benchmark) into `data/site/`, checks it against the website's published checksums, and records each file in `data/site/MANIFEST.csv`; new analyses should read these copies.
- `fetch_site_token_totals.py` fetches main-run token totals per benchmark, model and condition from the results website into `data/site_token_totals.csv`; all token totals in the paper come from the website.
- `token_usage.py` computes Galaxy ÷ custom-code token ratios for the main runs (from `data/site_token_totals.csv`) and for each BixBench token-optimization round (from `data/token_optimization_rounds.csv`); its outputs feed `figures/sfig_token_*` and `supplement/notes/token_usage.md`.
- `site_data.py` loads `data/site/` as tidy tables, one per benchmark, applying the website's rules (use `status`, drop superseded experiments and held reruns, never treat a missing score as zero) and the paper's model and condition names.
- `accuracy.py` computes accuracy per benchmark, model and condition, plus all models together, into `data/accuracy_by_model.csv`, and a per-benchmark summary across models into `data/accuracy_summary.csv`; it feeds `figures/sfig_accuracy_by_model`.
- `failure_analysis/` holds one write-up per task, named `<task-id>.md`, each ending with trace references.
- `error_taxonomy.py` gives every failed shell command and Galaxy interface call in the cached run event logs an error type, using the ordered rules in `error_rules_shell.py` and `error_rules_galaxy.py`, and counts them by condition, subcategory and run outcome into `data/error_taxonomy/`; `iwc_failed_results.py` assigns each failed IWC multi-step result its primary scorer reason. Both feed Supplementary Tables 1 and 2.

Rules: every number in the paper traces to a script here or a row in `data/results_manifest.csv`.
Verify agent-reported answers against independent ground truth, not the agent's own conclusion.
- `fetch_bix28_histories.py` refreshes the frozen public Galaxy history records used in Figure 2d and Supplementary Note 1 (network access to usegalaxy.org); the builds read only the frozen file.
- `fetch_galaxy_tool_routes.py` lists the jobs in the Galaxy history of every paper Galaxy run on usegalaxy.org, looks each tool ID up in the usegalaxy.org toolbox, and reads the MCP run calls from the cached traces, freezing all three into `data/galaxy_tool_routes/` (network access; `--offline` rebuilds from the git-ignored cache in `traces/galaxy_jobs/`).
  `galaxy_tool_routes.py` turns them into one tool route per run (only curated tools, mix, only UDT, no analysis jobs), checks the rule against the routes the website exports publish and against the traces, and writes `run_routes.csv` and `validation.json`; the results workbook and the circos plot read `run_routes.csv`.
  See `data/galaxy_tool_routes/README.md`.
