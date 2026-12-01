# Supplement

## Manual-outline agent-workbench package

The [four-page supplementary PDF](agent_workbench/supplementary_information.pdf) contains token consumption, imaging-task sensitivity, worked-history evidence and statistical/provenance notes.
Each supplementary figure includes its legend on the same page; the tables remain separate readable workbooks:

- [Package guide and build status](agent_workbench/README.md) and [consolidated supplementary tables](agent_workbench/Supplementary_Tables.xlsx), with a sheet-purpose/units/source index.
- [Supplementary Table 1](agent_workbench/supplementary_table_1.xlsx): WorkflowBench reported page statements, run coverage with unknown causal adjudication, and separate scorer symptoms.
- [Supplementary Table 2](agent_workbench/supplementary_table_2.xlsx): all traced BixBench cases, with classified and unresolved cases in separate sheets.
- [Worked-history evidence](agent_workbench/worked_history_evidence.xlsx): independently checked header-count evidence and the separately labelled, unverified gene-count narrative.
- [Token figure and source workbook](../figures/agent_workbench_supplement/figS1_tokens/): observed individual-run measurements and CompBioBench aggregate means, not invented run distributions.
- [Imaging-sensitivity figure and source workbook](../figures/agent_workbench_supplement/figS2_imaging_sensitivity/): equal-task estimates with every leave-one-task-out result.
- [Methods and evidence boundaries](agent_workbench/supplementary_notes.md), [legends](agent_workbench/figure_legends.md), and [input fingerprints](agent_workbench/inputs.csv).

Rebuild with `python analysis/build_agent_workbench_supplement.py`; verify the complete package with `python analysis/verify_agent_workbench_package.py --rebuild`.
The [main figures](../figures/agent_workbench/README.md) and this supplement follow `manuscript/manual_outline.md` without replacing the historical Quarto manuscript.
Final visual approval and supplementary versus Extended Data placement remain pending; narrative audit mechanisms are not independently established by this package.
Tool: Snowflake Cortex Code; model: `openai-gpt-6-astra`.

## Historical October package

The [current supplementary figures and legends](../figures/benchmark_results_summary/README.md) accompany the October Brief Communication.
The [seven-page supplementary PDF](../figures/benchmark_results_summary/supplementary_figures.pdf) presents each full-width plate with its legend.
The [rerun ledger and question-level verification](../figures/benchmark_results_summary/s2_reruns/README.md) cross-reference the author report.

Supplementary tables, notes, and figures, all generated from `data/results_manifest.csv` and `analysis/`.
The per-task failure analyses in `analysis/failure_analysis/` become supplementary notes here.
