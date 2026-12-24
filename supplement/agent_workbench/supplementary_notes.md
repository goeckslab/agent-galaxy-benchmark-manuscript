# Supplementary Note 1 | Identifying analytical errors and comparing independent agent-generated analyses through Galaxy histories

## Comparing attempts: correct and incorrect histories for one task

BixBench bix-28-q3 asks for the median PhyKIT long-branch score of fungal gene 996662at2759 (accepted answer -30.4551). GPT-5.6 Sol ran it three times in Galaxy. Replicates 2 and 3 reported -30.45505 and were correct; replicate 1 reported 146.3023. All three histories are public (worked_attempt_comparison.csv) and their PhyKIT jobs were retrieved from the usegalaxy.org API (figures/agent_workbench/sources/bix28_q3_sol_histories.json, written by analysis/fetch_bix28_histories.py). Each history ran PhyKIT metrics 0.2.0+galaxy0 on scogs_fungi.zip in verbose mode and recorded the same four per-taxon long-branch scores (median -30.45505). Replicate 1 then reran the tool with verbose set to false (history item 28), which returned a single value of 146.3023, and reported that value without reconciling it with the per-taxon output (item 25). Comparing the three histories locates the divergence at one parameter and reporting step rather than in the tool choice or inputs; this comparison is shown in Fig. 2d.

## Independently checked: a header counted as a measurement

For BixBench bix-52-q7, GPT-5.6 Sol Galaxy replicate 3 and GPT-5.6 Luna Galaxy replicate 2 reported 19,160 rather than 19,159. The existing independent checker reads public history datasets, not just the accepted-answer label. It counts measurements with 10 <= MethylationPercentage <= 90, excluding the header, in history item 5. In both failed histories, item 6 is the filtered table and item 7 is the line-count output. The retained header makes 19,160 physical lines but only 19,159 data rows. The correct comparator, Luna replicate 1, used Table Compute rather than the failing filter/count route.

## Evidence boundary and reproducibility

The source-fingerprinted check was retrieved on 2026-11-17. This build reconciles those derived check outputs and the checker fingerprint; it does not refetch histories. Run python analysis/check_bixbench_header.py --refresh to repeat the live check. worked_header_history_evidence.csv gives exact history URLs and counts. The original public-response fingerprints are in data/outline_verification/header_history_sources.json. Independent verification of this mechanism does not validate every audit classification.

## Reported, not independently verified: variable-gene default

WorkflowBench task-05, Galaxy, GPT-5.6 Luna replicate 1 and DeepSeek V4 Pro replicate 1 are named in narrative statement C34. That statement reports an older variable-gene tool pre-filling the top 2,000 genes, overriding requested mean and dispersion cutoffs. The page-derived table reports failures of result 5 and downstream results. The history links and scorer outcomes are traceable, but the underlying job parameters and causal attribution have not been independently checked. Treat the override as a reported explanation, not an established mechanism. worked_gene_count_evidence.csv identifies the two histories. No invented job IDs or tool versions are supplied.

## Established tool versus bespoke implementation

On the WorkflowBench multiplex imaging task, Galaxy runs produced 70 of 81 required outputs correctly and direct-code runs 7 of 81 (Extended Data Fig. 2). In Supplementary Table 1, direct-code runs substituted other illumination-correction, stitching or segmentation methods, in some cases because a package would not install (statements C77 and C79), whereas the Galaxy histories record the installed imaging tools, their versions and parameters. These are page narratives, not an independent re-analysis of each run.

## Retrospective inspection is not blinded validation

All examples were inspected with knowledge of the accepted answer. They show that Galaxy histories contain evidence that can locate some errors; they do not show that a researcher without the ground truth would identify the correct attempt, how long that would take, or whether histories are easier to review than direct-code artifacts. Galaxy histories record computational operations, not the agent's full reasoning.

## How to read the accompanying audit tables

Supplementary Table 1 preserves all reported page statements and their ambiguity; an accompanying coverage sheet lists every frozen run and keeps causal adjudication unknown. Scorer symptoms are separate from causes. Supplementary Table 2 retains all 49 traced cases, with 45 classified and four unresolved in separate sheets. Knowledge/execution labels and history visibility reproduce one reviewer's audit, not a new blinded adjudication.

# Statistical and provenance notes

## Frozen cohort and score denominators

WorkflowBench is the scored IWC long-chain export: ten tasks, three models, two conditions and three replicates (180 scored runs), not the older workflow-generation IWC cohort. Trial runs remain included and the frozen held-rerun list is empty. Its score is the proportion of required outputs passing each task's criteria, averaged with equal task weights, then equal model and replicate weights.

## Token units and missingness

Tokens are input plus output, with cached input counted once. BixBench and WorkflowBench provide individual-run measurements. CompBioBench provides aggregate totals and observed counts only: Galaxy 1,199 of 1,200 assigned runs; direct code 1,200 of 1,200. Ratios divide pooled observed total tokens, with missing usage left missing. Outcome token summaries are descriptive and model-confounded.

## Table scope

Supplementary Table 1 contains 92 overlapping narrative statements from the WorkflowBench task pages, not 92 independent runs or a complete causal census; unmentioned installation failures, substitutions or parameter mistakes are unknown, not absent. Supplementary Table 2 retains 49 traced BixBench cases, 45 classified and four unresolved; 34 classified cases have a correct attempt by the same model. Its Galaxy execution subset has 12 cases, seven judged identifiable from the history. Only the header example has the independent history-dataset check described above.

## Reproduction and disclosure

Build with python analysis/build_agent_workbench_supplement.py and check with python analysis/verify_agent_workbench_package.py --rebuild. inputs.csv records LF-normalized SHA-256 fingerprints of every input. Tool: Cortex Code; model: claude-opus-5-5. Panel headings revised with Codex (GPT-6). Labels were prepared with AI assistance and await author review.
