#!/usr/bin/env python3
"""Classify each paper Galaxy run by the tools its Galaxy history ran, and check the rule.

Run: python analysis/galaxy_tool_routes.py   (no network; reads data/galaxy_tool_routes/)

Inputs are frozen by analysis/fetch_galaxy_tool_routes.py:
- runs.csv: every Galaxy run of the paper with its history and the route the exports publish;
- run_tools.csv: per run, the jobs of its history counted by tool ID and job state;
- histories.csv: whether each history could be read, and when;
- tool_ids.csv: whether usegalaxy.org's toolbox resolves each tool ID;
- trace_calls.csv: per run, the tools the agent asked the MCP server to run (from its trace).

A job is an analysis job unless its tool is one of Galaxy's internal data-movement tools.
An analysis job is curated if the toolbox resolves its tool ID, and user-defined otherwise.
A run's route is then
- udt_only: user-defined jobs and no curated jobs;
- udt_and_standard: both;
- standard_only: curated jobs and no user-defined jobs;
- no_analysis_jobs: neither.

Which jobs count is not documented with the exports. The script scores candidate rules against
the 1,434 runs whose route the exports already publish (all 1,200 CompBioBench runs and the 234
BixBench runs published as using a UDT) and uses RULE below. It also derives a route from each
trace and reports how often the two independent records agree.

Jobs in a history the run's own trace ran tools in, other than the exported one, count for the
run (history_role "trace_target" in run_tools.csv). A run takes its route from its trace instead
of its histories in three cases, all flagged in route_source: its exported history cannot be read
anonymously (private), its trace ran tools in a history that is private, or its exported history
holds the jobs of more than one run. Writes run_routes.csv and validation.json beside the inputs.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "galaxy_tool_routes"
KEYS = ["benchmark", "task", "model", "replicate"]
UDT_ROUTES = {"udt_only", "udt_and_standard"}
# Candidate rules: which job states count, and whether implicit datatype converters count as curated tools.
RULES = {
    "any_state": dict(states=None, converters=True),
    "any_state_no_converters": dict(states=None, converters=False),
    "ok_only": dict(states={"ok"}, converters=True),
    "ok_only_no_converters": dict(states={"ok"}, converters=False),
}
RULE = "any_state_no_converters"


def route(udt: int, curated: int) -> str:
    if udt and curated:
        return "udt_and_standard"
    if udt:
        return "udt_only"
    if curated:
        return "standard_only"
    return "no_analysis_jobs"


def classify(run_tools: pd.DataFrame, tools: pd.DataFrame, states=None, converters=True) -> pd.DataFrame:
    tools = tools.copy()
    if not converters:
        tools.loc[tools.tool_id.str.startswith("CONVERTER_"), "tool_class"] = "internal"
    jobs = run_tools.merge(tools[["tool_id", "tool_class"]], on="tool_id", how="left")
    jobs.loc[jobs.tool_id.eq(""), "tool_class"] = "none"
    assert jobs.tool_class.notna().all(), "tool ID missing from tool_ids.csv"
    counted = jobs if states is None else jobs[jobs.state.isin(states)]
    table = counted.pivot_table(index=KEYS, columns="tool_class", values="jobs", aggfunc="sum", fill_value=0)
    table = table.reindex(columns=["curated", "user_defined", "internal"], fill_value=0)
    table = table.reindex(pd.MultiIndex.from_frame(run_tools[KEYS].drop_duplicates()), fill_value=0)
    out = table.rename(columns={"curated": "curated_jobs", "user_defined": "udt_jobs", "internal": "internal_jobs"})
    out["route"] = [route(u, c) for u, c in zip(out.udt_jobs, out.curated_jobs)]
    return out.reset_index()


def trace_routes(calls: pd.DataFrame) -> pd.DataFrame:
    """Route from the MCP run calls in each trace (any call status), with the trace's own status."""
    present = calls[calls.call.ne("")]
    counts = present.pivot_table(index=KEYS, columns="call", values="calls", aggfunc="sum", fill_value=0)
    counts = counts.reindex(columns=["curated", "udt"], fill_value=0)
    status = calls.drop_duplicates(KEYS).set_index(KEYS).trace
    counts = counts.reindex(status.index, fill_value=0)
    out = pd.DataFrame(dict(trace_status=status, trace_curated_calls=counts.curated, trace_udt_calls=counts.udt))
    out["trace_route"] = [route(u, c) if s != "missing" else "" for u, c, s in
                          zip(out.trace_udt_calls, out.trace_curated_calls, out.trace_status)]
    return out.reset_index()


def agreement(frame: pd.DataFrame, column: str, reference: str) -> dict:
    result = {}
    for bench, block in frame[frame[reference].ne("") & frame[column].ne("")].groupby("benchmark"):
        result[bench] = dict(runs=len(block), agree=int(block[column].eq(block[reference]).sum()),
                             confusion={f"{a} -> {b}": int(n) for (a, b), n in
                                        block.groupby([reference, column]).size().items() if a != b})
    return result


def main() -> None:
    runs = pd.read_csv(DATA / "runs.csv", keep_default_na=False)
    run_tools = pd.read_csv(DATA / "run_tools.csv", keep_default_na=False)
    tools = pd.read_csv(DATA / "tool_ids.csv", keep_default_na=False)
    calls = pd.read_csv(DATA / "trace_calls.csv", keep_default_na=False)
    histories = pd.read_csv(DATA / "histories.csv", keep_default_na=False)
    run_tools = run_tools.merge(histories[["history_id", "access", "retrieved_utc"]], on="history_id", how="left",
                                validate="many_to_one")
    assert run_tools.access.notna().all()
    for frame in (tools,):
        frame["in_toolbox"] = frame.in_toolbox.astype(str).eq("True")
    assert not runs.duplicated(KEYS).any()
    assert len(runs) == 1890 and runs.benchmark.value_counts().to_dict() == {
        "CompBioBench": 1200, "BixBench-Verified-50": 600, "IWC multi-step": 90}

    traces = trace_routes(calls)
    base = runs.merge(traces, on=KEYS, validate="1:1")
    exported = run_tools[run_tools.history_role.eq("exported")].drop_duplicates(KEYS)[KEYS + ["access", "retrieved_utc"]]
    base = base.merge(exported, on=KEYS, validate="1:1")
    targets = run_tools[run_tools.history_role.eq("trace_target")].drop_duplicates(KEYS + ["history_id"])
    readable_target = targets[targets.access.ne("unavailable")].set_index(KEYS).index
    private_target = targets[targets.access.eq("unavailable")].set_index(KEYS).index
    index = base.set_index(KEYS).index
    shared = base.history_id.duplicated(keep=False)
    private = base.access.eq("unavailable")
    partly_private = pd.Series(index.isin(private_target), index=base.index)
    use_trace = private | shared | partly_private

    scores = {}
    for name, rule in RULES.items():
        candidate = base.merge(classify(run_tools, tools, **rule), on=KEYS, validate="1:1")
        candidate = candidate[~use_trace]
        scores[name] = dict(vs_published=agreement(candidate, "route", "published_udt_mode"),
                            vs_trace=agreement(candidate, "route", "trace_route"))
    joined = base.merge(classify(run_tools, tools, **RULES[RULE]), on=KEYS, validate="1:1")
    joined["history_route"] = joined.route.where(~(private | shared), "")
    joined[["private_history_curated_calls", "private_history_udt_calls"]] = pd.NA
    joined["route_source"] = "galaxy_history_jobs"
    joined.loc[pd.Series(index.isin(readable_target), index=base.index), "route_source"] = \
        "galaxy_history_jobs; exported history plus the history the trace ran tools in"
    joined.loc[private, "route_source"] = "trace_mcp_calls; history private"
    joined.loc[shared, "route_source"] = "trace_mcp_calls; history shared by two runs"
    joined.loc[use_trace, "route"] = joined.loc[use_trace, "trace_route"]
    # Work split between readable histories and a private one: readable jobs plus the trace's calls into the private one.
    private_ids = set(targets[targets.access.eq("unavailable")].history_id)
    hidden = calls[calls.target_history.isin(private_ids)].groupby(KEYS + ["call"]).calls.sum().unstack(fill_value=0)
    hidden = hidden.reindex(columns=["curated", "udt"], fill_value=0)
    split = partly_private & ~private & ~shared
    for i in joined.index[split]:
        extra = hidden.loc[tuple(joined.loc[i, KEYS])]
        joined.loc[i, "route"] = route(joined.loc[i, "udt_jobs"] + extra.udt, joined.loc[i, "curated_jobs"] + extra.curated)
        joined.loc[i, ["private_history_curated_calls", "private_history_udt_calls"]] = [extra.curated, extra.udt]
    joined.loc[split, "route_source"] = "galaxy_history_jobs plus trace_mcp_calls into a private history"
    assert joined.route.ne("").all(), "a run has neither a readable history nor a trace"
    joined.loc[private | shared, ["curated_jobs", "udt_jobs", "internal_jobs"]] = pd.NA
    use_trace = private | shared

    columns = [*KEYS, "history_id", "route", "route_source", "published_udt_mode", "history_route", "trace_route",
               "curated_jobs", "udt_jobs", "internal_jobs", "private_history_curated_calls", "private_history_udt_calls",
               "trace_curated_calls", "trace_udt_calls", "trace_status", "access", "retrieved_utc"]
    joined[columns].sort_values(KEYS).to_csv(DATA / "run_routes.csv", index=False, lineterminator="\n")

    from_history = joined[~use_trace]
    jobs = from_history.groupby("benchmark")[["curated_jobs", "udt_jobs", "internal_jobs"]].sum().astype(int)
    report = dict(
        rule=RULE, rule_definition=dict(states="any" if RULES[RULE]["states"] is None else sorted(RULES[RULE]["states"]),
                                        converters_count_as_curated=RULES[RULE]["converters"]),
        runs=len(joined), routes_from_history=int((~use_trace).sum()),
        routes_from_trace=joined[use_trace][KEYS + ["route_source", "route"]].to_dict("records"),
        routes_from_history_plus_trace=joined[split][KEYS + ["route", "history_route", "trace_route"]].to_dict("records"),
        agreement_by_rule=scores,
        final_routes_vs_published=agreement(joined, "route", "published_udt_mode"),
        final_routes_vs_trace=agreement(joined, "route", "trace_route"),
        analysis_jobs_in_histories=jobs.to_dict("index"),
        udt_share_of_analysis_jobs_percent=(100 * jobs.udt_jobs / (jobs.udt_jobs + jobs.curated_jobs)).round(1).to_dict(),
        runs_with_udt=joined.groupby("benchmark").route.apply(lambda r: int(r.isin(UDT_ROUTES).sum())).to_dict(),
        runs_with_udt_percent=joined.groupby("benchmark").route.apply(lambda r: round(100 * r.isin(UDT_ROUTES).mean(), 1)).to_dict(),
        routes=joined.groupby(["benchmark", "route"]).size().unstack(fill_value=0).to_dict("index"),
        routes_by_model=joined.groupby(["benchmark", "model", "route"]).size().unstack(fill_value=0)
        .reset_index().to_dict("records"))
    (DATA / "validation.json").write_text(json.dumps(report, indent=1, default=int) + "\n", encoding="utf8")
    print(json.dumps({k: v for k, v in report.items() if k != "routes_by_model"}, indent=1, default=int))


if __name__ == "__main__":
    main()
