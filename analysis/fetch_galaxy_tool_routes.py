#!/usr/bin/env python3
"""Read the Galaxy job records of every paper Galaxy run and freeze the tools each run used.

Usage:
    python analysis/fetch_galaxy_tool_routes.py            # fetch missing histories, then freeze
    python analysis/fetch_galaxy_tool_routes.py --offline  # rebuild the frozen tables from the cache only

Runs come from the frozen website exports in data/site/:
- BixBench-Verified-50, Galaxy condition, non-superseded experiments (600 runs);
- CompBioBench, Galaxy condition, the four paper models (1,200 runs);
- IWC multi-step tasks, Galaxy condition, scored runs not held for rerun (90 runs).

For each run the script lists the jobs of its Galaxy history on usegalaxy.org
(GET /api/jobs?history_id=...) and caches the raw reply in traces/galaxy_jobs/ (git-ignored).
Some runs' traces show the agent running tools in a history other than the exported one; those
histories are read too and their jobs counted for that run (history_role "trace_target"), if no
other run used them (see trace_target_histories).
Each distinct tool ID is then looked up in the usegalaxy.org toolbox (GET /api/tools/<id>).
A tool ID that the toolbox resolves is a curated Galaxy tool; one it does not resolve is a
user-defined tool (UDT) owned by the account that ran the benchmark. Galaxy's internal tools
(IDs that start and end with "__", and upload1) are data movement, not analysis.

Histories are read anonymously first. Only if that fails is GALAXY_API_KEY sent (read from the
environment; never commit it). The access route used for each run is recorded.

Writes to data/galaxy_tool_routes/: runs.csv (the runs and their exported history links),
run_tools.csv (per run and history, jobs counted by tool ID and job state), histories.csv (access
route and retrieval time of each history), tool_ids.csv (toolbox lookup of every tool ID) and
trace_calls.csv (per run, the MCP run calls in its trace). analysis/galaxy_tool_routes.py turns
these into run-level routes and checks them against the routes the exports already publish.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

try:  # use the system trust store where a proxy re-signs TLS traffic
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import site_data as sd  # noqa: E402

SERVER = "https://usegalaxy.org"
CACHE = ROOT / "traces" / "galaxy_jobs"
TRACES = ROOT / "traces" / "codex_events"
OUT = ROOT / "data" / "galaxy_tool_routes"
CALLS = {"run_galaxy_tool_and_wait": "curated", "run_galaxy_udt_and_wait": "udt"}
PAPER_CBB_MODELS = {"GPT-5.5", "GPT-5.6 Sol", "GPT-5.6 Luna", "DeepSeek V4 Pro"}


class NotFound(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def history_id(url: str) -> str:
    """The encoded history ID; /u/<user>/h/<slug> links are resolved through Galaxy's redirect."""
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    if "id" in query:
        (value,) = query["id"]
        return value
    slugs = CACHE / "_slug_redirects.json"
    known = json.loads(slugs.read_text(encoding="utf8")) if slugs.exists() else {}
    if url not in known:
        opener = urllib.request.build_opener(NoRedirect)
        try:
            opener.open(urllib.request.Request(url, headers={"User-Agent": "manuscript-provenance"}), timeout=120)
            raise RuntimeError(f"no redirect for {url}")
        except urllib.error.HTTPError as error:
            if error.code not in (301, 302, 303, 307, 308):
                raise
            known[url] = error.headers["Location"]
        slugs.parent.mkdir(parents=True, exist_ok=True)
        slugs.write_text(json.dumps(known, indent=1, sort_keys=True) + "\n", encoding="utf8")
    (value,) = urllib.parse.parse_qs(urllib.parse.urlparse(known[url]).query)["id"]
    return value


def galaxy_runs() -> pd.DataFrame:
    rows = []
    bix = sd._load("bixbench/data/results.json")
    for item in bix["items"]:
        for experiment, conditions in item["results"].items():
            config = bix["experiments"][experiment]
            if config.get("superseded"):
                continue
            for r in conditions.get("galaxy_strict_skills", []):
                rows.append(dict(benchmark="BixBench-Verified-50", task=item["item_id"],
                                 model=sd.BIX_MODEL[config["configuration"]["model"]], replicate=int(r["replicate"]),
                                 experiment=experiment, history_url=r["history_url"],
                                 published_udt_mode=r.get("udt_mode") or ""))
    comp = sd._load("compbiobench/data/paper_results.json")
    for question, item in comp["items"].items():
        for model_id, conditions in item["runs"].items():
            model = sd.CBB_MODEL[model_id]
            if model not in PAPER_CBB_MODELS:
                continue
            for r in conditions.get("galaxy", []):
                rows.append(dict(benchmark="CompBioBench", task=question, model=model,
                                 replicate=int(r["replicate_id"][1:]), experiment=model_id,
                                 history_url=r["history_url"], published_udt_mode=r.get("udt_mode") or ""))
    lc = sd._load("iwc/long-chain/data/results.json")
    held = {(h["task"], h["model"], h["condition"], h["replicate"]) for h in lc["held_reruns"]}
    for item in lc["items"]:
        for r in item["runs"]:
            key = (item["task"], r["model"], r["condition"], r["replicate"])
            if r["condition"] != "galaxy" or r.get("status") != "scored" or key in held:
                continue
            if (r.get("score") or {}).get("acc") is None:
                continue
            rows.append(dict(benchmark="IWC multi-step", task=item["id"], model=sd.LC_MODEL[r["model"]],
                             replicate=int(r["replicate"]), experiment="long-chain",
                             history_url=r["galaxy_history_url"], published_udt_mode=""))
    frame = pd.DataFrame(rows)
    frame["history_id"] = frame.history_url.map(history_id)
    return frame


def get(path: str, key: str | None = None):
    headers = {"User-Agent": "manuscript-provenance", "Accept": "application/json"}
    if key:
        headers["x-api-key"] = key
    for attempt in range(6):
        try:
            request = urllib.request.Request(SERVER + path, headers=headers)
            with urllib.request.urlopen(request, timeout=120) as reply:
                return json.loads(reply.read())
        except urllib.error.HTTPError as error:
            if error.code in (400, 403, 404):
                raise NotFound(f"{error.code} {path}") from error
            time.sleep(5 * (attempt + 1))
        except Exception:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"giving up on {path}")


def list_jobs(history: str, key: str | None):
    jobs, offset = [], 0
    while True:
        page = get(f"/api/jobs?history_id={history}&limit=500&offset={offset}&order_by=create_time", key)
        jobs.extend(page)
        if len(page) < 500:
            return jobs
        offset += 500


def fetch_history(history: str, key: str | None) -> dict:
    path = CACHE / f"{history}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf8"))
    record = dict(history_id=history, retrieved_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    try:
        summary = get(f"/api/histories/{history}?keys=id,name,deleted,purged,count,update_time")
        record.update(access="anonymous", history=summary, jobs=list_jobs(history, None))
    except NotFound:
        if not key:
            record.update(access="unavailable", history=None, jobs=[])
        else:
            try:
                summary = get(f"/api/histories/{history}?keys=id,name,deleted,purged,count,update_time", key)
                record.update(access="api_key", history=summary, jobs=list_jobs(history, key))
            except NotFound:
                record.update(access="unavailable", history=None, jobs=[])
    for job in record["jobs"]:  # keep only what the classification needs; no command lines or user fields
        for field in ("command_line", "user_email", "user_id", "external_id", "handler", "job_runner_name"):
            job.pop(field, None)
    path.write_text(json.dumps(record, indent=0) + "\n", encoding="utf8")
    return record


def lookup_one(tool: str) -> dict:
    try:
        info = get(f"/api/tools/{urllib.parse.quote(tool, safe='')}")
        return dict(in_toolbox=True, name=info.get("name"), version=info.get("version"),
                    panel_section=info.get("panel_section_name"), evidence="tool_lookup")
    except NotFound:
        return dict(in_toolbox=False, name=None, version=None, panel_section=None, evidence="tool_lookup_404")


def lookup_tools(tool_ids, offline: bool, workers: int) -> pd.DataFrame:
    """Toolbox membership of each tool ID: the full listing first, then one lookup per remaining ID.

    The listing (GET /api/tools?in_panel=false) omits hidden tools such as datatype converters and
    lists toolshed tools by their newest version, so an ID absent from it is looked up on its own.
    """
    path = CACHE / "_toolbox_lookup.json"
    known = json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
    for value in known.values():
        value.setdefault("evidence", "tool_lookup" if value["in_toolbox"] else "tool_lookup_404")
    wanted = set(tool_ids)
    if wanted - set(known):
        if offline:
            raise SystemExit(f"--offline but {len(wanted - set(known))} tools were never looked up")
        listing_path = CACHE / "_toolbox_listing.json"
        if not listing_path.exists():
            listing = get("/api/tools?in_panel=false&tool_help=false")
            listing_path.write_text(json.dumps(dict(
                retrieved_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                tools=[{k: t.get(k) for k in ("id", "name", "version", "panel_section_name")} for t in listing])) + "\n",
                encoding="utf8")
        listed = {t["id"]: t for t in json.loads(listing_path.read_text(encoding="utf8"))["tools"]}
        for tool in sorted(wanted - set(known)):
            if tool in listed:
                t = listed[tool]
                known[tool] = dict(in_toolbox=True, name=t["name"], version=t["version"],
                                   panel_section=t["panel_section_name"], evidence="toolbox_listing")
        remaining = sorted(wanted - set(known))
        with cf.ThreadPoolExecutor(workers) as pool:
            for done, (tool, result) in enumerate(zip(remaining, pool.map(lookup_one, remaining)), 1):
                known[tool] = result
                if done % 500 == 0 or done == len(remaining):
                    path.write_text(json.dumps(known, indent=1, sort_keys=True) + "\n", encoding="utf8")
                    print(f"{done}/{len(remaining)} tool lookups", flush=True)
        path.write_text(json.dumps(known, indent=1, sort_keys=True) + "\n", encoding="utf8")
    rows = [dict(tool_id=t, **known[t]) for t in sorted(wanted)]
    frame = pd.DataFrame(rows)
    frame["internal"] = frame.tool_id.str.match(r"^__.*__$") | frame.tool_id.eq("upload1")
    frame["tool_class"] = "curated"
    frame.loc[~frame.in_toolbox, "tool_class"] = "user_defined"
    frame.loc[frame.internal, "tool_class"] = "internal"
    return frame


def representation_id(value) -> str:
    """The id of a UDT representation passed as an object, a JSON string or a YAML string."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            match = re.search(r"^id:\s*['\"]?([^'\"\s#]+)", value, re.MULTILINE)
            return match.group(1) if match else ""
    return str((value or {}).get("id") or "") if isinstance(value, dict) else ""


def trace_calls(runs: pd.DataFrame) -> pd.DataFrame:
    """Per run, the tools the agent asked the MCP server to run, read from the cached traces.

    The event logs are cached in traces/codex_events/ (index.csv maps each run to its file,
    named by the SHA-1 of its dataset path). A curated call is run_galaxy_tool_and_wait with its
    tool_id; a UDT call is run_galaxy_udt_and_wait with the id of the tool representation.
    """
    import gzip
    import hashlib
    index = pd.read_csv(TRACES / "index.csv")
    keys = ["benchmark", "task", "model", "replicate"]
    index = index[index.condition.eq(sd.GALAXY)].merge(runs[keys + ["history_id"]], on=keys, validate="1:1")
    rows = []
    for run in index.itertuples(index=False):
        base = dict(benchmark=run.benchmark, task=run.task, model=run.model, replicate=run.replicate)
        if not isinstance(run.events_path, str):
            rows.append(dict(base, trace="missing", call="", tool_id="", status="", other_history=False, calls=0))
            continue
        counts = {}
        path = TRACES / (hashlib.sha1(run.events_path.encode()).hexdigest() + ".jsonl.gz")
        with gzip.open(path, "rt", encoding="utf8", errors="replace") as handle:
            for line in handle:
                if '"item.completed"' not in line or "_and_wait" not in line:
                    continue
                try:
                    item = json.loads(line)["item"]
                except (json.JSONDecodeError, KeyError):
                    continue
                if item.get("type") != "mcp_tool_call" or item.get("tool") not in CALLS:
                    continue
                arguments = item.get("arguments") or {}
                call = CALLS[item["tool"]]
                tool = arguments.get("tool_id") if call == "curated" else representation_id(arguments.get("representation"))
                target = str(arguments.get("history_id") or run.history_id)
                key = (call, str(tool or ""), item.get("status", ""), target)
                counts[key] = counts.get(key, 0) + 1
        if not counts:
            rows.append(dict(base, trace="no_run_calls", call="", tool_id="", status="", target_history="", calls=0))
        for (call, tool, status, target), n in sorted(counts.items()):
            rows.append(dict(base, trace="present", call=call, tool_id=tool, status=status, target_history=target, calls=n))
    frame = pd.DataFrame(rows)
    own = frame.merge(runs[["benchmark", "task", "model", "replicate", "history_id"]], how="left")
    frame["other_history"] = frame.target_history.ne("") & frame.target_history.ne(own.history_id)
    return frame


def trace_target_histories(calls: pd.DataFrame, runs: pd.DataFrame) -> pd.DataFrame:
    """Histories, other than its exported one, in which a run's own trace ran tools.

    Kept only if the ID is well formed, is not another run's exported history, and no other run's
    trace ran tools in it, so that every job in it belongs to this run.
    """
    keys = ["benchmark", "task", "model", "replicate"]
    other = calls[calls.other_history & calls.target_history.str.fullmatch(r"[0-9a-f]{32}")]
    other = other[~other.target_history.isin(runs.history_id)].drop_duplicates(keys + ["target_history"])
    used = calls[calls.target_history.ne("")].drop_duplicates(keys + ["target_history"]).target_history.value_counts()
    return other[other.target_history.map(used).eq(1)][keys + ["target_history"]]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--offline", action="store_true", help="use cached replies only")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    key = os.environ.get("GALAXY_API_KEY")
    runs = galaxy_runs()
    histories = sorted(set(runs.history_id))
    if args.offline:
        missing = [h for h in histories if not (CACHE / f"{h}.json").exists()]
        if missing:
            raise SystemExit(f"--offline but {len(missing)} histories are not cached")
    records = {}
    with cf.ThreadPoolExecutor(args.workers) as pool:
        futures = {pool.submit(fetch_history, h, key): h for h in histories}
        for done, future in enumerate(cf.as_completed(futures), 1):
            records[futures[future]] = future.result()
            if done % 100 == 0:
                print(f"{done}/{len(histories)} histories", flush=True)

    calls = trace_calls(runs)
    targets = trace_target_histories(calls, runs)
    for history in sorted(set(targets.target_history)):
        if args.offline and not (CACHE / f"{history}.json").exists():
            raise SystemExit(f"--offline but trace-target history {history} is not cached")
        records[history] = fetch_history(history, key)

    def job_rows(run, history, role):
        record = records[history]
        base = dict(benchmark=run.benchmark, task=run.task, model=run.model, replicate=run.replicate,
                    history_id=history, history_role=role)
        counts = {}
        for job in record["jobs"]:
            counts[(job["tool_id"], job["state"])] = counts.get((job["tool_id"], job["state"]), 0) + 1
        if not counts:
            return [dict(base, tool_id="", state="", jobs=0)]
        return [dict(base, tool_id=tool, state=state, jobs=n) for (tool, state), n in sorted(counts.items())]

    rows = []
    extra = targets.groupby(["benchmark", "task", "model", "replicate"]).target_history.apply(sorted).to_dict()
    for run in runs.itertuples(index=False):
        rows.extend(job_rows(run, run.history_id, "exported"))
        for history in extra.get((run.benchmark, run.task, run.model, run.replicate), []):
            rows.extend(job_rows(run, history, "trace_target"))
    run_tools = pd.DataFrame(rows)
    tools = lookup_tools([t for t in run_tools.tool_id.unique() if t], args.offline, max(args.workers, 8))
    run_tools.to_csv(OUT / "run_tools.csv", index=False, lineterminator="\n")
    pd.DataFrame([dict(history_id=h, access=records[h]["access"], retrieved_utc=records[h]["retrieved_utc"],
                       jobs=len(records[h]["jobs"])) for h in sorted(set(run_tools.history_id))]
                 ).to_csv(OUT / "histories.csv", index=False, lineterminator="\n")
    tools.to_csv(OUT / "tool_ids.csv", index=False, lineterminator="\n")
    runs.to_csv(OUT / "runs.csv", index=False, lineterminator="\n")
    calls.to_csv(OUT / "trace_calls.csv", index=False, lineterminator="\n")
    print(f"{len(targets)} trace-target histories added for {targets.groupby(['benchmark', 'task', 'model', 'replicate']).ngroups} runs: "
          f"access {pd.Series([records[h]['access'] for h in targets.target_history]).value_counts().to_dict()}")
    access = pd.Series({h: r["access"] for h, r in records.items()}).value_counts().to_dict()
    print(f"{len(runs)} runs, {len(histories)} histories, access {access}, {len(tools)} tool IDs")


if __name__ == "__main__":
    main()
