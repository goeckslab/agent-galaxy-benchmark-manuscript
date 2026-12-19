"""Build the two-condition circos overview from frozen exports; no network calls.

Run from any directory: python figures/circos_plot/make_figure.py
All generated artifacts stay beside this script. No aggregate scores are inferred
from the plot: WorkflowBench dots are output checkpoints, not equal-task-weighted
benchmark scores. CompBioBench is excluded because it has no official per-question grades.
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
# CompBioBench is not plotted: it publishes no official per-question grades (see README).
WORKFLOW = "IWC-WorkflowBench"
BENCHMARKS = ["BixBench", WORKFLOW]
WORKFLOW_LABELS = {
    "task-01": "genome-assembly", "task-02": "ATAC-seq", "task-03": "16S-amplicon",
    "task-04": "RNA-seq", "task-05": "single-cell", "task-06": "CUT&RUN",
    "task-07": "metaproteomics", "task-08": "yeast-variants",
    "task-09": "multiplex-imaging", "task-10": "LC-MS",
}
FILES = {
    "BixBench": sd.SITE / "bixbench/data/results.json",
    "IWC-WorkflowBench": sd.SITE / "iwc/long-chain/data/results.json",
}
ROUTES = ROOT / "data/galaxy_tool_routes/run_routes.csv"
ROUTE_BENCHMARK = {"BixBench-Verified-50": "BixBench", "IWC multi-step": WORKFLOW}
UDT_MODES = {"udt_only", "udt_and_standard"}
ROUTE_VALUES = UDT_MODES | {"standard_only", "no_analysis_jobs"}
# Every artwork is drawn once per theme; the file stem gets the theme name as a prefix (README, colour choice).
# Neutral sectors keep the blue Galaxy bands the only saturated background.
THEMES = {
    "black": dict(BACKGROUND="#000000", TEXT="#FFFFFF", SECONDARY_TEXT="#D0D0D0", SEPARATOR="#AAAAAA",
                  LEADER="#666666", DIVIDER="#65736A",
                  COLORS={"correct": "#4DEA7B", "incorrect": "#FF6868", "unknown": "#BDBDBD"},
                  SECTOR_COLORS=["#141414", "#1C1C1C"], GALAXY_BACKGROUND="#0E4C92"),
    "white": dict(BACKGROUND="#FFFFFF", TEXT="#000000", SECONDARY_TEXT="#333333", SEPARATOR="#7A7A7A",
                  LEADER="#9A9A9A", DIVIDER="#8C8C8C",
                  COLORS={"correct": "#0B7A35", "incorrect": "#C81E1E", "unknown": "#7A7A7A"},
                  SECTOR_COLORS=["#F2F2F2", "#EAEAEA"], GALAXY_BACKGROUND="#A9C8EE"),
}


def apply_theme(name):
    """Set the module-level colours read by the drawing code, and matplotlib's page colours."""
    theme = THEMES[name]
    globals().update({key: value for key, value in theme.items() if key != "SECTOR_COLORS"})
    globals()["BACKGROUNDS"] = dict(zip(BENCHMARKS, theme["SECTOR_COLORS"]))
    plt.rcParams.update({"text.color": TEXT, "savefig.facecolor": BACKGROUND, "figure.facecolor": BACKGROUND,
                         "axes.facecolor": BACKGROUND})


END_ANGLE = 328.0
SECTOR_GAP = 6.0
MM = 25.4
SINGLE_MM = (400, 420)
COMPARISON_MM = (800, 420)
PUBLICATION_MM = (180, 190)
COMBINED_MODEL_PITCH = .155
COMBINED_RUN_PITCH = .0215
# Combined rings stop just inside the innermost track; the centre holds only the legend.
COMBINED_INNER = .965 - 3 * COMBINED_MODEL_PITCH - 5 * COMBINED_RUN_PITCH - .02
FONT = next((name for name in ("Arial", "Helvetica", "Liberation Sans")
             if name in {entry.name for entry in font_manager.fontManager.ttflist}), None)
if FONT is None:
    raise RuntimeError("Install Arial, Helvetica or Liberation Sans before rendering")
plt.rcParams.update({
    "font.family": FONT, "font.size": 7,
    "pdf.fonttype": 42, "svg.fonttype": "none", "svg.hashsalt": "circos-current-cohorts", "savefig.transparent": False,
})
apply_theme("black")


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def condition_label(name):
    return "Galaxy" if name == sd.GALAXY else "Custom code"


def load_routes():
    """Tool route of each Galaxy run, read from its Galaxy history jobs (analysis/galaxy_tool_routes.py)."""
    frame = pd.read_csv(ROUTES, keep_default_na=False)
    return {(ROUTE_BENCHMARK[r.benchmark], r.task, r.model, int(r.replicate)): r.route for r in frame.itertuples()
            if r.benchmark in ROUTE_BENCHMARK}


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
                marker="o",
                udt_evidence_source="galaxy_history_jobs" if condition == "Galaxy" else "",
                history_url=run.get("history_url") or run.get("galaxy_history_url") or "")


def missing_artifact_evidence(value):
    """Use explicit evaluator summaries, not generic 'missing' words in requirements.

    Every failed checkpoint is drawn red; a reported missing required file is recorded in
    `absent_output` and `mapping_reason` only, and does not diagnose its cause.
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
            return "incorrect", "No final answer in the frozen export; failure cause not inferred"
        return "incorrect", "Nonempty final answer rejected by the exported item grader"
    return "unknown", f"Unmapped status {status!r}; not inferred to be an execution failure"


def prepare():
    rows, tasks, checkpoints = [], [], []
    documents = {benchmark: load(path) for benchmark, path in FILES.items()}
    routes = load_routes()

    def galaxy_route(benchmark, task, model, condition, replicate):
        return routes[(benchmark, task, model, replicate)] if condition == "Galaxy" else ""
    benchmark, document = "BixBench", documents["BixBench"]
    for order, item in enumerate(document["items"]):
        task = item["item_id"]
        tasks.append(dict(benchmark=benchmark, task=task, title=item["question"], order=order, checkpoints=1, slots=1))
        for experiment, conditions in item["results"].items():
            config = document["experiments"][experiment]
            if config.get("superseded"):
                continue
            model = sd.BIX_MODEL[config["configuration"]["model"]]
            assert model in MODELS
            for condition, runs in conditions.items():
                for run in runs:
                    replicate = int(run["replicate"])
                    outcome, reason = answer_outcome(run["status"], run.get("answer"), "pass", "fail")
                    label = condition_label(sd.BIX_CONDITION[condition])
                    rows.append(dict(benchmark=benchmark, task=task, model=model,
                        condition=label, replicate=replicate,
                        checkpoint=1, checkpoint_name="Final answer", raw_status=run["status"],
                        passed=run["status"] == "pass", outcome=outcome, mapping_reason=reason,
                        absent_output=reason.startswith("No final answer"),
                        grading="Reviewed BixBench answer acceptance", experiment=experiment, answer=run.get("answer"),
                        source=FILES[benchmark].relative_to(ROOT).as_posix(), raw_reasons="",
                        **udt_evidence(run, label, galaxy_route(benchmark, task, model, label, replicate))))
    workflow = documents["IWC-WorkflowBench"]
    assert not workflow["held_reruns"], "Reconcile held reruns explicitly before plotting a changed cohort"
    maximum = max(len(run["score"]["results"]) for task in workflow["items"] for run in task["runs"])
    for order, task in enumerate(workflow["items"]):
        names = [item["name"] for item in task["runs"][0]["score"]["results"]]
        tasks.append(dict(benchmark=WORKFLOW, task=task["id"], title=task["title"],
                          order=order, checkpoints=len(names), slots=len(names)))
        checkpoints.extend(dict(task=task["id"], checkpoint=index + 1, checkpoint_name=name)
                           for index, name in enumerate(names))
        for run in task["runs"]:
            assert run["status"] == "scored"
            score = run["score"]
            label = condition_label(sd.LC_CONDITION[run["condition"]])
            route = galaxy_route(WORKFLOW, task["id"], sd.LC_MODEL[run["model"]], label, run["replicate"])
            assert names == [item["name"] for item in score["results"]]
            assert score["denominator"] == len(names)
            assert score["passed"] == sum(item["passed"] for item in score["results"])
            for index, result in enumerate(score["results"]):
                missing = missing_artifact_evidence(result["reasons"])
                outcome = "correct" if result["passed"] else "incorrect"
                reason = ("Checkpoint passed exported evaluator" if result["passed"] else
                          " | ".join(missing) if missing else "Checkpoint evaluated below pass criterion")
                rows.append(dict(benchmark=WORKFLOW, task=task["id"], model=sd.LC_MODEL[run["model"]],
                    condition=condition_label(sd.LC_CONDITION[run["condition"]]), replicate=run["replicate"],
                    checkpoint=index + 1, checkpoint_name=result["name"], raw_status=run["status"],
                    passed=bool(result["passed"]), outcome=outcome, mapping_reason=reason, absent_output=bool(missing) and not result["passed"],
                    grading="Required-output evaluator; dots are not an equal-task-weighted aggregate score",
                    experiment="iwc/long-chain", answer="", source=FILES[WORKFLOW].relative_to(ROOT).as_posix(),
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
            tasks.loc[index, "display_label"] = WORKFLOW_LABELS[row.task] if benchmark == WORKFLOW else row.task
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
    positions = data[data.benchmark.eq(WORKFLOW) & data.model.eq("GPT-5.6 Sol")][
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


def central_legend(ax, publication, condition=None):
    """Compact central legend with entries appropriate to the displayed conditions."""
    size = 5.5 if publication else 9
    handles = [Line2D([], [], marker="o", linestyle="none", markerfacecolor=COLORS[key],
                      markeredgecolor="none", markersize=3 if publication else 5, label=label)
               for key, label in [("correct", "Correct"), ("incorrect", "Incorrect"),
]]
    handles.append(Line2D([], [], marker="o", linestyle="none", markerfacecolor="white",
                           markeredgecolor="black", markersize=3 if publication else 5, label="Model not evaluated"))
    if condition is None:
        handles.append(Patch(facecolor=GALAXY_BACKGROUND, label="Galaxy tracks"))
    legend = ax.legend(handles=handles, loc="center", bbox_to_anchor=(0, .015),
                       bbox_transform=ax.transData, frameon=False, ncol=1, fontsize=size,
                       handlelength=1, handletextpad=.6, labelspacing=.45, borderpad=0,
                       title=("Galaxy 1-3, then Custom code 1-3" if condition is None else
                              f"{condition}\nOutside to inside: runs 1-3"),
                       title_fontsize=size)
    legend.set_gid("central-legend")
    # Matplotlib's default 1.09-em title spacing overlaps full glyph boxes (1.12 em in Arial) by a fraction of a point.
    legend.get_title().set_linespacing(1.3)
    return legend


def draw(ax, data, tasks, sectors, condition=None, publication=False, task_font=5.0, marker_area=1.3, staggered=True):
    combined = condition is None
    inner_radius = COMBINED_INNER if combined else .54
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
                outer = combined_radius(model, "Galaxy", 1) + COMBINED_RUN_PITCH / 2
                inner = combined_radius(model, "Galaxy", 3) - COMBINED_RUN_PITCH / 2
                ax.add_patch(Wedge((0, 0), outer, 90 - sector["end"], 90 - sector["start"],
                                  width=outer - inner, facecolor=GALAXY_BACKGROUND, edgecolor="none", zorder=1))
        arc(ax, sector["start"], sector["end"], 1, color=TEXT, linewidth=.8)
        middle = (sector["start"] + sector["end"]) / 2
        rotation = -middle if middle <= 90 or middle >= 270 else 180 - middle
        # Drawn as "WorkflowBench", the manuscript's name for the IWC multi-step set; data keys keep WORKFLOW.
        heading = "WorkflowBench" if sector["benchmark"] == WORKFLOW else sector["benchmark"]
        ax.text(*xy(middle, 1.37 if publication else 1.17), heading, rotation=rotation, ha="center", va="center",
                fontsize=7 if publication else 10 if combined else 12, weight="bold", rotation_mode="anchor")
        for model_index in range(1, 4):
            separator = (.965 - (model_index - 1) * COMBINED_MODEL_PITCH - (COMBINED_MODEL_PITCH + 5 * COMBINED_RUN_PITCH) / 2 if combined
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
        label_radius = 1.02 + (.15 * (task.order % 2) if task.slots == 1 and staggered else 0) if publication else 1.016
        ax.text(*xy(angle, label_radius), task.display_label, rotation=rotation, rotation_mode="anchor",
                ha=align, va="center", fontsize=task_font if publication else 7.5)
        if publication and label_radius > 1.02:
            ax.plot(*xy([angle, angle], np.array([1.005, label_radius - .012])), color=LEADER, linewidth=.3)
        if task.slots > 1:
            ax.plot(*xy([task.start_degrees] * 2, np.array([inner_radius, 1.])), color=DIVIDER, linewidth=.35)
    placeholders = unevaluated_positions(data)
    if not combined:
        placeholders = placeholders[placeholders.condition.eq(condition)]
    ax.scatter(*xy(placeholders.angle_degrees, placeholders[radius_column]), s=marker_area if publication else 7,
               facecolors="white", edgecolors="black", linewidths=.25 if publication else .45, zorder=3)
    selected = data if combined else data[data.condition.eq(condition)]
    for outcome, color in COLORS.items():
        for workflow in [False, True]:
            block = selected[selected.outcome.eq(outcome) & selected.benchmark.eq(WORKFLOW).eq(workflow)]
            ax.scatter(*xy(block.angle_degrees, block[radius_column]), marker="o",
                       s=marker_area if publication else 7 if workflow else 10,
                       facecolors=color, edgecolors="none", linewidths=.25, zorder=3)
    for model_index, model in enumerate(MODELS):
        if publication:
            center = (combined_radius(model, "Galaxy", 1) - 2.5 * COMBINED_RUN_PITCH if combined else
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
        central_legend(ax, publication)
        return selected
    if publication:
        central_legend(ax, publication, condition)
        return selected
    ax.text(0, .18, condition, ha="center", fontsize=18, weight="bold")
    ax.text(0, .07, "Three independent attempts per model", ha="center", fontsize=9)
    ax.text(0, -.02, "Outer to inner: run 1, run 2, run 3", ha="center", fontsize=8)
    ax.text(0, -.12, "WorkflowBench: one slot per required output\nWhite dots: model not evaluated",
            ha="center", fontsize=8, linespacing=1.5)
    return selected


def verify_data(data, tasks, maximum):
    udt_checks = verify_udt(data)
    keys = ["benchmark", "task", "model", "condition", "replicate"]
    assert not data.duplicated(keys + ["checkpoint"]).any()
    run_counts = data[keys].drop_duplicates().groupby("benchmark").size().to_dict()
    assert run_counts == {"BixBench": 1200, WORKFLOW: 180}, run_counts
    assert tasks.groupby("benchmark").size().to_dict() == {"BixBench": 50, WORKFLOW: 10}
    assert maximum == 12
    assert data.groupby(keys[:-1]).replicate.apply(lambda values: set(values) == {1, 2, 3}).all()
    assert not data[data.benchmark.eq(WORKFLOW)].model.eq("GPT-5.5").any()
    assert data.outcome.eq("correct").equals(data.passed)
    counts = data.groupby(keys).size().reset_index(name="count").merge(tasks[["benchmark", "task", "checkpoints"]])
    assert counts["count"].eq(counts.checkpoints).all()
    assert data.angle_degrees.between(0, END_ANGLE).all()
    # Absent answers/files are failures drawn red; the flag needs explicit evidence.
    absent = data[data.absent_output]
    assert absent.outcome.eq("incorrect").all()
    assert absent.mapping_reason.str.startswith(("No final answer", "Required file is missing:")).all()
    assert set(data.outcome) == {"correct", "incorrect"}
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
    reference = sd.bixbench_runs()
    reference = reference[reference.model.isin(MODELS)].copy()
    reference["condition"] = reference.condition.map(condition_label)
    reference["expected"] = reference.status.eq("pass")
    joined = data[data.benchmark.eq("BixBench")].merge(reference, left_on=["task", "model", "condition", "replicate"],
        right_on=["item", "model", "condition", "replicate"], validate="one_to_one")
    assert len(joined) == run_counts["BixBench"] and joined.passed.eq(joined.expected).all()
    workflow = data[data.benchmark.eq(WORKFLOW)].groupby(["task", "model", "condition", "replicate"]).passed.mean()
    reference = sd.iwc_multistep_runs().rename(columns={"item": "task"})
    reference["condition"] = reference.condition.map(condition_label)
    reference = reference.set_index(["task", "model", "condition", "replicate"]).acc.reindex(workflow.index)
    assert np.allclose(workflow, reference)
    return dict(run_counts=run_counts, plotted_dots=len(data), maximum_checkpoints=maximum,
                absent_output_dots_drawn_red=len(absent), current_cohorts_only=True, loader_reconciliation=True,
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
        assert udt_evidence({}, "Galaxy", mode)["udt_evidence_status"] == "udt_job_in_history"
        assert udt_evidence({"udt_mode": mode}, "Custom code")["udt_evidence_status"] == "not_applicable"
    assert udt_evidence({"udt_skill_invoked": True}, "Galaxy", "standard_only")["udt_evidence_status"] == "standard_only"
    assert udt_evidence({}, "Galaxy", "")["udt_evidence_status"] == "history_unavailable"
    assert data.marker.eq("o").all()
    # Every Galaxy run carries the route of its own history; Custom code runs carry none.
    routes = pd.read_csv(ROUTES, keep_default_na=False)
    routes = routes[routes.benchmark.isin(ROUTE_BENCHMARK)].assign(benchmark=lambda f: f.benchmark.map(ROUTE_BENCHMARK))
    runs = data.drop_duplicates(["benchmark", "task", "model", "condition", "replicate"])
    galaxy = runs[runs.condition.eq("Galaxy")].merge(routes, on=["benchmark", "task", "model", "replicate"],
                                                     validate="one_to_one", suffixes=("", "_routes"))
    assert len(galaxy) == len(routes) == 690 and galaxy.udt_mode.eq(galaxy.route).all()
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
    return dict(hollow_runs=galaxy[galaxy.udt_mode.isin(UDT_MODES)].groupby("benchmark").size().to_dict(),
                galaxy_runs_by_route=galaxy.groupby(["benchmark", "udt_evidence_status"]).size().unstack(fill_value=0).to_dict("index"))


def marker_envelope(marker, area, linewidth):
    """Conservative physical radius including marker outlines."""
    style = MarkerStyle(marker)
    vertices = style.get_path().transformed(style.get_transform()).vertices
    return float(np.linalg.norm(vertices, axis=1).max()) * math.sqrt(area) + linewidth / 2


def publication_figure(data, tasks, sectors, condition=None):
    """Choose the largest collision-free layout: font (5-7 pt) first, single-row labels before staggered, then marker area."""
    width, height = PUBLICATION_MM
    rejected = []
    for size in [7, 6.75, 6.5, 6.25, 6, 5.75, 5.5, 5.25, 5]:
        for staggered in [False, True]:
            fig = plt.figure(figsize=(width / MM, height / MM))
            ax = fig.add_axes([.005, .01, .99, .98])
            draw(ax, data, tasks, sectors, condition=condition, publication=True, task_font=size, staggered=staggered)
            proof = publication_text_check(fig)
            plt.close(fig)
            if proof["text_collisions"]:
                rejected.append(f"staggered={staggered}, {size} pt: {len(proof['text_collisions'])} text collisions")
                continue
            for area in [7.5, 7.0, 6.5, 6.0, 5.5, 5.0, 4.5, 4.0, 3.6, 3.2, 3.0, 2.8, 2.6, 2.4, 2.2, 2.0, 1.8, 1.6, 1.3]:
                fig, proof = publication_candidate(data, tasks, sectors, condition, size, area, staggered)
                if proof["minimum_marker_clearance_pt"] > 0:
                    proof["rejected_layouts"] = rejected
                    return fig, proof
                rejected.append(f"staggered={staggered}, {size} pt, marker area {area}: markers overlap")
                plt.close(fig)
    raise AssertionError("Publication layout cannot fit at >=5 pt; revise layout rather than reduce text further")


def publication_candidate(data, tasks, sectors, condition, size, area, staggered):
    width, height = PUBLICATION_MM
    fig = plt.figure(figsize=(width / MM, height / MM))
    ax = fig.add_axes([.005, .01, .99, .98])
    selected = draw(ax, data, tasks, sectors, condition=condition, publication=True, task_font=size,
                    marker_area=area, staggered=staggered)
    expected_count = len(data) if condition is None else int(data.condition.eq(condition).sum())
    assert len(selected) == expected_count
    proof = publication_text_check(fig)
    assert not proof["text_collisions"]
    fig.canvas.draw()
    placeholders = unevaluated_positions(data)
    if condition is None:
        points = pd.concat([selected, placeholders], ignore_index=True)
        radius_column, hole_radius = "combined_radius", COMBINED_INNER
    else:
        points = pd.concat([selected, placeholders[placeholders.condition.eq(condition)]], ignore_index=True)
        radius_column, hole_radius = "radius", .54
    coordinates = np.column_stack(xy(points.angle_degrees, points[radius_column]))
    physical_points = ax.transData.transform(coordinates) * 72 / fig.dpi
    markers = points.marker.fillna("o")
    envelopes = np.array([marker_envelope(marker, area, .25) for marker in markers])
    minimum_distance = float("inf")
    minimum_clearance = float("inf")
    for start in range(0, len(physical_points), 256):
        distances = np.linalg.norm(physical_points[start:start + 256, None] - physical_points[None, :], axis=2)
        for local in range(len(distances)):
            distances[local, start + local] = np.inf
        minimum_distance = min(minimum_distance, float(distances.min()))
        clearance = distances - envelopes[start:start + len(distances), None] - envelopes[None, :]
        minimum_clearance = min(minimum_clearance, float(clearance.min()))
    renderer = fig.canvas.get_renderer()
    corners = ax.get_legend().get_window_extent(renderer).get_points()
    corners = np.array([[x, y] for x in corners[:, 0] for y in corners[:, 1]])
    assert (np.linalg.norm(ax.transData.inverted().transform(corners), axis=1) < hole_radius - .015).all(), "Central legend overlaps data ring"
    proof["central_legend_inside_ring"] = True
    proof["minimum_marker_spacing_pt"] = minimum_distance
    proof["minimum_marker_clearance_pt"] = minimum_clearance
    proof["marker_area_pt2"] = area
    proof["staggered_bixbench_labels"] = staggered
    proof["task_font_pt"] = size
    proof["conditions"] = CONDITIONS if condition is None else [condition]
    proof["result_dots"] = len(selected)
    return fig, proof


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
    checks["unevaluated_white_dots"] = len(placeholders)
    checks["udt_route_source"] = "Galaxy history jobs, data/galaxy_tool_routes/run_routes.csv"
    summary = data.groupby(["benchmark", "condition", "outcome"]).size().rename("dots").reset_index()
    udt_runs = data.drop_duplicates(["benchmark", "task", "model", "condition", "replicate"])
    udt_counts = udt_runs.groupby(["benchmark", "model", "condition", "udt_evidence_status"]).size().rename("runs").reset_index()
    frames = {"source_data": data, "task_key": tasks,
              "checkpoint_key": checkpoints, "outcome_counts": summary,
              "absent_output_evidence": data[data.absent_output],
              "unevaluated_positions": placeholders,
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
    inputs = [*FILES.values(), ROUTES, Path(__file__), ROOT / "analysis/site_data.py"]
    pd.DataFrame([dict(path=path.relative_to(ROOT).as_posix(), sha256=hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                       hash_policy="LF-normalized bytes") for path in inputs]).to_csv(OUT / "inputs.csv", index=False, lineterminator="\n")
    artwork = []
    for theme in THEMES:
        apply_theme(theme)
        handles = [Line2D([], [], marker="o", linestyle="none", markerfacecolor=COLORS[key], markeredgecolor=BACKGROUND, markersize=5,
                          label=label) for key, label in [("correct", "Correct"), ("incorrect", "Incorrect")]]
        handles.append(Line2D([], [], marker="o", linestyle="none", markerfacecolor="white",
                               markeredgecolor="black", markeredgewidth=.6, markersize=5, label="Model not evaluated"))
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
            if conditions != [None]:
                fig.legend(handles=figure_handles, loc="lower center", bbox_to_anchor=(.5, .015), ncol=2, frameon=False, fontsize=9)
            artwork.append(export(fig, f"{theme}_{stem}", width, height, dpi))
        for condition, stem in [("Galaxy", "circos_galaxy"), ("Custom code", "circos_direct_code"),
                                (None, "circos_single_publication")]:
            publication, typography = publication_figure(data, tasks, sectors, condition=condition)
            artwork.append(export(publication, f"{theme}_{stem}", *PUBLICATION_MM, 450) | typography | dict(theme=theme))
    checks.update(artwork=artwork, font=FONT, tool="Cortex Code", model="openai-gpt-6-astra",
                  revisions=[dict(change="UDT markers from Galaxy history jobs for every Galaxy run, WorkflowBench included",
                                  tool="Claude Code", model="claude-opus-5-5", date="2026-12-10"),
                             dict(change="CompBioBench removed (no official per-question grades); adaptive publication font, label tier and marker area",
                                  tool="Claude Code", model="claude-opus-5-5", date="2026-12-11"),
                             dict(change="Black and white themes; Galaxy tracks on a blue band", tool="Claude Code",
                                  model="claude-opus-5-5", date="2026-12-11"),
                             dict(change="Yellow absent-output dots drawn red; hollow UDT markers removed (all solid)",
                                  tool="Claude Code", model="claude-opus-5-5", date="2026-12-11"),
                             dict(change="Overall count ring removed", tool="Claude Code", model="claude-opus-5-5", date="2026-12-11")],
                  limitations=["Absent answers and missing required files are drawn red, like other failures; "
                               "absent_output_evidence.csv lists them",
                               "UDT use is in the source data (udt_mode) but is not drawn",
                               "Labels are shortened; task_key.csv contains full questions", "Dense overview is not a 180-mm manuscript figure"])
    (OUT / "verification.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf8")
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
