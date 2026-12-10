"""Build the results workbook from frozen exports; no network calls.

Run from any directory: python figures/result_table/make_table.py
Writes result_table.xlsx, source_data.csv, inputs.csv and verification.json beside this script.

Scoring follows analysis/site_data.py:
- BixBench: reviewed pass status, 150 runs per model and condition.
- CompBioBench: official submission scores (accuracy, mistakes); per-question diagnostic
  matches only where per-question grades are required (consistency, Galaxy solution).
- WorkflowBench (IWC long-chain): required outputs, equal task weighting; GPT-5.5 not evaluated.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import site_data as sd

MODELS = ["GPT-5.6 Sol", "GPT-5.6 Luna", "DeepSeek V4 Pro", "GPT-5.5"]
CONDITIONS = [("Custom code", sd.CUSTOM), ("Galaxy", sd.GALAXY)]
BENCH = ["Bix-Bench", "CompBio", "IWC-workflow"]
NE = "n.e."
FILES = {"BixBench": sd.SITE / "bixbench/data/results.json",
         "CompBioBench": sd.SITE / "compbiobench/data/paper_results.json",
         "WorkflowBench": sd.SITE / "iwc/long-chain/data/results.json",
         "CompBioBench UDT table": sd.SITE / "compbiobench/data/public_udt_usage.tsv",
         "Galaxy tool routes": ROOT / "data/galaxy_tool_routes/run_routes.csv"}
CATEGORIES = {"standard_only": "Only curated tools", "udt_and_standard": "Mix", "udt_only": "Only UDT",
              "no_analysis_jobs": "No analysis jobs"}
CATEGORY_ORDER = list(CATEGORIES.values())
ROUTE_BENCH = {"BixBench-Verified-50": "Bix-Bench", "CompBioBench": "CompBio", "IWC multi-step": "IWC-workflow"}


def routes():
    """Tool route of every Galaxy run, read from its Galaxy history (analysis/galaxy_tool_routes.py)."""
    frame = pd.read_csv(FILES["Galaxy tool routes"], keep_default_na=False)
    frame["benchmark"] = frame.benchmark.map(ROUTE_BENCH)
    frame["galaxy_solution"] = frame.route.map(CATEGORIES)
    assert frame.galaxy_solution.notna().all()
    return frame[["benchmark", "task", "model", "replicate", "galaxy_solution", "route_source"]]


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def runs():
    """One row per BixBench or CompBioBench question attempt, with grade and UDT classification."""
    rows = []
    bix = load(FILES["BixBench"])
    for item in bix["items"]:
        for experiment, conditions in item["results"].items():
            config = bix["experiments"][experiment]
            if config.get("superseded"):
                continue
            model = sd.BIX_MODEL[config["configuration"]["model"]]
            for condition, records in conditions.items():
                for r in records:
                    rows.append(dict(benchmark="Bix-Bench", task=item["item_id"], model=model,
                                     condition=sd.BIX_CONDITION[condition], replicate=int(r["replicate"]),
                                     correct=r["status"] == "pass", udt_mode=r.get("udt_mode") or "",
                                     grade="reviewed pass status"))
    comp = load(FILES["CompBioBench"])
    for question, item in comp["items"].items():
        for model_id, conditions in item["runs"].items():
            model = sd.CBB_MODEL[model_id]
            if model not in MODELS:
                continue
            for condition, records in conditions.items():
                for r in records:
                    rows.append(dict(benchmark="CompBio", task=question, model=model,
                                     condition=sd.CBB_CONDITION[condition], replicate=int(r["replicate_id"][1:]),
                                     correct=r["status"] == "match", udt_mode=r.get("udt_mode") or "",
                                     grade="diagnostic match (unofficial)"))
    frame = pd.DataFrame(rows).rename(columns={"udt_mode": "exported_udt_mode"})
    frame = frame.merge(routes().assign(condition=sd.GALAXY), on=["benchmark", "task", "model", "condition", "replicate"],
                        how="left", validate="one_to_one")
    galaxy = frame.condition.eq(sd.GALAXY)
    assert frame[galaxy].galaxy_solution.notna().all() and frame[~galaxy].galaxy_solution.isna().all()
    frame["galaxy_solution"] = frame.galaxy_solution.fillna("")
    frame["score"] = frame.correct.astype(float)
    return frame


def workflow_attempts(workflow):
    """IWC-workflow Galaxy runs with their route; score is the run's share of required outputs passed."""
    galaxy = workflow[workflow.condition.eq(sd.GALAXY)].rename(columns={"item": "task"}).drop(columns="benchmark")
    iwc = routes()
    frame = galaxy.merge(iwc[iwc.benchmark.eq("IWC-workflow")], on=["task", "model", "replicate"], how="left",
                         validate="one_to_one")
    assert len(frame) == 90 and frame.galaxy_solution.notna().all() and frame.benchmark.eq("IWC-workflow").all()
    return frame.assign(score=frame.acc, condition=sd.GALAXY)


def accuracy_table(condition, bix, official, workflow):
    rows = []
    for model in MODELS:
        b = 100 * bix[(bix.model == model) & (bix.condition == condition)].correct.mean()
        c = official[(official.model == model) & (official.condition == condition)].official_score.mean()
        w_runs = workflow[(workflow.model == model) & (workflow.condition == condition)]
        w = 100 * w_runs.groupby("item").acc.mean().mean() if len(w_runs) else np.nan
        rows.append([model, b, c, w])
    table = pd.DataFrame(rows, columns=["Model", *BENCH])
    pooled = table[BENCH].mean(skipna=True)
    table.loc[len(table)] = ["All models", *pooled]
    table["All benchmarks"] = table[BENCH].mean(axis=1, skipna=True)
    return table


def mistake_table(condition, bix, official, workflow):
    rows = []
    for model in MODELS:
        b = int((~bix[(bix.model == model) & (bix.condition == condition)].correct).sum())
        c = official[(official.model == model) & (official.condition == condition)]
        c = int((100 - c.official_score).sum())
        w_runs = workflow[(workflow.model == model) & (workflow.condition == condition)]
        w = int((w_runs.denominator - w_runs.passed).sum()) if len(w_runs) else np.nan
        rows.append([model, b, c, w])
    table = pd.DataFrame(rows, columns=["Model", *BENCH])
    table.loc[len(table)] = ["All models", *table[BENCH].sum(min_count=1)]
    table["All benchmarks"] = table[BENCH].sum(axis=1, min_count=1)
    return table


def consistency_table(condition, attempts, workflow):
    rows = []
    for model in MODELS:
        cells = [model]
        for bench, total in [("Bix-Bench", 50), ("CompBio", 100)]:
            block = attempts[(attempts.benchmark == bench) & (attempts.model == model) & (attempts.condition == condition)]
            counts = block.groupby("task").correct.sum()
            assert len(counts) == total and block.groupby("task").size().eq(3).all()
            cells.append(int(counts.eq(3).sum()))
        w_runs = workflow[(workflow.model == model) & (workflow.condition == condition)]
        if len(w_runs):
            full = w_runs.assign(full=w_runs.passed.eq(w_runs.denominator)).groupby("item").full.sum()
            assert len(full) == 10
            cells.append(int(full.eq(3).sum()))
        else:
            cells.append(np.nan)
        rows.append(cells)
    table = pd.DataFrame(rows, columns=["Model", *BENCH])
    table.loc[len(table)] = ["All models", *table[BENCH].sum(min_count=1)]
    return table


def solution_tables(attempts, bench):
    galaxy = attempts[(attempts.benchmark == bench) & (attempts.condition == sd.GALAXY)]
    counts, accuracy, run_level = [], [], []
    for model in [*MODELS, "All models"]:
        block = galaxy if model == "All models" else galaxy[galaxy.model == model]
        if not len(block):
            continue
        counts.append([model, *[int(block.galaxy_solution.eq(c).sum()) for c in CATEGORY_ORDER], len(block)])
        accuracy.append([model, *[100 * block[block.galaxy_solution.eq(c)].score.mean()
                                  if block.galaxy_solution.eq(c).any() else np.nan for c in CATEGORY_ORDER]])
        used = block.galaxy_solution.isin(["Mix", "Only UDT"])
        curated = block.galaxy_solution.eq("Only curated tools")
        run_level.append([model, int(used.sum()), 100 * block[used].score.mean() if used.any() else np.nan,
                          int(curated.sum()), 100 * block[curated].score.mean() if curated.any() else np.nan])
    return (pd.DataFrame(counts, columns=["Model", *CATEGORY_ORDER, "Galaxy runs"]),
            pd.DataFrame(accuracy, columns=["Model", *CATEGORY_ORDER]),
            pd.DataFrame(run_level, columns=["Model", "Runs using a UDT", "Accuracy, runs using a UDT (%)",
                                             "Runs with only curated tools", "Accuracy, runs with only curated tools (%)"]))


TITLE = Font(bold=True, size=12)
HEADER = Font(bold=True)
FILL = PatternFill("solid", fgColor="DDEBF7")
NOTE = Font(italic=True, size=9, color="555555")


def write_block(sheet, row, title, frame, percent=False, note=None):
    sheet.cell(row, 1, title).font = TITLE
    row += 1
    for column, name in enumerate(frame.columns, 1):
        cell = sheet.cell(row, column, name)
        cell.font, cell.fill = HEADER, FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for values in frame.itertuples(index=False):
        row += 1
        for column, value in enumerate(values, 1):
            if isinstance(value, float) and np.isnan(value):
                value = NE
            elif isinstance(value, (float, np.floating)) and not percent:
                value = int(value)
            cell = sheet.cell(row, column, value)
            if percent and isinstance(value, (float, np.floating)):
                cell.value = round(float(value), 1)
                cell.number_format = "0.0"
            if values[0] == "All models":
                cell.font = HEADER
    if note:
        row += 1
        sheet.cell(row, 1, note).font = NOTE
    return row + 3


SUMMARY = [
    ("Table summary", "Index of the tabs in this workbook with a brief description of each."),
    ("Overall accuracy", "Accuracy (%) by model and benchmark, Custom code (top) and Galaxy (bottom). Bix-Bench: % of 150 answers "
     "accepted; CompBio: mean official submission score of 3 submissions; IWC-workflow: % of required outputs passed with "
     "tasks weighted equally. All benchmarks: unweighted mean of available benchmarks. All models: mean of models. "
     "n.e. = GPT-5.5 not evaluated on IWC-workflow."),
    ("Overall mistakes", "Number of wrong answers by model and benchmark, Custom code (top) and Galaxy (bottom). Bix-Bench: "
     "rejected answers of 150; CompBio: official points lost (100 minus score, summed over 3 submissions) of 300; "
     "IWC-workflow: failed required outputs of 261. All benchmarks and All models: sums."),
    ("Overall consistency", "Number of tasks a model answered correctly in all 3 runs, Custom code (top) and Galaxy (bottom). "
     "Bix-Bench of 50 questions; CompBio of 100 questions using unofficial diagnostic matches (official per-question grades "
     "are not released); IWC-workflow of 10 tasks, where a run counts only if every required output passed. All models: sum."),
    ("Galaxy solution", "Galaxy runs by tool route (Only curated tools, Mix, Only UDT, No analysis jobs), read from the jobs "
     "in each run's Galaxy history on usegalaxy.org: a tool the usegalaxy.org toolbox resolves is curated, any other "
     "non-internal tool is a user-defined tool (UDT). With accuracy within each route and a run-level comparison of runs "
     "that used a UDT with runs that used only curated tools. CompBio accuracy uses unofficial diagnostic matches. "
     "Method and checks: data/galaxy_tool_routes/README.md."),
]


def main():
    attempts = runs()
    bix = attempts[attempts.benchmark == "Bix-Bench"]
    official = sd.compbiobench_replicates()
    official = official[official.model.isin(MODELS)]
    workflow = sd.iwc_multistep_runs()
    assert len(bix) == 1200 and attempts.benchmark.eq("CompBio").sum() == 2400 and len(official) == 24
    assert len(workflow) == 180 and set(workflow.model) == set(MODELS[:3])

    wb = Workbook()
    summary = wb.active
    summary.title = "Table summary"
    summary.append(["Tab name", "Brief description"])
    for cell in summary[1]:
        cell.font, cell.fill = HEADER, FILL
    for name, text in SUMMARY:
        summary.append([name, text])
    for row in summary.iter_rows(min_row=2):
        row[1].alignment = Alignment(wrap_text=True, vertical="top")
    summary.column_dimensions["A"].width, summary.column_dimensions["B"].width = 22, 120

    tables, checks = {}, {}
    for tab, builder, percent, note in [
            ("Overall accuracy", accuracy_table, True, "Values in %. n.e. = not evaluated."),
            ("Overall mistakes", mistake_table, False, "Denominators per model: Bix-Bench 150 answers; CompBio 300 official points; "
                                                        "IWC-workflow 261 required outputs. n.e. = not evaluated.")]:
        sheet = wb.create_sheet(tab)
        row = 1
        for label, condition in CONDITIONS:
            frame = builder(condition, bix, official, workflow)
            tables[(tab, label)] = frame
            row = write_block(sheet, row, f"{label} condition", frame, percent, note)
    sheet = wb.create_sheet("Overall consistency")
    row = 1
    for label, condition in CONDITIONS:
        frame = consistency_table(condition, attempts, workflow)
        tables[("Overall consistency", label)] = frame
        row = write_block(sheet, row, f"{label} condition", frame, False,
                          "Tasks correct in all 3 runs. Totals per model: Bix-Bench 50; CompBio 100 (diagnostic); "
                          "IWC-workflow 10. n.e. = not evaluated.")
    sheet = wb.create_sheet("Galaxy solution")
    row = 1
    solution = pd.concat([attempts, workflow_attempts(workflow)], ignore_index=True)
    notes = {"Bix-Bench": "Accuracy = % of answers accepted.",
             "CompBio": "Accuracy uses unofficial per-question diagnostic matches, not official scores.",
             "IWC-workflow": "Accuracy = mean % of required outputs passed per run. GPT-5.5 was not evaluated."}
    for bench, title in [("Bix-Bench", "BixBench-Verified-50"), ("CompBio", "CompBioBench"), ("IWC-workflow", "IWC-workflow")]:
        counts, accuracy, run_level = solution_tables(solution, bench)
        tables[("Galaxy solution", bench, "counts")] = counts
        tables[("Galaxy solution", bench, "accuracy")] = accuracy
        tables[("Galaxy solution", bench, "run level")] = run_level
        traced = solution[solution.benchmark.eq(bench) & solution.route_source.fillna("").str.startswith("trace")]
        note = ("Route read from each run's Galaxy history jobs." +
                (f" {len(traced)} run(s) without a usable history take the route from the run trace." if len(traced) else ""))
        row = write_block(sheet, row, f"{title}: Galaxy runs by tool route (count)", counts, False, note)
        row = write_block(sheet, row, f"{title}: accuracy by tool route (%)", accuracy, True,
                          notes[bench] + " n.e. = no runs in that route.")
        row = write_block(sheet, row, f"{title}: run-level accuracy, UDT used vs only curated tools (%)", run_level, True,
                          "Each Galaxy run counted once; Mix and Only UDT runs count as 'using a UDT'.")
    for ws in wb.worksheets[1:]:
        ws.column_dimensions["A"].width = 20
        for column in range(2, 8):
            ws.column_dimensions[get_column_letter(column)].width = 18
    wb.save(OUT / "result_table.xlsx")

    long = []
    for key, frame in tables.items():
        melted = frame.melt(id_vars="Model", var_name="column", value_name="value")
        melted.insert(0, "table", " | ".join(key))
        long.append(melted)
    pd.concat(long).to_csv(OUT / "source_data.csv", index=False, lineterminator="\n", float_format="%.6g")
    inputs = [*FILES.values(), Path(__file__), ROOT / "analysis/site_data.py"]
    pd.DataFrame([dict(path=p.relative_to(ROOT).as_posix(),
                       sha256=hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()) for p in inputs]
                 ).to_csv(OUT / "inputs.csv", index=False, lineterminator="\n")

    # Reconcile with the manuscript figure data and other frozen summaries.
    reference = pd.read_csv(ROOT / "figures/agent_workbench/fig1_performance/dataset/source_data.csv")
    bench_name = {"BixBench-Verified-50": "Bix-Bench", "CompBioBench": "CompBio", "WorkflowBench": "IWC-workflow"}
    for r in reference.itertuples():
        label = "Galaxy" if r.condition == sd.GALAXY else "Custom code"
        model = "All models" if r.model == "Pooled" else r.model
        frame = tables[("Overall accuracy", label)].set_index("Model")
        assert abs(frame.loc[model, bench_name[r.benchmark]] - r.score) < 1e-6, (r.benchmark, r.model, r.condition)
    repeat = pd.read_csv(ROOT / "data/outline_verification/replicate_diagnostics.csv")
    for label, condition in CONDITIONS:
        frame = tables[("Overall consistency", label)].set_index("Model")
        for bench, column in [("BixBench", "Bix-Bench"), ("CompBioBench", "CompBio")]:
            expected = int(repeat[(repeat.benchmark == bench) & (repeat.condition == condition)].passed_3.iloc[0])
            assert frame.loc["All models", column] == expected, (bench, label)
    for label, condition in CONDITIONS:
        mistakes = tables[("Overall mistakes", label)].set_index("Model")
        assert mistakes.loc["All models", "Bix-Bench"] == (~bix[bix.condition == condition].correct).sum()
    galaxy = solution[solution.condition == sd.GALAXY]
    positive = galaxy.galaxy_solution.isin(["Mix", "Only UDT"])
    route_check = json.loads((ROOT / "data/galaxy_tool_routes/validation.json").read_text(encoding="utf8"))
    expected = {ROUTE_BENCH[b]: n for b, n in route_check["runs_with_udt"].items()}
    assert galaxy[positive].groupby("benchmark").size().reindex(list(expected), fill_value=0).to_dict() == expected
    assert galaxy.groupby("benchmark").size().to_dict() == {"Bix-Bench": 600, "CompBio": 1200, "IWC-workflow": 90}
    # The exported labels are unchanged; they are kept beside the history routes for comparison.
    udt = pd.read_csv(FILES["CompBioBench UDT table"], sep="\t", keep_default_na=False)
    assert len(udt) == 1200 and sorted(udt.udt_mode.value_counts().tolist()) == sorted(
        galaxy[galaxy.benchmark == "CompBio"].exported_udt_mode.value_counts().tolist())
    checks = dict(reconciled_with="figures/agent_workbench/fig1_performance/dataset/source_data.csv; "
                                  "data/outline_verification/replicate_diagnostics.csv; compbiobench public_udt_usage.tsv; "
                                  "data/galaxy_tool_routes/validation.json",
                  udt_positive_runs=expected, galaxy_route_source="data/galaxy_tool_routes/run_routes.csv",
                  tool="Cortex Code", model="claude-opus-5-5",
                  revisions=[dict(change="Galaxy solution tab reads tool routes from Galaxy history jobs, adds IWC-workflow",
                                  tool="Claude Code", model="claude-opus-5-5", date="2026-12-10")])
    (OUT / "verification.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf8")
    for key, frame in tables.items():
        print(" | ".join(key))
        print(frame.round(2).to_string(index=False), "\n")
    print("PASS: all reconciliation checks")


if __name__ == "__main__":
    main()
