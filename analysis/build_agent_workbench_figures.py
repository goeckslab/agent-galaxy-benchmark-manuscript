"""Build the manual-outline main figures without modifying the historical package.

Run: python analysis/build_agent_workbench_figures.py
Dependencies: repository requirements plus numpy, openpyxl, beautifulsoup4, pymupdf.
The build executes numerical, source reconciliation, workbook and PDF checks.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup
from openpyxl import load_workbook
from PIL import Image

from benchmark_records import ROOT, SOURCES, records
import site_data as sd
from verify_outline_claims import DRAWS, SEED, interval

sys.path.insert(0, str(ROOT / "figures/agent_workbench"))
import plot_style as style
from plot_style import C, G, GRID, INK, Plate, plt

OUT = ROOT / "figures/agent_workbench"
VERIFIED = ROOT / "data/outline_verification"
CONDITIONS = [sd.GALAXY, sd.CUSTOM]
COLORS = {sd.GALAXY: style.G, sd.CUSTOM: style.C}
MARKERS = {sd.GALAXY: "o", sd.CUSTOM: "s"}
LABELS = {sd.GALAXY: "Galaxy", sd.CUSTOM: "Direct code"}
REPEAT_BENCHMARKS = ["BixBench-Verified-50", "WorkflowBench"]
TOOL = "Cortex Code; claude-opus-5-5"
MODELS = sd.MODELS
MODEL_STYLES = style.MODEL_STYLES
DISPLAY_MODEL = {model: model for model in MODELS} | {"Pooled": "All models"}
# Display positions of the development stages; 1.18 is the measured GPT-5.5 prompt-and-skills rerun.
STAGES = ["Baseline", "Initial prompts", "Refined prompts", "MCP", "Compact replies", "Longer waits"]
STAGE_X = {0: 0, 1: 1, 1.18: 2, 2: 3, 3: 4, 4: 5}
HISTORY_RECORDS = ["Input datasets", "Tool and version", "Parameters", "Intermediate outputs", "Final outputs"]
METRIC_KEY = [("o", "Single attempt (mean)"), ("^", "Majority (2 of 3 correct)"),
              ("s", "Any attempt (oracle)"), ("D", "Best complete run (oracle)")]
NEUTRAL_EDGE = style.NEUTRAL
DIFFERS = "#F6E7C8"
FIG1_HEIGHT, FIG2_HEIGHT = 125, 165
INPUTS: set[Path] = set()


def csv(path):
    INPUTS.add(path)
    return pd.read_csv(path)


def js(path):
    INPUTS.add(path)
    return json.loads(path.read_text(encoding="utf8"))


def html(path):
    INPUTS.add(path)
    return BeautifulSoup(path.read_text(encoding="utf8"), "html.parser")


def same(actual, expected, label, atol=1e-8):
    assert np.allclose(actual, expected, atol=atol, rtol=0), (label, actual, expected)


def prepare():
    data, official, usage, _ = records()
    INPUTS.update(sd.SITE / name for name in ["MANIFEST.csv", "bixbench/data/results.json",
        "compbiobench/data/paper_results.json", "compbiobench/data/public_token_usage.tsv",
        "iwc/data/results.json", "iwc/data/token_usage.tsv"])
    workflow_json = js(sd.SITE / "iwc/long-chain/data/results.json")
    workflow = sd.iwc_multistep_runs().rename(columns={"item": "task"})
    assert len(workflow) == 180 and not workflow_json["held_reruns"]
    primary = data[data.benchmark.isin(["BixBench", "CompBioBench"])]
    assert len(primary) + len(workflow) == 3780
    clusters = csv(SOURCES / "bixbench_task_clusters.csv").set_index("task_id").cluster
    rows = []
    for benchmark, block, value, model_order in [
        ("BixBench-Verified-50", primary[primary.benchmark.eq("BixBench")], "item_score", MODELS),
        ("WorkflowBench", workflow, "acc", MODELS[1:]),
    ]:
        for model in [*model_order, "Pooled"]:
            selected = block if model == "Pooled" else block[block.model.eq(model)]
            tasks = selected.pivot_table(index="task", columns="condition", values=value) * 100
            ids = clusters.loc[tasks.index] if benchmark.startswith("BixBench") else None
            for condition in CONDITIONS:
                # A score interval resamples that condition's scores, NOT paired differences.
                low, high = interval(tasks[condition], ids, np.random.default_rng(SEED))
                rows.append(dict(panel="c" if benchmark.startswith("BixBench") else "e",
                    benchmark=benchmark, model=model, condition=condition, score=tasks[condition].mean(),
                    lower_95=low, upper_95=high, runs=len(selected)//2, tasks=len(tasks),
                    resampling_units=33 if ids is not None else 10,
                    endpoint="reviewed answer acceptance" if ids is not None else "required outputs passed",
                    weighting="equal tasks; equal models and replicates within task",
                    interval_basis="condition score; dataset-cluster percentile bootstrap" if ids is not None
                    else "condition score; task percentile bootstrap"))
    for model in [*MODELS, "Pooled"]:
        selected = official if model == "Pooled" else official[official.model.eq(model)]
        for condition in CONDITIONS:
            block = selected[selected.condition.eq(condition)]
            rows.append(dict(panel="d", benchmark="CompBioBench", model=model, condition=condition,
                score=block.official_pct.mean(), lower_95=np.nan, upper_95=np.nan,
                runs=int(block.answered.sum()), tasks=100, submissions=len(block),
                endpoint="official submission points", weighting="equal model/replicate submissions",
                interval_basis="none: official item-level scores unavailable"))
    scores = pd.DataFrame(rows)
    expected = csv(VERIFIED / "performance.csv")
    for benchmark, endpoint, label in [("BixBench", "reviewed acceptance", "BixBench-Verified-50"),
            ("CompBioBench", "official points", "CompBioBench"), ("IWC multi-step", "acc", "WorkflowBench")]:
        reference = expected[(expected.benchmark == benchmark) & (expected.endpoint == endpoint)
                             & expected.model.eq("Pooled")].iloc[0]
        measured = scores[(scores.benchmark == label) & scores.model.eq("Pooled")].set_index("condition")
        same(measured.loc[CONDITIONS, "score"], [reference.galaxy, reference.custom_code], label)
    assert scores[scores.panel.eq("d")].lower_95.isna().all()
    assert (scores.lower_95.dropna() >= 0).all() and (scores.upper_95.dropna() <= 100).all()

    design = pd.DataFrame([
        dict(benchmark="BixBench-Verified-50", tasks=50, models=4, conditions=2, replicates=3, assigned_runs=1200),
        dict(benchmark="CompBioBench", tasks=100, models=4, conditions=2, replicates=3, assigned_runs=2400),
        dict(benchmark="WorkflowBench", tasks=10, models=3, conditions=2, replicates=3, assigned_runs=180),
    ])
    assert (design.tasks * design.models * design.conditions * design.replicates == design.assigned_runs).all()

    output_rows = []
    for task in workflow_json["items"]:
        for run in task["runs"]:
            score = run["score"]
            assert score["passed"] == sum(output["passed"] for output in score["results"])
            assert score["denominator"] == len(score["results"])
            same(score["acc"], score["passed"] / score["denominator"], "workflow output score")
            for output in score["results"]:
                output_rows.append(dict(task=task["id"], title=task["title"], model=sd.LC_MODEL[run["model"]],
                    condition=sd.LC_CONDITION[run["condition"]], replicate=run["replicate"],
                    output=output["name"], passed=int(output["passed"])))
    outputs = pd.DataFrame(output_rows)
    imaging = outputs[outputs.title.str.contains("imaging", case=False)]
    assert imaging.task.nunique() == 1
    imaging_summary = imaging.groupby("condition").passed.agg(["sum", "size"]).rename(
        columns={"sum": "correct", "size": "required"}).reindex(CONDITIONS).reset_index()
    same(imaging_summary.correct, [70, 7], "imaging passed outputs")
    same(imaging_summary.required, [81, 81], "imaging required outputs")
    imaging_summary["score"] = 100 * imaging_summary.correct / imaging_summary.required
    imaging_summary["panel"] = "a"
    imaging_summary["task"] = imaging.task.iloc[0]
    imaging_summary["evidence_status"] = "recomputed from frozen per-output evaluator labels"
    imaging_summary["source"] = "data/site/iwc/long-chain/data/results.json"

    audit = csv(ROOT / "data/error_taxonomy/bixbench_agent_failures_traced.csv")
    assert len(audit) == 49 and audit.broad_category.eq("Unclear").sum() == 4
    classification = audit.groupby(["condition", "broad_category"]).size().rename("runs").reset_index()
    classification["category"] = classification.broad_category.replace({"Execution environment": "Execution", "Unclear": "Unresolved"})
    assert classification[classification.category.ne("Unresolved")].runs.sum() == 45
    same(classification[classification.category.eq("Knowledge")].set_index("condition").loc[CONDITIONS, "runs"],
         [12, 15], "knowledge classification")
    same(classification[classification.category.eq("Execution")].set_index("condition").loc[CONDITIONS, "runs"],
         [12, 6], "execution classification")
    classification["panel"] = "b"
    # History visibility is only defined for Galaxy runs; direct-code rows are "not applicable".
    galaxy_execution = audit[audit.broad_category.eq("Execution environment") & audit.condition.eq(sd.GALAXY)]
    visible = int(galaxy_execution.visible_in_history.eq("yes").sum())
    same([visible, len(galaxy_execution)], [7, 12], "Galaxy execution errors identifiable from histories")
    classification["visible_in_history"] = np.where(classification.category.eq("Execution")
        & classification.condition.eq(sd.GALAXY), visible, np.nan)
    classification["evidence_status"] = "reproduced single-reviewer audit labels; not independently adjudicated"
    classification["source"] = "data/error_taxonomy/bixbench_agent_failures_traced.csv"

    repeat_rows = []
    bix = primary[primary.benchmark.eq("BixBench")]
    for condition in CONDITIONS:
        counts = bix[bix.condition.eq(condition)].groupby(["task", "model"]).item_score.agg(["sum", "size"])
        assert counts["size"].eq(3).all() and len(counts) == 200
        repeat_rows.append(dict(benchmark="BixBench-Verified-50", condition=condition,
            single=100 * (counts["sum"] / 3).mean(), majority=100 * counts["sum"].ge(2).mean(),
            oracle=100 * counts["sum"].ge(1).mean(), groups=len(counts),
            all_failed=int(counts["sum"].eq(0).sum()), **{f"correct_{i}": int(counts["sum"].eq(i).sum()) for i in range(4)}, weighting="equal task/model groups"))
        counts = outputs[outputs.condition.eq(condition)].groupby(["task", "model", "output"]).passed.agg(["sum", "size"])
        assert counts["size"].eq(3).all() and len(counts) == 261
        counts["single"] = counts["sum"] / 3
        counts["majority"] = counts["sum"].ge(2).astype(float)
        counts["oracle"] = counts["sum"].ge(1).astype(float)
        means = counts.groupby("task")[["single", "majority", "oracle"]].mean().mean() * 100
        # Run-level best attempt: one complete run per task/model, unlike the output-level oracle.
        run_acc = outputs[outputs.condition.eq(condition)].groupby(["task", "model", "replicate"]).passed.mean()
        means["best_run"] = run_acc.groupby(["task", "model"]).max().groupby("task").mean().mean() * 100
        repeat_rows.append(dict(benchmark="WorkflowBench", condition=condition, **means.to_dict(),
            groups=len(counts), all_failed=int(counts["sum"].eq(0).sum()), **{f"correct_{i}": int(counts["sum"].eq(i).sum()) for i in range(4)},
            weighting="equal tasks; outputs/model groups averaged within each task"))
    for condition in CONDITIONS:
        counts = primary[primary.benchmark.eq("CompBioBench") & primary.condition.eq(condition)].groupby(
            ["task", "model"]).item_score.agg(["sum", "size"])
        assert counts["size"].eq(3).all() and len(counts) == 400
        repeat_rows.append(dict(benchmark="CompBioBench", condition=condition,
            single=100 * (counts["sum"] / 3).mean(), majority=100 * counts["sum"].ge(2).mean(),
            oracle=100 * counts["sum"].ge(1).mean(), groups=len(counts),
            all_failed=int(counts["sum"].eq(0).sum()), **{f"correct_{i}": int(counts["sum"].eq(i).sum()) for i in range(4)}, weighting="equal task/model groups"))
    repeat = pd.DataFrame(repeat_rows)
    verified_repeat = csv(VERIFIED / "replicate_diagnostics.csv")
    for row in repeat.itertuples():
        legacy_name = {"BixBench-Verified-50": "BixBench", "WorkflowBench": "IWC multi-step",
                       "CompBioBench": "CompBioBench"}[row.benchmark]
        reference = verified_repeat[(verified_repeat.benchmark == legacy_name) & (verified_repeat.condition == row.condition)].iloc[0]
        same([row.single, row.majority, row.oracle], reference[["single_pct", "two_passed_pct", "any_passed_pct"]].astype(float), "replicate diagnostics")
        if row.benchmark == "WorkflowBench":
            same(row.best_run, float(reference.best_run_pct), "run-level best attempt")
        same([getattr(row, f"correct_{i}") for i in range(4)], reference[[f"passed_{i}" for i in range(4)]].astype(int),
             "correct-attempt distribution")
    repeat["panel"] = "c"
    repeat["endpoint"] = repeat.benchmark.map({"BixBench-Verified-50": "reviewed answer acceptance",
        "CompBioBench": "reconstructed-key diagnostic; NOT official submission points",
        "WorkflowBench": "required outputs passed; equal task weights"})
    repeat["evidence_status"] = "recomputed from frozen labels; reconciled to replicate_diagnostics.csv"
    repeat["source"] = "data/outline_verification/replicate_diagnostics.csv; frozen benchmark records"

    return dict(scores=scores, design=design, official_submissions=official,
        score_runs=pd.concat([bix[["task", "model", "condition", "replicate", "item_score"]].rename(columns={"item_score": "score"}).assign(benchmark="BixBench-Verified-50"),
            workflow[["task", "model", "condition", "replicate", "acc"]].rename(columns={"acc": "score"}).assign(benchmark="WorkflowBench")]),
        clusters=clusters.reset_index(), paired_differences=expected,
        imaging=imaging_summary, imaging_outputs=imaging, classification=classification, audit=audit,
        repeat=repeat, history=history_example(data))


def history_example(data):
    """Verified public-history records for bix-28-q3, GPT-5.6 Sol, Galaxy (Figure 2d)."""
    export = js(SOURCES / "bix28_q3_sol_histories.json")
    runs = data[data.benchmark.eq("BixBench") & data.task.eq("bix-28-q3") & data.model.eq("GPT-5.6 Sol")
                & data.condition.eq(sd.GALAXY)].set_index("replicate")
    rows = []
    for replicate, history_id in export["histories"].items():
        replicate = int(replicate)
        verbose, nonverbose, version = [], [], None
        for record in export["records"]:
            if record["replicate"] != replicate or record["operation"]["metric"] != "long_branch_score":
                continue
            if not record["name"].startswith("PhyKIT metrics on"):
                continue
            lines = json.loads(record["output"])["ck_data"].splitlines()
            header, body = lines[0].split("\t"), [line.split("\t") for line in lines[1:]]
            if not body:
                continue
            version = record["tool_id"].rsplit("/", 1)[-1]
            values = [float(fields[header.index("value")]) for fields in body]
            (verbose if "taxon" in header else nonverbose).append(values)
        assert len(verbose) == 1 and len(verbose[0]) == 4, (replicate, verbose)
        run = runs.loc[replicate]
        rows.append(dict(task="bix-28-q3", model="GPT-5.6 Sol", condition=sd.GALAXY, replicate=replicate,
            history_url=f"{export['server']}/histories/view?id={history_id}", tool_version=version,
            verbose_values=len(verbose[0]), verbose_median=float(np.median(verbose[0])),
            nonverbose_value=nonverbose[0][0] if nonverbose else np.nan, reported=run.answer,
            grade="correct" if run.item_score == 1 else "incorrect",
            evidence_status="public usegalaxy.org history; retrieved " + export["retrieved_utc"] + "; reference grade retrospective"))
    history = pd.DataFrame(rows)
    same(history.verbose_median, [-30.45505] * 3, "per-taxon median in every history")
    assert history.grade.tolist() == ["incorrect", "correct", "correct"]
    assert history.nonverbose_value.notna().tolist() == [True, False, False]
    same(history.nonverbose_value.iloc[0], 146.3023, "non-verbose value reported by attempt 1")
    assert str(history.reported.iloc[0]) == "146.3023"
    history["panel"] = "d"
    history["source"] = "figures/agent_workbench/sources/bix28_q3_sol_histories.json (analysis/fetch_bix28_histories.py)"
    return history


def prepare_stages(data, usage):
    rounds = csv(ROOT / "data/token_optimization_rounds.csv").set_index("slug")
    july_tokens = html(SOURCES / "bixbench_july6_tokens_index.html")
    july_scores = html(SOURCES / "bixbench_july6_index.html")
    def july_card(document, condition, class_name):
        candidates = [card for card in document.select(class_name)
                      if card.find("span", string=condition) is not None or card.find("h3", string=condition) is not None]
        if len(candidates) != 1:
            candidates = [card for card in document.select(class_name)
                          if card.get_text(" ", strip=True).startswith(condition)]
        assert len(candidates) == 1, (class_name, condition, len(candidates))
        return candidates[0]
    # Archived cards are parsed structurally; no invented stage accuracy.
    july_g = july_card(july_tokens, "Galaxy-API code with skills", ".metric")
    july_c = july_card(july_tokens, "Open-ended code with skills", ".metric")
    galaxy_m = float(july_g.find("strong").get_text().removesuffix("M"))
    custom_m = float(july_c.find("strong").get_text().removesuffix("M"))
    july_accuracy = july_card(july_scores, "Galaxy-API code with skills", ".condition-row")
    july_passed = int(july_accuracy.find("small").get_text().split("/")[0])
    same([galaxy_m, custom_m, july_passed], [446.7, 81.5, 139], "July archived cards")
    optimized = js(SOURCES / "bixbench_token-optimization-oct2026_summary.json")
    optimized_runs = pd.DataFrame(optimized["runs"])
    assert len(optimized_runs) == 150 and optimized_runs.passed.sum() == 137
    info = optimized["statistics"]["stages"]
    assert optimized_runs.total_tokens.sum() == info["long_wait"]["total_tokens"]
    primary_tokens = usage[usage.benchmark.eq("BixBench")].groupby(["model", "condition"]).total_tokens.sum()
    gpt55_g, gpt55_c = [primary_tokens.loc[("GPT-5.5", condition)] for condition in CONDITIONS]
    same([gpt55_g / 1e6, gpt55_c / 1e6],
         rounds.loc["round2", ["galaxy_tokens_m", "custom_code_tokens_m"]].astype(float), "GPT-5.5 rounded historical totals", atol=.01)
    same([info["website_galaxy"]["total_tokens"], info["open_ended"]["total_tokens"]],
         [primary_tokens.loc[("GPT-5.6 Sol", condition)] for condition in CONDITIONS], "Sol baseline totals")
    entries = [dict(model="GPT-5.5", stage="Prompt and skills", order=1.18, ratio=galaxy_m/custom_m,
        galaxy_tokens=galaxy_m*1e6, custom_tokens=custom_m*1e6, galaxy_runs=150, custom_runs=150,
        correct=july_passed, scoring_version="archived July 6 acceptance", accuracy_evidence="archived HTML score card",
        token_precision="rounded website totals", source="bixbench_july6_tokens_index.html; bixbench_july6_index.html"),
        dict(model="GPT-5.5", stage="MCP execution", order=2, ratio=gpt55_g/gpt55_c, galaxy_tokens=gpt55_g,
        custom_tokens=gpt55_c, galaxy_runs=150, custom_runs=150, correct=rounds.loc["round2", "galaxy_correct"],
        scoring_version="historical acceptance (not current reviewed key)", accuracy_evidence="transcribed historical total; matches frozen raw_status",
        token_precision="integer provider total", source="data/token_optimization_rounds.csv; data/site/bixbench/data/results.json")]
    for order, key, label, correct, evidence in [
        (2, "website_galaxy", "MCP execution", rounds.loc["round2-sol", "galaxy_correct"], "transcribed historical total; current raw_status differs"),
        (3, "mcp_v2", "Compact replies", np.nan, "not reported in archived stage summary"),
        (4, "long_wait", "Longer waits", int(optimized_runs.passed.sum()), "150 archived batch run records"),
    ]:
        stage = info[key]
        ratio = (stage["total_tokens"] / stage["replicates"]) / info["open_ended"]["mean_tokens"]
        same(ratio, stage["galaxy_over_open_ended"], "stage ratio")
        entries.append(dict(model="GPT-5.6 Sol", stage=label, order=order, ratio=ratio,
            galaxy_tokens=stage["total_tokens"], custom_tokens=info["open_ended"]["total_tokens"],
            galaxy_runs=stage["replicates"]*50, custom_runs=150, correct=correct,
            scoring_version="not available" if pd.isna(correct) else "historical stage acceptance (not current reviewed key)",
            accuracy_evidence=evidence, token_precision="integer provider total; ratio of mean tokens per run",
            source="bixbench_token-optimization-oct2026_summary.json; data/token_optimization_rounds.csv"))
    for model in MODELS[2:]:
        totals = primary_tokens.loc[model]
        runs = data[data.benchmark.eq("BixBench") & data.model.eq(model)].groupby("condition").size()
        entries.append(dict(model=model, stage="MCP execution", order=2,
            ratio=(totals[sd.GALAXY]/runs[sd.GALAXY])/(totals[sd.CUSTOM]/runs[sd.CUSTOM]),
            galaxy_tokens=totals[sd.GALAXY], custom_tokens=totals[sd.CUSTOM],
            galaxy_runs=runs[sd.GALAXY], custom_runs=runs[sd.CUSTOM], correct=np.nan,
            scoring_version="not shown", accuracy_evidence="not an accuracy time series",
            token_precision="integer provider total", source="data/site/bixbench/data/results.json"))
    for entry in entries:
        entry["evidence_status"] = "measured; reproduced from archived rounded totals" if entry["order"] == 1.18 else "measured; reproduced from frozen provider totals"
        entry["approximate"] = False
    for slug, stage, order in [("baseline", "Baseline", 0), ("round1", "Prompt and skills", 1)]:
        source = rounds.loc[slug]
        entries.append(dict(model="GPT-5.5", stage=stage, order=order, ratio=source.ratio_reported,
            correct=np.nan, scoring_version="not available", accuracy_evidence="not reported",
            token_precision="approximate author report; no frozen run totals", source=source.source,
            evidence_status="approximate author-reported; not run-reproduced", approximate=True))
    stages = pd.DataFrame(entries).sort_values(["model", "order"]).reset_index(drop=True)
    same(stages.loc[stages.approximate, "ratio"], [20, 8], "author-reported approximations")
    stages["panel"] = "Supplementary Fig. 2"
    # plot_x is the display position: stage category plus a small per-model offset at the shared MCP stage.
    stages["plot_x"] = stages["order"].map(STAGE_X).astype(float)
    mcp = stages.stage.eq("MCP execution")
    stages.loc[mcp, "plot_x"] += stages.loc[mcp, "model"].map(
        dict(zip(MODELS, [-.12, -.12, .12, .12])))
    stages["accuracy_pct"] = 100 * stages.correct / stages.galaxy_runs
    stages["ratio_definition"] = "(Galaxy total / Galaxy runs) / (custom-code total / custom-code runs)"
    stages["comparison_limit"] = "sequential development, not a controlled ablation; Sol reuses custom-code baseline"
    current = data[(data.benchmark == "BixBench") & data.condition.eq(sd.GALAXY) & data.model.isin(MODELS[:2])]
    reviewed = current.groupby("model").agg(reviewed_correct=("item_score", "sum"),
        raw_correct=("raw_status", lambda values: values.eq("pass").sum()), runs=("item_score", "size")).reset_index()
    same(reviewed.reviewed_correct, [140, 139], "current reviewed Galaxy scores")
    return stages, reviewed


def condition_key(plate, x, y):
    """Single execution-condition key shared by the performance panels."""
    for offset, condition in [(0, sd.GALAXY), (17, sd.CUSTOM)]:
        plate.mark(x + offset, y, MARKERS[condition], COLORS[condition], COLORS[condition], size=4)
        plate.text(x + offset + 2.4, y, LABELS[condition], fontsize=style.TICK)


def save_figure(plate, name):
    folder = OUT / name / "output"
    folder.mkdir(parents=True, exist_ok=True)
    plate.fig.canvas.draw()
    renderer = plate.fig.canvas.get_renderer()
    # Every visible text artist must lie inside the page at its final physical size.
    from matplotlib.text import Text
    for artist in plate.fig.findobj(Text):
        if not artist.get_visible() or not artist.get_text():
            continue
        bounds = artist.get_window_extent(renderer)
        assert bounds.x0 >= -1 and bounds.y0 >= -1 and bounds.x1 <= plate.fig.bbox.x1 + 1 and bounds.y1 <= plate.fig.bbox.y1 + 1, artist.get_text()
        assert 5.5 <= artist.get_fontsize() <= style.PANEL, (artist.get_text(), artist.get_fontsize())
    stamp = datetime(2026, 11, 30, tzinfo=timezone.utc)
    plate.fig.savefig(folder / f"{name}.pdf", metadata={"Creator": TOOL, "CreationDate": stamp, "ModDate": stamp})
    plate.fig.savefig(folder / f"{name}.svg", metadata={"Date": "2026-11-30"})
    plate.fig.savefig(folder / f"{name}.png", dpi=450)
    plt.close(plate.fig)


def figure1(tables):
    plate = Plate(FIG1_HEIGHT)
    plate.panel(3, 5, "a", "Agent-directed planning and reviewable computational execution")
    top, height, middle = 14, 27, 27.5
    plate.text(18, 9.6, "Biological question", ha="center", fontsize=style.TICK, color=style.MUTED)
    plate.arrow(18, 11, 18, top)
    for x, width, title, body, fill in [
            (3, 30, "AI agent", "Analytical planning\nTool and parameter selection\nResult interpretation", "white"),
            (40, 31, "Galaxy-MCP", "Tool discovery\nDataset handling\nJob submission and monitoring", "white"),
            (78, 34, "Galaxy", "Established tools and UDTs\nManaged dependencies\nRemote computation", style.PALE)]:
        plate.box(x, top, width, height, color=fill, edge=style.NEUTRAL)
        plate.text(x + width/2, top + 4.5, title, ha="center", fontsize=style.HEADING, weight="bold")
        plate.text(x + width/2, top + 16.5, body, ha="center", fontsize=style.TICK, linespacing=1.5)
    plate.arrow(33, middle, 40, middle, both=True)
    plate.arrow(71, middle, 78, middle, both=True)
    plate.arrow(112, middle, 119, middle)
    # The analysis history is the shared record between Galaxy and the researcher.
    hx, hw = 119, 31
    plate.box(hx, top - 2, hw, height + 4, color=style.PALE, edge=style.G, lw=style.LW_ARROW)
    plate.text(hx + hw/2, top + 2.2, "Analysis history", ha="center", fontsize=style.HEADING, weight="bold")
    for index, record in enumerate(HISTORY_RECORDS):
        y = top + 5.4 + index * 4.6
        plate.box(hx + 2, y, hw - 4, 3.8, color="white", edge=style.G, lw=style.LW_SEPARATOR + .15)
        plate.text(hx + 4, y + 1.9, record, fontsize=style.TICK)
    plate.arrow(150, middle, 156, middle, both=True)
    plate.box(156, top, 22, height, color="white", edge=style.NEUTRAL)
    plate.text(167, top + 4.5, "Researcher", ha="center", fontsize=style.HEADING, weight="bold")
    plate.text(167, top + 16.5, "Inspect and\ncompare\nValidate and\ncorrect\nRerun, share\nand reuse", ha="center",
               fontsize=style.TICK, linespacing=1.3)
    feedback = top + height + 4
    plate.line(167, top + height, 167, feedback, color=style.MUTED, lw=style.LW_LINK, style="--")
    plate.line(167, feedback, 18, feedback, color=style.MUTED, lw=style.LW_LINK, style="--")
    plate.arrow(18, feedback, 18, top + height, dashed=True)
    plate.text(92, feedback + 2.2, "Analytical feedback (supported interaction; not evaluated in this study)",
               ha="center", fontsize=style.NOTE, color=style.MUTED)

    plate.panel(3, 53, "b", "Matched tasks under two execution conditions")
    columns = [("Tasks", 82), ("Models", 98), ("Conditions", 116), ("Attempts", 133), ("Assigned runs", 154)]
    plate.text(4, 58.5, "Benchmark", fontsize=style.TICK, weight="bold")
    for label, x in columns:
        plate.text(x, 58.5, label, ha="right", fontsize=style.TICK, weight="bold")
    plate.line(4, 60.5, 155, 60.5, color=INK, lw=style.LW_SEPARATOR)
    for index, row in enumerate(tables["design"].itertuples()):
        y = 63.5 + index * 3.6
        plate.text(4, y, row.benchmark, fontsize=style.TICK)
        models = f"{row.models}*" if row.benchmark == "WorkflowBench" else str(row.models)
        for value, (_, x) in zip([row.tasks, models, row.conditions, row.replicates, f"{row.assigned_runs:,}"], columns):
            plate.text(x, y, str(value), ha="right", fontsize=style.TICK)
    plate.line(4, 72.6, 155, 72.6, color=INK, lw=style.LW_SEPARATOR)
    plate.text(4, 75.2, "Total", fontsize=style.TICK)
    plate.text(154, 75.2, f"{tables['design'].assigned_runs.sum():,}", ha="right", fontsize=style.TICK)
    plate.text(158, 62.5, "One agent harness;\nGalaxy-mediated vs\ndirect code execution;\n3 independent attempts\n* GPT-5.5 not evaluated",
               va="top", fontsize=style.NOTE, color=style.MUTED, linespacing=1.35)

    condition_key(plate, 140, 83.5)
    labels = [*MODELS, "Pooled"]
    rows = {label: index for index, label in enumerate(MODELS)} | {"Pooled": 4.45}
    for left, letter, benchmark, axis_label in [
            (31, "c", "BixBench-Verified-50", "Correct answers (%)"),
            (81, "d", "CompBioBench", "Official score (%)"),
            (131, "e", "WorkflowBench", "Required outputs passed (%)")]:
        plate.panel(left - 4, 88, letter, benchmark)
        ax = plate.axes(left, 91, 45, 24)
        scores = tables["scores"][tables["scores"].benchmark.eq(benchmark)]
        for label in labels:
            if label not in set(scores.model):
                ax.text(50, rows[label], "Not evaluated", ha="center", va="center", fontsize=style.NOTE, color=style.MUTED)
                continue
            for offset, condition in [(-.17, sd.GALAXY), (.17, sd.CUSTOM)]:
                row = scores[scores.model.eq(label) & scores.condition.eq(condition)].iloc[0]
                size = 4.6 if label == "Pooled" else 3.8
                if pd.notna(row.lower_95):
                    ax.errorbar(row.score, rows[label] + offset, xerr=[[row.score - row.lower_95], [row.upper_95 - row.score]],
                                fmt=MARKERS[condition], color=COLORS[condition], markersize=size, capsize=0,
                                elinewidth=style.LW_ERROR, markeredgewidth=0)
                else:
                    ax.plot(row.score, rows[label] + offset, marker=MARKERS[condition], color=COLORS[condition],
                            markersize=size, markeredgewidth=0, linestyle="none")
        ax.axhline(3.72, color=GRID, linewidth=style.LW_SEPARATOR)
        ax.set_ylim(4.95, -.55)
        ax.set_xlim(0, 100)
        ax.set_xticks([0, 25, 50, 75, 100], [0, 25, 50, 75, 100])
        ax.set_yticks([rows[label] for label in labels],
                      [DISPLAY_MODEL[label] for label in labels] if letter == "c" else [""] * len(labels))
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.set_xlabel(axis_label)
    save_figure(plate, "fig1_performance")


def figure2(tables):
    plate = Plate(FIG2_HEIGHT)
    plate.panel(3, 5, "a", "Established tools support multiplex imaging")
    ax = plate.axes(27, 11, 55, 12)
    for ypos, row in enumerate(tables["imaging"].itertuples()):
        ax.barh(ypos, row.score, color=COLORS[row.condition], height=.55)
        ax.text(row.score + 2, ypos, f"{row.correct}/{row.required}", va="center", fontsize=style.TICK)
    ax.set_yticks([0, 1], [LABELS[c] for c in CONDITIONS])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100], [0, 25, 50, 75, 100])
    ax.set_xlabel("Required outputs passed (%)")
    ax.set_ylim(1.6, -.6)

    plate.panel(93, 5, "b", "Galaxy histories expose execution errors")
    classes = tables["classification"]
    for x, color, label in [(116, style.KNOWLEDGE, "Knowledge error"), (140, style.EXECUTION, "Execution error")]:
        plate.mark(x, 9.6, "s", color, color, size=4)
        plate.text(x + 2.4, 9.6, label, fontsize=style.TICK)
    ax = plate.axes(116, 12, 60, 10)
    for ypos, condition in enumerate(CONDITIONS):
        block = classes[classes.condition.eq(condition)].set_index("category")
        start = 0
        for category, color in [("Knowledge", style.KNOWLEDGE), ("Execution", style.EXECUTION)]:
            count = int(block.loc[category, "runs"])
            ax.barh(ypos, count, left=start, height=.55, color=color, linewidth=0)
            ax.text(start + count/2, ypos, str(count), color="white" if category == "Execution" else INK,
                    va="center", ha="center", fontsize=style.TICK)
            start += count
    totals = classes[classes.category.ne("Unresolved")].groupby("condition").runs.sum()
    ax.set_yticks([0, 1], [f"{LABELS[c]} (n = {totals[c]})" for c in CONDITIONS])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(0, 25)
    ax.set_xticks([0, 6, 12, 18, 24], [0, 6, 12, 18, 24])
    ax.set_xlabel("Classified failures (count)")
    ax.set_ylim(1.6, -.6)
    shown = int(classes.loc[classes.category.eq("Execution") & classes.condition.eq(sd.GALAXY), "visible_in_history"].item())
    total = int(classes.loc[classes.category.eq("Execution") & classes.condition.eq(sd.GALAXY), "runs"].item())
    plate.text(116, 31.6, f"{shown}/{total} Galaxy execution errors identifiable from histories",
               fontsize=style.TICK, color=style.G, weight="bold")
    inspect = plate.axes(116, 33.6, 60 * total / 25, 3.4)
    inspect.barh(0, shown, color=style.G, height=1, linewidth=0)
    inspect.barh(0, total - shown, left=shown, color=GRID, height=1, linewidth=0)
    inspect.text(shown / 2, 0, "Identifiable", color="white", ha="center", va="center", fontsize=style.NOTE)
    inspect.text(shown + (total - shown) / 2, 0, "Not identified", ha="center", va="center", fontsize=style.NOTE)
    inspect.set_xlim(0, total)
    inspect.set_ylim(-.5, .5)
    inspect.axis("off")

    repeat_panel(plate, tables["repeat"])
    validation_panel(plate, tables["history"])
    save_figure(plate, "fig2_interface")


def repeat_panel(plate, repeat, dy=0, letter="c", heading="Independent attempts often contain correct alternatives",
                 labels=LABELS):
    """Figure 2c (old) and 2d (new): distribution of correct attempts per group beside the correctness metrics."""
    plate.panel(3, 47 + dy, letter, heading)
    top, height = 58 + dy, 32
    ylim = (4.0, -.6)
    positions = {("BixBench-Verified-50", sd.GALAXY): 0, ("BixBench-Verified-50", sd.CUSTOM): 1,
                 ("WorkflowBench", sd.GALAXY): 2.4, ("WorkflowBench", sd.CUSTOM): 3.4}
    page_y = lambda value: top + height * (value - ylim[1]) / (ylim[0] - ylim[1])
    plate.text(44, 53 + dy, "Correct attempts of 3:", fontsize=style.TICK)
    for index, color in enumerate(style.ATTEMPTS):
        x = 67 + index * 7.5
        plate.mark(x, 53 + dy, "s", NEUTRAL_EDGE if index == 0 else color, color, size=4.2)
        plate.text(x + 2.2, 53 + dy, str(index), fontsize=style.TICK)
    for index, (marker, label) in enumerate(METRIC_KEY):
        x, y = 108 + (index % 2) * 34, 51 + dy + (index // 2) * 3.6
        plate.mark(x, y, marker, INK, INK if marker == "o" else "white", size=4)
        plate.text(x + 2.4, y, label, fontsize=style.TICK)
    distribution = plate.axes(44, top, 52, height)
    metrics = plate.axes(108, top, 68, height)
    for (benchmark, condition), ypos in positions.items():
        row = repeat[repeat.benchmark.eq(benchmark) & repeat.condition.eq(condition)].iloc[0]
        counts = [int(row[f"correct_{i}"]) for i in range(4)]
        assert sum(counts) == row.groups
        start = 0
        for index, count in enumerate(counts):
            share = 100 * count / row.groups
            distribution.barh(ypos, share, left=start, height=.62, color=style.ATTEMPTS[index],
                              edgecolor=NEUTRAL_EDGE if index == 0 else "none", linewidth=style.LW_SEPARATOR)
            if index in (0, 3):
                distribution.text(start + share/2, ypos, str(count), ha="center", va="center", fontsize=style.TICK,
                                  color="white" if index == 3 else INK)
            start += share
        distribution.text(101.5, ypos, f"n = {row.groups}", va="center", fontsize=style.NOTE, color=style.MUTED)
        plate.text(40, page_y(ypos), labels[condition], ha="right", fontsize=style.TICK)
        plate.mark(41.8, page_y(ypos), MARKERS[condition], COLORS[condition], COLORS[condition], size=3.6)
        color = COLORS[condition]
        metrics.hlines(ypos, row.single, row.oracle, color=NEUTRAL_EDGE, linewidth=style.LW_LINK, zorder=1)
        for metric, marker in [("single", "o"), ("majority", "^"), ("oracle", "s"), ("best_run", "D")]:
            if pd.isna(row.get(metric, np.nan)):
                continue
            metrics.plot(row[metric], ypos, marker=marker, color=color, markersize=4 if marker != "D" else 3.6,
                         markerfacecolor=color if metric == "single" else "white", markeredgewidth=.8,
                         linestyle="none", zorder=3)
        metrics.annotate(f"{row.single:.1f}", (row.single, ypos), xytext=(-5, 0), textcoords="offset points",
                         ha="right", va="center", fontsize=style.NOTE)
        metrics.annotate(f"{row.oracle:.1f}", (row.oracle, ypos), xytext=(5, 0), textcoords="offset points",
                         ha="left", va="center", fontsize=style.NOTE)
        if benchmark == "WorkflowBench":
            metrics.annotate(f"+{row.oracle - row.single:.1f} (oracle)", ((row.single + row.oracle) / 2, ypos),
                             xytext=(0, 4.2), textcoords="offset points", ha="center", va="bottom",
                             fontsize=style.NOTE, color=style.MUTED)
    for benchmark, rows in [("BixBench-Verified-50", (0, 1)), ("WorkflowBench", (2.4, 3.4))]:
        plate.text(3, page_y(sum(rows) / 2), benchmark, fontsize=style.TICK, va="center")
    for ax in (distribution, metrics):
        ax.set_ylim(*ylim)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
    distribution.set_xlim(0, 100)
    distribution.set_xticks([0, 50, 100], [0, 50, 100])
    distribution.set_xlabel("Groups (%), unweighted")
    metrics.set_xlim(50, 100)
    metrics.set_xticks([50, 60, 70, 80, 90, 100], [50, 60, 70, 80, 90, 100])
    metrics.set_xlabel("Correctness (%)")
    plate.text(3, 100.5 + dy, "Oracle scores use reference grades and are not selection methods; "
               "WorkflowBench correctness weights tasks equally.", fontsize=style.NOTE, color=style.MUTED)


def history_rows(attempt):
    """Records drawn in Figure 2d, built from the frozen public-history export."""
    rows = [("Input", "scogs_fungi.zip", False),
            ("Tool", f"PhyKIT {attempt.tool_version}", False),
            ("Setting", "long-branch, verbose", False),
            ("Output", f"{attempt.verbose_values} scores; median {attempt.verbose_median:.3f}", False)]
    if pd.notna(attempt.nonverbose_value):
        rows += [("Setting", "verbose = false", True),
                 ("Output", f"single value {attempt.nonverbose_value:.4f}", True)]
    rows.append(("Reported", f"{attempt.reported}", pd.notna(attempt.nonverbose_value)))
    return rows


def validation_panel(plate, history):
    """Figure 2d: proposed history-based validation, drawn with verified records of three real attempts."""
    plate.panel(3, 108, "d", "Proposed history-based validation")
    plate.text(52, 108, "Not experimentally evaluated", fontsize=style.TICK, color=style.MUTED, va="baseline")
    top = 114
    plate.box(3, top + 4, 22, 34, color="white", edge=style.NEUTRAL)
    plate.text(14, top + 21, "Same question,\nsame model:\nmedian PhyKIT\nlong-branch score\n(bix-28-q3;\nGPT-5.6 Sol)",
               ha="center", fontsize=style.TICK, linespacing=1.35)
    # One question feeds three independent attempts.
    plate.line(25, top + 21, 28, top + 21, color=style.MUTED, lw=style.LW_LINK)
    plate.line(28, top + 21, 28, top - 2.5, color=style.MUTED, lw=style.LW_LINK)
    plate.line(28, top - 2.5, 31 + 2 * 40.5 + 19, top - 2.5, color=style.MUTED, lw=style.LW_LINK)
    for index, attempt in enumerate(history.sort_values("replicate").itertuples()):
        x, width = 31 + index * 40.5, 38
        plate.arrow(x + width / 2, top - 2.5, x + width / 2, top)
        plate.box(x, top, width, 44, color=style.PALE, edge=style.G, lw=style.LW_OUTLINE)
        plate.text(x + 2, top + 3, f"Attempt {attempt.replicate} · Galaxy history", fontsize=style.TICK, weight="bold")
        plate.text(x + 2, top + 6.6, f"Reference grade: {attempt.grade}", fontsize=style.NOTE, color=style.MUTED)
        for row_index, (field, value, differs) in enumerate(history_rows(attempt)):
            y = top + 9 + row_index * 4.9
            plate.box(x + 1.5, y, width - 3, 4.1, color=DIFFERS if differs else "white",
                      edge=style.NEUTRAL if differs else style.G, lw=style.LW_SEPARATOR + .15)
            plate.text(x + 3, y + 2.05, field, fontsize=style.NOTE, color=style.MUTED)
            plate.text(x + 12.5, y + 2.05, value, fontsize=style.NOTE)
    plate.arrow(152, top + 9, 156, top + 9)
    for y, height, text in [(top, 18, "Researcher review\ncompares methods,\ntools and versions,\nparameters, inputs\nand intermediates"),
                            (top + 21.5, 8.5, "Select or correct\noperations"),
                            (top + 33.5, 10.5, "Rerun, share and\nreuse: reviewed\nanalysis")]:
        plate.box(156, y, 22, height, color="white", edge=style.NEUTRAL)
        plate.text(167, y + height / 2, text, ha="center", fontsize=style.NOTE, linespacing=1.3)
    plate.arrow(167, top + 18, 167, top + 21.5)
    plate.arrow(167, top + 30, 167, top + 33.5)
    plate.text(3, top + 47.5, "Highlighted records differ between attempts. Grades are retrospective reference grades; "
               "histories record operations, not the agent's full reasoning.", fontsize=style.NOTE, color=style.MUTED)


def draw_stages(plate, stages, top, left=22, width=152, height=46, labels=STAGES, note=True, baseline="Direct code", key_x=4):
    """Supplementary Fig. 2 and Figure 1b: model-specific trajectories; open markers and dotted links are approximate reports."""
    x = key_x
    for model, (color, marker) in MODEL_STYLES.items():
        plate.mark(x + 1, top, marker, color, color)
        plate.text(x + 3.4, top, model, fontsize=style.TICK)
        x += 4.4 + 1.25 * len(model)
    plate.mark(x + 4, top, "o", INK, "white")
    plate.text(x + 6.4, top, "Approximate author report", fontsize=style.TICK)
    ax = plate.axes(left, top + 9, width, height)
    primary = STAGE_X[2]
    ax.annotate("", xy=(primary - .32, 31), xytext=(primary + .32, 31), arrowprops=dict(arrowstyle="-", linewidth=style.LW_LINK, color=style.MUTED))
    ax.text(primary, 33, "Primary experiments", ha="center", va="bottom", fontsize=style.NOTE, color=style.MUTED)
    ax.axhline(1, color=NEUTRAL_EDGE, linestyle="--", linewidth=style.LW_REFERENCE)
    ax.text(5.25, 1.06, f"{baseline} (1x)", ha="right", va="bottom", fontsize=style.NOTE, color=style.MUTED)
    for model in MODELS:
        block = stages[stages.model.eq(model)].sort_values("order")
        color, marker = MODEL_STYLES[model]
        for index in range(len(block) - 1):
            segment = block.iloc[index:index + 2]
            ax.plot(segment.plot_x, segment.ratio, color=color,
                    linestyle=":" if segment.approximate.any() else "-", linewidth=style.LW_LINK)
        for approximate, face in [(True, "white"), (False, color)]:
            points = block[block.approximate.eq(approximate)]
            ax.plot(points.plot_x, points.ratio, linestyle="none", marker=marker, color=color, markerfacecolor=face,
                    markersize=4, markeredgewidth=.8)
        for row in block.itertuples():
            offset, align = (0, 5.5), "center"
            if row.stage == "MCP execution":
                offset, align = ((-5, 0), "right") if row.plot_x < primary else ((5, 0), "left")
            label = f"~{row.ratio:.0f}x" if row.approximate else f"{row.ratio:.2f}x"
            ax.annotate(label, (row.plot_x, row.ratio), xytext=offset, textcoords="offset points",
                        ha=align, va="center" if row.stage == "MCP execution" else "bottom", fontsize=style.NOTE, color=color)
    ax.set_yscale("log")
    ax.set_ylim(.85, 40)
    ax.set_xlim(-.4, 5.4)
    ax.set_yticks([1, 2, 5, 10, 20], ["1x", "2x", "5x", "10x", "20x"])
    ax.minorticks_off()
    ax.set_ylabel(f"Galaxy/{baseline.lower()} token ratio")
    ax.set_xticks(range(len(STAGES)), labels)
    if note:
        plate.text(4, top + 63, "Sequential development; not a controlled ablation.", fontsize=style.NOTE, color=style.MUTED)
    return ax


FIGURE1_LEGEND = """# Figure 1 | Galaxy enables structured execution of agent-directed analyses with comparable analytical accuracy

**a,** Agent-directed planning and Galaxy-mediated execution. The agent plans the analysis, selects tools and parameters and interprets outputs; Galaxy-MCP provides tool discovery, dataset handling and job submission and monitoring (bidirectional arrows: iterative tool use and execution feedback); Galaxy runs each job with established tools or user-defined tools (UDTs), managed dependencies and remote computation. Each job's input datasets, tool and version, parameters, intermediate and final outputs are recorded in an analysis history that researchers can inspect, compare, validate, correct, rerun, share and reuse. The dashed arrow marks analytical feedback from researchers, an interaction Galaxy supports but that was not evaluated in this study. **b,** Study design: matched tasks under Galaxy-mediated and direct code execution with one agent harness and three independent attempts per task, model and condition (3,780 assigned runs). GPT-5.5 was not evaluated on WorkflowBench. Statistical pairing between conditions is at the task or data-capsule level, not the replicate level. **c,** Final-answer accuracy on BixBench-Verified-50 by model and pooled across models (150 runs per model and condition). **d,** Mean official submission score on CompBioBench by model and pooled; no interval is shown because official item-level grades are unavailable. **e,** Percentage of required WorkflowBench outputs passed by model and pooled (GPT-5.6 Sol, GPT-5.6 Luna and DeepSeek V4 Pro; three runs each), with equal weight per task.

Blue circles, Galaxy; orange squares, direct code; larger symbols, all models. Horizontal bars in c and e, 95% percentile bootstrap intervals of each condition score (200,000 resamples, seed 20261028), resampling 33 BixBench data capsules or 10 WorkflowBench tasks; they are not paired-difference intervals. Comparable observed accuracy is not a test of equivalence or non-inferiority.
"""

FIGURE2_LEGEND = """# Figure 2 | Galaxy histories expose analytical failures and provide a basis for validating agent-generated analyses

**a,** Required outputs passed in the multiplex imaging WorkflowBench task with Galaxy's installed tools (70 of 81) and with direct code execution (7 of 81); one task, three models, three independent attempts and nine required outputs per condition. **b,** Classification of 45 BixBench failures traced through execution logs into knowledge errors, in which agents selected an inappropriate analytical approach, and execution errors, in which an approach was implemented incorrectly (Galaxy, n = 24; direct code, n = 21). Four traced failures with no identified agent mistake (three Galaxy, one direct code) are excluded. The lower bar shows that 7 of the 12 classified Galaxy execution errors could be identified directly from the corresponding analysis histories; direct-code failures were not assessed for history inspectability. One reviewer assigned all labels retrospectively, with knowledge of the accepted answers (Supplementary Table 2). **c,** Repeated attempts on BixBench-Verified-50 (200 task-model groups per condition) and WorkflowBench (261 required-output-model groups per condition). Left, unweighted distribution of groups by the number of correct attempts out of three; counts are shown for zero and three correct attempts. Right, single-attempt correctness (mean), majority correctness (at least two of three attempts correct), any-attempt correctness (at least one of three attempts correct) and, for WorkflowBench, the best complete run (the highest-scoring single run per task and model). WorkflowBench correctness weights tasks equally, so it cannot be computed from the unweighted counts at left. Majority correctness uses reference grades and is not majority voting. Any-attempt correctness and best complete run are oracle upper bounds based on reference grades, not selection methods; on WorkflowBench, any-attempt correctness can combine correct outputs from different attempts (output level, 86.5% Galaxy and 70.9% direct code), whereas the best complete run selects one whole history (83.0% Galaxy and 67.9% direct code). **d,** Proposed history-based validation, illustrated with three verified public Galaxy histories of the same BixBench question (bix-28-q3, median PhyKIT long-branch score of gene 996662at2759) attempted by GPT-5.6 Sol. All three histories ran PhyKIT metrics 0.2.0+galaxy0 in verbose mode and recorded four per-taxon scores with median -30.455; attempt 1 additionally ran the tool in non-verbose mode and reported its single value, 146.3023 (highlighted records). Correct and incorrect labels are retrospective reference grades. Researchers could compare such records across attempts, select or correct operations, and rerun, share and reuse the reviewed analysis; this is a proposed application of existing Galaxy capabilities, not an experimentally evaluated human validation procedure. Histories record computational operations, not the agent's full reasoning. Token use across interface-engineering stages is shown in Supplementary Fig. 2.
"""

STAGES_LEGEND = ("Galaxy-to-direct-code ratio of mean tokens per run on BixBench-Verified-50 across sequential interface-development stages, by model (blue circles, GPT-5.5; orange squares, GPT-5.6 Sol; green triangles, GPT-5.6 Luna; pink diamonds, DeepSeek V4 Pro). "
    "Stages: initial tests without an MCP server (baseline), initial prompts and skills, refined prompts and skills (measured GPT-5.5 rerun), Galaxy-MCP execution (the primary experiments, all four models), compact replies and longer intervals between job-status checks. "
    "Open symbols and dotted links are approximate author reports for GPT-5.5 (~20x and ~8x), not run-reproduced; filled symbols are measured from archived run totals (GPT-5.5 5.48x and 2.81x; GPT-5.6 Sol 3.45x, 2.42x and 1.53x; GPT-5.6 Luna 6.29x; DeepSeek V4 Pro 3.30x). "
    "Lines connect stages of the same model only; GPT-5.5 and GPT-5.6 Sol trajectories are not one continuous improvement, and the final GPT-5.6 Sol batch reuses the direct-code baseline. "
    "Where measured, Galaxy accuracy under each stage's historical scoring was 139 of 150 runs for GPT-5.5 after refined prompts and 136-137 of 150 at the MCP and longer-wait stages; compact-reply accuracy is unavailable (source data). "
    "Development was sequential, not a controlled ablation.")


def write_tables(name, sheets, legend_text):
    folder = OUT / name
    dataset = folder / "dataset"
    dataset.mkdir(parents=True, exist_ok=True)
    if name == "fig1_performance":
        identity = "Figure 1 | Structured execution with comparable analytical accuracy"
        endpoints = "a: conceptual architecture; b: assigned runs; c: BixBench reviewed answer acceptance; d: official CompBioBench submission points; e: WorkflowBench required outputs passed"
        units = "Scores and limits: percent; paired differences: percentage points; study design: task/model/condition/replicate/run counts"
        uncertainty = f"c,e: 95% condition-score percentile bootstrap intervals, {DRAWS} draws, seed {SEED}; BixBench dataset clusters and WorkflowBench tasks. d: no interval. Paired-difference intervals are separate, not score error bars."
    else:
        identity = "Figure 2 | Galaxy histories expose analytical failures and provide a basis for validating agent-generated analyses"
        endpoints = "a: imaging required outputs passed; b: classified BixBench knowledge/execution failures and Galaxy execution errors identifiable from histories; c: single/majority/any-attempt correctness for BixBench-Verified-50 and WorkflowBench plus WorkflowBench run-level best attempt (CompBioBench reconstructed-key diagnostics kept in repeat_diagnostics only, NOT official points); d: conceptual diagram, no data"
        units = "Imaging: counts and percent; audit: case counts; repeat diagnostics: percent"
        uncertainty = "Descriptive estimates; no confidence intervals. Audit denominator excludes unresolved cases. Majority/oracle/best-run correctness uses ground truth, not deployable selection."
    metadata = pd.DataFrame([
        {"field": "figure", "value": identity},
        {"field": "endpoints", "value": endpoints},
        {"field": "units", "value": units},
        {"field": "uncertainty", "value": uncertainty},
        {"field": "legend", "value": "../legend.md"},
        {"field": "source_data", "value": "source_data.csv"},
        {"field": "source_fingerprints", "value": "../../inputs.csv"},
        {"field": "tool_model", "value": TOOL},
    ])
    sheets = {"read_me": metadata, **sheets}
    for label, table in sheets.items():
        table.to_csv(dataset / f"{label}.csv", index=False, lineterminator="\n", float_format="%.12g")
    with pd.ExcelWriter(dataset / f"{name}_source_data.xlsx", engine="openpyxl") as writer:
        for label, table in sheets.items():
            table.to_excel(writer, sheet_name=label[:31], index=False)
        workbook = writer.book
        workbook.properties.creator = TOOL
        for sheet in workbook:
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for column in sheet.columns:
                sheet.column_dimensions[column[0].column_letter].width = min(65, max(12, len(str(column[0].value))+2))
    (folder / "legend.md").write_text(legend_text, encoding="utf8")
    code = folder / "code"
    code.mkdir(exist_ok=True)
    (code / "make_figure.py").write_text('"""Regenerate the two aligned main figures and verify their source data."""\n'
        'import runpy\nimport sys\nfrom pathlib import Path\n'
        'root = Path(__file__).resolve().parents[4]\nsys.path.insert(0, str(root / "analysis"))\n'
        'runpy.run_path(str(root / "analysis/build_agent_workbench_figures.py"), run_name="__main__")\n', encoding="utf8")


def verify_outputs():
    import pymupdf as fitz
    report = []
    for name, height, panels in [("fig1_performance", FIG1_HEIGHT, 5), ("fig2_interface", FIG2_HEIGHT, 4)]:
        folder = OUT / name
        document = fitz.open(folder / "output" / f"{name}.pdf")
        assert len(document) == 1
        page = document[0]
        same([page.rect.width, page.rect.height], np.array([180, height]) / 25.4 * 72, "PDF dimensions", atol=.001)
        assert all(document.extract_font(font[0])[3] for font in page.get_fonts()), "unembedded font"
        assert not page.get_images(), "unexpected rasterized PDF artwork"
        text = page.get_text()
        assert "WorkflowBench" in text and "Galaxy" in text
        spans = [span for block in page.get_text("dict")["blocks"] if "lines" in block
                 for line in block["lines"] for span in line["spans"]]
        for index, first in enumerate(spans):
            for second in spans[index+1:]:
                overlap = fitz.Rect(first["bbox"]) & fitz.Rect(second["bbox"])
                assert overlap.width <= 1 or overlap.height <= 2, (first["text"], second["text"])
        workbook = load_workbook(folder / "dataset" / f"{name}_source_data.xlsx", read_only=True, data_only=True)
        assert "source_data" in workbook.sheetnames
        for sheet in workbook:
            table = pd.read_csv(folder / "dataset" / f"{sheet.title}.csv")
            assert sheet.max_row == len(table)+1 and sheet.max_column == len(table.columns), sheet.title
            exported = pd.DataFrame(list(sheet.values)[1:], columns=list(sheet.values)[0])
            for column in table.select_dtypes(include="number"):
                assert np.allclose(pd.to_numeric(exported[column]).astype(float), table[column],
                                   equal_nan=True, rtol=1e-10, atol=1e-9), (sheet.title, column)
        with Image.open(folder / "output" / f"{name}.png") as preview:
            assert preview.width >= 180 / 25.4 * 300
            assert preview.info["dpi"][0] >= 449
        report.append(dict(figure=name, panels=panels, width_mm=180, height_mm=height,
            embedded_fonts=True, raster_images_in_pdf=0, png_dpi=450, source_workbook_checked=True))
        workbook.close()
        document.close()
    (OUT / "verification.json").write_text(json.dumps(dict(figures=report,
        bootstrap=dict(draws=DRAWS, seed=SEED, type="condition-score percentile intervals"),
        checked="cohort, scoring, imaging, audit denominators, repeat weighting, archived stages, PDF bounds/fonts and workbook shapes",
        visual_review="Automated checks do not establish visual quality; inspect output PNGs",
        tool="Cortex Code", model="claude-opus-5-5"), indent=2)+"\n", encoding="utf8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tables = prepare()
    fig1 = dict(source_data=tables["scores"], study_design=tables["design"], score_runs=tables["score_runs"],
        official_submissions=tables["official_submissions"], bixbench_clusters=tables["clusters"],
        paired_differences=tables["paired_differences"])
    repeat_points = tables["repeat"].melt(
        id_vars=["panel", "benchmark", "condition", "endpoint", "evidence_status", "source", "weighting", "groups"],
        value_vars=["single", "majority", "oracle"], var_name="metric", value_name="accuracy_pct")
    repeat_points = repeat_points[repeat_points.benchmark.isin(REPEAT_BENCHMARKS)].reset_index(drop=True)
    repeat_points["marker"] = repeat_points.metric.map({"single": "filled circle", "majority": "open triangle", "oracle": "open square"})
    best = tables["repeat"][tables["repeat"].benchmark.eq("WorkflowBench")].set_index("condition").best_run
    # The legend quotes these values; keep it in step with the data.
    same(best.loc[CONDITIONS].round(1), [83.0, 67.9], "run-level best attempt quoted in legend")
    best_points = tables["repeat"][tables["repeat"].benchmark.eq("WorkflowBench")][
        ["panel", "benchmark", "condition", "endpoint", "evidence_status", "source", "weighting", "groups", "best_run"]].rename(
        columns={"best_run": "accuracy_pct"}).assign(metric="best_run", marker="text only",
        weighting="best complete run per task/model; equal tasks")
    fig2 = dict(source_data=pd.concat([tables["imaging"], tables["classification"], repeat_points, best_points], ignore_index=True),
        imaging=tables["imaging"], imaging_outputs=tables["imaging_outputs"], classifications=tables["classification"],
        audit_all49=tables["audit"], repeat_diagnostics=tables["repeat"], repeat_points=repeat_points,
        history_example=tables["history"])
    write_tables("fig1_performance", fig1, FIGURE1_LEGEND)
    write_tables("fig2_interface", fig2, FIGURE2_LEGEND)
    figure1(tables)
    figure2(tables)
    INPUTS.update([Path(__file__).resolve(), ROOT / "analysis/benchmark_records.py", ROOT / "analysis/site_data.py",
        ROOT / "analysis/verify_outline_claims.py", ROOT / "figures/agent_workbench/plot_style.py",
        ROOT / "manuscript/results.qmd", ROOT / "analysis/extract_agent_workbench_references.py",
        OUT / "design_reference/README.md", OUT / "design_reference/slide15.png", OUT / "design_reference/slide20.png"])
    fingerprints = pd.DataFrame([dict(path=path.relative_to(ROOT).as_posix(),
        sha256=hashlib.sha256(path.read_bytes() if path.suffix == ".png" else path.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        hash_policy="raw bytes" if path.suffix == ".png" else "LF-normalized bytes")
        for path in sorted(INPUTS)])
    fingerprints.to_csv(OUT / "inputs.csv", index=False, lineterminator="\n")
    verify_outputs()
    (OUT / "README.md").write_text('''# Main figures

Figures 1 and 2 of the manuscript (`manuscript/results.qmd`).

- [Figure 1](fig1_performance/output/fig1_performance.pdf): Galaxy-MCP, study design and accuracy on the three benchmarks ([legend](fig1_performance/legend.md)).
- [Figure 2](fig2_interface/output/fig2_interface.pdf): imaging outputs, BixBench failure classification with history-identifiable errors, repeated-attempt distributions beside the correctness metrics, and proposed history-based validation drawn from three verified public Galaxy histories ([legend](fig2_interface/legend.md)). The token-development panel is Supplementary Fig. 2, built by `analysis/build_agent_workbench_supplement.py`.
- Shared artwork specification (palette, fonts, line widths, panel labels) is in `plot_style.py`; both builders import it.
- Each figure has a 180-mm PDF, an editable-text SVG and a 450-dpi PNG in `output/`, and CSV source tables plus one Excel workbook in `dataset/`. Each workbook starts with a `read_me` sheet giving endpoints, units and uncertainty.
- `sources/` holds the archived inputs that are not in `data/site/`, with their provenance in `sources/sources_manifest.csv`.
- `inputs.csv` fingerprints every input; `verification.json` records the checks the build ran.
- `design_reference/` holds the slide images that fixed the layout of Figure 2c and Supplementary Fig. 2.

## Rebuild

From the repository root, run `python analysis/build_agent_workbench_figures.py`, then `python analysis/verify_agent_workbench_package.py --rebuild` to check figures, supplement and source data together.
Requires the repository Python packages plus numpy, openpyxl, beautifulsoup4 and pymupdf.

## Interpretation limits

WorkflowBench is the multi-step `iwc/long-chain` cohort, with equal task weights.
Error bars are condition-score bootstrap intervals, not paired-difference intervals; official CompBioBench scores have none.
The BixBench audit has 45 classified and 4 unresolved cases, labelled by one reviewer.
Majority and any-attempt correctness use the ground truth.
Token-stage accuracy uses each stage's historical scoring; compact-reply accuracy is unavailable.
No statistical equivalence or controlled ablation is claimed.

## Discrepancies with the December 2026 lab-meeting slides

Values follow the frozen exports, not the slides.
The slides give 3.67x for DeepSeek V4 Pro at the MCP stage; the frozen BixBench totals give 3.30x (pooled Galaxy total / pooled direct-code total, released DeepSeek V4 Pro via Codex), and 3.67x could not be reproduced from the exports.
The slides pair a `bix-16-q1` history screenshot with the `bix-52-q7` header example; these are different cases, and Figure 2d instead uses verified histories of `bix-28-q3`.
Older token figures (BixBench 4.2x, CompBioBench 2.7x, IWC 0.92x) come from earlier cohorts, including the IWC workflow-generation experiment, and are not used.
CompBioBench repeated-attempt distributions are not shown because official item-level grades are unavailable.

Generated with Cortex Code, model claude-opus-5-5; automated checks are not visual or author sign-off.
''', encoding="utf8")
    print("PASS: main-figure numerical reconciliation, rendering, PDF fonts/dimensions and source workbooks")
    print(OUT)


if __name__ == "__main__":
    main()
