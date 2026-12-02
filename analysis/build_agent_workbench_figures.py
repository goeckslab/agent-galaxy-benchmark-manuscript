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
from plot_style import C, G, GRID, INK, Plate, plt

OUT = ROOT / "figures/agent_workbench"
VERIFIED = ROOT / "data/outline_verification"
CONDITIONS = [sd.GALAXY, sd.CUSTOM]
COLORS = {sd.GALAXY: "#012c6c", sd.CUSTOM: "#80acdd"}
MARKERS = {sd.GALAXY: "o", sd.CUSTOM: "s"}
LABELS = {sd.GALAXY: "Galaxy", sd.CUSTOM: "Direct code"}
REPEAT_BENCHMARKS = ["BixBench-Verified-50", "WorkflowBench"]
TOOL = "Cortex Code; claude-opus-5-5"
MODELS = sd.MODELS
MODEL_STYLES = dict(zip(MODELS, [("#2a78d6", "o"), ("#e34948", "s"),
                                ("#1baf7a", "^"), ("#eda100", "D")]))
STAGES = ["Baseline", "Prompt and skills", "MCP execution", "Compact replies", "Longer waits"]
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
            all_failed=int(counts["sum"].eq(0).sum()), weighting="equal task/model groups"))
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
            groups=len(counts), all_failed=int(counts["sum"].eq(0).sum()),
            weighting="equal tasks; outputs/model groups averaged within each task"))
    for condition in CONDITIONS:
        counts = primary[primary.benchmark.eq("CompBioBench") & primary.condition.eq(condition)].groupby(
            ["task", "model"]).item_score.agg(["sum", "size"])
        assert counts["size"].eq(3).all() and len(counts) == 400
        repeat_rows.append(dict(benchmark="CompBioBench", condition=condition,
            single=100 * (counts["sum"] / 3).mean(), majority=100 * counts["sum"].ge(2).mean(),
            oracle=100 * counts["sum"].ge(1).mean(), groups=len(counts),
            all_failed=int(counts["sum"].eq(0).sum()), weighting="equal task/model groups"))
    repeat = pd.DataFrame(repeat_rows)
    verified_repeat = csv(VERIFIED / "replicate_diagnostics.csv")
    for row in repeat.itertuples():
        legacy_name = {"BixBench-Verified-50": "BixBench", "WorkflowBench": "IWC multi-step",
                       "CompBioBench": "CompBioBench"}[row.benchmark]
        reference = verified_repeat[(verified_repeat.benchmark == legacy_name) & (verified_repeat.condition == row.condition)].iloc[0]
        same([row.single, row.majority, row.oracle], reference[["single_pct", "two_passed_pct", "any_passed_pct"]].astype(float), "replicate diagnostics")
        if row.benchmark == "WorkflowBench":
            same(row.best_run, float(reference.best_run_pct), "run-level best attempt")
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
        repeat=repeat)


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
    stages["plot_x"] = stages["order"]
    mcp = stages.stage.eq("MCP execution")
    stages.loc[mcp, "plot_x"] += stages.loc[mcp, "model"].map(
        dict(zip(MODELS, [-.07, -.07, .07, .07])))
    stages["accuracy_pct"] = 100 * stages.correct / stages.galaxy_runs
    stages["ratio_definition"] = "(Galaxy total / Galaxy runs) / (custom-code total / custom-code runs)"
    stages["comparison_limit"] = "sequential development, not a controlled ablation; Sol reuses custom-code baseline"
    current = data[(data.benchmark == "BixBench") & data.condition.eq(sd.GALAXY) & data.model.isin(MODELS[:2])]
    reviewed = current.groupby("model").agg(reviewed_correct=("item_score", "sum"),
        raw_correct=("raw_status", lambda values: values.eq("pass").sum()), runs=("item_score", "size")).reset_index()
    same(reviewed.reviewed_correct, [140, 139], "current reviewed Galaxy scores")
    return stages, reviewed


def legend(plate, y):
    for x, condition in [(116, sd.GALAXY), (143, sd.CUSTOM)]:
        plate.mark(x, y, MARKERS[condition], COLORS[condition], COLORS[condition])
        plate.text(x + 3, y, LABELS[condition], fontsize=6)


def grid(ax, axis="y"):
    ax.grid(axis=axis, color=GRID, linewidth=.45)
    ax.set_axisbelow(True)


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
        assert 5 <= artist.get_fontsize() <= 7, (artist.get_text(), artist.get_fontsize())
    stamp = datetime(2026, 11, 30, tzinfo=timezone.utc)
    plate.fig.savefig(folder / f"{name}.pdf", metadata={"Creator": TOOL, "CreationDate": stamp, "ModDate": stamp})
    plate.fig.savefig(folder / f"{name}.svg", metadata={"Date": "2026-11-30"})
    plate.fig.savefig(folder / f"{name}.png", dpi=450)
    plt.close(plate.fig)


def figure1(tables):
    plate = Plate(171)
    plate.heading(3, 5, "a", "Agents plan; Galaxy executes and records; researchers review")
    for x, width, heading, details in [
        (4, 30, "Agent", "Plans the analysis\nChooses tools\nSets parameters"),
        (44, 34, "Galaxy-MCP", "Discovery and skills\nDataset handling\nJob execution"),
        (88, 43, "Galaxy", "Curated tools + UDTs\nManaged dependencies\nRemote computation"),
        (141, 35, "Researcher", "Inspects histories\nValidates results\nShares and reruns"),
    ]:
        plate.box(x, 11, width, 28)
        plate.text(x+width/2, 16, heading, ha="center", weight="bold", fontsize=7)
        plate.text(x+width/2, 28, details, ha="center", fontsize=6, linespacing=1.6)
    for start, end in [(34, 44), (78, 88), (131, 141)]:
        plate.arrow(start, 25, end, 25)
    plate.box(88, 42, 88, 11)
    plate.arrow(109, 39, 109, 42)
    plate.text(132, 47.5, "History: tool, version, parameters, inputs and outputs", ha="center", fontsize=6)
    plate.text(4, 47, "UDTs: agent-written code executed and recorded by Galaxy", fontsize=6)

    plate.heading(3, 62, "b", "Matched tasks, two execution conditions, three independent attempts")
    design = tables["design"]
    for x, row in zip([4, 63, 122], design.itertuples()):
        plate.box(x, 68, 54, 24)
        plate.text(x+27, 73, row.benchmark, ha="center", weight="bold", fontsize=6.5)
        plate.text(x+27, 80, f"{row.tasks} tasks | {row.models} models | 2 conditions", ha="center", fontsize=6)
        plate.text(x+27, 87, f"3 attempts = {row.assigned_runs:,} assigned runs", ha="center", fontsize=6)
    plate.text(4, 97, "Same agent harness; Galaxy-mediated versus direct code execution. Total: 3,780 assigned runs.", fontsize=6)
    legend(plate, 103)
    for left, letter, benchmark, title, models in [
        (14, "c", "BixBench-Verified-50", "BixBench-Verified-50", MODELS),
        (74, "d", "CompBioBench", "CompBioBench", MODELS),
        (134, "e", "WorkflowBench", "WorkflowBench", MODELS[1:]),
    ]:
        plate.heading(left-10, 109, letter, title)
        ax = plate.axes(left, 116, 41, 35)
        labels = [*models, "Pooled"]
        for offset, condition in [(-.13, sd.GALAXY), (.13, sd.CUSTOM)]:
            block = tables["scores"][(tables["scores"].benchmark == benchmark) & tables["scores"].condition.eq(condition)].set_index("model").loc[labels]
            xvalues = np.arange(len(labels)) + offset
            if block.lower_95.notna().all():
                ax.errorbar(xvalues, block.score,
                    yerr=np.vstack([block.score-block.lower_95, block.upper_95-block.score]),
                    fmt=MARKERS[condition], color=COLORS[condition], markersize=3, capsize=1.5, elinewidth=.7,
                    markeredgewidth=.6)
            else:
                ax.plot(xvalues, block.score, linestyle="none", marker=MARKERS[condition], color=COLORS[condition], markersize=3)
        short = {"GPT-5.5": "5.5", "GPT-5.6 Sol": "Sol", "GPT-5.6 Luna": "Luna", "DeepSeek V4 Pro": "DeepSeek", "Pooled": "All"}
        ax.set_xticks(np.arange(len(labels)), [short[label] for label in labels], fontsize=5.5)
        ax.set_ylim(0, 103)
        ax.set_yticks([0, 25, 50, 75, 100], [0, 25, 50, 75, 100], fontsize=6)
        ax.set_xlim(-.5, len(labels)-.5)
        ax.set_ylabel("Score (%)" if letter == "c" else "", fontsize=6)
        grid(ax)
        footer = {"c": "Reviewed acceptance; 50 tasks", "d": "Official points; no paired CI", "e": "Required outputs; equal task weights"}[letter]
        plate.text(left+20, 162, footer, fontsize=5.5, ha="center")
    save_figure(plate, "fig1_performance")


def figure2(tables):
    plate = Plate(215)
    plate.heading(3, 5, "a", "Established tools: multiplex imaging outputs")
    plate.heading(93, 5, "b", "Galaxy histories exposed execution errors")
    ax = plate.axes(28, 14, 55, 32)
    for ypos, row in enumerate(tables["imaging"].itertuples()):
        ax.barh(ypos, row.score, color=COLORS[row.condition], height=.42)
        ax.text(row.score+2, ypos, f"{row.correct}/{row.required}", va="center", fontsize=6)
    ax.set_yticks([0, 1], [LABELS[c] for c in CONDITIONS], fontsize=6)
    ax.set_xlim(0, 116)
    ax.set_xticks([0, 50, 100], [0, 50, 100], fontsize=6)
    ax.set_xlabel("Required outputs passed (%)", fontsize=6)
    ax.invert_yaxis()
    grid(ax, "x")
    plate.text(4, 58, "One task; 3 models x 3 attempts x 9 outputs", fontsize=6)
    ax = plate.axes(120, 14, 55, 32)
    classes = tables["classification"]
    for ypos, condition in enumerate(CONDITIONS):
        block = classes[classes.condition.eq(condition)].set_index("category")
        start = 0
        for category, shade in [("Knowledge", "#012c6c"), ("Execution", "#b5d1ef")]:
            count = int(block.loc[category, "runs"])
            ax.barh(ypos, count, left=start, height=.42, color=shade, edgecolor=shade)
            if category == "Execution" and condition == sd.GALAXY:
                # Hatched share: execution errors judged identifiable from the Galaxy history.
                shown = int(block.loc[category, "visible_in_history"])
                ax.barh(ypos, shown, left=start, height=.42, color="none", edgecolor="#012c6c", hatch="////", linewidth=0)
            ax.text(start+count/2, ypos, str(count), color="white" if category == "Knowledge" else INK,
                va="center", ha="center", fontsize=6, bbox=None if category == "Knowledge" else dict(facecolor="#b5d1ef", edgecolor="none", pad=.6))
            start += count
    ax.set_yticks([0, 1], [LABELS[c] for c in CONDITIONS], fontsize=6)
    ax.set_xlim(0, 25)
    ax.set_xticks([0, 12, 24], [0, 12, 24], fontsize=6)
    ax.set_xlabel("Classified failures (count)", fontsize=6)
    ax.invert_yaxis()
    grid(ax, "x")
    shown = int(classes.loc[classes.category.eq("Execution") & classes.condition.eq(sd.GALAXY), "visible_in_history"].item())
    plate.text(94, 58, f"Dark: knowledge | light: execution | hatched: {shown} of 12 identifiable from histories", fontsize=5.5)
    plate.text(94, 64, "45 of 49 traced; 4 unresolved (3 Galaxy, 1 direct code)", fontsize=5.5)

    plate.heading(3, 73, "c", "Repeated attempts: correct alternatives often existed")
    for xpos, marker, face, label in [(55, "o", COLORS[sd.GALAXY], "Single"),
            (85, "^", "white", "Majority"), (119, "s", "white", "Any attempt correct")]:
        plate.mark(xpos, 81, marker, COLORS[sd.GALAXY], face)
        plate.text(xpos+3, 81, label, fontsize=6)
    ax = plate.axes(53, 87, 120, 46)
    positions = [3.2, 2.2, .4, -.6]
    row_labels = []
    units = {"BixBench-Verified-50": "unit: task-model answer", "WorkflowBench": "unit: required output"}
    for index, benchmark in enumerate(REPEAT_BENCHMARKS):
        for condition_index, condition in enumerate(CONDITIONS):
            ypos = positions[2*index+condition_index]
            row = tables["repeat"][(tables["repeat"].benchmark == benchmark) & tables["repeat"].condition.eq(condition)].iloc[0]
            values = row[["single", "majority", "oracle"]].astype(float)
            ax.hlines(ypos, values.min(), values.max(), color="#d8e4f2", linewidth=3, zorder=1)
            for metric, marker, offset, align in [("single", "o", (-5, -8), "right"),
                    ("majority", "^", (0, 6), "center"), ("oracle", "s", (5, -8), "left")]:
                ax.plot(row[metric], ypos, marker=marker, color=COLORS[condition],
                    markerfacecolor=COLORS[condition] if metric == "single" else "white",
                    markersize=4, markeredgewidth=.9, zorder=3)
                ax.annotate(f"{row[metric]:.1f}", (row[metric], ypos), xytext=offset,
                    textcoords="offset points", ha=align, fontsize=5.5, color=INK)
            row_labels.append(LABELS[condition])
        middle = sum(positions[2*index:2*index+2])/2
        page_y = 87 + 46*(4-middle)/5.4
        plate.text(4, page_y - 2.2, benchmark, fontsize=6, weight="bold")
        plate.text(4, page_y + 2.2, units[benchmark], fontsize=5.5)
    ax.set_yticks(positions, row_labels, fontsize=5.5)
    for tick, condition in zip(ax.get_yticklabels(), CONDITIONS*2):
        tick.set_color(COLORS[condition])
    ax.set_ylim(-1.4, 4)
    ax.set_xlim(50, 100)
    ax.set_xticks([50, 60, 70, 80, 90, 100], [50, 60, 70, 80, 90, 100], fontsize=6)
    ax.set_xlabel("Correct (%)", fontsize=6)
    grid(ax, "x")
    best = tables["repeat"][tables["repeat"].benchmark.eq("WorkflowBench")].set_index("condition").best_run
    plate.text(4, 143, "Any-attempt correctness uses the ground truth: an upper bound, not a selection method.", fontsize=5.5)
    plate.text(4, 148, f"WorkflowBench any-attempt is output-level; best single complete run: {best[sd.GALAXY]:.1f} Galaxy, "
               f"{best[sd.CUSTOM]:.1f} direct code.", fontsize=5.5)

    plate.heading(3, 157, "d", "Proposed application (not evaluated): history-based validation of independent attempts")
    plate.box(3, 166, 22, 30)
    plate.text(14, 181, "Biological\nquestion", ha="center", fontsize=6, weight="bold")
    for index in range(3):
        y = 166 + index*11
        plate.box(32, y, 22, 8)
        plate.text(43, y+4, f"Agent attempt {index+1}", ha="center", fontsize=5.5)
        plate.box(61, y, 26, 8, color="#dbe7f3")
        plate.text(74, y+4, f"Galaxy history {index+1}", ha="center", fontsize=5.5)
        plate.arrow(25, 181, 32, y+4)
        plate.arrow(54, y+4, 61, y+4)
        plate.arrow(87, y+4, 94, 181)
    plate.box(94, 164, 40, 34)
    plate.text(114, 169, "Researcher compares", ha="center", fontsize=6, weight="bold")
    plate.text(114, 183.5, "tools and versions\nparameters\ninput datasets\nintermediate outputs", ha="center", fontsize=5.5, linespacing=1.5)
    plate.arrow(134, 181, 140, 181)
    plate.box(140, 166, 17, 30)
    plate.text(148.5, 181, "Select or\ncorrect\noperations", ha="center", fontsize=5.5, linespacing=1.5)
    plate.arrow(157, 181, 161, 181)
    plate.box(161, 166, 17, 30)
    plate.text(169.5, 181, "Rerun,\nshare and\nreuse", ha="center", fontsize=5.5, linespacing=1.5)
    plate.text(4, 206, "Conceptual illustration of existing Galaxy capabilities motivated by panels b and c; "
               "human validation was not measured.", fontsize=5.5)
    save_figure(plate, "fig2_interface")


def draw_stages(plate, stages, top):
    """Token-development panel, shared by Supplementary Fig. 2."""
    for xpos, model, label in zip([22, 63, 101, 137], MODELS, ["GPT-5.5", "Sol", "Luna", "DeepSeek"]):
        color, marker = MODEL_STYLES[model]
        plate.mark(xpos, top, marker, color, color)
        plate.text(xpos+3, top, label, fontsize=6)
    ax = plate.axes(18, top+7, 154, 30)
    ax.axvspan(1.72, 2.28, color="#eef2f7", zorder=0)
    ax.axhline(1, color="#555559", linestyle="--", linewidth=.7)
    ax.text(2, 32, "all four models", ha="center", va="top", fontsize=5)
    ax.text(3, 1.08, "direct code (1x)", ha="center", va="bottom", fontsize=5)
    for model in MODELS:
        block = stages[stages.model.eq(model)].sort_values("order")
        color, marker = MODEL_STYLES[model]
        positions = block.plot_x
        for index in range(len(block)-1):
            segment = block.iloc[index:index+2]
            ax.plot(segment.plot_x, segment.ratio, color=color,
                linestyle=":" if segment.approximate.any() else "-", linewidth=.9)
        ax.plot(positions, block.ratio, linestyle="none", marker=marker, color=color, markersize=4, markeredgewidth=.7)
        for xpos, row in zip(positions, block.itertuples()):
            offset, align = (0, 6), "center"
            if row.stage == "MCP execution":
                offset, align = ((-6, 2), "right") if model in MODELS[:2] else ((6, 2), "left")
                if model == "GPT-5.5":
                    offset = (-6, -7)
            if row.order == 1.18:
                offset, align = (-5, -10), "right"
            label = f"~{row.ratio:.0f}x*" if row.approximate else f"{row.ratio:.2f}x"
            ax.annotate(label, (xpos, row.ratio), xytext=offset, textcoords="offset points",
                ha=align, fontsize=5.5, color=color)
    ax.set_yscale("log")
    ax.set_ylim(.85, 36)
    ax.set_xlim(-.22, 4.22)
    ax.set_yticks([1, 2, 5, 10, 20], ["1x", "2x", "5x", "10x", "20x"], fontsize=5.5)
    ax.minorticks_off()
    ax.set_ylabel("Galaxy / direct-code\ntokens (log)", fontsize=6)
    ax.set_xticks(range(5), STAGES, fontsize=5.5)
    grid(ax)
    plate.text(4, top+48, "* Approximate author reports, not run-reproduced. Sequential development, not a controlled ablation.", fontsize=5.5)
    return ax

FIGURE1_LEGEND = """# Figure 1 | Galaxy enables structured execution of agent-directed analyses with comparable analytical accuracy

**a,** Galaxy-MCP connects agent-directed planning with Galaxy-mediated execution. Agents use MCP tools and skills for tool discovery, parameter specification, dataset handling and job orchestration; Galaxy runs each job with versioned tools and managed dependencies on remote infrastructure and records its tool, version, parameters, inputs and outputs in a history accessible to researchers. When needed, agents write user-defined tools (UDTs), which Galaxy executes and records like any other job. **b,** Study design. Galaxy-mediated and direct code execution were compared on BixBench-Verified-50, CompBioBench and WorkflowBench, with four models (three on WorkflowBench) and three independent runs per task and condition (3,780 assigned runs). **c,** Final-answer accuracy on BixBench-Verified-50 by model and condition (150 runs per model and condition). **d,** Mean official score on CompBioBench by model and condition; no interval is shown because the benchmark reports aggregate submission scores. **e,** Percentage of required WorkflowBench outputs produced correctly by model and condition (GPT-5.6 Sol, GPT-5.6 Luna and DeepSeek V4 Pro; three runs each), with equal weight per task.

Dark-blue circles, Galaxy; light-blue squares, direct code. 5.5, GPT-5.5; Sol, GPT-5.6 Sol; Luna, GPT-5.6 Luna; DeepSeek, DeepSeek V4 Pro; All, pooled models. Error bars in c and e, 95% percentile bootstrap intervals of each condition score (200,000 resamples, seed 20261028), resampling 33 BixBench dataset clusters or 10 WorkflowBench tasks; they are not paired-difference intervals.
"""

FIGURE2_LEGEND = """# Figure 2 | Galaxy histories expose analytical failures and provide a basis for validating agent-generated analyses

**a,** Required outputs produced correctly in the multiplex imaging WorkflowBench task with Galaxy's installed tools (70 of 81) and with direct code execution (7 of 81); 3 models x 3 attempts x 9 outputs per condition. **b,** Classification of 45 BixBench failures traced through execution logs into knowledge errors, in which agents selected an inappropriate analytical approach, and execution errors, in which an approach was implemented incorrectly (Galaxy, n = 24; direct code, n = 21). Seven of the 12 classified Galaxy execution errors could be identified directly from the corresponding analysis histories (hatched). Four traced failures with no identified agent mistake are excluded (Supplementary Table 2); one reviewer assigned the labels, with knowledge of the correct answer. **c,** Correctness of single attempts (filled circle, mean), majority correctness (open triangle, at least two of three attempts correct) and any-attempt correctness (open square, at least one of three attempts correct) on BixBench-Verified-50 and WorkflowBench, by execution condition. The evaluation unit is the task-model answer for BixBench-Verified-50 (200 per condition) and the required output for WorkflowBench (261 output-model combinations per condition, equal task weights). Majority and any-attempt correctness are computed with the ground truth and are not answer-voting procedures; any-attempt correctness is a ground-truth-based upper bound at the corresponding unit. On WorkflowBench, correct outputs can come from different attempts; choosing the best single complete run per task and model gives 83.0% (Galaxy) and 67.9% (direct code). **d,** Proposed history-based validation of independent analytical attempts. Galaxy histories preserve the tools, versions, parameters, input datasets and intermediate outputs underlying each attempt, allowing researchers to compare analytical operations, investigate errors, and select, correct, rerun and reuse analyses. This panel illustrates a potential application of Galaxy's existing capabilities rather than an experimentally evaluated human validation procedure. Token use across interface-engineering stages is shown in Supplementary Fig. 2.
"""

STAGES_LEGEND = ("Interface engineering on BixBench-Verified-50: Galaxy-to-direct-code ratio of mean tokens per run across development stages, by model (blue circles, GPT-5.5; red squares, GPT-5.6 Sol; green triangles, GPT-5.6 Luna; yellow diamonds, DeepSeek V4 Pro). "
    "Stages: initial tests without an MCP server (baseline), refined prompts and skills, Galaxy-MCP execution (shaded; the primary experiments), compact replies, and longer intervals between job-status checks. Baseline (~20x) and the first prompt-and-skills round (~8x) are approximate author reports (dotted links); the other points are measured. The primary experiments' MCP ratios were GPT-5.5 2.81x, Sol 3.45x, Luna 6.29x and DeepSeek 3.30x. The measured GPT-5.5 prompt-and-skills rerun (5.48x) connects to MCP with a solid blue line; Sol continues through compact replies (2.42x) and longer waits (1.53x). Galaxy accuracy, under each stage's historical scoring, was 139 of 150 runs for GPT-5.5 after prompt and skills and 136-137 of 150 at the MCP and longer-wait stages; compact-reply accuracy is unavailable (source data). Development was sequential, not a controlled ablation.")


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
    for name, height, panels in [("fig1_performance", 171, 5), ("fig2_interface", 215, 4)]:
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
        audit_all49=tables["audit"], repeat_diagnostics=tables["repeat"], repeat_points=repeat_points)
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
- [Figure 2](fig2_interface/output/fig2_interface.pdf): imaging outputs, BixBench failure classification with history-identifiable errors, repeated attempts, and a conceptual panel of proposed history-based validation ([legend](fig2_interface/legend.md)). The token-development panel is Supplementary Fig. 2, built by `analysis/build_agent_workbench_supplement.py`.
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

Generated with Cortex Code, model claude-opus-5-5; automated checks are not visual or author sign-off.
''', encoding="utf8")
    print("PASS: main-figure numerical reconciliation, rendering, PDF fonts/dimensions and source workbooks")
    print(OUT)


if __name__ == "__main__":
    main()
