# Circos overview of individual benchmark results

Run `python figures/circos_plot/make_figure.py` from the repository root.
The builder reads frozen exports only; it does not change source data or existing manuscript figures.

The plot shows two benchmarks: BixBench (Verified-50) and WorkflowBench, the IWC multi-step set (labelled "WorkflowBench" in the plot, as in the manuscript; data files keep the key "IWC-WorkflowBench").
CompBioBench is not plotted because it publishes only one official score per 100-answer submission, not official per-question grades.
Its per-question labels can only be reconstructed by exact text matching, and these diagnostic counts differ from the official scores in 18 of 24 submissions (by -3 to +4 points).
CompBioBench results are reported from the official submission scores in `figures/result_table` (tab "CompBio grading").

## Outputs

Every artwork below is written twice, with the theme as a file-name prefix: `black_` (black page, the original design) and `white_` (white page), for example `black_circos_single_publication.png` and `white_circos_single_publication.png`.
Layout, data and checks are identical between themes; only colours differ (see "Colour choice" below).

- `circos_single_publication`: final-size 180 x 190 mm version (PDF, editable SVG, 450-dpi PNG), with radial task labels and 5-7 pt typography. Use this version without further reduction for publication review.
- `circos_single`: both conditions in one enlarged circle, PDF, SVG and 450-dpi PNG (400 x 420 mm). This is the latest layout.
- `circos_galaxy` and `circos_direct_code`: matching publication-format circles, each in PDF, SVG and 450-dpi PNG (180 x 190 mm), using the same layout search and central legend layout as `circos_single_publication`.
- `circos_comparison`: Custom code on the left and Galaxy on the right, PDF, SVG and 300-dpi PNG (800 x 420 mm).
- `source_data.csv` / `source_data.xlsx`: every plotted dot, original grade, outcome mapping, coordinates, source path and evaluation unit.
- `task_key.csv`: full original questions/titles, core-name display labels and task positions.
- `unevaluated_positions.csv`: white-dot placeholders for the unevaluated GPT-5.5 WorkflowBench block, separate from measured outcomes.
- `checkpoint_key.csv`: clockwise checkpoint ordering within WorkflowBench tasks.
- `absent_output_evidence.csv`: failures with no exported answer or a reported missing required file (drawn red), and the evidence for each.
- `outcome_counts.csv`, `inputs.csv`, `verification.json`: outcome counts, source fingerprints and automated checks.
- `udt_counts.csv` (also in the workbook): run counts by model, condition, and tool-route status from the Galaxy history (not drawn).

`circos_single` and `circos_comparison` remain large, zoomable overviews; `circos_single_publication`, `circos_galaxy` and `circos_direct_code` are built at 180-mm width.
Use PDF or SVG to read the task labels at full size.

## Publication typography

The [Nature figure specifications](https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/) require editable Arial/Helvetica-style text at 5-7 pt at final size (8 pt for panel letters).
The publication builder tries task-label sizes from 7 down to 5 pt in 0.25-pt increments.
At each size it first tries BixBench task IDs on one radial tier, then on two alternating tiers with fine leader lines, and keeps the first collision-free candidate.
For that layout it then picks the largest dot area (7.5 down to 1.3 pt²) whose outlines still clear every neighbouring dot.
The chosen font, tiering and dot area for each version are recorded in `verification.json` (`task_font_pt`, `staggered_bixbench_labels`, `marker_area_pt2`).
Model labels use 6 pt, benchmark headings 7 pt and the central legend 5.5 pt.
Publication-format legends fit inside the central hole. Their bounds are checked against the innermost data row.
Redundant track numbers are replaced by a central outside-to-inside explanation.
The publication-specific checks test rotated PDF text rectangles, page bounds, the 5-7 pt range, and physical dot spacing. Actual sizes are recorded in `verification.json`.
This verifies typography and export properties, not journal acceptance. The Nature Methods-specific formatting page was blocked by a browser challenge during this revision; the 180-mm width follows the project's stricter target. The retained red/green encoding still requires accessibility review.

## Reading the circles

The perimeter starts at 12 o'clock and runs clockwise, with a gap before it closes for model labels.
Neutral dark-gray sector backgrounds (`#141414`, `#1C1C1C`) divide BixBench (Verified-50) and IWC-WorkflowBench (the current multi-step cohort).
The `black_` artwork uses a black page, white labels and bright green and red outcome dots; the `white_` artwork uses a white page, black labels and darker outcome colours.
Task labels run radially, perpendicular to the circle's tangent.
Labels use original BixBench task IDs and short WorkflowBench names such as `single-cell`.
Benchmark labels sit outside the circle, beyond the radial task IDs.
In `circos_single`, each model has six radial tracks, outside to inside: Galaxy runs 1-3, then Custom code runs 1-3.
Blue bands (`#0E4C92` black theme, `#A9C8EE` white theme) mark Galaxy tracks; light-gray arcs separate model blocks.

### Colour choice

Galaxy bands: the bands are the only saturated background on a neutral field, so the Galaxy tracks are the first thing the eye picks out (colour pop-out), while Custom code tracks stay on the neutral sector colour.
Blue is far in hue from the green and red outcome dots, so the bands do not read as an outcome.
The band stays dark enough for the dots to remain legible: WCAG contrast ratios against the band are 5.4 for green, 3.0 for red and 8.5 for white dots (red meets the 3:1 minimum for graphical objects), and the band itself contrasts 2.2:1 with the sector background (the previous gray `#383838` gave 1.6:1).
Brighter blues raise the band contrast but push red dots below 3:1, so `#0E4C92` is the brightest tested choice that keeps every outcome colour at 3:1 or more.

The colours above are the `black_` theme. The `white_` theme applies the same principles on a white page:

| Element | Black theme | White theme | Why the white value |
| --- | --- | --- | --- |
| Page / text | `#000000` / `#FFFFFF` | `#FFFFFF` / `#000000` | Inverted |
| Sector backgrounds | `#141414`, `#1C1C1C` | `#F2F2F2`, `#EAEAEA` | Neutral, so the blue band is again the only saturated background |
| Galaxy band | `#0E4C92` | `#A9C8EE` | Light blue of the same hue; dark bands on a white page would swamp the dots |
| Correct | `#4DEA7B` | `#0B7A35` | Darker green: 3.2:1 on the band, 4.9:1 on the sector |
| Incorrect | `#FF6868` | `#C81E1E` | Darker red: 3.3:1 on the band, 5.1:1 on the sector |

The white-theme band contrasts 1.5:1 with the sector background; on a light page the band is picked out mainly by its saturation, not its lightness.
The individual-circle and side-by-side alternatives retain three radial tracks per model: run 1 outside, run 3 inside.
Source tables include `radius` for the individual circles and `combined_radius` for the single-circle layout.
There is no pairing of independent replicate trajectories between execution conditions.

BixBench has one dot per task/run.
Each WorkflowBench task is exactly as wide as its number of required outputs (8 to 12; 87 in total), so every angular slot, in both benchmarks, holds one question or output.
Actual outputs retain their original evaluator order and uniform spacing and fill their task segment.
There are no empty slots; no outcomes are added or removed.
GPT-5.5 was not evaluated on WorkflowBench; its tracks show white dots at the actual checkpoint positions to preserve the visual outline.
Checkpoint numbers are omitted from the artwork; `checkpoint_key.csv` preserves their ordering.
WorkflowBench task sectors are wider when a task has more required outputs; sector area is not a performance measure.

## Status colors and evidence limits

### Individual result dots

- **All result dots are solid circles.** Use of user-defined tools (UDTs) is recorded in the source data but not drawn.
- **Green:** reviewed accepted BixBench answer; passing WorkflowBench checkpoint.
- **Red:** any failure: a rejected BixBench answer, no exported final answer, a failed checkpoint, or a checkpoint whose evaluator reports `Required file is missing:`. The plot does not distinguish these causes; `absent_output` in the source data flags the absent answers and files (16 dots), with the evidence in `mapping_reason`.
- **White with black outline:** model not evaluated; these placeholders are excluded from run counts and outcome statistics.


Absent answers and files are failures in the benchmark grades. Only explicit evidence sets `absent_output`; generic missing fields, unreadable content and incidental execution-log errors do not.
Unknown statuses trigger a validation failure rather than being silently colored as failures.

Tool routes come from the jobs in each Galaxy run's history on usegalaxy.org (`data/galaxy_tool_routes/`, method and checks in its README). A tool the usegalaxy.org toolbox resolves is curated; any other tool, apart from Galaxy's internal data-movement tools and implicit converters, is a UDT. Every Galaxy run has a route: BixBench 242 runs with a UDT, 356 with only curated tools and 2 without analysis jobs; WorkflowBench 0, 90 and 0. Six runs without a usable history (four private, two sharing one history) take their route from the run trace. The routes the exports publish are kept as `exported_udt_mode` and agree with the history routes for 231 of 234 published BixBench runs. Skill invocation alone is not evidence of UDT use.
No WorkflowBench Galaxy history holds a UDT job (status `standard_only`). Routes are run-level, and no checkpoint is attributed to a particular tool. UDT jobs count in any state, so a route does not show that a UDT job succeeded or produced the graded answer.
The source table preserves `udt_mode` (history route), `exported_udt_mode`, `udt_evidence_status`, `udt_evidence_source`, `history_url` and `marker` for auditing; the existing `source` column identifies the frozen export. Outcome scores, marker coordinates and comparison counts do not depend on the route.

WorkflowBench dots are individual required outputs. Their pooled proportion is not the manuscript's equal-task-weighted benchmark score.
The older IWC workflow-generation cohort, superseded BixBench experiments and the additional Astra model are excluded.

## Verification

The build verifies 1,200 BixBench and 180 WorkflowBench runs (50 + 87 = 137 columns); unique dot identities; three attempts per evaluated group; exact checkpoint counts; matching condition geometry; and the evidence for every absent answer or file.
Grades are independently reconciled with existing `analysis/site_data.py` loaders, without changing their scoring rules.
Exports are checked for physical dimensions, embedded PDF fonts, editable SVG text, PNG resolution and page-bound text.
UDT checks match every Galaxy run to its history route, keep the exported classifications unchanged beside them (reconciled to the BixBench summaries), and count the 242 BixBench Galaxy runs whose history holds a UDT job. Publication spacing checks include marker outlines.
Red/green colors follow the requested scheme and are not sufficient for all forms of color-vision deficiency; consult the textual source data where necessary.

Tool: Cortex Code; model: openai-gpt-6-astra.
Tool routes from Galaxy histories (2026-12-10 revision) and CompBioBench removal with adaptive layout (2026-12-11 revision): Claude Code; model: claude-opus-5-5.
