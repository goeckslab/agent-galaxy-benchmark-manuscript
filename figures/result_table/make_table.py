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
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import site_data as sd

MODELS = ["GPT-5.6 Sol", "GPT-5.6 Luna", "DeepSeek V4 Pro", "GPT-5.5"]
CONDITIONS = [("Custom code", sd.CUSTOM), ("Galaxy", sd.GALAXY)]
BENCH = ["Bix-Bench", "CompBio", "IWC-workflow"]
NE = "n.e."
# Same bootstrap settings as analysis/verify_outline_claims.py.
DRAWS, SEED = 200_000, 20261028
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


def submission_scores(bix, official, workflow):
    """One accuracy per completed benchmark run (model, condition, replicate), like a CompBio submission.

    Bix-Bench: % of the 50 answers accepted in that run; CompBio: the official submission score;
    IWC-workflow: % of required outputs passed in that run, averaged over the 10 tasks with equal weight.
    """
    rows = [dict(benchmark="Bix-Bench", model=m, condition=c, replicate=r, score=100 * b.correct.mean())
            for (m, c, r), b in bix.groupby(["model", "condition", "replicate"])]
    rows += [dict(benchmark="CompBio", model=r.model, condition=r.condition, replicate=int(r.replicate),
                  score=float(r.official_score)) for r in official.itertuples()]
    rows += [dict(benchmark="IWC-workflow", model=m, condition=c, replicate=r, score=100 * b.groupby("item").acc.mean().mean())
             for (m, c, r), b in workflow.groupby(["model", "condition", "replicate"])]
    scores = pd.DataFrame(rows)
    assert scores.groupby(["benchmark", "model", "condition"]).size().eq(3).all()
    return scores


def submission_bootstrap(scores, model=None, condition=None, rng=None):
    """Percentile bootstrap over the 3 runs of each model and condition, models weighted equally.

    Returns (lower, upper) for one condition's score, or for Galaxy - Custom code when condition is None. The draw
    order matches analysis/verify_outline_claims.submission_interval so the CompBio difference reconciles exactly.
    """
    rng = np.random.default_rng(SEED) if rng is None else rng
    models = sorted(scores.model.unique()) if model is None else [model]
    boot = np.zeros(DRAWS)
    for cond, sign in ([(condition, 1)] if condition else [(sd.GALAXY, 1), (sd.CUSTOM, -1)]):
        for name in models:
            values = scores[(scores.model == name) & (scores.condition == cond)].score.to_numpy(float)
            boot += sign * values[rng.integers(3, size=(DRAWS, 3))].mean(1) / len(models)
    return np.quantile(boot, [.025, .975])


def per_run_tables(scores):
    """Mean accuracy over the 3 completed runs with 95% interval, per condition and for the difference."""
    shown, values = {}, {}
    for label, condition in [*CONDITIONS, ("Galaxy - Custom code", None)]:
        display, numeric = [], []
        for model in [*MODELS, "All models"]:
            d_row, n_row = {"Model": model}, {"Model": model}
            for bench in BENCH:
                block = scores[scores.benchmark == bench]
                if model != "All models":
                    block = block[block.model == model]
                if block.empty:
                    d_row[bench] = NE
                    n_row.update({f"{bench}: mean": np.nan, f"{bench}: lower": np.nan, f"{bench}: upper": np.nan})
                    continue
                means = block.groupby(["model", "condition"]).score.mean().unstack("condition").mean()
                mean = means[condition] if condition else means[sd.GALAXY] - means[sd.CUSTOM]
                low, high = submission_bootstrap(block, None if model == "All models" else model, condition)
                d_row[bench] = f"{mean:+.1f} ({low:+.1f} to {high:+.1f})" if condition is None else \
                    f"{mean:.1f} ({low:.1f}-{high:.1f})"
                n_row.update({f"{bench}: mean": mean, f"{bench}: lower": low, f"{bench}: upper": high})
            display.append(d_row)
            numeric.append(n_row)
        shown[label], values[label] = pd.DataFrame(display), pd.DataFrame(numeric)
    return shown, values


def task_difference_intervals(bix, workflow):
    """Galaxy - Custom code intervals from resampling tasks, as in the manuscript.

    Uses analysis/verify_outline_claims.interval. Bix-Bench resamples the 33 data capsules with one generator shared
    across models in the manuscript's order, so every Bix-Bench value equals data/outline_verification/performance.csv.
    IWC-workflow resamples its 10 tasks with a fresh generator per model; the pooled value equals performance.csv.
    """
    import verify_outline_claims as voc
    clusters = pd.read_csv(ROOT / "figures/agent_workbench/sources/bixbench_task_clusters.csv").set_index("task_id").cluster
    result = {}
    rng = np.random.default_rng(SEED)
    for model in [*sd.MODELS, "All models"]:
        block = bix if model == "All models" else bix[bix.model == model]
        task = block.pivot_table(index="task", columns="condition", values="correct", aggfunc="mean") * 100
        diff = task[sd.GALAXY] - task[sd.CUSTOM]
        result[("Bix-Bench", model)] = (diff.mean(), *voc.interval(diff, clusters.loc[task.index], rng))
    for model in [*MODELS[:3], "All models"]:
        block = workflow if model == "All models" else workflow[workflow.model == model]
        task = block.pivot_table(index="item", columns="condition", values="acc", aggfunc="mean") * 100
        diff = task[sd.GALAXY] - task[sd.CUSTOM]
        result[("IWC-workflow", model)] = (diff.mean(), *voc.interval(diff))
    return result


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
    """Wrong-answer counts and their denominators (answers, official points, required outputs)."""
    rows, totals = [], []
    for model in MODELS:
        answers = bix[(bix.model == model) & (bix.condition == condition)]
        b = int((~answers.correct).sum())
        c = official[(official.model == model) & (official.condition == condition)]
        c_total = 100 * len(c)
        c = int((100 - c.official_score).sum())
        w_runs = workflow[(workflow.model == model) & (workflow.condition == condition)]
        w = int((w_runs.denominator - w_runs.passed).sum()) if len(w_runs) else np.nan
        w_total = int(w_runs.denominator.sum()) if len(w_runs) else np.nan
        rows.append([model, b, c, w])
        totals.append([model, len(answers), c_total, w_total])
    table = pd.DataFrame(rows, columns=["Model", *BENCH])
    denominator = pd.DataFrame(totals, columns=["Model", *BENCH])
    for frame in (table, denominator):
        frame.loc[len(frame)] = ["All models", *frame[BENCH].sum(min_count=1)]
        frame["All benchmarks"] = frame[BENCH].sum(axis=1, min_count=1)
    return table, denominator


def with_percentage(counts, denominator):
    """Display 'count (x.x%)', percentage of the matching denominator."""
    shown = counts.copy().astype(object)
    for column in counts.columns[1:]:
        shown[column] = [NE if np.isnan(n) else f"{int(n)} ({100 * n / d:.1f}%)"
                         for n, d in zip(counts[column].astype(float), denominator[column].astype(float))]
    return shown


def workflow_outputs():
    """One row per WorkflowBench required output and run, from the frozen long-chain export."""
    data = load(FILES["WorkflowBench"])
    assert not data["held_reruns"]
    rows = []
    for task in data["items"]:
        for run in task["runs"]:
            assert run["status"] == "scored"
            for index, result in enumerate(run["score"]["results"]):
                rows.append(dict(task=f"{task['id']}:{index + 1}", model=sd.LC_MODEL[run["model"]],
                                 condition=sd.LC_CONDITION[run["condition"]], replicate=int(run["replicate"]),
                                 correct=bool(result["passed"])))
    return pd.DataFrame(rows)


def repeat_table(condition, attempts, outputs):
    """For each benchmark, count task-model groups by correct runs out of 3 ('n (x.x%)' of that model's groups)."""
    sources = {"Bix-Bench": attempts[attempts.benchmark == "Bix-Bench"],
               "CompBio": attempts[attempts.benchmark == "CompBio"], "IWC-workflow": outputs}
    counts, shares = [], []
    for model in [*MODELS, "All models"]:
        count_row, share_row = {"Model": model}, {"Model": model}
        for bench, frame in sources.items():
            block = frame[frame.condition == condition]
            if model != "All models":
                block = block[block.model == model]
            groups = block.groupby(["model", "task"]).correct.agg(["sum", "size"])
            assert groups["size"].eq(3).all()
            for k in range(4):
                column = f"{bench}: {k} of 3"
                n = int(groups["sum"].eq(k).sum()) if len(groups) else np.nan
                count_row[column] = n
                share_row[column] = 100 * n / len(groups) if len(groups) else np.nan
        counts.append(count_row)
        shares.append(share_row)
    counts, shares = pd.DataFrame(counts), pd.DataFrame(shares)
    shown = counts.copy().astype(object)
    for column in counts.columns[1:]:
        shown[column] = [NE if np.isnan(float(n)) else f"{int(n)} ({p:.1f}%)" for n, p in zip(counts[column], shares[column])]
    return counts, shares, shown


def condition_table(attempts, outputs):
    """Per task-model pair, compare correct runs out of 3 between Galaxy and Custom code."""
    sources = {"Bix-Bench": attempts[attempts.benchmark == "Bix-Bench"],
               "CompBio": attempts[attempts.benchmark == "CompBio"], "IWC-workflow": outputs}
    outcomes = ["Galaxy more", "Custom code more", "Tie", "Neither correct"]
    counts, shares = [], []
    for model in [*MODELS, "All models"]:
        count_row, share_row = {"Model": model}, {"Model": model}
        for bench, frame in sources.items():
            block = frame if model == "All models" else frame[frame.model == model]
            correct = block.groupby(["model", "task", "condition"]).correct.sum().unstack("condition")
            for outcome in outcomes:
                column = f"{bench}: {outcome}"
                if not len(correct):
                    count_row[column] = share_row[column] = np.nan
                    continue
                galaxy, custom = correct[sd.GALAXY], correct[sd.CUSTOM]
                mask = {"Galaxy more": galaxy > custom, "Custom code more": custom > galaxy,
                        "Tie": (galaxy == custom) & (galaxy > 0), "Neither correct": (galaxy == 0) & (custom == 0)}[outcome]
                count_row[column] = int(mask.sum())
                share_row[column] = 100 * mask.mean()
        counts.append(count_row)
        shares.append(share_row)
    counts, shares = pd.DataFrame(counts), pd.DataFrame(shares)
    shown = counts.copy().astype(object)
    for column in counts.columns[1:]:
        shown[column] = [NE if np.isnan(float(n)) else f"{int(n)} ({p:.1f}%)" for n, p in zip(counts[column], shares[column])]
    return counts, shares, shown


def grading_tables(attempts, official):
    """Reconcile CompBio official submission scores with per-question exact-match diagnostics.

    No per-question official grades exist, so nothing is regraded: the tables only show where the two sources agree.
    """
    diagnostic = attempts[attempts.benchmark == "CompBio"].groupby(["model", "condition", "replicate"]).correct.sum()
    per = official.set_index(["model", "condition", "replicate"]).official_score.to_frame()
    per["diagnostic"] = diagnostic.reindex(per.index)
    assert per.notna().all().all()
    per["difference"] = per.diagnostic - per.official_score
    per = per.reset_index()
    per["condition"] = per.condition.map({sd.GALAXY: "Galaxy", sd.CUSTOM: "Custom code"})
    order = {m: i for i, m in enumerate(MODELS)}
    per = per.sort_values(["model", "condition", "replicate"], key=lambda s: s.map(order) if s.name == "model" else s)
    submissions = per.rename(columns={"model": "Model", "condition": "Condition", "replicate": "Run",
                                      "official_score": "Official score", "diagnostic": "Diagnostic matches",
                                      "difference": "Diagnostic - official"})
    rows = []
    for model in [*MODELS, "All models"]:
        block = per if model == "All models" else per[per.model == model]
        means = block.groupby("condition")[["official_score", "diagnostic"]].mean()
        official_gap = means.loc["Galaxy", "official_score"] - means.loc["Custom code", "official_score"]
        diagnostic_gap = means.loc["Galaxy", "diagnostic"] - means.loc["Custom code", "diagnostic"]
        lead = lambda gap: "Galaxy" if gap > 0 else "Custom code" if gap < 0 else "Tie"
        rows.append([model, means.loc["Custom code", "official_score"], means.loc["Custom code", "diagnostic"],
                     means.loc["Galaxy", "official_score"], means.loc["Galaxy", "diagnostic"],
                     official_gap, diagnostic_gap, lead(official_gap), lead(diagnostic_gap),
                     "yes" if lead(official_gap) == lead(diagnostic_gap) else "NO"])
    models = pd.DataFrame(rows, columns=["Model", "Custom code: official", "Custom code: diagnostic", "Galaxy: official",
                                         "Galaxy: diagnostic", "Galaxy - Custom code: official",
                                         "Galaxy - Custom code: diagnostic", "Higher (official)", "Higher (diagnostic)",
                                         "Same direction"])
    # Questions whose reference may be unreliable or where exact matching may be stricter than the official grader.
    comp = load(FILES["CompBioBench"])
    flagged = []
    for position, (question, item) in enumerate(comp["items"].items(), 1):
        records = [r for model_id, conditions in item["runs"].items() if sd.CBB_MODEL[model_id] in MODELS
                   for records in conditions.values() for r in records]
        matches = sum(r["status"] == "match" for r in records)
        near = 0
        for r in records:
            try:
                answer, reference = float(str(r["answer"]).strip()), float(str(item["reference"]).strip())
            except (TypeError, ValueError):
                continue
            near += r["status"] != "match" and reference != 0 and abs(answer - reference) / abs(reference) <= .01
        if matches <= 1 or near:
            flagged.append([f"C{position:03d}", question, len(records), matches, near])
    questions = pd.DataFrame(flagged, columns=["Alias", "Question", "Runs", "Diagnostic matches",
                                               "Mismatches within 1% of reference"])
    return submissions, models, questions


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
TAB_ORDER = ["Table summary", "Overview accuracy", "Accuracy per completed run", "Correct runs out of 3", "Task consistency",
             "Overview mistakes", "Galaxy solution", "CompBio grading"]
HEADER = Font(bold=True)
FILL = PatternFill("solid", fgColor="DDEBF7")
NOTE = Font(italic=True, size=9, color="555555")
THIN = Side(style="thin")


def explain(sheet, text, width=6):
    """Row 1: 'Table <n> - <tab name>'; row 2: the tab's explanation, once, above all tables."""
    number = sheet.parent.worksheets.index(sheet)
    sheet.cell(1, 1, f"Table {number} - {sheet.title}").font = Font(bold=True, size=14)
    sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=width)
    cell = sheet.cell(2, 1, text)
    cell.font = NOTE
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    sheet.row_dimensions[2].height = 15 * (1 + len(text) // 110)
    return 4


def write_block(sheet, row, title, frame, percent=False, start=1, groups=None):
    """Write a titled table with its top-left cell at (row, start); returns the next free row.

    groups: optional [(label, number of columns), ...] written as a merged header row above the column headers,
    starting at the second column.
    """
    sheet.cell(row, start, title).font = TITLE
    row += 1
    if groups:
        column = start + 1
        for label, width in groups:
            sheet.merge_cells(start_row=row, start_column=column, end_row=row, end_column=column + width - 1)
            cell = sheet.cell(row, column, label)
            cell.font = Font(bold=True, size=16)
            cell.alignment = Alignment(horizontal="center")
            for offset in range(width):
                sheet.cell(row, column + offset).border = Border(
                    left=THIN if offset == 0 else None, right=THIN if offset == width - 1 else None, top=THIN, bottom=THIN)
            column += width
        sheet.row_dimensions[row].height = 21
        row += 1
    for offset, name in enumerate(frame.columns):
        cell = sheet.cell(row, start + offset, name)
        cell.font, cell.fill = HEADER, FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center" if offset else None)
    for values in frame.itertuples(index=False):
        row += 1
        for offset, value in enumerate(values):
            if isinstance(value, float) and np.isnan(value):
                value = NE
            elif isinstance(value, (float, np.floating)) and not percent:
                value = int(value)
            cell = sheet.cell(row, start + offset, value)
            if offset:
                cell.alignment = Alignment(horizontal="center")
            if percent and isinstance(value, (float, np.floating)):
                cell.value = round(float(value), 1)
                cell.number_format = "0.0"
            if values[0] == "All models":
                cell.font = HEADER
    return row + 3


SUMMARY = [
    ("Table summary", "Index of the tabs in this workbook with a brief description of each."),
    ("Overview accuracy", "Accuracy (%) by model and benchmark, Custom code (top) and Galaxy (bottom). Bix-Bench: % of 150 answers "
     "accepted; CompBio: mean official submission score of 3 submissions; IWC-workflow: % of required outputs passed with "
     "tasks weighted equally. All benchmarks: unweighted mean of available benchmarks. All models: mean of models. "
     "n.e. = GPT-5.5 not evaluated on IWC-workflow."),
    ("Overview mistakes", "Number of wrong answers by model and benchmark, Custom code (top) and Galaxy (bottom). Bix-Bench: "
     "rejected answers of 150; CompBio: official points lost (100 minus score, summed over 3 submissions) of 300; "
     "IWC-workflow: failed required outputs of 261. All benchmarks and All models: sums."),
    ("Galaxy solution", "Run-level comparison of Galaxy runs that used a user-defined tool (UDT; Mix or Only UDT) with runs "
     "that used only curated tools, one table per benchmark: number of runs with accuracy in parentheses. Routes are read "
     "from the jobs in each run's Galaxy history on usegalaxy.org: a tool the usegalaxy.org toolbox resolves is curated, any "
     "other non-internal tool is a UDT. CompBio accuracy uses unofficial diagnostic matches. "
     "Method and checks: data/galaxy_tool_routes/README.md."),
    ("Correct runs out of 3", "Task-model combinations by the number of their 3 runs that were correct (0, 1, 2 or 3), "
     "by benchmark, Custom code (top) and Galaxy (bottom), with percentages. Bix-Bench and CompBio count questions "
     "(CompBio: unofficial diagnostic matches); IWC-workflow counts required outputs."),
    ("Task consistency", "Task-model pairs by which condition had more correct runs out of 3 (Galaxy more, Custom "
     "code more, Tie, Neither correct), by model and benchmark, with percentages. Same units as Correct runs out of 3."),
    ("Accuracy per completed run", "Accuracy with each of the 3 runs of a benchmark treated as one completed "
     "submission, like CompBioBench: mean of the 3 run scores with a 95% bootstrap interval over runs, per condition and for "
     "Galaxy - Custom code, plus each run's score. Intervals cover run-to-run variation only."),
    ("CompBio grading", "Reconciliation of CompBioBench official submission scores with the unofficial per-question "
     "exact-match diagnostic used by per-question views: per submission, per model and condition (including whether the "
     "two sources agree on which condition is higher), and questions where the diagnostic reference may be unreliable."),
]


def main():
    attempts = runs()
    bix = attempts[attempts.benchmark == "Bix-Bench"]
    official = sd.compbiobench_replicates()
    official = official[official.model.isin(MODELS)]
    workflow = sd.iwc_multistep_runs()
    assert len(bix) == 1200 and attempts.benchmark.eq("CompBio").sum() == 2400 and len(official) == 24
    assert len(workflow) == 180 and set(workflow.model) == set(MODELS[:3])
    submissions, grading, flagged = grading_tables(attempts, official)
    differing = int(submissions["Diagnostic - official"].ne(0).sum())
    span = f"{int(submissions['Diagnostic - official'].min()):+d} to {int(submissions['Diagnostic - official'].max()):+d}"
    disagree = ", ".join(grading[(grading.Model != "All models") & grading["Same direction"].eq("NO")].Model)
    diagnostic_caveat = (f" CompBio diagnostic matches differ from the official scores in {differing} of {len(submissions)} "
                         f"submissions ({span} points; see the CompBio grading tab) and are not used to compare conditions.")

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
            ("Overview accuracy", accuracy_table, True,
             "Accuracy in %, Custom code (top) and Galaxy (bottom). Bix-Bench: % of 150 answers accepted; CompBio: mean "
             "official submission score of 3 submissions; IWC-workflow: % of required outputs passed, tasks weighted equally. "
             "All benchmarks: unweighted mean of the available benchmarks. All models: mean of models. "
             "n.e. = not evaluated (GPT-5.5 was not run on IWC-workflow)."),
            ("Overview mistakes", mistake_table, False,
             "Number of wrong answers, Custom code (top) and Galaxy (bottom), with the percentage of the denominator in "
             "parentheses. Denominators per model: Bix-Bench 150 answers; CompBio 300 official points (100 minus score, "
             "summed over 3 submissions); IWC-workflow 261 required outputs. All models: sums over models. All benchmarks: "
             "sum of counts in these different units, and its percentage is of the summed denominators. n.e. = not evaluated.")]:
        sheet = wb.create_sheet(tab)
        row = explain(sheet, note, 5)
        for label, condition in CONDITIONS:
            frame = builder(condition, bix, official, workflow)
            if tab == "Overview mistakes":
                frame, denominator = frame
                percentage = frame.copy()
                percentage[percentage.columns[1:]] = 100 * frame[frame.columns[1:]] / denominator[denominator.columns[1:]]
                tables[(tab, label, "percent")] = percentage
                tables[(tab, label)] = frame
                row = write_block(sheet, row, f"{label} condition", with_percentage(frame, denominator), percent)
                continue
            tables[(tab, label)] = frame
            row = write_block(sheet, row, f"{label} condition", frame, percent)
    sheet = wb.create_sheet("Galaxy solution")
    solution = pd.concat([attempts, workflow_attempts(workflow)], ignore_index=True)
    traced = {bench: int((solution.benchmark.eq(bench) & solution.route_source.fillna("").str.startswith("trace")).sum())
              for bench in BENCH}
    fallback = "; ".join(f"{bench} {count}" for bench, count in traced.items() if count)
    source_note = ("Routes are read from each run's Galaxy history jobs" +
                   (f"; runs without a usable history take the route from the run trace ({fallback})" if fallback else "") +
                   ". Accuracy: Bix-Bench = % of answers accepted; CompBio = unofficial per-question diagnostic matches, not "
                   "official scores; IWC-workflow = mean % of required outputs passed per run (GPT-5.5 was not evaluated).")
    row = explain(sheet,
                  "Run-level comparison of Galaxy runs that used a user-defined tool (UDT) with runs that used only curated "
                  "tools, one table per benchmark. Each cell shows the number of runs with their accuracy (%) in parentheses; "
                  "each Galaxy run is counted once, and Mix or Only UDT runs count as 'using a UDT'. " + source_note +
                  " n.e. = no runs in that group." + diagnostic_caveat, 3)
    benches = [("Bix-Bench", "BixBench-Verified-50"), ("CompBio", "CompBioBench"), ("IWC-workflow", "IWC-workflow")]
    accuracies = {}
    for bench, title in benches:
        counts, accuracy, run_level = solution_tables(solution, bench)
        tables[("Galaxy solution", bench, "counts")] = counts
        tables[("Accuracy by tool route", bench)] = accuracy
        tables[("Galaxy solution", bench, "run level")] = run_level
        accuracies[bench] = accuracy
        shown = pd.DataFrame({"Model": run_level.Model})
        for label, runs_column, accuracy_column in [
                ("Runs using a UDT (accuracy %)", "Runs using a UDT", "Accuracy, runs using a UDT (%)"),
                ("Runs with only curated tools (accuracy %)", "Runs with only curated tools",
                 "Accuracy, runs with only curated tools (%)")]:
            shown[label] = [f"{int(n)} ({NE if np.isnan(a) else f'{a:.1f}%'})"
                            for n, a in zip(run_level[runs_column], run_level[accuracy_column].astype(float))]
        row = write_block(sheet, row, f"{title}: run-level accuracy, UDT used vs only curated tools", shown, False)
    sheet = wb.create_sheet("Accuracy per completed run")
    run_scores = submission_scores(bix, official, workflow)
    row = explain(sheet,
                  "Each of the 3 runs of a benchmark is treated as one completed submission, as CompBioBench already is, and "
                  "scored once: Bix-Bench = % of its 50 answers accepted; CompBio = the official submission score; "
                  "IWC-workflow = % of required outputs passed, averaged over the 10 tasks with equal weight. Cells give the "
                  "mean of the 3 runs with a 95% percentile bootstrap interval (200,000 draws, seed 20261028) from resampling "
                  "the 3 runs of each model and condition; All models weights models equally. Runs are not paired between "
                  "conditions. These intervals reflect run-to-run variation on the same questions or tasks, not the choice of "
                  "questions, so they are narrower than, and not comparable with, the task-resampling intervals in the "
                  "manuscript; with 3 runs each (10 distinct resamples per model and condition) the per-model intervals are "
                  "rough. n.e. = not evaluated (GPT-5.5 was not run on IWC-workflow).", 4)
    shown, values = per_run_tables(run_scores)
    for label, frame in shown.items():
        title = ("Difference, Galaxy - Custom code (points)" if label.startswith("Galaxy -")
                 else f"{label} condition: mean accuracy over 3 runs (%)")
        tables[("Accuracy per completed run", label)] = values[label]
        row = write_block(sheet, row, title, frame, False)
    runs_wide = run_scores.assign(condition=run_scores.condition.map({sd.GALAXY: "Galaxy", sd.CUSTOM: "Custom code"}))
    runs_wide = runs_wide.pivot_table(index=["model", "condition"], columns=["benchmark", "replicate"], values="score")
    runs_wide.columns = [f"{bench}: run {replicate}" for bench, replicate in runs_wide.columns]
    runs_wide = runs_wide.reset_index()
    runs_wide.insert(0, "Model", runs_wide.pop("model") + " | " + runs_wide.pop("condition"))
    runs_wide = runs_wide.set_index("Model").reindex(
        [f"{m} | {c}" for m in MODELS for c in ("Custom code", "Galaxy")]).reset_index()
    tables[("Accuracy per completed run", "runs")] = runs_wide
    row = write_block(sheet, row, "Accuracy of each completed run (%)", runs_wide, True)
    # Side by side: the same Galaxy - Custom code difference with its run-resampling and task-resampling intervals.
    task_ci = task_difference_intervals(bix, workflow)
    run_ci = values["Galaxy - Custom code"].set_index("Model")
    fmt = lambda d, lo, hi: f"{d:+.1f} ({lo:+.1f} to {hi:+.1f})"
    compare, compare_values = [], []
    for model in [*MODELS, "All models"]:
        shown_row, value_row = {"Model": model}, {"Model": model}
        for bench in BENCH:
            d, lo, hi = run_ci.loc[model, [f"{bench}: mean", f"{bench}: lower", f"{bench}: upper"]]
            shown_row[f"{bench}: runs"] = NE if np.isnan(d) else fmt(d, lo, hi)
            value_row.update({f"{bench}: runs lower": lo, f"{bench}: runs upper": hi})
            if bench == "CompBio":
                shown_row[f"{bench}: tasks"] = "n.a."
                value_row.update({f"{bench}: tasks lower": np.nan, f"{bench}: tasks upper": np.nan})
            elif (bench, model) in task_ci:
                td, tlo, thi = task_ci[(bench, model)]
                assert abs(td - d) < 1e-9, (bench, model)
                shown_row[f"{bench}: tasks"] = fmt(d, tlo, thi)
                value_row.update({f"{bench}: tasks lower": tlo, f"{bench}: tasks upper": thi})
            else:
                shown_row[f"{bench}: tasks"] = NE
                value_row.update({f"{bench}: tasks lower": np.nan, f"{bench}: tasks upper": np.nan})
        compare.append(shown_row)
        compare_values.append(value_row)
    compare = pd.DataFrame(compare)
    tables[("Accuracy per completed run", "interval comparison")] = pd.DataFrame(compare_values)
    compare.columns = ["Model", *["Resampling runs" if c.endswith(": runs") else "Resampling tasks" for c in compare.columns[1:]]]
    row = write_block(sheet, row, "Difference, Galaxy - Custom code: interval from resampling the 3 runs vs from resampling "
                                  "tasks (manuscript)", compare, False, groups=[(bench, 2) for bench in BENCH])
    sheet.cell(row - 2, 1, "n.a. = not possible: CompBio has no per-question official grades, so tasks cannot be "
                           "resampled. Bix-Bench resamples 33 data capsules; IWC-workflow resamples its 10 tasks.").font = NOTE
    sheet = wb.create_sheet("Correct runs out of 3")
    row = explain(sheet,
                  "Number of task-model combinations by how many of their 3 runs were correct (0, 1, 2 or 3), Custom code "
                  "(top) and Galaxy (bottom), with the percentage of that model's combinations in parentheses. Units: "
                  "Bix-Bench 50 questions per model (reviewed pass status); CompBio 100 questions per model (unofficial "
                  "diagnostic matches); IWC-workflow 87 required outputs per model, each counted as correct or not in each "
                  "run. All models: sum over models. n.e. = not evaluated (GPT-5.5 was not run on IWC-workflow)." + diagnostic_caveat, 13)
    outputs = workflow_outputs()
    groups = [(bench, 4) for bench in BENCH]
    group_row = row + 1
    for label, condition in CONDITIONS:
        counts, shares, shown = repeat_table(condition, attempts, outputs)
        tables[("Correct runs out of 3", label)] = counts
        tables[("Correct runs out of 3", label, "percent")] = shares
        # The benchmark name sits once in the merged group row above the top table; columns read "k of 3".
        shown.columns = ["Model", *[column.split(": ", 1)[1] for column in shown.columns[1:]]]
        row = write_block(sheet, row, f"{label} condition", shown, False,
                          groups=groups if condition == CONDITIONS[0][1] else None)
    # Thin lines frame each benchmark from its group header down to the last row of the bottom table.
    last_row = row - 3
    for index in range(len(BENCH)):
        first, last = 2 + 4 * index, 5 + 4 * index
        for r in range(group_row + 1, last_row + 1):
            for column in (first, last):
                cell = sheet.cell(r, column)
                cell.border = Border(left=THIN if column == first else None, right=THIN if column == last else None,
                                     bottom=THIN if r == last_row else None)
        for column in range(first + 1, last):
            sheet.cell(last_row, column).border = Border(bottom=THIN)
    sheet = wb.create_sheet("Task consistency")
    row = explain(sheet,
                  "For each task and model, the number of correct runs out of 3 with Galaxy is compared with Custom code: "
                  "Galaxy more, Custom code more, Tie (equal and at least one correct) or Neither correct (no correct run in "
                  "either condition). Cells give the number of task-model pairs with the percentage of that model's pairs in "
                  "parentheses. Units: Bix-Bench 50 questions per model; CompBio 100 questions per model (unofficial "
                  "diagnostic matches); IWC-workflow 87 required outputs per model. All models: sum over models. "
                  "n.e. = not evaluated (GPT-5.5 was not run on IWC-workflow)." + diagnostic_caveat, 5)
    counts, shares, shown = condition_table(attempts, outputs)
    tables[("Task consistency",)] = counts
    tables[("Task consistency", "percent")] = shares
    for bench, title in [("Bix-Bench", "BixBench-Verified-50"), ("CompBio", "CompBioBench"), ("IWC-workflow", "IWC-workflow")]:
        columns = [c for c in shown.columns if c.startswith(f"{bench}: ")]
        part = shown[["Model", *columns]].rename(columns={c: c.split(": ", 1)[1] for c in columns})
        row = write_block(sheet, row, f"{title}: task-model pairs by which condition had more correct runs", part, False)
    sheet = wb.create_sheet("CompBio grading")
    row = explain(sheet,
                  "CompBioBench publishes only an official score per 100-answer submission; per-question official grades are "
                  "not released. Per-question views (Correct runs out of 3, Task consistency, Galaxy solution; the circos plot omits CompBio) "
                  "therefore use an unofficial diagnostic: an exact, case-insensitive text match between the answer and a "
                  "reconstructed reference. The diagnostic count differs from the official score in "
                  f"{differing} of {len(submissions)} submissions ({span} points), and the Galaxy - Custom code direction "
                  f"differs between the two sources for {disagree or 'no model'}. Official scores are used for all CompBio "
                  "accuracy and condition comparisons; diagnostic matches only show patterns across questions and runs. "
                  "The last table lists questions with at most one diagnostic match in 24 runs, or numeric answers within 1% "
                  "of the reference that exact matching rejects, as possible reference or tolerance problems; they are not "
                  "regraded.", 10)
    row = write_block(sheet, row, "Per submission: official score vs diagnostic matches (of 100)", submissions, False)
    row = write_block(sheet, row, "Per model and condition: means, and which condition is higher under each source",
                      grading, True)
    row = write_block(sheet, row, "Questions where the diagnostic reference may be unreliable", flagged, False)
    tables[("CompBio grading", "per submission")] = submissions.rename(columns={"Model": "model"}).assign(
        Model=lambda f: f.model + " | " + f.Condition + " | run " + f.Run.astype(str)).drop(columns=["model", "Condition", "Run"])
    tables[("CompBio grading", "per model")] = grading
    tables[("CompBio grading", "questions")] = flagged.rename(columns={"Alias": "Model"})
    for ws in wb.worksheets[1:]:
        ws.column_dimensions["A"].width = 20
        for column in range(2, 8):
            ws.column_dimensions[get_column_letter(column)].width = 18
    wb["Galaxy solution"].column_dimensions["B"].width = wb["Galaxy solution"].column_dimensions["C"].width = 30
    for sheet in (wb["Correct runs out of 3"], wb["Task consistency"]):
        for row_cells in sheet.iter_rows(min_row=4):
            if row_cells[0].value == "Model":
                for header in row_cells[1:]:
                    header.alignment = Alignment(wrap_text=False, vertical="center", horizontal="center")
        # Size each column to its longest header or value so headers stay on one line.
        for column in range(2, sheet.max_column + 1):
            longest = max(len(str(sheet.cell(r, column).value or "")) for r in range(5, sheet.max_row + 1))
            sheet.column_dimensions[get_column_letter(column)].width = longest + 3
    # Table 5 keeps the column widths chosen for it (per benchmark group: Bix-Bench, CompBio, IWC-workflow).
    sheet = wb["Correct runs out of 3"]
    for index, width in enumerate([20, 18, 23]):
        for column in range(2 + 4 * index, 6 + 4 * index):
            sheet.column_dimensions[get_column_letter(column)].width = width
    # Tab order; 'Table n' titles follow it, and the summary index lists the tabs in the same order.
    wb._sheets = [wb[name] for name in TAB_ORDER]
    for number, ws in enumerate(wb.worksheets[1:], 1):
        ws["A1"].value = f"Table {number} - {ws.title}"
    index = {name: text for name, text in SUMMARY}
    for offset, name in enumerate(TAB_ORDER, 2):
        summary.cell(offset, 1, name)
        summary.cell(offset, 2, index[name])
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
        frame = tables[("Overview accuracy", label)].set_index("Model")
        assert abs(frame.loc[model, bench_name[r.benchmark]] - r.score) < 1e-6, (r.benchmark, r.model, r.condition)
    repeat = pd.read_csv(ROOT / "data/outline_verification/replicate_diagnostics.csv")
    for label, condition in CONDITIONS:
        repeats = tables[("Correct runs out of 3", label)].set_index("Model")
        for bench, column in [("BixBench", "Bix-Bench"), ("CompBioBench", "CompBio"), ("IWC multi-step", "IWC-workflow")]:
            reference = repeat[(repeat.benchmark == bench) & (repeat.condition == condition)].iloc[0]
            for k in range(4):
                assert repeats.loc["All models", f"{column}: {k} of 3"] == reference[f"passed_{k}"], (bench, label, k)
    for label, condition in CONDITIONS:
        mistakes = tables[("Overview mistakes", label)].set_index("Model")
        assert mistakes.loc["All models", "Bix-Bench"] == (~bix[bix.condition == condition].correct).sum()
    # Accuracy per completed run: means equal Overview accuracy (balanced design), and the CompBio difference interval
    # equals the manuscript's (analysis/verify_outline_claims.py -> data/outline_verification/performance.csv).
    for label, _ in CONDITIONS:
        runs_table = tables[("Accuracy per completed run", label)].set_index("Model")
        overview = tables[("Overview accuracy", label)].set_index("Model")
        for bench in BENCH:
            same_mean = runs_table[f"{bench}: mean"].fillna(-1) - overview[bench].fillna(-1)
            assert same_mean.abs().max() < 1e-9, (label, bench)
    performance = pd.read_csv(ROOT / "data/outline_verification/performance.csv")
    reference = performance[(performance.benchmark == "CompBioBench") & (performance.endpoint == "official points")].iloc[0]
    difference = tables[("Accuracy per completed run", "Galaxy - Custom code")].set_index("Model").loc["All models"]
    assert abs(difference["CompBio: lower"] - reference.lower_95) < 1e-9 and abs(difference["CompBio: upper"] - reference.upper_95) < 1e-9
    # Task-resampling intervals equal the manuscript's (every Bix-Bench row, and the pooled IWC-workflow row).
    compared = tables[("Accuracy per completed run", "interval comparison")].set_index("Model")
    for benchmark, endpoint, bench, models in [("BixBench", "reviewed acceptance", "Bix-Bench", MODELS),
                                               ("IWC multi-step", "acc", "IWC-workflow", [])]:
        for model in [*models, "All models"]:
            ref = performance[(performance.benchmark == benchmark) & (performance.endpoint == endpoint) &
                              (performance.model == ("Pooled" if model == "All models" else model))].iloc[0]
            assert abs(compared.loc[model, f"{bench}: tasks lower"] - ref.lower_95) < 1e-9, (bench, model)
            assert abs(compared.loc[model, f"{bench}: tasks upper"] - ref.upper_95) < 1e-9, (bench, model)
    # Galaxy vs Custom code, recomputed from the circos plot's dots (one dot per run and question or required output).
    # The circos plot has no CompBio (no official per-question grades), so CompBio is rebuilt from its frozen export.
    dots = pd.read_csv(ROOT / "figures/circos_plot/source_data.csv")
    assert set(dots.benchmark) == {"BixBench", "IWC-WorkflowBench"}
    dots["bench"] = dots.benchmark.map({"BixBench": "Bix-Bench", "IWC-WorkflowBench": "IWC-workflow"})
    comp = load(FILES["CompBioBench"])
    comp_dots = pd.DataFrame([dict(bench="CompBio", model=sd.CBB_MODEL[model], task=item["question_id"], checkpoint=1,
                                   condition="Galaxy" if sd.CBB_CONDITION[condition] == sd.GALAXY else "Custom code",
                                   replicate=int(r["replicate_id"].removeprefix("r")), passed=r["status"] == "match")
                              for item in comp["items"].values() for model, conditions in item["runs"].items()
                              if sd.CBB_MODEL[model] in MODELS
                              for condition, records in conditions.items() for r in records])
    assert len(comp_dots) == 2400
    dots = pd.concat([dots, comp_dots], ignore_index=True)
    per = dots.groupby(["bench", "model", "task", "checkpoint", "condition"]).passed.sum().unstack("condition")
    versus = tables[("Task consistency",)].set_index("Model")
    for (bench, model), block in per.groupby(level=[0, 1]):
        galaxy, custom = block["Galaxy"], block["Custom code"]
        for outcome, mask in [("Galaxy more", galaxy > custom), ("Custom code more", custom > galaxy),
                              ("Tie", (galaxy == custom) & (galaxy > 0)), ("Neither correct", (galaxy == 0) & (custom == 0))]:
            assert versus.loc[model, f"{bench}: {outcome}"] == mask.sum(), (bench, model, outcome)
    # CompBio grading: diagnostic totals equal the export's match labels, official scores equal the loader, and the published
    # match labels are exactly a case-insensitive text comparison with the reference.
    circos_totals = dots[dots.bench.eq("CompBio")].assign(condition=lambda f: f.condition.map(
        {"Galaxy": sd.GALAXY, "Custom code": sd.CUSTOM})).groupby(["model", "condition", "replicate"]).passed.sum()
    check = official.set_index(["model", "condition", "replicate"]).official_score
    shown_grading = submissions.assign(condition=submissions.Condition.map({"Galaxy": sd.GALAXY, "Custom code": sd.CUSTOM})
                                       ).set_index(["Model", "condition", "Run"])
    for key in check.index:
        assert shown_grading.loc[key, "Official score"] == check[key]
        assert shown_grading.loc[key, "Diagnostic matches"] == circos_totals[key], key
    for item in comp["items"].values():
        for conditions in item["runs"].values():
            for records in conditions.values():
                for r in records:
                    exact = str(r["answer"]).strip().lower() == str(item["reference"]).strip().lower()
                    assert exact == (r["status"] == "match"), item["question_id"]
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
