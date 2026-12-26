# Parameter checks

Counts of how the Galaxy MCP server's parameter checks behaved in the Galaxy attempts of the three benchmarks in the paper: BixBench-Verified-50 (600 attempts), CompBioBench (1,200) and WorkflowBench (90; GPT-5.5 was not tested on it).
Written by `analysis/parameter_checks.py` from the private run event logs in the git-ignored cache `traces/codex_events/`.
The tables hold counts only, with no trace text, tool inputs or parameter values.

| File | One row per |
|---|---|
| `summary.csv` | benchmark × measure: numerator, denominator and percent |
| `calls.csv` | benchmark × input format × check (on or off) × outcome: calls, and attempts with at least one such call |
| `refused_values.csv` | benchmark × input format × kind of difference, for each parameter entry listed in a refusal for a differing value |
| `resubmissions.csv` | benchmark × input format × refusal kind × outcome of the first later call that re-sent the same request unchanged with the check off |
| `check_off_context.csv` | benchmark × outcome of the call just before the first check-off call of a tool in an attempt |
| `interface_markers.csv` | benchmark × model: attempts with a log, and attempts whose replies show the later interface (an input template from `inspect_galaxy_tool`, or a shortened run reply that points to its full record) |
| `attempts_without_log.csv` | benchmark × model: Galaxy attempts with no cached event log (12 CompBioBench attempts) |

## Definitions

- **Call**: a completed `run_galaxy_tool_and_wait` call. Calls started without a completed reply (1, 31 and 2) are excluded. User-defined tools run through `run_galaxy_udt_and_wait`, which checks the tool definition instead and is not counted here.
- **Check**: the build-before-submission check. It is on unless the agent passed `validate_before_submit=false`.
- **Input format**: nested (Galaxy's `21.01` format) or flat (`legacy`). The replies to refused calls do not state the format the server used, so it is derived from the request as the server code at Galaxy_benchmark commit 9da2d8c68 does (`_select_input_format`): `legacy` and `21.01` as requested; `auto`, also the default, is flat if any top-level key contains `|` and nested otherwise. That code converts nested requests to the flat format (`_legacy_build_inputs`) before asking Galaxy to build the job. Whether the server version of each benchmark used the same rules is not recorded in the logs.
- **Outcomes**: refused before submission because the build reported an error, because a requested parameter came back with a different value (`requested value differs`), or because requested parameters were missing from the build (`omitted only`); not submitted for another reason; or submitted, with the server's comparison of the job's recorded parameters with the request (`recorded value differs`, `omitted only`, `recorded values match`, no explicitly set parameters to compare, or no comparison in the reply). Shortened replies of the later interface keep only the comparison's status under `checks`; it is read from there. A differing comparison makes the job's status non-`ok`, and such replies are not shortened, so they keep the details.
- **Unchanged re-send**: a later call in the same attempt with the same tool, the same requested input format and identical tool inputs, the check off, and a submitted job. Agents chose which refusals to re-send, so the re-sends are not a random sample of refusals.
- **Refusal rates** use calls with the check on as the denominator, because calls with the check off cannot be refused.

## Limits

- The comparison after a job covers only parameters the agent set explicitly. It was reported for 2,548 of 2,877 submitted BixBench jobs, 7,239 of 8,067 CompBioBench jobs and 7,374 of 8,308 WorkflowBench jobs; the rest had no explicitly set parameters or no comparison in the reply.
- Server versions are not recorded in the logs; `interface_markers.csv` shows which attempts' replies carry features of the later interface. All 90 WorkflowBench attempts (traces `iwc/run_traces_october2026_multistep`) and 16 BixBench DeepSeek V4 Pro attempts (the `integrity_reruns_20261023` source runs in `data/results_manifest.csv`) do; no other BixBench or CompBioBench attempt does. Instructions given in the prompt, such as longer waits between job checks, leave no such marker.
- `recorded values match` means that the parameters Galaxy recorded for the job equal the request. It does not show that the analysis was appropriate.
- Refusals for a differing value in flat-format requests were never re-sent unchanged with the check off, so the logs give no direct test of them.
