"""Freeze verified Galaxy history records for the bix-28-q3 GPT-5.6 Sol worked example.

Run: python analysis/fetch_bix28_histories.py
Writes figures/agent_workbench/sources/bix28_q3_sol_histories.json with the PhyKIT
jobs (tool, version, selector, verbosity) and the full text of their outputs, read
from the public usegalaxy.org API. The figure builds read only the frozen file.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures/agent_workbench/sources/bix28_q3_sol_histories.json"
SERVER = "https://usegalaxy.org"
HISTORIES = {1: "bbd44e69cb8906b58d9d62a9c114c194", 2: "bbd44e69cb8906b5f2be930db0cc3703",
             3: "bbd44e69cb8906b5c9b65e4f740dc8be"}


def get(path, raw=False):
    for attempt in range(5):
        try:
            request = urllib.request.Request(SERVER + path, headers={"User-Agent": "manuscript-provenance"})
            body = urllib.request.urlopen(request, timeout=90).read()
            return body.decode("utf8") if raw else json.loads(body)
        except Exception:
            time.sleep(4 * (attempt + 1))
    raise RuntimeError(path)


def operation(params):
    value = json.loads(params["operation"])
    mode = value["input_mode"]
    return dict(metric=value.get("selector"), input_mode=mode.get("selector"),
                verbose=value.get("verbose", value.get("verbose_output")),
                filter_regex=mode.get("filter_regex"), filter_suffix=mode.get("filter_suffix"), raw=value)


def main():
    records = []
    for replicate, history in HISTORIES.items():
        contents = get(f"/api/histories/{history}/contents?v=dev&keys=hid,name,id,deleted,history_content_type")
        for item in sorted(contents, key=lambda entry: entry["hid"]):
            if item["history_content_type"] != "dataset" or item["deleted"] or not item["name"].startswith("PhyKIT"):
                continue
            info = get(f"/api/datasets/{item['id']}?keys=creating_job,misc_blurb")
            job = get(f"/api/jobs/{info['creating_job']}?full=true")
            text = get(f"/api/datasets/{item['id']}/display?preview=true", raw=True)
            records.append(dict(replicate=replicate, history_id=history, hid=item["hid"], name=item["name"],
                                tool_id=job["tool_id"], tool_version=job.get("tool_version"), blurb=info.get("misc_blurb"),
                                operation=operation(job["params"]), output=text[:4000],
                                output_sha256=hashlib.sha256(text.encode("utf8")).hexdigest()))
    OUT.write_text(json.dumps(dict(server=SERVER, retrieved_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                   task="bix-28-q3", model="GPT-5.6 Sol", condition="Galaxy", histories=HISTORIES,
                                   records=records), indent=1) + "\n", encoding="utf8")
    print(OUT, len(records), "records")


if __name__ == "__main__":
    main()
