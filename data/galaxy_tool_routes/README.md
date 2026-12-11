# Galaxy tool routes

Which kind of Galaxy tool each paper Galaxy run used, read from the run's Galaxy history.
Written by `analysis/fetch_galaxy_tool_routes.py` (network) and `analysis/galaxy_tool_routes.py` (offline).
Read by `figures/result_table/make_table.py` (Galaxy solution tab) and `figures/circos_plot/make_figure.py` (hollow markers).

## Runs covered

All 1,890 Galaxy runs of the paper cohorts in `data/site/`: BixBench-Verified-50 (600 runs, non-superseded experiments), CompBioBench (1,200 runs, the four paper models) and the IWC multi-step tasks (90 runs, scored and not held for rerun).

## Method

1. Each run's history link comes from the frozen export. Fifty-one CompBioBench links use the `/u/<user>/h/<slug>` form and are resolved through Galaxy's redirect to the history ID.
2. The jobs of each history are listed with `GET /api/jobs?history_id=<id>` on usegalaxy.org, anonymously. Histories retrieved on 2026-12-10.
3. Each distinct tool ID (5,244) is checked against the usegalaxy.org toolbox. The full listing (`GET /api/tools?in_panel=false`, 9,891 tools, 2026-12-10) is used first. Every ID not in it is looked up on its own (`GET /api/tools/<id>`), because the listing omits hidden tools and older toolshed versions.
4. A tool the toolbox resolves is curated. A tool it does not resolve is a user-defined tool (UDT); all 4,692 such IDs returned 404, and none has a toolshed prefix.
5. Galaxy's internal tools (IDs that start and end with `__`, and `upload1`) and implicit datatype converters (`CONVERTER_*`) move or convert data and are not counted as analysis jobs.
6. A run's route is `udt_only`, `udt_and_standard` (mix), `standard_only` or `no_analysis_jobs`, from its UDT and curated jobs. Jobs count in any state, failed ones included.

The run traces (cached in the git-ignored `traces/codex_events/`) record each MCP call the agent made to run a tool (`run_galaxy_tool_and_wait`, `run_galaxy_udt_and_wait`) and the history it targeted.
They are used in three ways, each flagged in `run_routes.csv` column `route_source`.

- Thirty runs sent run calls to a history other than the exported one. Well-formed target IDs used by no other run are read too (22 histories, 22 runs). Seven are readable and their jobs count for the run. Fifteen are private, and the run's trace calls into them are added to its readable jobs.
- Four BixBench DeepSeek V4 Pro histories are private (`bix-32-q2` replicates 1-3, `bix-55-q1` replicate 3). These runs take their route from the trace alone.
- `bix-11-q1`, GPT-5.6 Sol, replicates 2 and 3 share one history in the export, and both traces ran tools in it. These two runs take their route from the trace alone.

## Checks

The rule was chosen by comparing candidate rules with the routes the exports already publish: all 1,200 CompBioBench runs and the 234 BixBench runs published as using a UDT.
Counting jobs in any state without converters agreed best (`validation.json`, `agreement_by_rule`).
Counting only successful jobs agreed with 974 of 1,187 CompBioBench runs, so the published labels count attempted jobs.

Final routes agree with the published routes for 231 of 234 BixBench runs and 1,187 of 1,200 CompBioBench runs (`final_routes_vs_published`).
There are 16 differences (`run_routes.csv` rows where `route` and `published_udt_mode` differ).
In 12 runs (11 CompBioBench, 1 BixBench) the export says mix, but the histories hold UDT jobs and no curated job. For the 11 CompBioBench runs the traces show curated tool calls that returned without leaving a job in the history.
In 4 runs the history holds a curated format-conversion or data-retrieval job (`csv_to_tabular`, `xlsx2tsv`, `ucsc_table_direct1`) that the export does not count.

Routes agree with the routes derived from the traces for all 90 IWC runs, 552 of 600 BixBench runs and 1,066 of 1,188 CompBioBench runs (`final_routes_vs_trace`).
Traces are the weaker record. Ninety-eight traces (87 DeepSeek V4 Pro runs and 11 GPT-5.5 CompBioBench runs) contain no MCP run call, yet 96 of their histories hold analysis jobs. Some UDT calls never became jobs, and some UDT jobs in histories have no matching call in the trace.

Two GPT-5.6 Luna CompBioBench traces pass a curated tool's ID (`cat1`, `bam_to_sam`) as a UDT's ID. The jobs with those IDs ran the curated tools' commands and count as curated.

## Results (`validation.json`)

| | BixBench-Verified-50 | CompBioBench | IWC multi-step |
| --- | --- | --- | --- |
| Galaxy runs | 600 | 1,200 | 90 |
| Only curated tools | 356 | 353 | 90 |
| Mix | 116 | 440 | 0 |
| Only UDT | 126 | 404 | 0 |
| No analysis jobs | 2 | 3 | 0 |
| Runs with a UDT | 242 (40.3%) | 844 (70.3%) | 0 |
| UDT jobs of analysis jobs in readable histories | 595 of 7,349 (8.1%) | 4,687 of 15,902 (29.5%) | 0 of 9,749 |

Of the 366 BixBench runs the export leaves unclassified, 356 used only curated tools, 8 used a UDT and 2 ran no Galaxy job.
The two BixBench runs without jobs (`bix-27-q5` replicate 1 and `bix-43-q2` replicate 3, DeepSeek V4 Pro) are runs without a final answer, and their traces contain no run call.

## Limits

- A route says which tools a run's histories hold, not which job produced the graded answer, and not that a UDT job succeeded.
- Toolbox membership is read from usegalaxy.org on 2026-12-10. A tool removed from the toolbox since the runs would be counted as a UDT. No ID classed as a UDT has a toolshed prefix.
- Histories can change after a run. Job lists are frozen at retrieval, and the cache in `traces/galaxy_jobs/` keeps the raw replies (without command lines or user fields).
- `trace_calls.csv` is derived from the private trace dataset. It holds tool IDs, call status and target history IDs only.

## Files

| File | Contents |
| --- | --- |
| `runs.csv` | The 1,890 runs with exported history link, resolved history ID and published route |
| `run_tools.csv` | Per run and history (`exported` or `trace_target`), jobs counted by tool ID and job state |
| `histories.csv` | Each history read, whether it was readable anonymously, retrieval time and job count |
| `tool_ids.csv` | Every tool ID with its toolbox lookup and class (`curated`, `user_defined`, `internal`) |
| `trace_calls.csv` | Per run, MCP run calls by kind, tool ID, call status and target history |
| `run_routes.csv` | The route of each run, its source, and the published, history and trace routes beside it |
| `validation.json` | Rule comparison, agreement with published and trace routes, counts above |

Rebuild offline: `python analysis/fetch_galaxy_tool_routes.py --offline` then `python analysis/galaxy_tool_routes.py`.
Refetch: `python analysis/fetch_galaxy_tool_routes.py` after deleting `traces/galaxy_jobs/`.
