# Circos overview of individual benchmark results

Run `python figures/circos_plot/make_figure.py` from the repository root.
The builder reads frozen exports only; it does not change source data or existing manuscript figures.

## Outputs

- `circos_single_publication`: final-size 180 x 190 mm version (PDF, editable SVG, 450-dpi PNG), with staggered radial task labels and 5-7 pt typography. Use this version without further reduction for publication review.
- `circos_single`: both conditions in one enlarged circle, PDF, SVG and 450-dpi PNG (400 x 420 mm). This is the latest layout.
- `circos_galaxy` and `circos_direct_code`: matching publication-format circles, each in PDF, SVG and 450-dpi PNG (180 x 190 mm), using the same typography, staggered task labels and central legend layout as `circos_single_publication`.
- `circos_comparison`: Custom code on the left and Galaxy on the right, PDF, SVG and 300-dpi PNG (800 x 420 mm).
- `source_data.csv` / `source_data.xlsx`: every plotted dot, original grade, outcome mapping, coordinates, source path and evaluation unit.
- `task_key.csv`: full original questions/titles, core-name display labels and task positions.
- `compbiobench_id_key.csv`: local plot IDs `C001`-`C100` mapped to original CompBioBench IDs and questions (also included in the workbook).
- `unevaluated_positions.csv`: white-dot placeholders for the unevaluated GPT-5.5 WorkflowBench block, separate from measured outcomes.
- `checkpoint_key.csv`: clockwise checkpoint ordering within WorkflowBench tasks.
- `yellow_evidence.csv`: all yellow dots and the explicit evidence supporting their mapping.
- `outcome_counts.csv`, `inputs.csv`, `verification.json`: outcome counts, source fingerprints and automated checks.
- `task_comparison.csv` (also in the workbook): green-dot totals for each condition and the innermost column-summary category, with checkpoint identity for WorkflowBench.
- `udt_counts.csv` (also in the workbook): run counts by model, condition, tool-route status from the Galaxy history and marker.

`circos_single` and `circos_comparison` remain large, zoomable overviews; `circos_single_publication`, `circos_galaxy` and `circos_direct_code` are built at 180-mm width.
Use PDF or SVG to read the task labels at full size.

## Publication typography

The [Nature figure specifications](https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/) require editable Arial/Helvetica-style text at 5-7 pt at final size (8 pt for panel letters).
The publication builder tries task-label sizes from 7 down to 5 pt in 0.25-pt increments and selects the largest collision-free candidate for this layout.
Model labels use 6 pt, benchmark headings 7 pt, the central legend 5.5 pt, and the diagnostic-grading note 5 pt.
Publication-format legends fit inside the central hole. Their bounds are checked against the innermost data or summary row.
Individual-condition legends show only their own outcome categories; the cross-condition Overall count ring remains in the combined circles only.
Dense task IDs alternate between two radial tiers with fine leader lines; redundant track numbers are replaced by a central outside-to-inside explanation.
The publication-specific checks test rotated PDF text rectangles, page bounds, the 5-7 pt range, and physical dot spacing. Actual sizes are recorded in `verification.json`.
This verifies typography and export properties, not journal acceptance. The Nature Methods-specific formatting page was blocked by a browser challenge during this revision; the 180-mm width follows the project's stricter target. The retained red/green encoding still requires accessibility review.

## Reading the circles

The perimeter starts at 12 o'clock and runs clockwise, with a gap before it closes for model labels.
Muted dark sector backgrounds divide BixBench (Verified-50), CompBioBench and IWC-WorkflowBench (the current multi-step cohort).
Artwork uses a black page background, white labels and bright green, red and yellow outcome dots.
Task labels run radially, perpendicular to the circle's tangent.
Labels use original BixBench task IDs, local CompBioBench plot IDs `C001`-`C100`, and short WorkflowBench names such as `single-cell`.
The CompBioBench export has no shorter official ID field. The local aliases follow its frozen task order, are not official benchmark IDs, and do not change the task IDs used for scoring or data joins.
Benchmark labels sit outside the circle, beyond the radial task IDs.
In `circos_single`, each model has six radial tracks, outside to inside: Galaxy runs 1-3, then Custom code runs 1-3.
Dark-gray bands mark Galaxy tracks; light-gray arcs separate model blocks.
The individual-circle and side-by-side alternatives retain three radial tracks per model: run 1 outside, run 3 inside.
Source tables include `radius` for the individual circles and `combined_radius` for the single-circle layout.
There is no pairing of independent replicate trajectories between execution conditions.

BixBench and CompBioBench have one dot per task/run.
Each WorkflowBench task has 12 angular checkpoint slots on each of the three run tracks.
Actual outputs retain their original evaluator order and uniform spacing, centered within each task segment.
Unused space is split equally between the beginning and end, including half-slot padding for odd checkpoint counts; no outcomes are added or removed.
GPT-5.5 was not evaluated on WorkflowBench; its tracks show white dots at the actual checkpoint positions to preserve the visual outline.
Checkpoint numbers are omitted from the artwork; `checkpoint_key.csv` preserves their ordering.
WorkflowBench task sectors are wider to accommodate checkpoints; sector area is not a performance measure.

## Status colors and evidence limits

### Innermost summary row (combined circles)

One summary dot per radial column compares green-dot totals across all evaluated models and runs.
BixBench and CompBioBench have one column per task; WorkflowBench has one column per required-output checkpoint (87 checkpoint-summary dots across ten tasks).
The denominators match between conditions for each column. Unevaluated white placeholders and unused slots are excluded.

- Cyan (`#00DFFF`): Galaxy has more green dots.
- Magenta (`#FF55DD`): Custom code has more green dots.
- Dark gray (`#555555`): equal nonzero green-dot totals.
- Black (`#000000`): neither condition has any green dots (takes precedence over a tie).

Gray and black summary dots have thin light outlines so both remain visible on the black page.

This is a descriptive count comparison, not a significance test, whole-run success criterion or official CompBioBench score.
It is not a majority vote or an oracle selection procedure. WorkflowBench summaries align with the centered checkpoint columns rather than collapsing an entire task to one summary dot.

### Individual result dots

- **Hollow circle:** the Galaxy history of this task/model/replicate holds at least one user-defined-tool (UDT) job, in any job state (route `udt_only` or `udt_and_standard` in `data/galaxy_tool_routes/run_routes.csv`). A black center contrasts with an outcome-colored outline (green, red or yellow). Other attempts on the same task are not changed.
- **Filled outcome circle:** the Galaxy history holds no UDT job (route `standard_only` or `no_analysis_jobs`), or the attempt is Custom code. Unevaluated placeholders and Overall count symbols retain their separate encodings.
- **Green:** reviewed accepted BixBench answer; CompBioBench diagnostic match; passing WorkflowBench checkpoint.
- **Red:** nonempty rejected BixBench answer; CompBioBench diagnostic mismatch; failed checkpoint without explicit absent-file evidence.
- **Yellow:** no exported final answer, or the evaluator explicitly reports `Required file is missing:`. This represents an absent required result, NOT a diagnosed crash. A checkpoint may have partial output and still lack a required file.
- **White with black outline:** model not evaluated; these placeholders are excluded from run counts and outcome statistics.
- **Blank:** structurally inapplicable checkpoint slot; never a failed result.

Yellow dots remain failures in the benchmark grades. Generic missing fields, unreadable content and incidental execution-log errors are not relabelled yellow.
Unknown statuses trigger a validation failure rather than being silently colored as failures.

Tool routes come from the jobs in each Galaxy run's history on usegalaxy.org (`data/galaxy_tool_routes/`, method and checks in its README). A tool the usegalaxy.org toolbox resolves is curated; any other tool, apart from Galaxy's internal data-movement tools and implicit converters, is a UDT. Every Galaxy run has a route: BixBench 242 runs with a UDT, 356 with only curated tools and 2 without analysis jobs; CompBioBench 844, 353 and 3; WorkflowBench 0, 90 and 0. Six runs without a usable history (four private, two sharing one history) take their route from the run trace. The routes the exports publish are kept as `exported_udt_mode` and agree with the history routes for 231 of 234 published BixBench runs and 1,187 of 1,200 CompBioBench runs. Skill invocation alone is not evidence of UDT use.
No WorkflowBench Galaxy history holds a UDT job, so its markers are filled circles with status `standard_only`. Routes are run-level: every checkpoint dot of a run shares the run's marker, and no checkpoint is attributed to a particular tool. Hollow circles count UDT jobs in any state, so they do not show that a UDT job succeeded or produced the graded answer.
The source table preserves `udt_mode` (history route), `exported_udt_mode`, `udt_evidence_status`, `udt_evidence_source`, `history_url`, `marker` and `marker_fill` for auditing; the existing `source` column identifies the frozen export. Outcome scores, marker coordinates and comparison counts do not change.

**CompBioBench colors are reconstructed-reference diagnostic matches, not official item-level grades.** Official submission scores cannot be recovered by summing these dots.
WorkflowBench dots are individual required outputs. Their pooled proportion is not the manuscript's equal-task-weighted benchmark score.
The older IWC workflow-generation cohort, superseded BixBench experiments and the additional Astra model are excluded.

## Verification

The build verifies 1,200 BixBench, 2,400 CompBioBench and 180 WorkflowBench runs; unique dot identities; three attempts per evaluated group; exact checkpoint counts; matching condition geometry; and every yellow mapping.
Grades are independently reconciled with existing `analysis/site_data.py` loaders, without changing their scoring rules.
Exports are checked for physical dimensions, embedded PDF fonts, editable SVG text, PNG resolution and page-bound text.
UDT checks match every Galaxy run to its history route, keep the exported classifications unchanged beside them (reconciled to the BixBench summaries and the CompBioBench UDT table), and verify that only the 1,086 Galaxy runs whose history holds a UDT job use hollow circles. Publication spacing checks include marker outlines.
Red/green colors follow the requested scheme and are not sufficient for all forms of color-vision deficiency; consult the textual source data where necessary.

Tool: Cortex Code; model: openai-gpt-6-astra.
Tool routes from Galaxy histories (2026-12-10 revision): Claude Code; model: claude-opus-5-5.
