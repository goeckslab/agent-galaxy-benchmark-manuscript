"""Build the two-condition circos overview from frozen exports; no network calls.

Run from any directory: python figures/circos_plot/make_figure.py
All generated artifacts stay beside this script. No aggregate scores are inferred
from the plot: CompBioBench item matches are diagnostic and WorkflowBench dots
are output checkpoints, not equal-task-weighted benchmark scores.
"""
from __future__ import annotations

import hashlib
from io import BytesIO
import json
import math
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("SOURCE_DATE_EPOCH", "1796256000")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.markers import MarkerStyle
from matplotlib.patches import Patch, Wedge
import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import site_data as sd

MODELS = ["GPT-5.6 Sol", "GPT-5.6 Luna", "DeepSeek V4 Pro", "GPT-5.5"]
assert sorted(MODELS) == sorted(sd.MODELS)
CONDITIONS = ["Galaxy", "Custom code"]
BENCHMARKS = ["BixBench", "CompBioBench", "IWC-WorkflowBench"]
WORKFLOW_LABELS = {
    "task-01": "genome-assembly", "task-02": "ATAC-seq", "task-03": "16S-amplicon",
    "task-04": "RNA-seq", "task-05": "single-cell", "task-06": "CUT&RUN",
    "task-07": "metaproteomics", "task-08": "yeast-variants",
    "task-09": "multiplex-imaging", "task-10": "LC-MS",
}
FILES = {
    "BixBench": sd.SITE / "bixbench/data/results.json",
    "CompBioBench": sd.SITE / "compbiobench/data/paper_results.json",
    "IWC-WorkflowBench": sd.SITE / "iwc/long-chain/data/results.json",
}
UDT_TABLE = sd.SITE / "compbiobench/data/public_udt_usage.tsv"
ROUTES = ROOT / "data/galaxy_tool_routes/run_routes.csv"
ROUTE_BENCHMARK = {"BixBench-Verified-50": "BixBench", "CompBioBench": "CompBioBench", "IWC multi-step": "IWC-WorkflowBench"}
UDT_MODES = {"udt_only", "udt_and_standard"}
ROUTE_VALUES = UDT_MODES | {"standard_only", "no_analysis_jobs"}
BACKGROUND = "#000000"
TEXT = "#FFFFFF"
SECONDARY_TEXT = "#D0D0D0"
SEPARATOR = "#AAAAAA"
COLORS = {"correct": "#4DEA7B", "incorrect": "#FF6868", "unavailable_output": "#FFE34D", "unknown": "#BDBDBD"}
SUMMARY_STYLES = {
    "galaxy_more": ("#00DFFF", "Galaxy: more green dots"),
    "direct_more": ("#FF55DD", "Custom code: more green dots"),
    "tie": ("#555555", "Equal green dots (>0)"),
    "neither": ("#000000", "Neither has green dots"),
}
SUMMARY_RADIUS = .407
BACKGROUNDS = dict(zip(BENCHMARKS, ["#101C29", "#231526", "#11241B"]))
END_ANGLE = 328.0
SECTOR_GAP = 3.0
MM = 25.4
SINGLE_MM = (400, 420)
COMPARISON_MM = (800, 420)
PUBLICATION_MM = (180, 190)
COMBINED_MODEL_PITCH = .14
COMBINED_RUN_PITCH = .018
GALAXY_BACKGROUND = "#383838"
FONT = next((name for name in ("Arial", "Helvetica", "Liberation Sans")
             if name in {entry.name for entry in font_manager.fontManager.ttflist}), None)
if FONT is None:
    raise RuntimeError("Install Arial, Helvetica or Liberation Sans before rendering")
plt.rcParams.update({
    "font.family": FONT, "font.size": 7, "text.color": TEXT,
    "pdf.fonttype": 42, "svg.fonttype": "none", "svg.hashsalt": "circos-current-cohorts",
    "savefig.facecolor": BACKGROUND, "figure.facecolor": BACKGROUND,
    "axes.facecolor": BACKGROUND, "savefig.transparent": False,
})


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def condition_label(name):
    return "Galaxy" if name == sd.GALAXY else "Custom code"


def load_routes():
    """Tool route of each Galaxy run, read from its Galaxy history jobs (analysis/galaxy_tool_routes.py)."""
    frame = pd.read_csv(ROUTES, keep_default_na=False)
    return {(ROUTE_BENCHMARK[r.benchmark], r.task, r.model, int(r.replicate)): r.route for r in frame.itertuples()}


def udt_evidence(run, condition, route=""):
    """Encode the run's tool route from its Galaxy history jobs, not skill invocation or job success.

    `route` is "" for Custom code and for a Galaxy run whose history could not be read.
    The route exported with the run, where there is one, is kept for auditing only.
    """
    exported = run.get("udt_mode") or ""
    assert exported in ROUTE_VALUES | {""}, exported
    assert route in ROUTE_VALUES | {""}, route
    if condition != "Galaxy":
        mode, status = "", "not_applicable"
    else:
        mode = route
        status = "udt_job_in_history" if route in UDT_MODES else route or "history_unavailable"
    return dict(udt_mode=mode, exported_udt_mode=exported, udt_evidence_status=status,
                marker="o", marker_fill="hollow" if status == "udt_job_in_history" else "filled",
                udt_evidence_source="galaxy_history_jobs" if condition == "Galaxy" else "",
                history_url=run.get("history_url") or run.get("galaxy_history_url") or "")


def missing_artifact_evidence(value):
    """Use explicit evaluator summaries, not generic 'missing' words in requirements.

    A missing field/column or unreadable content is an evaluated failure (red).
    A reported missing required file is yellow; this does not diagnose its cause.
    """
    matches = []
    if isinstance(value, dict):
        summary = value.get("summary", "")
        if summary.startswith("Required file is missing:"):
            matches.append(summary)
        for key, child in value.items():
            if key not in {"requirement", "summary"}:
                matches.extend(missing_artifact_evidence(child))
    elif isinstance(value, list):
        for child in value:
            matches.extend(missing_artifact_evidence(child))
    return matches


def answer_outcome(status, answer, pass_status, fail_status):
    if status == pass_status:
        assert answer is not None and str(answer).strip(), "A passing answer cannot be empty"
        return "correct", "Accepted by the exported item grader"
    if status == fail_status:
        if answer is None or not str(answer).strip():
            return "unavailable_output", "No final answer in the frozen export; failure cause not inferred"
        return "incorrect", "Nonempty final answer rejected by the exported item grader"
    return "unknown", f"Unmapped status {status!r}; not inferred to be an execution failure"


def prepare():
    rows, tasks, checkpoints = [], [], []
    documents = {benchmark: load(path) for benchmark, path in FILES.items()}
    routes = load_routes()

    def galaxy_route(benchmark, task, model, condition, replicate):
        return routes[(benchmark, task, model, replicate)] if condition == "Galaxy" else ""
    for benchmark in BENCHMARKS[:2]:
        document = documents[benchmark]
        items = document["items"] if benchmark == "BixBench" else document["items"].values()
        for order, item in enumerate(items):
            task = item["item_id"] if benchmark == "BixBench" else item["question_id"]
            tasks.append(dict(benchmark=benchmark, task=task, title=item["question"], order=order, checkpoints=1, slots=1))
            if benchmark == "BixBench":
                groups = []
                for experiment, conditions in item["results"].items():
                    config = document["experiments"][experiment]
                    if config.get("superseded"):
                        continue
                    model = sd.BIX_MODEL[config["configuration"]["model"]]
                    groups.append((model, conditions, sd.BIX_CONDITION, "pass", "fail", experiment))
                grading = "Reviewed BixBench answer acceptance"
            else:
                groups = [(sd.CBB_MODEL[model], conditions, sd.CBB_CONDITION, "match", "different", model)
                          for model, conditions in item["runs"].items() if sd.CBB_MODEL[model] in MODELS]
                grading = "Diagnostic reconstructed-reference match; NOT official item grade"
            for model, conditions, mapping, pass_status, fail_status, experiment in groups:
                assert model in MODELS
                for condition, runs in conditions.items():
                    for run in runs:
                        replicate = int(run["replicate"]) if benchmark == "BixBench" else int(run["replicate_id"].removeprefix("r"))
                        outcome, reason = answer_outcome(run["status"], run.get("answer"), pass_status, fail_status)
                        label = condition_label(mapping[condition])
                        rows.append(dict(benchmark=benchmark, task=task, model=model,
                            condition=label, replicate=replicate,
                            checkpoint=1, checkpoint_name="Final answer", raw_status=run["status"],
                            passed=run["status"] == pass_status, outcome=outcome, mapping_reason=reason,
                            grading=grading, experiment=experiment, answer=run.get("answer"),
                            source=FILES[benchmark].relative_to(ROOT).as_posix(), raw_reasons="",
                            **udt_evidence(run, label, galaxy_route(benchmark, task, model, label, replicate))))
    workflow = documents["IWC-WorkflowBench"]
    assert not workflow["held_reruns"], "Reconcile held reruns explicitly before plotting a changed cohort"
    maximum = max(len(run["score"]["results"]) for task in workflow["items"] for run in task["runs"])
    for order, task in enumerate(workflow["items"]):
        names = [item["name"] for item in task["runs"][0]["score"]["results"]]
        tasks.append(dict(benchmark=BENCHMARKS[2], task=task["id"], title=task["title"],
                          order=order, checkpoints=len(names), slots=maximum))
        checkpoints.extend(dict(task=task["id"], checkpoint=index + 1, checkpoint_name=name)
                           for index, name in enumerate(names))
        for run in task["runs"]:
            assert run["status"] == "scored"
            score = run["score"]
            label = condition_label(sd.LC_CONDITION[run["condition"]])
            route = galaxy_route(BENCHMARKS[2], task["id"], sd.LC_MODEL[run["model"]], label, run["replicate"])
            assert names == [item["name"] for item in score["results"]]
            assert score["denominator"] == len(names)
            assert score["passed"] == sum(item["passed"] for item in score["results"])
            for index, result in enumerate(score["results"]):
                missing = missing_artifact_evidence(result["reasons"])
                outcome = "correct" if result["passed"] else "unavailable_output" if missing else "incorrect"
                reason = ("Checkpoint passed exported evaluator" if result["passed"] else
                          " | ".join(missing) if missing else "Checkpoint evaluated below pass criterion")
                rows.append(dict(benchmark=BENCHMARKS[2], task=task["id"], model=sd.LC_MODEL[run["model"]],
                    condition=condition_label(sd.LC_CONDITION[run["condition"]]), replicate=run["replicate"],
                    checkpoint=index + 1, checkpoint_name=result["name"], raw_status=run["status"],
                    passed=bool(result["passed"]), outcome=outcome, mapping_reason=reason,
                    grading="Required-output evaluator; dots are not an equal-task-weighted aggregate score",
                    experiment="iwc/long-chain", answer="", source=FILES[BENCHMARKS[2]].relative_to(ROOT).as_posix(),
                    raw_reasons=json.dumps(result["reasons"], ensure_ascii=True), evaluator_score=result["score"],
                    **udt_evidence(run, label, route)))
    return pd.DataFrame(rows), pd.DataFrame(tasks), pd.DataFrame(checkpoints), maximum


def geometry(data, tasks):
    tasks = tasks.copy()
    total_slots = tasks.slots.sum()
    unit = (END_ANGLE - 2 * SECTOR_GAP) / total_slots
    sectors, cursor = [], 0.0
    for benchmark in BENCHMARKS:
        start = cursor
        for index, row in tasks[tasks.benchmark.eq(benchmark)].iterrows():
            tasks.loc[index, "start_degrees"] = cursor
            tasks.loc[index, "end_degrees"] = cursor + row.slots * unit
            tasks.loc[index, "label_degrees"] = cursor + row.slots * unit / 2
            # Local display aliases follow the frozen export order; original IDs stay unchanged.
            tasks.loc[index, "display_label"] = (
                f"C{int(row.order) + 1:03d}" if benchmark == "CompBioBench" else
                WORKFLOW_LABELS[row.task] if benchmark == BENCHMARKS[2] else row.task)
            cursor += row.slots * unit
        sectors.append(dict(benchmark=benchmark, start=start, end=cursor))
        cursor += SECTOR_GAP
    data = data.merge(tasks[["benchmark", "task", "start_degrees", "slots", "checkpoints"]],
                      on=["benchmark", "task"], validate="many_to_one")
    # Center actual checkpoints in each fixed-width task segment; split unused slots equally.
    data["padding_slots_each_side"] = (data.slots - data.checkpoints) / 2
    data["angle_degrees"] = data.start_degrees + (data.padding_slots_each_side + data.checkpoint - .5) * unit
    centers = data.groupby(["benchmark", "task"]).angle_degrees.agg(["min", "max"])
    expected_centers = tasks.set_index(["benchmark", "task"]).label_degrees.reindex(centers.index)
    assert np.allclose((centers["min"] + centers["max"]) / 2, expected_centers)
    data["radius"] = [.965 - MODELS.index(model) * .12 - (replicate - 1) * .028
                      for model, replicate in zip(data.model, data.replicate)]
    data["combined_radius"] = [combined_radius(model, condition, replicate)
                               for model, condition, replicate in zip(data.model, data.condition, data.replicate)]
    return data, tasks, sectors


def combined_radius(model, condition, replicate):
    """Outside inward per model: Galaxy 1-3, then Custom code 1-3."""
    track = (0 if condition == "Galaxy" else 3) + replicate - 1
    return .965 - MODELS.index(model) * COMBINED_MODEL_PITCH - track * COMBINED_RUN_PITCH


def xy(angle, radius):
    radians = np.deg2rad(angle)
    return radius * np.sin(radians), radius * np.cos(radians)


def unevaluated_positions(data):
    """Copy checkpoint geometry, not grades, for the unevaluated GPT-5.5 block."""
    positions = data[data.benchmark.eq(BENCHMARKS[2]) & data.model.eq("GPT-5.6 Sol")][
        ["benchmark", "task", "condition", "replicate", "checkpoint", "checkpoint_name", "angle_degrees"]].copy()
    positions["model"] = "GPT-5.5"
    positions["radius"] = .965 - MODELS.index("GPT-5.5") * .12 - (positions.replicate - 1) * .028
    positions["combined_radius"] = [combined_radius("GPT-5.5", condition, replicate)
                                    for condition, replicate in zip(positions.condition, positions.replicate)]
    positions["outcome"] = "not_evaluated"
    keys = ["benchmark", "task", "model", "condition", "replicate", "checkpoint"]
    assert not positions.duplicated(keys).any()
    assert positions.merge(data, on=keys).empty
    assert len(positions) == 522
    return positions


def arc(ax, start, end, radius, **kwargs):
    angles = np.linspace(start, end, 400)
    ax.plot(*xy(angles, radius), **kwargs)


def comparison_category(galaxy, direct):
    if galaxy == 0 and direct == 0:
        return "neither"
    if galaxy > direct:
        return "galaxy_more"
    if direct > galaxy:
        return "direct_more"
    return "tie"


def task_comparison(data, tasks):
    """Compare each radial column: final answers or individual workflow checkpoints."""
    unit = ["benchmark", "task", "checkpoint", "checkpoint_name"]
    counts = data.assign(green=data.outcome.eq("correct")).groupby(
        unit + ["condition"]).agg(green=("green", "sum"), evaluated=("green", "size"))
    green = counts.green.unstack("condition")
    evaluated = counts.evaluated.unstack("condition")
    assert green.notna().all().all()
    assert evaluated.Galaxy.eq(evaluated["Custom code"]).all()
    positions = data[unit + ["angle_degrees"]].drop_duplicates()
    assert not positions.duplicated(unit).any()
    summary = positions.merge(
        green.rename(columns={"Galaxy": "galaxy_green", "Custom code": "direct_green"}).reset_index(),
        on=unit, validate="one_to_one").merge(tasks[["benchmark", "task", "display_label"]],
                                             on=["benchmark", "task"], validate="many_to_one")
    summary = summary.merge(evaluated.rename(columns={"Galaxy": "galaxy_evaluated", "Custom code": "direct_evaluated"}).reset_index(),
                            on=unit, validate="one_to_one")
    summary["category"] = [comparison_category(galaxy, direct)
                           for galaxy, direct in zip(summary.galaxy_green, summary.direct_green)]
    summary["combined_radius"] = SUMMARY_RADIUS
    summary["color"] = summary.category.map(lambda category: SUMMARY_STYLES[category][0])
    summary["definition"] = "Raw green-dot counts per final answer or workflow checkpoint across evaluated models and runs; not significance or official CompBioBench scoring"
    assert len(summary) == int(tasks.checkpoints.sum())
    assert summary.groupby("benchmark").size().to_dict() == {"BixBench": 50, "CompBioBench": 100, "IWC-WorkflowBench": 87}
    assert summary[["galaxy_green", "direct_green"]].sum().sum() == data.passed.sum()
    assert [comparison_category(*pair) for pair in [(3, 1), (1, 3), (2, 2), (0, 0)]] == list(SUMMARY_STYLES)
    return summary


def summary_handles(size):
    return [Line2D([], [], marker="o", linestyle="none", markerfacecolor=color,
                   markeredgecolor="#CCCCCC" if category in {"tie", "neither"} else "none",
                   markeredgewidth=.35, markersize=size, label=label)
            for category, (color, label) in SUMMARY_STYLES.items()]


def udt_handle(size):
    return Line2D([], [], marker="o", linestyle="none", markerfacecolor=BACKGROUND,
                  markeredgecolor=COLORS["correct"], markeredgewidth=.6,
                  markersize=size, label="Galaxy: ran a UDT")


def central_legend(ax, publication, condition=None):
    """Compact central legend with entries appropriate to the displayed conditions."""
    size = 5.5 if publication else 9
    handles = [Line2D([], [], marker="o", linestyle="none", markerfacecolor=COLORS[key],
                      markeredgecolor="none", markersize=3 if publication else 5, label=label)
               for key, label in [("correct", "Correct / match"), ("incorrect", "Incorrect / mismatch"),
                                  ("unavailable_output", "Absent answer / file")]]
    handles.append(Line2D([], [], marker="o", linestyle="none", markerfacecolor="white",
                           markeredgecolor="black", markersize=3 if publication else 5, label="Model not evaluated"))
    if condition != "Custom code":
        handles.append(udt_handle(3 if publication else 5))
    if condition is None:
        handles.append(Patch(facecolor=GALAXY_BACKGROUND, label="Galaxy tracks"))
    summary = summary_handles(3 if publication else 5) if condition is None else []
    for handle, label in zip(summary, ["Galaxy: more green", "Custom code: more green", "Equal green (>0)", "Neither has green"]):
        handle.set_label(label)
    legend = ax.legend(handles=handles + summary, loc="center", bbox_to_anchor=(0, .015),
                       bbox_transform=ax.transData, frameon=False, ncol=1, fontsize=size,
                       handlelength=1, handletextpad=.6, labelspacing=.45, borderpad=0,
                       title=("Galaxy 1-3, then Custom code 1-3\nInner row: Overall count" if condition is None else
                              f"{condition}\nOutside to inside: runs 1-3"),
                       title_fontsize=size)
    legend.set_gid("central-legend")
    # Matplotlib's default 1.09-em title spacing overlaps full glyph boxes (1.12 em in Arial) by a fraction of a point.
    legend.get_title().set_linespacing(1.3)
    note = ax.text(0, -.30, "CompBioBench: diagnostic\nmatches, not official grades", ha="center", va="center",
                   fontsize=5 if publication else 7, color=SECONDARY_TEXT, linespacing=1.4)
    note.set_gid("central-caveat")
    return legend


def draw(ax, data, tasks, sectors, condition=None, publication=False, task_font=5.0):
    combined = condition is None
    inner_radius = .436 if combined else .54
    radius_column = "combined_radius" if combined else "radius"
    ax.set_aspect("equal")
    extent = 1.40 if publication else 1.20
    ax.set_xlim(-extent, extent)
    ax.set_ylim(-extent, extent)
    ax.axis("off")
    for sector in sectors:
        ax.add_patch(Wedge((0, 0), 1.0, 90 - sector["end"], 90 - sector["start"], width=1 - inner_radius,
                          facecolor=BACKGROUNDS[sector["benchmark"]], edgecolor="none", zorder=0))
        if combined:
            for model in MODELS:
                outer = combined_radius(model, "Galaxy", 1) + .009
                inner = combined_radius(model, "Galaxy", 3) - .009
                ax.add_patch(Wedge((0, 0), outer, 90 - sector["end"], 90 - sector["start"],
                                  width=outer - inner, facecolor=GALAXY_BACKGROUND, edgecolor="none", zorder=1))
        arc(ax, sector["start"], sector["end"], 1, color=TEXT, linewidth=.8)
        middle = (sector["start"] + sector["end"]) / 2
        rotation = -middle if middle <= 90 or middle >= 270 else 180 - middle
        ax.text(*xy(middle, 1.37 if publication else 1.17), sector["benchmark"], rotation=rotation, ha="center", va="center",
                fontsize=7 if publication else 10 if combined else 12, weight="bold", rotation_mode="anchor")
        for model_index in range(1, 4):
            separator = (.965 - (model_index - 1) * COMBINED_MODEL_PITCH - .115 if combined
                         else .965 - (model_index - 1) * .12 - .088)
            arc(ax, sector["start"], sector["end"], separator,
                color=SEPARATOR, linewidth=.45)
    for task in tasks.itertuples():
        angle = task.label_degrees
        rotation = 90 - angle
        align = "left"
        if 180 < angle < 360:
            rotation += 180
            align = "right"
        label_radius = 1.02 + (.15 * (task.order % 2) if task.slots == 1 else 0) if publication else 1.016
        ax.text(*xy(angle, label_radius), task.display_label, rotation=rotation, rotation_mode="anchor",
                ha=align, va="center", fontsize=task_font if publication else 7.5)
        if publication and label_radius > 1.02:
            ax.plot(*xy([angle, angle], np.array([1.005, label_radius - .012])), color="#666666", linewidth=.3)
        if task.slots > 1:
            ax.plot(*xy([task.start_degrees] * 2, np.array([inner_radius, 1.])), color="#65736A", linewidth=.35)
    placeholders = unevaluated_positions(data)
    if not combined:
        placeholders = placeholders[placeholders.condition.eq(condition)]
    ax.scatter(*xy(placeholders.angle_degrees, placeholders[radius_column]), s=1.3 if publication else 7,
               facecolors="white", edgecolors="black", linewidths=.25 if publication else .45, zorder=3)
    selected = data if combined else data[data.condition.eq(condition)]
    for outcome, color in COLORS.items():
        for workflow in [False, True]:
            block = selected[selected.outcome.eq(outcome) & selected.benchmark.eq(BENCHMARKS[2]).eq(workflow)]
            for fill, marked in block.groupby("marker_fill"):
                hollow = fill == "hollow"
                ax.scatter(*xy(marked.angle_degrees, marked[radius_column]), marker="o",
                           s=1.3 if publication else 7 if workflow else 10,
                           facecolors=BACKGROUND if hollow else color,
                           edgecolors=color if hollow else BACKGROUND if outcome == "unavailable_output" else "none",
                           linewidths=(.35 if publication else .6) if hollow else .25, zorder=3)
    for model_index, model in enumerate(MODELS):
        if publication:
            center = (combined_radius(model, "Galaxy", 1) - .045 if combined else
                      .965 - model_index * .12 - .028)
            model_label = model.replace("GPT-5.6 ", "GPT-5.6\n").replace("DeepSeek V4 Pro", "DeepSeek\nV4 Pro")
            ax.text(*xy(-17, center), model_label, fontsize=6, ha="center", va="center", weight="bold", linespacing=1.5)
            continue
        if combined:
            outer = combined_radius(model, "Galaxy", 1)
            ax.text(*xy(-24, outer - .045), model, fontsize=8, ha="center", va="center", weight="bold")
            for track_condition in ["Galaxy", "Custom code"]:
                ax.text(*xy(-10, combined_radius(model, track_condition, 2)), track_condition,
                        fontsize=6.5, ha="center", va="center",
                        bbox=dict(facecolor=GALAXY_BACKGROUND if track_condition == "Galaxy" else BACKGROUND,
                                  edgecolor="none", pad=1.5))
                for replicate in range(1, 4):
                    ax.text(*xy(-2, combined_radius(model, track_condition, replicate)), str(replicate),
                            ha="right", va="center", fontsize=5.5)
            continue
        radius = .965 - model_index * .12
        ax.text(*xy(-16, radius - .028), model, fontsize=8, ha="center", va="center", weight="bold")
        for replicate in range(1, 4):
            ax.text(*xy(-2, radius - (replicate - 1) * .028), str(replicate), ha="right", va="center", fontsize=6)
    if combined:
        comparison = task_comparison(data, tasks)
        for sector in sectors:
            arc(ax, sector["start"], sector["end"], .432, color=SEPARATOR, linewidth=.45)
        ax.scatter(*xy(comparison.angle_degrees, comparison.combined_radius),
                   c=comparison.color, s=1.8 if publication else 14,
                   edgecolors=["#CCCCCC" if category in {"tie", "neither"} else "none" for category in comparison.category],
                   linewidths=.1 if publication else .4, zorder=4)
        ax.text(*xy(-17, SUMMARY_RADIUS), "Overall count", ha="center", va="center",
                fontsize=5.5 if publication else 8, weight="bold")
        central_legend(ax, publication)
        return selected
    if publication:
        central_legend(ax, publication, condition)
        return selected
    ax.text(0, .18, condition, ha="center", fontsize=18, weight="bold")
    ax.text(0, .07, "Three independent attempts per model", ha="center", fontsize=9)
    ax.text(0, -.02, "Outer to inner: run 1, run 2, run 3", ha="center", fontsize=8)
    ax.text(0, -.12, "WorkflowBench: up to 12 checkpoints per run\nWhite dots: model not evaluated\nBlank slots: checkpoint not applicable",
            ha="center", fontsize=8, linespacing=1.5)
    ax.text(0, -.26, "CompBioBench: diagnostic item matches\nNOT official item grades", ha="center", fontsize=8,
            color=SECONDARY_TEXT, linespacing=1.5)
    return selected


def verify_data(data, tasks, maximum):
    udt_checks = verify_udt(data)
    keys = ["benchmark", "task", "model", "condition", "replicate"]
    assert not data.duplicated(keys + ["checkpoint"]).any()
    run_counts = data[keys].drop_duplicates().groupby("benchmark").size().to_dict()
    assert run_counts == {"BixBench": 1200, "CompBioBench": 2400, "IWC-WorkflowBench": 180}, run_counts
    assert tasks.groupby("benchmark").size().to_dict() == {"BixBench": 50, "CompBioBench": 100, "IWC-WorkflowBench": 10}
    assert maximum == 12
    comp_labels = tasks[tasks.benchmark.eq("CompBioBench")].display_label
    assert comp_labels.is_unique and comp_labels.tolist() == [f"C{index:03d}" for index in range(1, 101)]
    assert data.groupby(keys[:-1]).replicate.apply(lambda values: set(values) == {1, 2, 3}).all()
    assert not data[data.benchmark.eq(BENCHMARKS[2])].model.eq("GPT-5.5").any()
    assert data.outcome.eq("correct").equals(data.passed)
    counts = data.groupby(keys).size().reset_index(name="count").merge(tasks[["benchmark", "task", "checkpoints"]])
    assert counts["count"].eq(counts.checkpoints).all()
    assert data.angle_degrees.between(0, END_ANGLE).all()
    # Explicit absent-answer/file evidence is necessary for every yellow dot.
    yellow = data[data.outcome.eq("unavailable_output")]
    assert yellow.mapping_reason.str.startswith(("No final answer", "Required file is missing:")).all()
    assert not data.outcome.eq("unknown").any(), "Review newly introduced statuses before publishing"
    pivot = data.pivot(index=["benchmark", "task", "model", "replicate", "checkpoint"], columns="condition", values="angle_degrees")
    assert pivot.notna().all().all() and np.allclose(pivot.Galaxy, pivot["Custom code"])
    radial = data.pivot(index=["benchmark", "task", "model", "replicate", "checkpoint"],
                        columns="condition", values="combined_radius")
    assert np.allclose(radial.Galaxy - radial["Custom code"], 3 * COMBINED_RUN_PITCH)
    for model_index, model in enumerate(MODELS):
        assert combined_radius(model, "Galaxy", 3) > combined_radius(model, "Custom code", 1)
        if model_index < len(MODELS) - 1:
            assert combined_radius(model, "Custom code", 3) > combined_radius(MODELS[model_index + 1], "Galaxy", 1)
    # Independent reconciliation against the existing read-only loaders.
    for benchmark, reference in [("BixBench", sd.bixbench_runs()), ("CompBioBench", sd.compbiobench_item_runs())]:
        reference = reference[reference.model.isin(MODELS)].copy()
        reference["condition"] = reference.condition.map(condition_label)
        reference["expected"] = reference.status.eq("pass" if benchmark == "BixBench" else "match")
        joined = data[data.benchmark.eq(benchmark)].merge(reference, left_on=["task", "model", "condition", "replicate"],
            right_on=["item", "model", "condition", "replicate"], validate="one_to_one")
        assert len(joined) == run_counts[benchmark] and joined.passed.eq(joined.expected).all()
    workflow = data[data.benchmark.eq(BENCHMARKS[2])].groupby(["task", "model", "condition", "replicate"]).passed.mean()
    reference = sd.iwc_multistep_runs().rename(columns={"item": "task"})
    reference["condition"] = reference.condition.map(condition_label)
    reference = reference.set_index(["task", "model", "condition", "replicate"]).acc.reindex(workflow.index)
    assert np.allclose(workflow, reference)
    return dict(run_counts=run_counts, plotted_dots=len(data), maximum_checkpoints=maximum,
                yellow_dots=len(yellow), current_cohorts_only=True, loader_reconciliation=True,
                udt_routes_from_histories=udt_checks)


def publication_text_check(fig):
    """Check oriented PDF text boxes, avoiding false overlaps from radial bounding boxes."""
    import pymupdf
    buffer = BytesIO()
    fig.savefig(buffer, format="pdf")
    polygons, sizes, collisions = [], [], []
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as document:
        page = document[0]
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    if not span["text"].strip():
                        continue
                    quad = pymupdf.recover_quad(line["dir"], span)
                    polygon = np.array([tuple(point) for point in [quad.ul, quad.ur, quad.lr, quad.ll]])
                    assert (polygon >= 0).all() and (polygon[:, 0] <= page.rect.width).all() and (polygon[:, 1] <= page.rect.height).all(), span["text"]
                    assert 4.99 <= span["size"] <= 7.01, (span["text"], span["size"])
                    sizes.append(span["size"])
                    polygons.append((span["text"], polygon))
    for index, (first_text, first) in enumerate(polygons):
        for second_text, second in polygons[index + 1:]:
            separated = False
            for polygon in [first, second]:
                for edge in np.roll(polygon, -1, axis=0) - polygon:
                    axis = np.array([-edge[1], edge[0]])
                    axis /= np.linalg.norm(axis)
                    first_projection, second_projection = first @ axis, second @ axis
                    if first_projection.max() <= second_projection.min() + .1 or second_projection.max() <= first_projection.min() + .1:
                        separated = True
                        break
                if separated:
                    break
            if not separated:
                collisions.append((first_text, second_text))
    return dict(minimum_font_pt=min(sizes), maximum_font_pt=max(sizes), text_collisions=collisions,
                text_spans_checked=len(polygons), rotated_text_checked=True)


def verify_udt(data):
    for mode in UDT_MODES:
        assert udt_evidence({}, "Galaxy", mode)["marker_fill"] == "hollow"
        assert udt_evidence({"udt_mode": mode}, "Custom code")["marker_fill"] == "filled"
        assert udt_evidence({"udt_mode": mode}, "Galaxy", "standard_only")["marker_fill"] == "filled"
    for mode in ("", "standard_only", "no_analysis_jobs"):
        assert udt_evidence({}, "Galaxy", mode)["marker_fill"] == "filled"
    assert udt_evidence({"udt_skill_invoked": True}, "Galaxy", "standard_only")["udt_evidence_status"] == "standard_only"
    assert udt_evidence({}, "Galaxy", "")["udt_evidence_status"] == "history_unavailable"
    expected = data.condition.eq("Galaxy") & data.udt_mode.isin(UDT_MODES)
    assert data.marker.eq("o").all()
    assert data.marker_fill.eq("hollow").equals(expected)
    # Every Galaxy run carries the route of its own history; Custom code runs carry none.
    routes = pd.read_csv(ROUTES, keep_default_na=False)
    routes["benchmark"] = routes.benchmark.map(ROUTE_BENCHMARK)
    runs = data.drop_duplicates(["benchmark", "task", "model", "condition", "replicate"])
    galaxy = runs[runs.condition.eq("Galaxy")].merge(routes, on=["benchmark", "task", "model", "replicate"],
                                                     validate="one_to_one", suffixes=("", "_routes"))
    assert len(galaxy) == len(routes) == 1890 and galaxy.udt_mode.eq(galaxy.route).all()
    assert runs[runs.condition.eq("Custom code")].udt_mode.eq("").all()
    # The exported labels are kept unchanged beside the history routes.
    bix = load(FILES["BixBench"])
    for experiment, config in bix["experiments"].items():
        if config.get("superseded"):
            continue
        for condition, records in config["conditions"].items():
            if sd.BIX_CONDITION[condition] != sd.GALAXY:
                continue
            block = runs[runs.benchmark.eq("BixBench") & runs.experiment.eq(experiment) & runs.condition.eq("Galaxy")]
            for mode in UDT_MODES:
                assert block.exported_udt_mode.eq(mode).sum() == records["udt_usage"][mode]
    table = pd.read_csv(UDT_TABLE, sep="\t", keep_default_na=False)
    comp = runs[runs.benchmark.eq("CompBioBench") & runs.condition.eq("Galaxy")]
    joined = comp.merge(table, left_on=["task", "history_url"], right_on=["question_id", "history_url"],
                        validate="one_to_one", suffixes=("", "_table"))
    assert len(joined) == len(comp) == len(table) == 1200
    assert joined.exported_udt_mode.eq(joined.udt_mode_table).all()
    return dict(hollow_runs=galaxy[galaxy.udt_mode.isin(UDT_MODES)].groupby("benchmark").size().to_dict(),
                galaxy_runs_by_route=galaxy.groupby(["benchmark", "udt_evidence_status"]).size().unstack(fill_value=0).to_dict("index"))


def marker_envelope(marker, area, linewidth):
    """Conservative physical radius including marker outlines."""
    style = MarkerStyle(marker)
    vertices = style.get_path().transformed(style.get_transform()).vertices
    return float(np.linalg.norm(vertices, axis=1).max()) * math.sqrt(area) + linewidth / 2


def publication_figure(data, tasks, sectors, condition=None):
    """Choose the largest collision-free task font within the Nature 5-7 pt range."""
    width, height = PUBLICATION_MM
    for size in [7, 6.75, 6.5, 6.25, 6, 5.75, 5.5, 5.25, 5]:
        fig = plt.figure(figsize=(width / MM, height / MM))
        ax = fig.add_axes([.005, .01, .99, .98])
        selected = draw(ax, data, tasks, sectors, condition=condition, publication=True, task_font=size)
        expected_count = len(data) if condition is None else int(data.condition.eq(condition).sum())
        assert len(selected) == expected_count
        proof = publication_text_check(fig)
        if not proof["text_collisions"]:
            fig.canvas.draw()
            placeholders = unevaluated_positions(data)
            if condition is None:
                points = pd.concat([selected, placeholders, task_comparison(data, tasks)], ignore_index=True)
                radius_column, hole_radius = "combined_radius", SUMMARY_RADIUS
            else:
                points = pd.concat([selected, placeholders[placeholders.condition.eq(condition)]], ignore_index=True)
                radius_column, hole_radius = "radius", .54
            coordinates = np.column_stack(xy(points.angle_degrees, points[radius_column]))
            physical_points = ax.transData.transform(coordinates) * 72 / fig.dpi
            markers = points.marker.fillna("o")
            envelopes = np.array([marker_envelope(marker, 1.3, .35 if fill == "hollow" else .25)
                                  for marker, fill in zip(markers, points.marker_fill.fillna("filled"))])
            if condition is None:
                envelopes[-len(task_comparison(data, tasks)):] = marker_envelope("o", 1.8, .1)
            minimum_distance = float("inf")
            minimum_clearance = float("inf")
            for start in range(0, len(physical_points), 256):
                distances = np.linalg.norm(physical_points[start:start + 256, None] - physical_points[None, :], axis=2)
                for local in range(len(distances)):
                    distances[local, start + local] = np.inf
                minimum_distance = min(minimum_distance, float(distances.min()))
                clearance = distances - envelopes[start:start + len(distances), None] - envelopes[None, :]
                minimum_clearance = min(minimum_clearance, float(clearance.min()))
            assert minimum_clearance > 0, "Publication markers overlap"
            renderer = fig.canvas.get_renderer()
            for artist in [ax.get_legend(), *[text for text in ax.texts if text.get_gid() == "central-caveat"]]:
                corners = artist.get_window_extent(renderer).get_points()
                corners = np.array([[x, y] for x in corners[:, 0] for y in corners[:, 1]])
                assert (np.linalg.norm(ax.transData.inverted().transform(corners), axis=1) < hole_radius - .015).all(), "Central legend overlaps data ring"
            proof["central_legend_inside_ring"] = True
            proof["minimum_marker_spacing_pt"] = minimum_distance
            proof["minimum_marker_clearance_pt"] = minimum_clearance
            proof["udt_hollow_circles"] = int(selected.marker_fill.eq("hollow").sum())
            proof["task_font_pt"] = size
            proof["conditions"] = CONDITIONS if condition is None else [condition]
            proof["result_dots"] = len(selected)
            return fig, proof
        print(f"Publication task font {size}: {len(proof['text_collisions'])} text collisions; first: {proof['text_collisions'][:3]}")
        plt.close(fig)
    raise AssertionError("Publication layout cannot fit at >=5 pt; revise layout rather than reduce text further")


def export(fig, stem, width_mm, height_mm, dpi):
    from matplotlib.text import Text
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for artist in fig.findobj(Text):
        if not artist.get_visible() or not artist.get_text():
            continue
        box = artist.get_window_extent(renderer)
        assert box.x0 >= 0 and box.y0 >= 0 and box.x1 <= fig.bbox.x1 and box.y1 <= fig.bbox.y1, artist.get_text()
    fig.savefig(OUT / f"{stem}.pdf", metadata={"Creator": "Cortex Code; openai-gpt-6-astra", "CreationDate": None, "ModDate": None})
    fig.savefig(OUT / f"{stem}.svg", metadata={"Date": None})
    # Replace a complete PNG instead of truncating an existing image during export.
    with BytesIO() as buffer:
        fig.savefig(buffer, format="png", dpi=dpi)
        temporary = OUT / f"{stem}.tmp.png"
        temporary.write_bytes(buffer.getvalue())
        temporary.replace(OUT / f"{stem}.png")
    plt.close(fig)
    import pymupdf
    from PIL import Image
    from xml.etree import ElementTree
    with pymupdf.open(OUT / f"{stem}.pdf") as doc:
        page = doc[0]
        assert np.allclose([page.rect.width, page.rect.height], np.array([width_mm, height_mm]) * 72 / MM, atol=.01)
        assert not page.get_images()
        assert all(doc.extract_font(font[0])[3] for font in page.get_fonts())
    svg = ElementTree.parse(OUT / f"{stem}.svg")
    assert svg.findall(".//{http://www.w3.org/2000/svg}text")
    with Image.open(OUT / f"{stem}.png") as image:
        assert image.info["dpi"][0] >= dpi - 1
    return dict(figure=stem, width_mm=width_mm, height_mm=height_mm, png_dpi=dpi, embedded_fonts=True, editable_svg_text=True)


def main():
    data, tasks, checkpoints, maximum = prepare()
    data, tasks, sectors = geometry(data, tasks)
    checks = verify_data(data, tasks, maximum)
    placeholders = unevaluated_positions(data)
    comparison = task_comparison(data, tasks)
    checks["column_summary_counts"] = comparison.category.value_counts().to_dict()
    checks["workflow_summary_checkpoints"] = int(comparison.benchmark.eq("IWC-WorkflowBench").sum())
    checks["unevaluated_white_dots"] = len(placeholders)
    checks["udt_hollow_circles"] = data[data.marker_fill.eq("hollow")].groupby("benchmark").size().to_dict()
    checks["udt_route_source"] = "Galaxy history jobs, data/galaxy_tool_routes/run_routes.csv"
    summary = data.groupby(["benchmark", "condition", "outcome"]).size().rename("dots").reset_index()
    udt_runs = data.drop_duplicates(["benchmark", "task", "model", "condition", "replicate"])
    udt_counts = udt_runs.groupby(["benchmark", "model", "condition", "udt_evidence_status", "marker", "marker_fill"]).size().rename("runs").reset_index()
    frames = {"source_data": data, "task_key": tasks,
              "compbiobench_id_key": tasks[tasks.benchmark.eq("CompBioBench")][["display_label", "task", "title"]],
              "checkpoint_key": checkpoints, "outcome_counts": summary,
              "yellow_evidence": data[data.outcome.eq("unavailable_output")],
              "unevaluated_positions": placeholders, "task_comparison": comparison,
              "udt_counts": udt_counts}
    for name, frame in frames.items():
        frame.to_csv(OUT / f"{name}.csv", index=False, lineterminator="\n", float_format="%.12g")
    with pd.ExcelWriter(OUT / "source_data.xlsx", engine="openpyxl", engine_kwargs={}) as writer:
        for name, frame in frames.items():
            frame.to_excel(writer, sheet_name=name, index=False)
        for sheet in writer.book:
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for cells in sheet.columns:
                sheet.column_dimensions[cells[0].column_letter].width = min(50, max(12, len(str(cells[0].value)) + 2))
            for row in sheet:
                for cell in row:
                    assert cell.data_type != "f", "Do not export input strings as Excel formulas"
    inputs = [*FILES.values(), UDT_TABLE, ROUTES, Path(__file__), ROOT / "analysis/site_data.py"]
    pd.DataFrame([dict(path=path.relative_to(ROOT).as_posix(), sha256=hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                       hash_policy="LF-normalized bytes") for path in inputs]).to_csv(OUT / "inputs.csv", index=False, lineterminator="\n")
    artwork = []
    handles = [Line2D([], [], marker="o", linestyle="none", markerfacecolor=COLORS[key], markeredgecolor=BACKGROUND, markersize=5,
                      label=label) for key, label in [("correct", "Correct / diagnostic match"), ("incorrect", "Incorrect / diagnostic mismatch"),
                                                      ("unavailable_output", "Absent answer / required file (cause not inferred)")]]
    handles.append(Line2D([], [], marker="o", linestyle="none", markerfacecolor="white",
                           markeredgecolor="black", markeredgewidth=.6, markersize=5, label="Model not evaluated"))
    handles.append(udt_handle(5))
    for conditions, stem, dimensions, dpi in [(["Custom code", "Galaxy"], "circos_comparison", COMPARISON_MM, 300),
            ([None], "circos_single", SINGLE_MM, 450)]:
        width, height = dimensions
        fig = plt.figure(figsize=(width / MM, height / MM))
        for index, condition in enumerate(conditions):
            ax = fig.add_axes([index / len(conditions), .01 if conditions == [None] else .04,
                               1 / len(conditions), .98 if conditions == [None] else .94])
            draw(ax, data, tasks, sectors, condition)
        figure_handles = handles + ([Patch(facecolor=GALAXY_BACKGROUND, edgecolor="none", label="Galaxy tracks")]
                                    if conditions == [None] else [])
        if conditions == [None]:
            figure_handles += summary_handles(5)
        if conditions != [None]:
            fig.legend(handles=figure_handles, loc="lower center", bbox_to_anchor=(.5, .015), ncol=2, frameon=False, fontsize=9)
        artwork.append(export(fig, stem, width, height, dpi))
    for condition, stem in [("Galaxy", "circos_galaxy"), ("Custom code", "circos_direct_code"),
                            (None, "circos_single_publication")]:
        publication, typography = publication_figure(data, tasks, sectors, condition=condition)
        artwork.append(export(publication, stem, *PUBLICATION_MM, 450) | typography)
    checks.update(artwork=artwork, font=FONT, tool="Cortex Code", model="openai-gpt-6-astra",
                  revisions=[dict(change="UDT markers from Galaxy history jobs for every Galaxy run, WorkflowBench included",
                                  tool="Claude Code", model="claude-opus-5-5", date="2026-12-10")],
                  limitations=["CompBioBench uses diagnostic matches, not official item grades", "Yellow does not establish a crash or failure cause",
                               "Hollow circles mark Galaxy runs whose history holds at least one UDT job, in any job state; "
                               "they do not show that the UDT job succeeded or produced the graded answer",
                               "WorkflowBench markers are run-level; no checkpoint is attributed to a particular tool",
                               "Labels are shortened; task_key.csv contains full questions", "Dense overview is not a 180-mm manuscript figure"])
    (OUT / "verification.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf8")
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
