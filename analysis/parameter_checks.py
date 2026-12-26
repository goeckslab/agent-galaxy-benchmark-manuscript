#!/usr/bin/env python3
"""Count how the Galaxy MCP server's parameter checks behaved in the Galaxy attempts of the paper's benchmarks.

For every `run_galaxy_tool_and_wait` call in the run event logs, the script records
- the input format the server used: nested (Galaxy's "21.01" format) or flat ("legacy"),
- whether the agent turned the check before submission off (`validate_before_submit=false`),
- the outcome: refused before submission (build error, a requested value differs, or requested
  parameters omitted from the build) or submitted, with the result of the comparison after the job
  between the parameters Galaxy recorded and the request.

It also finds refused requests that the agent later re-sent unchanged with the check off. The comparison
after that job shows which parameter values Galaxy recorded for the request the check had refused.
These re-sends are a selected subset of the refusals: agents chose which requests to re-send.

Scope: Galaxy attempts of BixBench-Verified-50 (600), CompBioBench (1,200) and WorkflowBench (90; the
`IWC multi-step` rows of the trace index). The IWC workflow-generation cohort is excluded, as in the paper.

Input format. The server's replies to refused calls do not state the format it used, so the format is
derived from the request as the server code at Galaxy_benchmark commit 9da2d8c68 does
(`_select_input_format`): "legacy" and "21.01" are used as requested; "auto", which is also the default,
becomes flat when any top-level key contains "|" and nested otherwise. For nested requests that code
converts the request to the flat format (`_legacy_build_inputs`) before asking Galaxy to build the job.
Whether the server version that ran each benchmark used the same rules is not recorded in the logs.

The event logs are private (Hugging Face dataset goeckslab/galaxy-agent-benchmark-run-traces) and are read
from the git-ignored cache `traces/codex_events/` (see `analysis/error_taxonomy.py`). No trace text, tool
input or parameter value is written out; the outputs hold counts only.

Writes, in data/parameter_checks/:
  summary.csv               one row per benchmark and measure: numerator, denominator, percent
  calls.csv                 benchmark x input format x check x outcome: calls and attempts with such a call
  refused_values.csv        benchmark x input format x kind of difference, for the parameter entries
                            listed in refusals for a differing value
  resubmissions.csv         benchmark x refusal kind x outcome of the unchanged re-send with the check off
  check_off_context.csv     benchmark x outcome of the most recent earlier call of the same tool in the
                            same attempt, for calls with the check off
  attempts_without_log.csv  benchmark x model: Galaxy attempts with no cached event log

Usage (from the repository root):
    python analysis/parameter_checks.py
"""
from __future__ import annotations

import gzip
import hashlib
import json
import pathlib
from collections import Counter, defaultdict

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
CACHE = ROOT / "traces/codex_events"
OUT = ROOT / "data/parameter_checks"

BENCHMARKS = {"BixBench-Verified-50": "BixBench", "CompBioBench": "CompBioBench", "IWC multi-step": "WorkflowBench"}
TOOL = "run_galaxy_tool_and_wait"

REFUSED_VALUE = "refused: requested value differs"
REFUSED_OMITTED = "refused: requested parameters omitted only"
REFUSED_ERROR = "refused: build error"
NOT_SUBMITTED = "not submitted: other failure"
RAN_VALUE = "submitted: recorded value differs"
RAN_OMITTED = "submitted: requested parameters omitted only"
RAN_MATCHED = "submitted: recorded values match"
RAN_NOTHING = "submitted: no explicit parameters to compare"
RAN_UNSPECIFIED = "submitted: difference reported without detail"
RAN_NONE = "submitted: no comparison in reply"
NO_REPLY = "reply not parsed"
OUTCOMES = [REFUSED_ERROR, REFUSED_VALUE, REFUSED_OMITTED, NOT_SUBMITTED, RAN_VALUE, RAN_OMITTED,
            RAN_MATCHED, RAN_NOTHING, RAN_UNSPECIFIED, RAN_NONE, NO_REPLY]
REFUSALS = {REFUSED_ERROR, REFUSED_VALUE, REFUSED_OMITTED}


def cache_file(events_path: str) -> pathlib.Path:
    return CACHE / (hashlib.sha1(events_path.encode()).hexdigest() + ".jsonl.gz")


def reply_of(item: dict) -> dict:
    result = item.get("result") or {}
    reply = result.get("structured_content") or {}
    if not reply:
        try:
            reply = json.loads(result["content"][0]["text"])
        except (KeyError, IndexError, TypeError, ValueError):
            reply = {}
    return reply if isinstance(reply, dict) else {}


def input_format(arguments: dict) -> str:
    """Nested or flat, following _select_input_format of the server code at commit 9da2d8c68."""
    requested = arguments.get("input_format", "auto")
    if requested == "21.01":
        return "nested"
    if requested == "legacy":
        return "flat"
    inputs = arguments.get("tool_inputs")
    if isinstance(inputs, dict) and any("|" in str(key) for key in inputs):
        return "flat"
    return "nested"


def outcome(reply: dict) -> str:
    if not reply:
        return NO_REPLY
    status = reply.get("status")
    provenance = reply.get("parameter_provenance") or {}
    if status == "validation_failed":
        return REFUSED_ERROR
    if status == "validation_parameter_mismatch":
        return REFUSED_VALUE if provenance.get("mismatches") else REFUSED_OMITTED
    if reply.get("submitted") is False or status == "submission_returned_no_jobs":
        return NOT_SUBMITTED
    if not provenance:
        # Shorter replies of the later interface keep only the comparison's status, under "checks".
        checks = reply.get("checks") if isinstance(reply.get("checks"), dict) else {}
        compact = checks.get("parameter_provenance")
        if compact == "matched":
            return RAN_MATCHED
        if compact in ("no_explicit_non_dataset_parameters", "not_comparable"):
            return RAN_NOTHING
        if compact == "mismatch":
            return RAN_UNSPECIFIED
        return RAN_NONE
    if provenance.get("mismatches"):
        return RAN_VALUE
    if provenance.get("status") == "mismatch":
        return RAN_OMITTED
    if provenance.get("status") == "matched":
        return RAN_MATCHED
    return RAN_NOTHING


def difference_kind(entry: dict) -> str:
    expected, resolved = entry.get("expected"), entry.get("resolved")
    if resolved in (None, "", [], {}):
        return "build returned no value"
    if str(expected).strip().lower() == str(resolved).strip().lower():
        return "same value after normalization"
    try:
        if float(expected) == float(resolved):
            return "same value after normalization"
    except (TypeError, ValueError):
        pass
    return "different value"


def read_calls(path: pathlib.Path) -> tuple[list[dict], int, bool]:
    """Return the completed run_galaxy_tool_and_wait calls in order, the number started without completion,
    and whether any reply carries a feature of the later interface (an input template from
    inspect_galaxy_tool, or a shortened run reply pointing to its full record)."""
    started, completed, calls = set(), set(), []
    later = False
    with gzip.open(path, "rt", encoding="utf8", errors="replace") as fh:
        for line in fh:
            if "input_template" in line and "inspect_galaxy_tool" in line and '"item.completed"' in line:
                later = True
            if TOOL not in line:
                continue
            if "full_record" in line and '"item.completed"' in line:
                later = True
            try:
                event = json.loads(line)
            except ValueError:
                continue
            item = event.get("item") or {}
            if item.get("type") != "mcp_tool_call" or item.get("tool") != TOOL:
                continue
            if event.get("type") == "item.started":
                started.add(item.get("id"))
                continue
            if event.get("type") != "item.completed":
                continue
            completed.add(item.get("id"))
            arguments = item.get("arguments") or {}
            reply = reply_of(item)
            calls.append(dict(
                tool=arguments.get("tool_id"),
                request=json.dumps([arguments.get("input_format", "auto"), arguments.get("tool_inputs")],
                                   sort_keys=True),
                fmt=input_format(arguments),
                check="off" if arguments.get("validate_before_submit") is False else "on",
                outcome=outcome(reply),
                differences=[difference_kind(e) for e in
                             ((reply.get("parameter_provenance") or {}).get("mismatches") or [])
                             if isinstance(e, dict)],
            ))
    return calls, len(started - completed), later


def main() -> None:
    index = pd.read_csv(CACHE / "index.csv")
    index = index[index.benchmark.isin(BENCHMARKS) & (index.condition == "Galaxy")].copy()
    index["benchmark"] = index.benchmark.map(BENCHMARKS)

    calls_count, calls_attempts = Counter(), defaultdict(set)
    refused_values, resubmissions, check_off_context = Counter(), Counter(), Counter()
    per_benchmark = defaultdict(Counter)
    attempt_sets = defaultdict(lambda: defaultdict(set))
    missing = Counter()
    markers = defaultdict(Counter)

    for row in index.itertuples():
        b = row.benchmark
        per_benchmark[b]["attempts"] += 1
        path = cache_file(row.events_path) if isinstance(row.events_path, str) else None
        if path is None or not path.exists():
            missing[(b, row.model)] += 1
            continue
        per_benchmark[b]["attempts with log"] += 1
        attempt = (row.task, row.model, row.replicate)
        calls, unfinished, later = read_calls(path)
        markers[(b, row.model)]["attempts with log"] += 1
        markers[(b, row.model)]["attempts with later-interface replies"] += later
        per_benchmark[b]["calls started without completion"] += unfinished
        if calls:
            attempt_sets[b]["with a call"].add(attempt)
        for i, call in enumerate(calls):
            key = (b, call["fmt"], call["check"], call["outcome"])
            calls_count[key] += 1
            calls_attempts[key].add(attempt)
            attempt_sets[b][call["outcome"]].add(attempt)
            if call["check"] == "off":
                attempt_sets[b]["check off"].add(attempt)
                earlier = [c for c in calls[:i] if c["tool"] == call["tool"]]
                if not any(c["check"] == "off" for c in earlier):
                    # First call of this tool in this attempt with the check off: what happened just before.
                    check_off_context[(b, earlier[-1]["outcome"] if earlier else "no earlier call of this tool")] += 1
            if call["outcome"] == REFUSED_VALUE:
                for kind in call["differences"]:
                    refused_values[(b, call["fmt"], kind)] += 1
            if call["outcome"] in (REFUSED_VALUE, REFUSED_OMITTED):
                resend = next((c for c in calls[i + 1:] if c["tool"] == call["tool"]
                               and c["request"] == call["request"] and c["check"] == "off"
                               and c["outcome"].startswith("submitted")), None)
                resubmissions[(b, call["fmt"], call["outcome"],
                               resend["outcome"] if resend else "not re-sent unchanged")] += 1

    OUT.mkdir(parents=True, exist_ok=True)

    calls_df = pd.DataFrame([dict(benchmark=b, input_format=f, check=c, outcome=o, calls=n,
                                  attempts=len(calls_attempts[(b, f, c, o)]))
                             for (b, f, c, o), n in calls_count.items()])
    calls_df["outcome"] = pd.Categorical(calls_df.outcome, OUTCOMES, ordered=True)
    calls_df = calls_df.sort_values(["benchmark", "input_format", "check", "outcome"])
    calls_df.to_csv(OUT / "calls.csv", index=False)

    pd.DataFrame([dict(benchmark=b, input_format=f, difference=k, entries=n)
                  for (b, f, k), n in sorted(refused_values.items())]).to_csv(OUT / "refused_values.csv", index=False)
    pd.DataFrame([dict(benchmark=b, input_format=f, refusal=r, resend_outcome=o, refusals=n)
                  for (b, f, r, o), n in sorted(resubmissions.items())]).to_csv(OUT / "resubmissions.csv", index=False)
    pd.DataFrame([dict(benchmark=b, earlier_call_of_same_tool=o, first_check_off_calls=n)
                  for (b, o), n in sorted(check_off_context.items())]).to_csv(OUT / "check_off_context.csv", index=False)
    pd.DataFrame([dict(benchmark=b, model=m, attempts_with_log=c["attempts with log"],
                       attempts_with_later_interface_replies=c["attempts with later-interface replies"])
                  for (b, m), c in sorted(markers.items())]).to_csv(OUT / "interface_markers.csv", index=False)
    pd.DataFrame([dict(benchmark=b, model=m, attempts_without_log=n)
                  for (b, m), n in sorted(missing.items())],
                 columns=["benchmark", "model", "attempts_without_log"]).to_csv(OUT / "attempts_without_log.csv",
                                                                                index=False)

    rows = []

    def add(b, measure, numerator, denominator, note=""):
        rows.append(dict(benchmark=b, measure=measure, numerator=numerator, denominator=denominator,
                         percent=round(100 * numerator / denominator, 1) if denominator else None, note=note))

    for b in BENCHMARKS.values():
        c = calls_df[calls_df.benchmark == b]
        sets, pb = attempt_sets[b], per_benchmark[b]
        with_log = pb["attempts with log"]
        n_calls = int(c.calls.sum())
        add(b, "Galaxy attempts with a cached event log", with_log, pb["attempts"])
        add(b, "attempts with at least one run_galaxy_tool_and_wait call", len(sets["with a call"]), with_log)
        add(b, "run_galaxy_tool_and_wait calls started without a completed reply", pb["calls started without completion"],
            n_calls + pb["calls started without completion"], "excluded from all other rows")
        add(b, "calls in nested format", int(c[c.input_format == "nested"].calls.sum()), n_calls)
        add(b, "calls with the check off", int(c[c.check == "off"].calls.sum()), n_calls)
        add(b, "attempts with at least one call with the check off", len(sets["check off"]), with_log)
        on = c[c.check == "on"]
        for o in (REFUSED_ERROR, REFUSED_VALUE, REFUSED_OMITTED):
            add(b, f"calls with the check on: {o}", int(on[on.outcome == o].calls.sum()), int(on.calls.sum()))
            add(b, f"attempts with at least one call: {o}", len(sets[o]), with_log)
        for f in ("nested", "flat"):
            fo = on[on.input_format == f]
            add(b, f"{f}-format calls with the check on: {REFUSED_VALUE}",
                int(fo[fo.outcome == REFUSED_VALUE].calls.sum()), int(fo.calls.sum()))
        submitted = c[c.outcome.astype(str).str.startswith("submitted")]
        for chk in ("on", "off"):
            s = submitted[submitted.check == chk]
            add(b, f"submitted jobs with the check {chk}: {RAN_VALUE}",
                int(s[s.outcome == RAN_VALUE].calls.sum()), int(s.calls.sum()))
            add(b, f"submitted jobs with the check {chk}: {RAN_OMITTED}",
                int(s[s.outcome == RAN_OMITTED].calls.sum()), int(s.calls.sum()))
        for r in (REFUSED_VALUE, REFUSED_OMITTED):
            refused = sum(n for (bb, _, rr, _), n in resubmissions.items() if bb == b and rr == r)
            resent = Counter()
            for (bb, f, rr, o), n in resubmissions.items():
                if bb == b and rr == r and o != "not re-sent unchanged":
                    resent[o] += n
                    resent[(f, o)] += n
            total = sum(n for k, n in resent.items() if isinstance(k, str))
            add(b, f"'{r}' refusals later re-sent unchanged with the check off", total, refused)
            for o in (RAN_VALUE, RAN_OMITTED, RAN_MATCHED):
                add(b, f"unchanged re-sends with the check off after '{r}': {o}", resent[o], total,
                    "re-sends are chosen by the agent and are not a random sample of refusals")
            flat_total = sum(n for k, n in resent.items() if isinstance(k, tuple) and k[0] == "flat")
            add(b, f"flat-format unchanged re-sends after '{r}': {RAN_VALUE}", resent[("flat", RAN_VALUE)], flat_total)
        first_off = sum(n for (bb, _), n in check_off_context.items() if bb == b)
        first_off_after_refusal = sum(n for (bb, o), n in check_off_context.items() if bb == b and o in REFUSALS)
        first_off_after_omitted = check_off_context[(b, REFUSED_OMITTED)]
        add(b, "first check-off call per attempt and tool, just after a refusal of that tool",
            first_off_after_refusal, first_off)
        add(b, "first check-off call per attempt and tool, just after an omitted-only refusal of that tool",
            first_off_after_omitted, first_off)
        ran = submitted.calls.sum()
        compared = int(submitted[submitted.outcome.isin([RAN_VALUE, RAN_OMITTED, RAN_MATCHED])].calls.sum())
        add(b, "submitted jobs whose reply reports a parameter comparison", compared, int(ran),
            "the rest had no explicitly set parameters or no comparison in the reply")
        add(b, "submitted jobs with a difference reported without detail",
            int(submitted[submitted.outcome == RAN_UNSPECIFIED].calls.sum()), int(ran))
        add(b, "attempts whose replies show the later interface",
            sum(c["attempts with later-interface replies"] for (bb, _), c in markers.items() if bb == b), with_log,
            "input templates or shortened run replies; see interface_markers.csv")

    pd.DataFrame(rows).to_csv(OUT / "summary.csv", index=False)
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
