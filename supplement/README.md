# Supplement

The supplementary information for the manuscript is in [agent_workbench/](agent_workbench/README.md):

- [Supplementary information PDF](agent_workbench/supplementary_information.pdf): Supplementary Fig. 1 (token consumption), Supplementary Fig. 2 (token development across interface-engineering stages), Supplementary Fig. 3 (replicate-level accuracy), Supplementary Note 1 (identifying analytical errors and comparing independent attempts through Galaxy histories) and a scope and provenance note.
- [Supplementary tables](agent_workbench/Supplementary_Tables.xlsx): Supplementary Table 1 (computational failure modes on WorkflowBench) and Supplementary Table 2 (classification and inspectability of BixBench failures), with an index sheet giving each sheet's purpose, units and source.
- [Supplementary Table 3](agent_workbench/supplementary_table_3.xlsx): the nine tools of the Galaxy MCP server and its comparison with the community galaxy-mcp server, written by `analysis/build_brief_figures.py`.
- [Supplementary Fig. 1 source data](../figures/agent_workbench_supplement/figS1_tokens/) and [Supplementary Fig. 2 source data](../figures/agent_workbench_supplement/figS2_token_development/).

Rebuild with `python analysis/build_agent_workbench_supplement.py` and verify with `python analysis/verify_agent_workbench_package.py --rebuild`.

Everything here is generated from `data/site/`, `data/error_taxonomy/`, `data/outline_verification/` and `analysis/`.
`notes/` holds earlier working notes, and the per-task failure analyses in `analysis/failure_analysis/` can become supplementary notes.
