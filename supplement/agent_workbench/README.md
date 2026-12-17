# Supplementary information

Supplementary material for the manuscript in `manuscript/`.

## Deliverables

- [Supplementary information PDF](supplementary_information.pdf): Supplementary Fig. 1 (token consumption), Supplementary Fig. 2 (token development across interface-engineering stages), Supplementary Fig. 3 (replicate-level accuracy), Supplementary Fig. 4 (interactive cards of the Galaxy plugin), Supplementary Note 1 (identifying analytical errors and comparing independent attempts through Galaxy histories) and a scope and provenance note.
- [Supplementary tables](Supplementary_Tables.xlsx): Supplementary Table 1 (computational failure modes on WorkflowBench), Supplementary Table 2 (classification and inspectability of BixBench failures) and the worked-history evidence behind Supplementary Note 1. An `index` sheet gives each sheet's purpose, units and source.
- [Supplementary Table 3](supplementary_table_3.xlsx): the nine tools of the Galaxy MCP server and its comparison with the community galaxy-mcp server, both read from source code. Written by `analysis/build_brief_figures.py`, also as `supplementary_table_3_mcp_tools.csv` and `supplementary_table_3_community_comparison.csv`.
- The same tables as CSV files and as the three source workbooks they are assembled from.
- [Supplementary Fig. 1](../../figures/agent_workbench_supplement/figS1_tokens/figS1_tokens.pdf) , [Supplementary Fig. 2](../../figures/agent_workbench_supplement/figS2_token_development/figS2_token_development.pdf) and [Supplementary Fig. 3](../../figures/agent_workbench_supplement/figS3_replicates/figS3_replicates.pdf) as PDF, SVG and PNG, each with a source workbook. [Supplementary Fig. 4](../../figures/galaxy_plugin/output/figS4_plugin_cards.pdf) as PDF, SVG and PNG, built from the card crops and provenance in `figures/galaxy_plugin/cards/`.
- [Legend](figure_legends.md), [notes as text](supplementary_notes.md), [input fingerprints](inputs.csv) and [build checks](verification.json).

## Rebuild

From the repository root:

```sh
python analysis/build_agent_workbench_figures.py
python analysis/build_agent_workbench_supplement.py
python analysis/verify_agent_workbench_package.py --rebuild
```

## Evidence limits

WorkflowBench is the multi-step `iwc/long-chain` cohort, with equal task weights.
CompBioBench token values are published aggregates, not run-level measurements.
Table 1 statements overlap and do not assign causes to individual runs; unassessed mechanisms are unknown, not absent.
Table 2 reproduces a single-reviewer audit and keeps the four unresolved cases separately.
The header example in Note 1 was checked independently against public history datasets; the gene-count default is a reported explanation that was not independently verified.
All Note 1 examples were inspected retrospectively with knowledge of the answer; they are not blinded validation.

Generated with Cortex Code, model claude-opus-5-5; labels and text await author review.
