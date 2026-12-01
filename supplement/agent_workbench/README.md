# Agent workbench supplement

This generated package follows `manuscript/manual_outline.md` and remains separate from the historical Quarto manuscript.

## Deliverables

- [Supplementary information PDF](supplementary_information.pdf): token figure, imaging sensitivity, worked-history evidence and statistical/provenance notes.
- [Consolidated supplementary tables](Supplementary_Tables.xlsx): an index describes each sheet's purpose, units, original workbook and source sheet. All sheets from the separate workbooks are retained.
- [Table 1](supplementary_table_1.xlsx), [Table 2](supplementary_table_2.xlsx), and [worked histories](worked_history_evidence.xlsx) remain available separately, alongside their CSV exports.
- [Token figure](../../figures/agent_workbench_supplement/figS1_tokens/figS1_tokens.pdf) and [source workbook](../../figures/agent_workbench_supplement/figS1_tokens/source_data.xlsx).
- [Imaging-sensitivity figure](../../figures/agent_workbench_supplement/figS2_imaging_sensitivity/figS2_imaging_sensitivity.pdf) and [source workbook](../../figures/agent_workbench_supplement/figS2_imaging_sensitivity/source_data.xlsx).
- [Legends](figure_legends.md), [evidence and methods notes](supplementary_notes.md), [source fingerprints](inputs.csv), and [builder checks](verification.json).
- [Main figures and source data](../../figures/agent_workbench/README.md).

The figure directories also contain editable SVG, PNG previews and source_data.csv. Each supplementary figure and its legend fit on one PDF page. Tables are supplied separately rather than compressed into PDF pages.

## Rebuild and validation

Run from the repository root:

```sh
python analysis/build_agent_workbench_figures.py
python analysis/build_agent_workbench_supplement.py
python analysis/verify_agent_workbench_package.py --rebuild
```

Dependencies: the repository requirements plus numpy, openpyxl, beautifulsoup4 and pymupdf. The builders check frozen counts and source reconciliation, regenerate figures/tables and refresh LF-normalized input fingerprints. The independent package validator checks raw scores, intervals, token coverage, audit boundaries, independent genomic/DESeq2/PhyKIT spot checks, workbook contents, PDF dimensions/fonts/text bounds and deterministic CSV rebuilds.

## Build and review status

The lead workflow reports successful visual inspection of all four distinct figures and both note-page previews. This is a lead-agent review, not author approval. The isolated verifier's image-reading calls returned image placeholders, so that verifier could not independently assess visual quality; its automated PDF checks are separate evidence.

The existing manuscript build is blocked in the installed Quarto 1.1.189: `quarto render manuscript` fails at `manuscript/figure-formats.lua:4` because `quarto.doc.is_format` is unavailable. The historical filter and source metadata are unchanged. This package is not a claim of manuscript build success or submission readiness.

The historical `analysis/verify_outline_claims.py` also has a Windows integer-dtype assertion failure despite equal compared counts. The package validator repeats the relevant numerical and independent-ground-truth checks without that dtype comparison. It does not modify historical verification outputs. Author visual/scientific approval and supplementary versus Extended Data placement remain pending.

## Evidence limits

WorkflowBench means the multi-step `iwc/long-chain` cohort, not the older workflow-generation cohort. Scores use equal task weights. CompBioBench token measurements are aggregate totals/observed counts, not reconstructed run distributions; missing usage stays missing. Table 1 narratives overlap and do not assign causes to individual runs: unassessed mechanisms are unknown, not absent. Table 2 reproduces a single-reviewer audit, retaining unresolved cases separately. The existing header example has independent public-history evidence, but this build does not refetch histories. The variable-gene mechanism is reported, not independently verified. Historical stage accuracy is not harmonized, and no controlled optimization ablation or statistical equivalence is claimed. The author-held rerun report is absent and remains unverified.

Generated with Snowflake Cortex Code, model `openai-gpt-6-astra`.
