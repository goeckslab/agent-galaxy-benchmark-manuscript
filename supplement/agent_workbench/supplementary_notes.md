# Supplementary Note 1 | Worked history evidence

## Independently checked: a header counted as a measurement

For BixBench bix-52-q7, GPT-5.6 Sol Galaxy replicate 3 and GPT-5.6 Luna Galaxy replicate 2 reported 19,160 rather than 19,159. The existing independent checker reads public history datasets, not just the accepted-answer label. It counts measurements with 10 <= MethylationPercentage <= 90, excluding the header, in history item 5. In both failed histories, item 6 is the filtered table and item 7 is the line-count output. The retained header makes 19,160 physical lines but only 19,159 data rows. The correct comparator, Luna replicate 1, used Table Compute rather than the failing filter/count route.

## Evidence boundary and reproducibility

The source-fingerprinted check was retrieved on 2026-11-17. This build reconciles those derived check outputs and the checker fingerprint; it does not refetch histories. Run python analysis/check_bixbench_header.py --refresh to repeat the live check. worked_header_history_evidence.csv gives exact history URLs and counts. The original public-response fingerprints are in data/outline_verification/header_history_sources.json. Independent verification of this mechanism does not validate every audit classification.

## Reported, not independently verified: variable-gene default

WorkflowBench task-05, Galaxy, GPT-5.6 Luna replicate 1 and DeepSeek V4 Pro replicate 1 are named in narrative statement C34. That statement reports an older variable-gene tool pre-filling the top 2,000 genes, overriding requested mean and dispersion cutoffs. The page-derived table reports failures of result 5 and downstream results. Here, the history links and scorer outcomes are traceable, but the underlying job parameters and causal attribution have not been independently checked. Treat the override as a reported explanation, not an established mechanism. worked_gene_count_evidence.csv identifies the two histories. No invented job IDs or tool versions are supplied.

## How to read the accompanying audit tables

Supplementary Table 1 preserves all reported page statements and their ambiguity; an accompanying coverage sheet lists every frozen run and keeps causal adjudication unknown. Scorer symptoms are separate from causes. Supplementary Table 2 retains all 49 traced cases, with 45 classified and four unresolved in separate sheets. Knowledge/execution labels and history visibility reproduce one reviewer's audit, not a new blinded adjudication.

# Statistical and provenance notes

## Frozen cohort and score denominators

This supplement uses the current BixBench experiments, official CompBioBench submissions and the scored IWC long-chain export named WorkflowBench in the manual outline. It never substitutes the older workflow-generation IWC cohort. WorkflowBench comprises ten tasks, three models, two conditions and three replicates (180 scored runs). Trial runs remain included and the frozen held-rerun list is empty. Its score is the proportion of required outputs passing each task's criteria, averaged with equal task weights, then equal model and replicate weights.

## Token units, missingness and uncertainty

Tokens are input plus output, including cached input once. BixBench and WorkflowBench provide individual-run measurements. CompBioBench uses public_token_usage.tsv aggregate totals and observed counts: Galaxy 1,199 of 1,200 assigned runs; custom code 1,200 of 1,200. Its displayed means use observed counts. Ratios divide pooled observed total tokens, with missing usage left missing. Outcome token summaries are descriptive and model-confounded; they do not establish that cost and correctness are unrelated. This supplement does not invent per-run CompBioBench measurements or confidence intervals.

## Sensitivity and main-figure statistical methods

Supplementary Fig. 2 repeats equal-task score aggregation after omitting imaging and exports every leave-one-task-out estimate. This is exploratory sensitivity, not a proposal to exclude tasks. The existing outline verifier uses paired task resampling for WorkflowBench and paired dataset-cluster resampling for BixBench (200,000 bootstrap draws; seed 20261028), conditional on tested models. These are not equivalence tests. Official CompBioBench aggregate scores do not supply a paired item-level interval. See analysis/verify_outline_claims.py; this supplement does not attach difference intervals to score points.

## Table scope and independent ground truth

Table 1 contains 92 overlapping narrative statements, not 92 independent runs or a complete causal census. Unmentioned installation failures, substitutions, parameter mistakes or defaults are unknown, never negative labels. Table 2 retains 49 traced cases, 45 classified and four unresolved; 34 classified cases have a correct sibling attempt. Its Galaxy execution subset has 12 cases, seven judged history-visible. Only the header example has the independent history-dataset check described here; other labels remain source reconciliation.

## Reproduction and disclosure

Build with python analysis/build_agent_workbench_supplement.py. Source CSVs and per-figure Excel files accompany editable vector PDF/SVG and 450-dpi PNG previews. Every supplementary figure and its legend occupy one PDF page at 180-mm width. Tables are separate CSV/XLSX files, not compressed into unreadable PDF pages. inputs.csv records LF-normalized SHA-256 fingerprints. Tool: Snowflake Cortex Code; model: openai-gpt-6-astra. Historical source packages are read but not overwritten.
