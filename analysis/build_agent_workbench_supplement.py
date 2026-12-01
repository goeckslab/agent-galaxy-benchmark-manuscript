"""Build the manual-outline supplement without modifying the historical package.

Run: python analysis/build_agent_workbench_supplement.py
All outputs are confined to supplement/agent_workbench and
figures/agent_workbench_supplement. Assertions verify frozen records, table
crosswalks, measurement coverage, sensitivity estimates and workbook round trips.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import textwrap

os.environ.setdefault("SOURCE_DATE_EPOCH", "1793145600")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font

import site_data as sd
from benchmark_records import ROOT, KEY, records

sys.path.insert(0, str(ROOT / "figures/benchmark_results_summary"))
import plot_style as style

OUT = ROOT / "supplement/agent_workbench"
FIG = ROOT / "figures/agent_workbench_supplement"
CHECK = ROOT / "data/outline_verification"
G, C = sd.GALAXY, sd.CUSTOM
COLORS = {G: style.G, C: style.C}
MARKERS = {G: "o", C: "s"}
INPUTS = set()


def read_csv(path):
    INPUTS.add(path)
    return pd.read_csv(path)


def read_json(path):
    INPUTS.add(path)
    return json.loads(path.read_text(encoding="utf8"))


def csv(frame, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, lineterminator="\n", float_format="%.12g")


def workbook(path, sheets):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for cell in sheet[1]:
                cell.font = Font(bold=True)
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            for column in sheet.columns:
                width = min(65, max(12, max(len(str(cell.value or "")) for cell in column[:30]) + 2))
                sheet.column_dimensions[column[0].column_letter].width = width
            for row in sheet.iter_rows(min_row=2):
                for cell in row:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                    # Preserve identifiers and evidence literally, never as spreadsheet formulas.
                    if cell.data_type == "f":
                        cell.data_type = "s"
    loaded = load_workbook(path, read_only=True, data_only=False)
    for name, frame in sheets.items():
        assert loaded[name].max_row == len(frame) + 1, (path, name)
        assert [cell.value for cell in next(loaded[name].rows)] == list(frame.columns)
    loaded.close()


def inputs_and_tables():
    data, _, usage, _ = records()
    INPUTS.update(sd.SITE / name for name in ["MANIFEST.csv", "bixbench/data/results.json",
        "compbiobench/data/paper_results.json", "compbiobench/data/public_token_usage.tsv",
        "iwc/long-chain/data/results.json"])
    bix = read_json(sd.SITE / "bixbench/data/results.json")
    workflow = read_json(sd.SITE / "iwc/long-chain/data/results.json")
    assert workflow["held_reruns"] == []
    token_rows, workflow_rows, symptoms = [], [], []
    for item in bix["items"]:
        for experiment, conditions in item["results"].items():
            config = bix["experiments"][experiment]
            if config.get("superseded"):
                continue
            for condition, runs in conditions.items():
                for run in runs:
                    token_rows.append(dict(benchmark="BixBench", task=item["item_id"],
                        model=sd.BIX_MODEL[config["configuration"]["model"]],
                        condition=sd.BIX_CONDITION[condition], replicate=run["replicate"],
                        tokens=run["usage"]["input_tokens"] + run["usage"]["output_tokens"],
                        correct=run["status"] == "pass", measurement_level="individual run"))
    for item in workflow["items"]:
        for run in item["runs"]:
            score = run["score"]
            assert run["status"] == "scored"
            assert score["passed"] == sum(result["passed"] for result in score["results"])
            assert score["denominator"] == len(score["results"])
            assert np.isclose(score["acc"], score["passed"] / score["denominator"])
            row = dict(benchmark="WorkflowBench", task=item["id"], title=item["title"],
                model=sd.LC_MODEL[run["model"]], condition=sd.LC_CONDITION[run["condition"]],
                replicate=run["replicate"], passed=score["passed"], denominator=score["denominator"],
                score_pct=100 * score["acc"], history_url=run.get("galaxy_history_url") or "",
                trace_url=run.get("run_trace_url") or "", trial_run=run.get("trial_run", False))
            workflow_rows.append(row)
            assert run["tokens_input"] is not None and run["tokens_output"] is not None
            token_rows.append(dict(benchmark="WorkflowBench", task=item["id"], model=row["model"],
                condition=row["condition"], replicate=row["replicate"],
                tokens=run["tokens_input"] + run["tokens_output"],
                correct=score["passed"] == score["denominator"], measurement_level="individual run"))
            for result in score["results"]:
                if not result["passed"]:
                    symptoms.append(dict(**{key: row[key] for key in KEY}, output=result["name"],
                        output_score=result["score"], scorer_reasons=json.dumps(result["reasons"], ensure_ascii=True),
                        interpretation="Output-level symptom; not a causal adjudication"))
    tokens, runs = pd.DataFrame(token_rows), pd.DataFrame(workflow_rows)
    assert len(tokens) == 1380 and len(runs) == 180
    assert runs.groupby(KEY[:-1]).replicate.apply(lambda values: set(values) == {1, 2, 3}).all()
    assert tokens.tokens.notna().all() and tokens.tokens.gt(0).all()
    comp = usage[usage.benchmark.eq("CompBioBench")].copy()
    coverage = comp.groupby("condition")[["assigned", "observed"]].sum()
    assert coverage.loc[G].tolist() == [1200, 1199]
    assert coverage.loc[C].tolist() == [1200, 1200]
    summaries = tokens.groupby(["benchmark", "model", "condition"]).tokens.agg(
        assigned="size", observed="count", total_tokens="sum", mean_tokens="mean",
        median_tokens="median").reset_index()
    summaries["measurement_level"] = "individual runs summarized"
    aggregate = comp.groupby(["benchmark", "model", "condition"])[["assigned", "observed", "total_tokens"]].sum().reset_index()
    aggregate["mean_tokens"] = aggregate.total_tokens / aggregate.observed
    aggregate["measurement_level"] = "published aggregate; no reconstructed run distribution"
    summaries = pd.concat([summaries, aggregate], ignore_index=True)
    pooled = summaries.groupby(["benchmark", "condition"])[["assigned", "observed", "total_tokens"]].sum().reset_index()
    totals = pooled.pivot(index="benchmark", columns="condition", values="total_tokens")
    pooled["galaxy_custom_ratio"] = pooled.benchmark.map(totals[G] / totals[C])
    expected = read_csv(CHECK / "token_costs.csv").replace({"IWC multi-step": "WorkflowBench"})
    expected = expected[expected.benchmark.isin(["BixBench", "CompBioBench", "WorkflowBench"])]
    match = pooled.merge(expected, on=["benchmark", "condition"], suffixes=("", "_check"), validate="one_to_one")
    for name in ["assigned", "observed", "total_tokens", "galaxy_custom_ratio"]:
        assert np.allclose(match[name], match[name + "_check"])
    source = pd.concat([tokens, aggregate.rename(columns={"mean_tokens": "tokens"})], ignore_index=True)
    source["tokens_definition"] = "input plus output tokens; cached input included, not added again"
    return data, tokens, runs, summaries, pooled, source, comp, pd.DataFrame(symptoms)


def sensitivity(runs):
    rows = []
    for model in ["Pooled", *sd.LC_MODEL.values()]:
        block = runs if model == "Pooled" else runs[runs.model.eq(model)]
        tasks = block.pivot_table(index="task", columns="condition", values="score_pct")
        assert len(tasks) == 10
        for omitted in ["none", *tasks.index]:
            scores = tasks.drop(omitted, errors="ignore").mean()
            rows.append(dict(model=model, omitted_task=omitted, tasks=10 if omitted == "none" else 9,
                galaxy=scores[G], custom_code=scores[C], difference=scores[G] - scores[C],
                weighting="equal tasks; equal models and replicates within task",
                interpretation="descriptive leave-one-task-out sensitivity; no exclusion recommended"))
    result = pd.DataFrame(rows)
    existing = read_csv(CHECK / "multistep_leave_one_out.csv")
    joined = result[result.model.eq("Pooled")].merge(existing, on="omitted_task", suffixes=("", "_check"))
    assert len(joined) == 10
    for name in ["galaxy", "custom_code", "difference"]:
        assert np.allclose(joined[name], joined[name + "_check"])
    imaging = runs[runs.task.eq("task-09")].groupby("condition")[["passed", "denominator"]].sum()
    assert imaging.loc[G].tolist() == [70, 81] and imaging.loc[C].tolist() == [7, 81]
    return result


def audit_tables(data, runs, symptoms):
    causes = read_csv(ROOT / "data/error_taxonomy/iwc_multistep_page_causes.csv").fillna("")
    causes["evidence_status"] = "Reported page narrative; not independently adjudicated"
    causes["scope_warning"] = "Statements may overlap; stated counts cannot be summed into unique runs"
    causes["missingness_rule"] = "Unmentioned mechanisms are unknown, not absent"
    causes["source_page"] = causes.task.map(lambda task: f"https://goeckslab.github.io/galaxy-agent-benchmark/iwc/long-chain/{task}/")
    causes["source_table"] = "data/error_taxonomy/iwc_multistep_page_causes.csv"
    assert len(causes) == 92 and causes.cause_id.is_unique
    assert causes.loc[causes.cause_id.eq("C34"), "task"].item() == "task-05"
    runs = runs.copy()
    runs["causal_adjudication"] = "unknown; not performed for this supplement"
    runs["task_context_statement_ids"] = ["; ".join(causes.loc[
        causes.task.eq(row.task) & (causes.condition.eq(row.condition) | causes.condition.str.startswith("both")),
        "cause_id"]) for row in runs.itertuples()]
    runs["context_warning"] = "Task/condition context only; IDs do not assign causes to this run"
    csv(causes, OUT / "supplementary_table_1_workflow_evidence.csv")
    csv(runs, OUT / "supplementary_table_1_run_coverage.csv")
    csv(symptoms, OUT / "supplementary_table_1_output_symptoms.csv")
    guide = pd.DataFrame([
        {"field": "page_statements", "meaning": "One row per reported statement, NOT one independently classified run. Preserve models/runs as written."},
        {"field": "run_coverage", "meaning": "All frozen WorkflowBench runs; mechanisms unassessed. Context IDs are not run-level cause assignments."},
        {"field": "output_symptoms", "meaning": "Frozen scorer reasons for failed outputs; outcome evidence, not proof of the reported mechanism."},
        {"field": "n_runs_stated", "meaning": "Overlapping narrative counts; never sum as unique runs or estimate failure-mechanism prevalence."},
        {"field": "unknown", "meaning": "No causal review was completed here; unknown must not be interpreted as absent."},
    ])
    workbook(OUT / "supplementary_table_1.xlsx", {"page_statements": causes, "run_coverage": runs,
        "output_symptoms": symptoms, "read_me": guide})
    audit = read_csv(ROOT / "data/error_taxonomy/bixbench_agent_failures_traced.csv").fillna("")
    audit["benchmark"] = "BixBench"
    source = data[data.benchmark.eq("BixBench")][KEY + ["history", "item_url", "status"]]
    audit = audit.merge(source, on=KEY, validate="one_to_one")
    assert len(audit) == 49 and audit.status.eq("fail").all()
    audit["classification_status"] = np.where(audit.broad_category.eq("Unclear"), "unresolved", "classified")
    audit["another_attempt_correct"] = audit.siblings_correct.gt(0)
    audit["independent_evidence"] = "Not independently adjudicated in this supplement"
    header = read_csv(CHECK / "header_history_check.csv")
    for row in header[header.status.eq("fail")].itertuples():
        mask = audit.task.eq(row.task) & audit.model.eq(sd.BIX_MODEL[row.model]) & audit.replicate.eq(row.replicate) & audit.condition.eq(G)
        assert mask.sum() == 1
        audit.loc[mask, "independent_evidence"] = "Header mechanism independently checked against public history datasets; see Supplementary Note 1"
    classified = audit[audit.classification_status.eq("classified")]
    unresolved = audit[audit.classification_status.eq("unresolved")]
    assert len(classified) == 45 and len(unresolved) == 4
    counts = classified.groupby(["condition", "broad_category"]).size()
    assert counts.to_dict() == {(G, "Execution environment"): 12, (G, "Knowledge"): 12,
        (C, "Execution environment"): 6, (C, "Knowledge"): 15}
    assert classified.another_attempt_correct.sum() == 34
    assert classified.query("condition == @G and broad_category == 'Execution environment'").visible_in_history.eq("yes").sum() == 7
    csv(audit, OUT / "supplementary_table_2_bixbench_audit.csv")
    csv(unresolved, OUT / "supplementary_table_2_unresolved.csv")
    workbook(OUT / "supplementary_table_2.xlsx", {"all_traced": audit, "classified": classified,
        "unresolved": unresolved, "read_me": pd.DataFrame([{"note": "Single-reviewer classifications reproduced, not independently relabelled. Unresolved rows remain separate from the classified denominator."},
        {"note": "History visibility is an audit judgement. Another-attempt correctness comes from the released reviewed-answer scores, not prospective answer selection."}])})
    return causes, header


def check_page_bounds(fig):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    page = fig.bbox
    for artist in fig.findobj(matplotlib.text.Text):
        if not artist.get_visible() or not artist.get_text():
            continue
        bounds = artist.get_window_extent(renderer)
        # Ignore unused tick artists outside an axis's displayed range.
        if artist.axes is not None and artist not in artist.axes.texts and artist not in [artist.axes.title, artist.axes.xaxis.label, artist.axes.yaxis.label]:
            continue
        assert bounds.x0 >= -1 and bounds.y0 >= -1 and bounds.x1 <= page.x1 + 1 and bounds.y1 <= page.y1 + 1, (artist.get_text(), bounds.bounds)


def save_figure(fig, folder, pdf):
    check_page_bounds(fig)
    directory = FIG / folder
    directory.mkdir(parents=True, exist_ok=True)
    for suffix in ["pdf", "svg", "png"]:
        fig.savefig(directory / f"{folder}.{suffix}", dpi=450, facecolor="white")
    pdf.savefig(fig)
    plt.close(fig)


def label_legend(fig, y=.94):
    handles = [Line2D([], [], color=COLORS[condition], marker=MARKERS[condition], linestyle="none", label=condition, markersize=4)
               for condition in [G, C]]
    fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(.98, y), ncol=2, fontsize=7)


def wrapped_text(fig, text, y, width=128, size=7):
    lines = textwrap.fill(text, width=width, break_long_words=False, break_on_hyphens=False)
    return fig.text(.04, y, lines, va="top", fontsize=size, linespacing=1.4)


def token_figure(tokens, summaries, pooled, source, comp, pdf):
    folder = "figS1_tokens"
    directory = FIG / folder
    directory.mkdir(parents=True, exist_ok=True)
    outcomes = tokens[tokens.benchmark.eq("BixBench") & tokens.condition.eq(G)].groupby("correct").tokens.agg(["count", "median", "mean"]).reset_index()
    csv(source, directory / "source_data.csv")
    workbook(directory / "source_data.xlsx", {"measurements": source, "model_summaries": summaries,
        "benchmark_totals": pooled, "compbio_submissions": comp, "galaxy_outcomes": outcomes})
    fig = plt.figure(figsize=(180 / 25.4, 200 / 25.4))
    fig.text(.04, .975, "Supplementary Fig. 1 | Token consumption", fontsize=9, weight="bold", va="top")
    label_legend(fig)
    short = {"GPT-5.5": "5.5", "GPT-5.6 Sol": "5.6 Sol", "GPT-5.6 Luna": "5.6 Luna", "DeepSeek V4 Pro": "DeepSeek"}
    for column, bench in enumerate(["BixBench", "CompBioBench", "WorkflowBench"]):
        ax = fig.add_axes([.09 + column * .31, .56, .25, .30])
        models = [model for model in sd.MODELS if model in summaries[summaries.benchmark.eq(bench)].model.unique()]
        for model_index, model in enumerate(models):
            for condition, offset in [(G, -.17), (C, .17)]:
                position = model_index + offset
                if bench == "CompBioBench":
                    value = summaries.query("benchmark == @bench and model == @model and condition == @condition").mean_tokens.item() / 1e6
                    ax.plot(position, value, marker=MARKERS[condition], color=COLORS[condition], ms=4, linestyle="none")
                else:
                    values = tokens.query("benchmark == @bench and model == @model and condition == @condition").tokens.to_numpy() / 1e6
                    assert np.quantile(values, .05) > .008 and np.quantile(values, .95) < 100
                    ax.boxplot([values], positions=[position], widths=.24, whis=(5, 95), patch_artist=True,
                        boxprops={"facecolor": "white", "edgecolor": COLORS[condition], "linewidth": .7},
                        medianprops={"color": COLORS[condition], "linewidth": 1.1},
                        whiskerprops={"color": COLORS[condition], "linewidth": .65},
                        capprops={"color": COLORS[condition], "linewidth": .65}, showfliers=False)
                    ax.plot(position, np.median(values), marker=MARKERS[condition], color=COLORS[condition], ms=2.4)
        ax.set_yscale("log")
        ax.set_ylim(.008, 100)
        ax.set_yticks([.01, .1, 1, 10, 100], labels=["0.01", "0.1", "1", "10", "100"])
        ax.set_xticks(range(len(models)), [short[model] for model in models], rotation=35, ha="right", fontsize=6)
        ax.set_xlim(-.6, len(models) - .4)
        ax.grid(axis="y", color=style.GRID, lw=.45)
        ax.set_axisbelow(True)
        ax.set_title(f"{'abc'[column]}  {bench}", fontsize=7, loc="left", pad=7, weight="bold")
        ax.set_ylabel("Tokens per observed run (millions)", fontsize=6.5) if column == 0 else None
        detail = "Aggregate means only" if bench == "CompBioBench" else "Median, quartiles; 5th-95th percentiles"
        ax.text(.5, -.25, detail, transform=ax.transAxes, ha="center", fontsize=5.5)
    ax = fig.add_axes([.10, .285, .35, .17])
    for position, correct in enumerate([True, False]):
        values = tokens.query("benchmark == 'BixBench' and condition == @G and correct == @correct").tokens.to_numpy() / 1e6
        ax.boxplot([values], positions=[position], widths=.35, whis=(5, 95), patch_artist=True,
            boxprops={"facecolor": "white", "edgecolor": style.G}, medianprops={"color": style.G},
            whiskerprops={"color": style.G}, capprops={"color": style.G}, showfliers=False)
        ax.text(position, .94, f"Median {np.median(values):.2f} M\nn = {len(values)}", ha="center", va="top", fontsize=6,
            transform=ax.get_xaxis_transform())
    ax.set_ylim(0, 85)
    ax.set_xticks([0, 1], ["Correct", "Incorrect"])
    ax.set_ylabel("Tokens per run (millions)", fontsize=6.5)
    ax.set_title("d  Galaxy BixBench outcomes", loc="left", fontsize=7, weight="bold", pad=7)
    ax.grid(axis="y", color=style.GRID, lw=.45)
    fig.text(.54, .46, "e  Total-token ratios and coverage", fontsize=7, weight="bold")
    for position, bench in enumerate(["BixBench", "CompBioBench", "WorkflowBench"]):
        block = pooled[pooled.benchmark.eq(bench)].set_index("condition")
        fig.text(.54, .42 - position * .065, f"{bench}: {block.galaxy_custom_ratio.iloc[0]:.2f}x\n"
                 f"Observed / assigned: {int(block.loc[G, 'observed'])}/{int(block.loc[G, 'assigned'])} Galaxy\n"
                 f"{int(block.loc[C, 'observed'])}/{int(block.loc[C, 'assigned'])} custom code", fontsize=6.5, linespacing=1.4)
    legend = ("a-c, Input plus output tokens (cached input is included, not added again). BixBench and WorkflowBench boxes show individual-run "
        "quartiles, medians and 5th-95th percentile whiskers; extremes are not shown. Symbols distinguish conditions. CompBioBench symbols are "
        "published total tokens divided by observed runs; no run-level distribution is reconstructed. Models: GPT-5.5, GPT-5.6 Sol, GPT-5.6 Luna "
        "and DeepSeek V4 Pro; WorkflowBench excludes GPT-5.5. d, Descriptive Galaxy BixBench outcome groups, pooled across models; association "
        "does not test independence of token use and correctness. e, Ratios of observed total tokens, not per-run or model-average ratios. "
        "CompBioBench has one missing Galaxy measurement, retained as missing. Source: frozen releases; source_data.xlsx records denominators.")
    wrapped_text(fig, legend, .20)
    save_figure(fig, folder, pdf)
    return legend


def sensitivity_figure(frame, runs, pdf):
    folder = "figS2_imaging_sensitivity"
    directory = FIG / folder
    directory.mkdir(parents=True, exist_ok=True)
    csv(frame, directory / "source_data.csv")
    workbook(directory / "source_data.xlsx", {"leave_one_task_out": frame, "workflow_runs": runs})
    fig = plt.figure(figsize=(180 / 25.4, 180 / 25.4))
    fig.text(.04, .975, "Supplementary Fig. 2 | Imaging-task sensitivity", fontsize=9, weight="bold", va="top")
    label_legend(fig)
    ax = fig.add_axes([.27, .30, .31, .54])
    delta = fig.add_axes([.70, .30, .25, .54])
    models = ["Pooled", "GPT-5.6 Sol", "GPT-5.6 Luna", "DeepSeek V4 Pro"]
    labels = []
    for model_index, model in enumerate(models):
        for omitted_index, omitted in enumerate(["none", "task-09"]):
            position = 7 - (2 * model_index + omitted_index)
            row = frame[frame.model.eq(model) & frame.omitted_task.eq(omitted)].iloc[0]
            ax.plot([row.custom_code, row.galaxy], [position, position], color=style.GRID, lw=1.5)
            for condition, value in [(G, row.galaxy), (C, row.custom_code)]:
                ax.plot(value, position, marker=MARKERS[condition], color=COLORS[condition], ms=4)
            delta.plot(row.difference, position, marker="D" if omitted == "none" else "o", color=style.INK,
                       markerfacecolor=style.INK if omitted == "none" else "white", ms=4)
            delta.text(row.difference + 1, position, f"{row.difference:+.1f}", va="center", fontsize=6.5)
            labels.append(f"{model}\n{'All tasks' if omitted == 'none' else 'Without imaging'}")
    ax.set_yticks(range(7, -1, -1), labels, fontsize=6.5)
    ax.set_xlim(0, 100)
    ax.set_ylim(-.6, 7.6)
    ax.set_xlabel("Required outputs passed (%)", fontsize=7)
    delta.set_yticks([])
    delta.set_xlim(-10, 22)
    delta.set_xticks([-10, 0, 10, 20])
    plotted = frame[frame.omitted_task.isin(["none", "task-09"])]
    assert plotted.difference.between(-9, 20).all()
    delta.set_ylim(ax.get_ylim())
    delta.set_xlabel("Galaxy - custom code (points)", fontsize=6.5)
    delta.axvline(0, color=style.MUTED, lw=.6)
    for axes in [ax, delta]:
        axes.grid(axis="x", color=style.GRID, lw=.45)
        axes.set_axisbelow(True)
    ax.set_title("a  Scores", loc="left", fontsize=7, weight="bold")
    delta.set_title("b  Paired differences", loc="left", fontsize=7, weight="bold")
    pooled = frame[frame.model.eq("Pooled")].set_index("omitted_task")
    legend = (f"a, WorkflowBench scores use equal task weights, with models and replicates weighted equally within each task. "
        f"All tasks: Galaxy {pooled.loc['none', 'galaxy']:.1f}%, custom code {pooled.loc['none', 'custom_code']:.1f}%. "
        f"Without multiplex imaging (task-09): Galaxy {pooled.loc['task-09', 'galaxy']:.1f}%, custom code "
        f"{pooled.loc['task-09', 'custom_code']:.1f}%. b, Paired differences; filled diamonds include all tasks and open circles omit imaging. "
        "These descriptive sensitivity estimates do not justify excluding the imaging task or establish statistical equivalence. "
        "Imaging itself contributed 70/81 passed required outputs in Galaxy and 7/81 with custom code. Its output count is not the "
        "denominator used to weight benchmark-wide scores. All ten leave-one-task-out estimates are supplied in source_data.xlsx; "
        "no confidence intervals are claimed in this sensitivity figure. The frozen cohort includes scored trial runs and excludes held reruns.")
    wrapped_text(fig, legend, .21)
    save_figure(fig, folder, pdf)
    return legend


def note_page(pdf, title, sections, filename):
    fig = plt.figure(figsize=(180 / 25.4, 245 / 25.4))
    fig.text(.05, .96, title, fontsize=10, weight="bold", va="top")
    position = .90
    for heading, paragraph in sections:
        fig.text(.05, position, heading, fontsize=8.5, weight="bold", va="top")
        position -= .028
        lines = textwrap.fill(paragraph, width=106, break_long_words=False, break_on_hyphens=False)
        fig.text(.05, position, lines, fontsize=8, va="top", linespacing=1.4)
        position -= (len(lines.splitlines()) * 11.2 / (245 / 25.4 * 72)) + .028
    assert position > .045, (filename, position)
    check_page_bounds(fig)
    pdf.savefig(fig)
    fig.savefig(OUT / filename, dpi=200)
    plt.close(fig)


def notes(pdf, causes, header, runs):
    failed = header[header.status.eq("fail")]
    assert len(header) == 3 and len(failed) == 2
    assert header.independently_counted_removed.eq(19159).all()
    assert failed.filtered_data_rows.eq(19159).all() and failed.filtered_physical_lines.eq(19160).all()
    provenance = read_json(CHECK / "header_history_sources.json")
    INPUTS.add(ROOT / "analysis/check_bixbench_header.py")
    assert hashlib.sha256((ROOT / "analysis/check_bixbench_header.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest() == provenance["script_sha256"]
    header = header.copy()
    header["independent_rule"] = provenance["independent_rule"]
    header["source_fingerprints"] = "data/outline_verification/header_history_sources.json"
    csv(header, OUT / "worked_header_history_evidence.csv")
    gene = runs[runs.task.eq("task-05") & runs.condition.eq(G) & runs.replicate.eq(1) & runs.model.isin(["GPT-5.6 Luna", "DeepSeek V4 Pro"])].copy()
    assert len(gene) == 2
    gene["cause_id"] = "C34"
    gene["reported_mechanism"] = causes.loc[causes.cause_id.eq("C34"), "paraphrase"].item()
    gene["evidence_status"] = "Reported narrative only; job parameters and causal attribution not independently verified"
    csv(gene, OUT / "worked_gene_count_evidence.csv")
    sections = [
        ("Independently checked: a header counted as a measurement", "For BixBench bix-52-q7, GPT-5.6 Sol Galaxy replicate 3 and GPT-5.6 Luna Galaxy replicate 2 reported 19,160 rather than 19,159. The existing independent checker reads public history datasets, not just the accepted-answer label. It counts measurements with 10 <= MethylationPercentage <= 90, excluding the header, in history item 5. In both failed histories, item 6 is the filtered table and item 7 is the line-count output. The retained header makes 19,160 physical lines but only 19,159 data rows. The correct comparator, Luna replicate 1, used Table Compute rather than the failing filter/count route."),
        ("Evidence boundary and reproducibility", "The source-fingerprinted check was retrieved on " + provenance["retrieved_utc"].split("T")[0] + ". This build reconciles those derived check outputs and the checker fingerprint; it does not refetch histories. Run python analysis/check_bixbench_header.py --refresh to repeat the live check. worked_header_history_evidence.csv gives exact history URLs and counts. The original public-response fingerprints are in data/outline_verification/header_history_sources.json. Independent verification of this mechanism does not validate every audit classification."),
        ("Reported, not independently verified: variable-gene default", "WorkflowBench task-05, Galaxy, GPT-5.6 Luna replicate 1 and DeepSeek V4 Pro replicate 1 are named in narrative statement C34. That statement reports an older variable-gene tool pre-filling the top 2,000 genes, overriding requested mean and dispersion cutoffs. The page-derived table reports failures of result 5 and downstream results. Here, the history links and scorer outcomes are traceable, but the underlying job parameters and causal attribution have not been independently checked. Treat the override as a reported explanation, not an established mechanism. worked_gene_count_evidence.csv identifies the two histories. No invented job IDs or tool versions are supplied."),
        ("How to read the accompanying audit tables", "Supplementary Table 1 preserves all reported page statements and their ambiguity; an accompanying coverage sheet lists every frozen run and keeps causal adjudication unknown. Scorer symptoms are separate from causes. Supplementary Table 2 retains all 49 traced cases, with 45 classified and four unresolved in separate sheets. Knowledge/execution labels and history visibility reproduce one reviewer's audit, not a new blinded adjudication.")]
    note_page(pdf, "Supplementary Note 1 | Worked history evidence", sections, "note_1_preview.png")
    stats = [
        ("Frozen cohort and score denominators", "This supplement uses the current BixBench experiments, official CompBioBench submissions and the scored IWC long-chain export named WorkflowBench in the manual outline. It never substitutes the older workflow-generation IWC cohort. WorkflowBench comprises ten tasks, three models, two conditions and three replicates (180 scored runs). Trial runs remain included and the frozen held-rerun list is empty. Its score is the proportion of required outputs passing each task's criteria, averaged with equal task weights, then equal model and replicate weights."),
        ("Token units, missingness and uncertainty", "Tokens are input plus output, including cached input once. BixBench and WorkflowBench provide individual-run measurements. CompBioBench uses public_token_usage.tsv aggregate totals and observed counts: Galaxy 1,199 of 1,200 assigned runs; custom code 1,200 of 1,200. Its displayed means use observed counts. Ratios divide pooled observed total tokens, with missing usage left missing. Outcome token summaries are descriptive and model-confounded; they do not establish that cost and correctness are unrelated. This supplement does not invent per-run CompBioBench measurements or confidence intervals."),
        ("Sensitivity and main-figure statistical methods", "Supplementary Fig. 2 repeats equal-task score aggregation after omitting imaging and exports every leave-one-task-out estimate. This is exploratory sensitivity, not a proposal to exclude tasks. The existing outline verifier uses paired task resampling for WorkflowBench and paired dataset-cluster resampling for BixBench (200,000 bootstrap draws; seed 20261028), conditional on tested models. These are not equivalence tests. Official CompBioBench aggregate scores do not supply a paired item-level interval. See analysis/verify_outline_claims.py; this supplement does not attach difference intervals to score points."),
        ("Table scope and independent ground truth", "Table 1 contains 92 overlapping narrative statements, not 92 independent runs or a complete causal census. Unmentioned installation failures, substitutions, parameter mistakes or defaults are unknown, never negative labels. Table 2 retains 49 traced cases, 45 classified and four unresolved; 34 classified cases have a correct sibling attempt. Its Galaxy execution subset has 12 cases, seven judged history-visible. Only the header example has the independent history-dataset check described here; other labels remain source reconciliation."),
        ("Reproduction and disclosure", "Build with python analysis/build_agent_workbench_supplement.py. Source CSVs and per-figure Excel files accompany editable vector PDF/SVG and 450-dpi PNG previews. Every supplementary figure and its legend occupy one PDF page at 180-mm width. Tables are separate CSV/XLSX files, not compressed into unreadable PDF pages. inputs.csv records LF-normalized SHA-256 fingerprints. Tool: Snowflake Cortex Code; model: openai-gpt-6-astra. Historical source packages are read but not overwritten.")]
    note_page(pdf, "Supplementary methods | Statistics and provenance", stats, "methods_preview.png")
    text = "# Supplementary Note 1 | Worked history evidence\n\n" + "\n\n".join("## " + heading + "\n\n" + paragraph for heading, paragraph in sections)
    text += "\n\n# Statistical and provenance notes\n\n" + "\n\n".join("## " + heading + "\n\n" + paragraph for heading, paragraph in stats) + "\n"
    (OUT / "supplementary_notes.md").write_text(text, encoding="utf8")
    workbook(OUT / "worked_history_evidence.xlsx", {"header_check": header, "gene_count_reported": gene,
        "public_source_fingerprints": pd.DataFrame(provenance["sources"])})


def consolidated_tables():
    specifications = [
        ("supplementary_table_1.xlsx", "page_statements", "T1_page_statements", "Reported WorkflowBench narratives; overlapping statements, not independent run classifications", "Statements; n_runs_stated is a reported count, not additive"),
        ("supplementary_table_1.xlsx", "run_coverage", "T1_run_coverage", "Frozen WorkflowBench runs with causal adjudication explicitly unknown", "Runs; passed/denominator are output counts; score_pct is percent"),
        ("supplementary_table_1.xlsx", "output_symptoms", "T1_output_symptoms", "Failed output scorer symptoms, separate from causal mechanisms", "Outputs; output_score is the released scorer value"),
        ("supplementary_table_1.xlsx", "read_me", "T1_read_me", "Table 1 interpretation and missingness rules", "Text definitions"),
        ("supplementary_table_2.xlsx", "all_traced", "T2_all_traced", "All traced BixBench cases, retaining unresolved cases", "Cases; siblings_correct is an attempt count; another_attempt_correct is boolean"),
        ("supplementary_table_2.xlsx", "classified", "T2_classified", "Classified BixBench subset used for failure-category denominators", "Cases; sibling attempt counts; boolean correctness"),
        ("supplementary_table_2.xlsx", "unresolved", "T2_unresolved", "Unresolved cases excluded from classified denominators", "Cases; sibling attempt counts; boolean correctness"),
        ("supplementary_table_2.xlsx", "read_me", "T2_read_me", "Table 2 single-reviewer audit and answer-selection caveats", "Text definitions"),
        ("worked_history_evidence.xlsx", "header_check", "history_header_check", "Independent public-history header-count evidence", "Data rows and physical lines; identifiers and evidence text"),
        ("worked_history_evidence.xlsx", "gene_count_reported", "history_gene_count_reported", "Reported variable-gene mechanism, not independently established", "Runs; output counts; score_pct is percent; narrative evidence"),
        ("worked_history_evidence.xlsx", "public_source_fingerprints", "history_source_fingerprints", "Public-history response fingerprints from the existing independent check", "Bytes and SHA-256 strings; source URLs"),
    ]
    sheets, index = {}, []
    for filename, source_sheet, name, purpose, units in specifications:
        source = load_workbook(OUT / filename, read_only=True, data_only=False)
        values = list(source[source_sheet].values)
        sheets[name] = pd.DataFrame(values[1:], columns=values[0])
        source.close()
        index.append(dict(sheet=name, purpose=purpose, units=units,
                          source_workbook=filename, source_sheet=source_sheet))
    workbook(OUT / "Supplementary_Tables.xlsx", {"index": pd.DataFrame(index), **sheets})


def package_readme():
    (OUT / "README.md").write_text('''# Agent workbench supplement

This generated package follows `manuscript/manual_outline.md` and remains separate from the historical Quarto manuscript.

## Deliverables

- [Supplementary information PDF](supplementary_information.pdf): token figure, imaging sensitivity, worked-history evidence and statistical/provenance notes.
- [Consolidated supplementary tables](Supplementary_Tables.xlsx): an index describes each sheet's purpose, units, original workbook and source sheet. All sheets from the separate workbooks are retained.
- [Table 1](supplementary_table_1.xlsx), [Table 2](supplementary_table_2.xlsx), and [worked histories](worked_history_evidence.xlsx) remain available separately, alongside their CSV exports.
- [Token figure](../../figures/agent_workbench_supplement/figS1_tokens/figS1_tokens.pdf) and [source workbook](../../figures/agent_workbench_supplement/figS1_tokens/source_data.xlsx).
- [Imaging-sensitivity figure](../../figures/agent_workbench_supplement/figS2_imaging_sensitivity/figS2_imaging_sensitivity.pdf) and [source workbook](../../figures/agent_workbench_supplement/figS2_imaging_sensitivity/source_data.xlsx).
- [Legends](figure_legends.md), [evidence and methods notes](supplementary_notes.md), [source fingerprints](inputs.csv), and [builder checks](verification.json).
- [Main figures and source data](../../figures/agent_workbench/README.md).

The figure directories also contain editable SVG, PNG previews and source_data.csv. Each supplementary figure and its legend fit on one PDF page. Tables are supplied separately rather than compressed into PDF pages.

## Rebuild and validation

Run from the repository root:

```sh
python analysis/build_agent_workbench_figures.py
python analysis/build_agent_workbench_supplement.py
python analysis/verify_agent_workbench_package.py --rebuild
```

Dependencies: the repository requirements plus numpy, openpyxl, beautifulsoup4 and pymupdf. The builders check frozen counts and source reconciliation, regenerate figures/tables and refresh LF-normalized input fingerprints. The independent package validator checks raw scores, intervals, token coverage, audit boundaries, independent genomic/DESeq2/PhyKIT spot checks, workbook contents, PDF dimensions/fonts/text bounds and deterministic CSV rebuilds.

## Build and review status

The lead workflow reports successful visual inspection of all four distinct figures and both note-page previews. This is a lead-agent review, not author approval. The isolated verifier's image-reading calls returned image placeholders, so that verifier could not independently assess visual quality; its automated PDF checks are separate evidence.

The existing manuscript build is blocked in the installed Quarto 1.1.189: `quarto render manuscript` fails at `manuscript/figure-formats.lua:4` because `quarto.doc.is_format` is unavailable. The historical filter and source metadata are unchanged. This package is not a claim of manuscript build success or submission readiness.

The historical `analysis/verify_outline_claims.py` also has a Windows integer-dtype assertion failure despite equal compared counts. The package validator repeats the relevant numerical and independent-ground-truth checks without that dtype comparison. It does not modify historical verification outputs. Author visual/scientific approval and supplementary versus Extended Data placement remain pending.

## Evidence limits

WorkflowBench means the multi-step `iwc/long-chain` cohort, not the older workflow-generation cohort. Scores use equal task weights. CompBioBench token measurements are aggregate totals/observed counts, not reconstructed run distributions; missing usage stays missing. Table 1 narratives overlap and do not assign causes to individual runs: unassessed mechanisms are unknown, not absent. Table 2 reproduces a single-reviewer audit, retaining unresolved cases separately. The existing header example has independent public-history evidence, but this build does not refetch histories. The variable-gene mechanism is reported, not independently verified. Historical stage accuracy is not harmonized, and no controlled optimization ablation or statistical equivalence is claimed. The author-held rerun report is absent and remains unverified.

Generated with Snowflake Cortex Code, model `openai-gpt-6-astra`.
''', encoding="utf8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    data, tokens, runs, summaries, pooled, source, comp, symptoms = inputs_and_tables()
    frame = sensitivity(runs)
    causes, header = audit_tables(data, runs, symptoms)
    with PdfPages(OUT / "supplementary_information.pdf", metadata={"Title": "Agent workbench supplementary information", "Creator": "Snowflake Cortex Code; openai-gpt-6-astra", "CreationDate": None, "ModDate": None}) as pdf:
        legend1 = token_figure(tokens, summaries, pooled, source, comp, pdf)
        legend2 = sensitivity_figure(frame, runs, pdf)
        notes(pdf, causes, header, runs)
        assert pdf.get_pagecount() == 4
    consolidated_tables()
    package_readme()
    (OUT / "figure_legends.md").write_text("# Supplementary Fig. 1 | Token consumption\n\n" + legend1 + "\n\n# Supplementary Fig. 2 | Imaging-task sensitivity\n\n" + legend2 + "\n", encoding="utf8")
    INPUTS.update([Path(__file__).resolve(), ROOT / "analysis/benchmark_records.py", ROOT / "analysis/site_data.py",
        ROOT / "analysis/verify_outline_claims.py", ROOT / "figures/benchmark_results_summary/plot_style.py"])
    csv(pd.DataFrame([dict(path=path.relative_to(ROOT).as_posix(),
        sha256=hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest(), hash_policy="LF-normalized bytes")
        for path in sorted(INPUTS)]), OUT / "inputs.csv")
    checks = dict(status="passed", workflow_runs=len(runs), individual_token_measurements=len(tokens),
        workflow_page_statements=len(causes), bixbench_traced=49, bixbench_classified=45, bixbench_unresolved=4,
        header_checked_histories=len(header), supplementary_pdf_pages=4,
        verification="Frozen hashes and counts; independent existing header-check outputs; table crosswalks; token coverage and totals; sensitivity reconciliation; workbook round trips",
        limitations=["Narrative causes not independently adjudicated", "Header histories not refetched by this build",
            "CompBioBench run-level token distributions unavailable", "Visual page review must be performed separately"],
        tool="Snowflake Cortex Code", model="openai-gpt-6-astra")
    (OUT / "verification.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf8")
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
