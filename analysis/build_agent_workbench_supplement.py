"""Build the manual-outline supplement without modifying the historical package.

Run: python analysis/build_agent_workbench_supplement.py
All outputs are confined to supplement/agent_workbench and
figures/agent_workbench_supplement. Assertions verify frozen records, table
crosswalks, measurement coverage and workbook round trips.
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

sys.path.insert(0, str(ROOT / "figures/agent_workbench"))
import plot_style as style
import build_agent_workbench_figures as figures

OUT = ROOT / "supplement/agent_workbench"
FIG = ROOT / "figures/agent_workbench_supplement"
CHECK = ROOT / "data/outline_verification"
G, C = sd.GALAXY, sd.CUSTOM
COLORS = {G: style.G, C: style.C}
MARKERS = {G: "o", C: "s"}
INPUTS = set()
STAGES_HEIGHT = 82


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


LABELS = {G: "Galaxy", C: "Direct code"}
TOOL = "Cortex Code; claude-opus-5-5; headings revised with Codex (GPT-6)"


def label_legend(fig, y=.94):
    handles = [Line2D([], [], color=COLORS[condition], marker=MARKERS[condition], linestyle="none", label=LABELS[condition], markersize=4)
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
    plate = style.Plate(118)
    for x, condition in [(122, G), (140, C)]:
        plate.mark(x, 5, MARKERS[condition], COLORS[condition], COLORS[condition], size=4)
        plate.text(x + 2.4, 5, LABELS[condition], fontsize=style.TICK)
    plate.panel(3, 5, "a", "Across all models, agents typically used more tokens per run with Galaxy than with direct code")
    short = {"GPT-5.5": "GPT-5.5", "GPT-5.6 Sol": "GPT-5.6\nSol", "GPT-5.6 Luna": "GPT-5.6\nLuna", "DeepSeek V4 Pro": "DeepSeek\nV4 Pro"}
    for column, bench in enumerate(["BixBench", "CompBioBench", "WorkflowBench"]):
        left = 20 + column * 54
        ax = plate.axes(left, 15, 47, 34)
        models = [model for model in sd.MODELS if model in summaries[summaries.benchmark.eq(bench)].model.unique()]
        for model_index, model in enumerate(models):
            for condition, offset in [(G, -.18), (C, .18)]:
                position = model_index + offset
                if bench == "CompBioBench":
                    value = summaries.query("benchmark == @bench and model == @model and condition == @condition").mean_tokens.item() / 1e6
                    ax.plot(position, value, marker=MARKERS[condition], color=COLORS[condition], ms=4, linestyle="none", markeredgewidth=0)
                else:
                    values = tokens.query("benchmark == @bench and model == @model and condition == @condition").tokens.to_numpy() / 1e6
                    assert np.quantile(values, .05) > .008 and np.quantile(values, .95) < 100
                    ax.boxplot([values], positions=[position], widths=.28, whis=(5, 95), patch_artist=True,
                        boxprops={"facecolor": "white", "edgecolor": COLORS[condition], "linewidth": style.LW_LINK},
                        medianprops={"color": COLORS[condition], "linewidth": 1.0},
                        whiskerprops={"color": COLORS[condition], "linewidth": style.LW_LINK},
                        capprops={"color": COLORS[condition], "linewidth": style.LW_LINK}, showfliers=False)
        ax.set_yscale("log")
        ax.set_ylim(.008, 100)
        ax.set_yticks([.01, .1, 1, 10, 100], ["0.01", "0.1", "1", "10", "100"])
        ax.minorticks_off()
        ax.set_xticks(range(len(models)), [short[model] for model in models])
        ax.set_xlim(-.6, len(models) - .4)
        plate.text(left, 12, bench, fontsize=style.TICK)
        if column == 0:
            ax.set_ylabel("Tokens per observed run (millions)")
        detail = "Published aggregate means" if bench == "CompBioBench" else "Run-level distributions"
        plate.text(left + 47, 12, detail, ha="right", fontsize=style.NOTE, color=style.MUTED)

    plate.panel(3, 66, "b", "Median token use was higher for correct Galaxy runs on BixBench")
    ax = plate.axes(20, 74, 60, 30)
    for position, correct in enumerate([True, False]):
        values = tokens.query("benchmark == 'BixBench' and condition == @G and correct == @correct").tokens.to_numpy() / 1e6
        assert (values > 0).all()
        ax.boxplot([values], positions=[position], widths=.4, whis=(5, 95), patch_artist=True, vert=False,
            boxprops={"facecolor": "white", "edgecolor": style.G, "linewidth": style.LW_LINK},
            medianprops={"color": style.G, "linewidth": 1.0}, whiskerprops={"color": style.G, "linewidth": style.LW_LINK},
            capprops={"color": style.G, "linewidth": style.LW_LINK}, showfliers=False)
        ax.text(1.02, position, f"median {np.median(values):.2f} M; n = {len(values)}", transform=ax.get_yaxis_transform(),
                va="center", fontsize=style.NOTE)
    ax.set_xscale("log")
    ax.set_xlim(.1, 100)
    ax.set_xticks([.1, 1, 10, 100], ["0.1", "1", "10", "100"])
    ax.minorticks_off()
    ax.set_yticks([0, 1], ["Correct", "Incorrect"])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_ylim(1.6, -.6)
    ax.set_xlabel("Tokens per run (millions)")

    plate.panel(115, 66, "c", "Galaxy’s token overhead peaked on BixBench")
    ax = plate.axes(140, 74, 36, 30)
    benches = ["BixBench", "CompBioBench", "WorkflowBench"]
    for position, bench in enumerate(benches):
        ratio = pooled[pooled.benchmark.eq(bench)].galaxy_custom_ratio.iloc[0]
        ax.plot(ratio, position, marker="o", color=style.INK, markersize=4, linestyle="none")
        ax.annotate(f"{ratio:.2f}x", (ratio, position), xytext=(5, 0), textcoords="offset points", va="center", fontsize=style.NOTE)
    ax.axvline(1, color=style.NEUTRAL, linestyle="--", linewidth=style.LW_REFERENCE)
    ax.set_xscale("log")
    ax.set_xlim(.8, 8)
    ax.set_xticks([1, 2, 4, 8], ["1x", "2x", "4x", "8x"])
    ax.minorticks_off()
    ax.set_yticks(range(3), benches)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_ylim(2.6, -.6)
    ax.set_xlabel("Pooled tokens (Galaxy / direct code)")
    legend = ("a, Tokens per run for Galaxy-mediated and direct code execution on BixBench-Verified-50, CompBioBench and WorkflowBench, by model "
        "(input plus output tokens; cached input counted once). BixBench and WorkflowBench boxes show individual-run medians, quartiles and "
        "5th-95th percentile whiskers; CompBioBench symbols are published total tokens divided by observed runs, because run-level values are not released. "
        "WorkflowBench excludes GPT-5.5. b, Tokens per run for correct (n = 537) and incorrect (n = 63) Galaxy runs on BixBench-Verified-50, pooled across "
        "models; descriptive only and possibly confounded by model. c, Ratio of pooled observed total tokens (Galaxy / direct code) per benchmark; no "
        "uncertainty interval is computed. Observed / assigned runs: BixBench 600/600 in both conditions; CompBioBench 1,199/1,200 Galaxy (one measurement "
        "missing, not imputed) and 1,200/1,200 direct code; WorkflowBench 90/90 in both conditions. Source data: source_data.xlsx.")
    save_figure(plate.fig, folder, pdf)
    return legend


def stages_figure(pdf):
    """Supplementary Fig. 2: token development, moved from the main Figure 2."""
    folder = "figS2_token_development"
    directory = FIG / folder
    directory.mkdir(parents=True, exist_ok=True)
    data, _, usage, _ = records()
    stages, reviewed = figures.prepare_stages(data, usage)
    INPUTS.update(figures.INPUTS)
    csv(stages, directory / "source_data.csv")
    workbook(directory / "source_data.xlsx", {"development_stages": stages, "current_reviewed_accuracy": reviewed})
    plate = style.Plate(STAGES_HEIGHT)
    plate.panel(3, 5, None, "The Galaxy-to-code token ratio fell for GPT-5.5 and GPT-5.6 Sol during interface development on BixBench")
    figures.draw_stages(plate, stages, 12)
    save_figure(plate.fig, folder, pdf)
    return figures.STAGES_LEGEND



def replicate_figure(pdf):
    """Supplementary Fig. 3: replicate-level variability behind Fig. 2b (current cohorts only)."""
    folder = "figS3_replicates"
    directory = FIG / folder
    directory.mkdir(parents=True, exist_ok=True)
    dataset = ROOT / "figures/agent_workbench/fig1_performance/dataset"
    runs = read_csv(dataset / "score_runs.csv")
    official = read_csv(dataset / "official_submissions.csv")
    means = read_csv(dataset / "source_data.csv")
    # Replicate scores keep each benchmark's weighting: equal tasks within a replicate (BixBench, WorkflowBench);
    # CompBioBench uses official submission points, one submission per model, condition and replicate.
    replicate = runs.groupby(["benchmark", "model", "condition", "replicate", "task"]).score.mean().groupby(
        ["benchmark", "model", "condition", "replicate"]).mean().mul(100).rename("score").reset_index()
    replicate = pd.concat([replicate.assign(observation="replicate mean over tasks"),
        official.rename(columns={"official_pct": "score"})[["model", "condition", "replicate", "score"]].assign(
            benchmark="CompBioBench", observation="official submission score")], ignore_index=True)
    model_means = means[means.model.ne("Pooled")]
    for row in model_means.itertuples():
        block = replicate[replicate.benchmark.eq(row.benchmark) & replicate.model.eq(row.model) & replicate.condition.eq(row.condition)]
        assert len(block) == 3
        if row.benchmark != "CompBioBench":
            assert np.isclose(block.score.mean(), row.score), (row.benchmark, row.model, row.condition)
    csv(replicate, directory / "source_data.csv")
    workbook(directory / "source_data.xlsx", {"replicate_scores": replicate, "condition_means": means})
    plate = style.Plate(70)
    for x, condition in [(50, G), (68, C)]:
        plate.mark(x, 5, MARKERS[condition], COLORS[condition], COLORS[condition], size=4)
        plate.text(x + 2.4, 5, LABELS[condition], fontsize=style.TICK)
    plate.text(90, 5, "Open symbols show individual attempts and filled symbols show means", fontsize=style.NOTE, color=style.MUTED)
    rows = {model: index for index, model in enumerate(sd.MODELS)}
    for column, (letter, bench, label, limits) in enumerate([
            ("a", "BixBench-Verified-50", "Correct answers (%)", (70, 100)),
            ("b", "CompBioBench", "Official score (%)", (70, 100)),
            ("c", "WorkflowBench", "Required outputs passed (%)", (0, 100))]):
        left = 31 + column * 50
        finding = {
            "BixBench-Verified-50": "All models averaged over 80% correct",
            "CompBioBench": "Mean scores differed by <1.5 points per model",
            "WorkflowBench": "All three models scored higher with Galaxy",
        }[bench]
        plate.panel(left - 4, 12, letter, bench)
        plate.text(left + .2, 15.5, finding, fontsize=6, color=style.INK)
        ax = plate.axes(left, 20, 43, 36)
        for model, ypos in rows.items():
            block = replicate[replicate.benchmark.eq(bench) & replicate.model.eq(model)]
            if block.empty:
                ax.text(sum(limits) / 2, ypos, "Not evaluated", ha="center", va="center", fontsize=style.NOTE, color=style.MUTED)
                continue
            for offset, condition in [(-.17, G), (.17, C)]:
                values = block[block.condition.eq(condition)].score
                ax.plot(values, [ypos + offset] * len(values), linestyle="none", marker=MARKERS[condition], markersize=3,
                        markerfacecolor="white", markeredgecolor=COLORS[condition], markeredgewidth=.6)
                mean = model_means[model_means.benchmark.eq(bench) & model_means.model.eq(model) & model_means.condition.eq(condition)].score.item()
                ax.plot(mean, ypos + offset, marker=MARKERS[condition], color=COLORS[condition], markersize=4, markeredgewidth=0)
        ax.set_ylim(3.6, -.6)
        ax.set_xlim(*limits)
        ax.set_yticks(list(rows.values()), list(rows) if column == 0 else [""] * len(rows))
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.set_xlabel(label)
    legend = ("Replicate-level scores behind Fig. 2b. Open symbols, the three independent attempts per model and condition: "
        "the mean over tasks within a replicate for BixBench-Verified-50 and WorkflowBench (equal task weights), and the official "
        "submission score for CompBioBench. Filled symbols, condition means as in Fig. 2b. Replicates are independent trajectories and are "
        "not paired between conditions. Axes a and b span 70-100%; c spans 0-100%. GPT-5.5 was not evaluated on WorkflowBench. "
        "The earlier IWC workflow-generation cohort is a separate experiment and is not shown. Source data: source_data.xlsx.")
    save_figure(plate.fig, folder, pdf)
    return legend


PLUGIN = ROOT / "figures/galaxy_plugin"


def plugin_cards_figure(pdf):
    """Supplementary Fig. 4: the Galaxy plugin's interactive cards, cropped from its public demonstration video."""
    cards = PLUGIN / "cards"
    provenance = read_json(cards / "provenance.json")
    INPUTS.add(cards / "provenance.json")
    images = {}
    for record in provenance["cards"]:
        path = cards / record["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == record["sha256"], path
        INPUTS.add(path)
        images[path.stem] = plt.imread(path)
    width, gap, top = 88, 4, 9
    def height(name):
        rows, columns = images[name].shape[:2]
        return (width - 2) * rows / columns
    layout = [("a", "Track a DESeq2 job in the chat", "run_status_card", 0, top),
              ("b", "Review analysis outputs in the Galaxy history", "history_card", width + gap, top),
              ("c", "Inspect the volcano plot and open the original in Galaxy", "dataset_card", 0, top + height("run_status_card") + 10)]
    page_height = max(y + height(name) for *_, name, _, y in layout) + 2
    plate = style.Plate(page_height)
    for letter, heading, name, left, y in layout:
        plate.panel(left + 1, y - 3, letter, heading)
        ax = plate.axes(left + 1, y, width - 2, height(name))
        ax.imshow(images[name], interpolation="antialiased")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(True)
            spine.set_color(style.GRID)
            spine.set_linewidth(.5)
    check_page_bounds(plate.fig)
    output = PLUGIN / "output"
    output.mkdir(parents=True, exist_ok=True)
    for suffix in ["pdf", "svg", "png"]:
        plate.fig.savefig(output / f"figS4_plugin_cards.{suffix}", dpi=450, facecolor="white")
    pdf.savefig(plate.fig)
    plt.close(plate.fig)
    times = ", ".join(f"{record['frame_time_s']} s" for record in provenance["cards"])
    return ("Frames from the public demonstration video \"Install and run a first analysis\" in the Galaxy plugin repository, "
            f"in which Claude runs a yeast RNA-seq analysis on usegalaxy.org (frame times {times}). "
            "a, Run-status card for a DESeq2 job, with job counts, automatic refresh every 15 s and buttons to refresh the status "
            "or view the history. b, History card listing the latest outputs and their states, with buttons to open the history in "
            "Galaxy and to upload files. c, Dataset card showing a volcano plot from the same history, with a link to the original in "
            "Galaxy. The benchmark runs did not use the plugin. Crops, crop boxes and the video's SHA-256 are in figures/galaxy_plugin/cards.")


def note_page(pdf, title, sections, filename):
    """Typeset sections, continuing on further pages when one is full; returns the page count."""
    line_height = 11.2 / (245 / 25.4 * 72)
    pages, fig = 0, None
    for heading, paragraph in sections:
        lines = textwrap.fill(paragraph, width=106, break_long_words=False, break_on_hyphens=False)
        needed = .028 + len(lines.splitlines()) * line_height + .028
        if fig is None or position - needed < .045:
            if fig is not None:
                check_page_bounds(fig)
                pdf.savefig(fig)
                plt.close(fig)
            fig = plt.figure(figsize=(180 / 25.4, 245 / 25.4))
            label = title if pages == 0 else title.split(" | ")[0] + " (continued)"
            heading_lines = textwrap.fill(label, width=82)
            fig.text(.05, .96, heading_lines, fontsize=10, weight="bold", va="top", linespacing=1.3)
            position = .93 - .022 * len(heading_lines.splitlines())
            pages += 1
        fig.text(.05, position, heading, fontsize=8.5, weight="bold", va="top")
        fig.text(.05, position - .028, lines, fontsize=8, va="top", linespacing=1.4)
        position -= needed
        assert position > .045, (filename, position)
    check_page_bounds(fig)
    pdf.savefig(fig)
    plt.close(fig)
    return pages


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
    bix = read_json(sd.SITE / "bixbench/data/results.json")
    item = next(entry for entry in bix["items"] if entry["item_id"] == "bix-28-q3")
    pair = pd.DataFrame([dict(task="bix-28-q3", question=item["question"], accepted_answer=item["accepted_answers"],
        model="GPT-5.6 Sol", condition=G, replicate=run["replicate"], status=run["status"], answer=run["answer"],
        history_url=run["history_url"]) for run in item["results"]["sol_jul31"]["galaxy_strict_skills"]])
    assert pair.status.tolist() == ["fail", "pass", "pass"] and pair.answer.iloc[0] == "146.3023"
    assert pair.history_url.str.startswith("https://usegalaxy.org/histories/view?id=").all()
    traced = read_csv(ROOT / "data/error_taxonomy/bixbench_agent_failures_traced.csv")
    record = traced[(traced.task == "bix-28-q3") & (traced.model == "GPT-5.6 Sol") & traced.condition.eq(G)].iloc[0]
    assert record.replicate == 1 and record.siblings_correct == 2 and record.visible_in_history == "yes"
    pair["audit_evidence"] = np.where(pair.status.eq("fail"), record.evidence, "")
    pair["evidence_status"] = "Answers and history URLs from frozen results; mechanism from the single-reviewer audit, inspected with knowledge of the answer"
    csv(pair, OUT / "worked_attempt_comparison.csv")
    sections = [
        ("Comparing attempts: correct and incorrect histories for one task", "BixBench bix-28-q3 asks for the median PhyKIT long-branch score of fungal gene 996662at2759 (accepted answer -30.4551). GPT-5.6 Sol ran it three times in Galaxy. Replicates 2 and 3 reported -30.45505 and were correct; replicate 1 reported 146.3023. All three histories are public (worked_attempt_comparison.csv) and their PhyKIT jobs were retrieved from the usegalaxy.org API (figures/agent_workbench/sources/bix28_q3_sol_histories.json, written by analysis/fetch_bix28_histories.py). Each history ran PhyKIT metrics 0.2.0+galaxy0 on scogs_fungi.zip in verbose mode and recorded the same four per-taxon long-branch scores (median -30.45505). Replicate 1 then reran the tool with verbose set to false (history item 28), which returned a single value of 146.3023, and reported that value without reconciling it with the per-taxon output (item 25). Comparing the three histories locates the divergence at one parameter and reporting step rather than in the tool choice or inputs; this comparison is shown in Fig. 2d."),
        ("Independently checked: a header counted as a measurement", "For BixBench bix-52-q7, GPT-5.6 Sol Galaxy replicate 3 and GPT-5.6 Luna Galaxy replicate 2 reported 19,160 rather than 19,159. The existing independent checker reads public history datasets, not just the accepted-answer label. It counts measurements with 10 <= MethylationPercentage <= 90, excluding the header, in history item 5. In both failed histories, item 6 is the filtered table and item 7 is the line-count output. The retained header makes 19,160 physical lines but only 19,159 data rows. The correct comparator, Luna replicate 1, used Table Compute rather than the failing filter/count route."),
        ("Evidence boundary and reproducibility", "The source-fingerprinted check was retrieved on " + provenance["retrieved_utc"].split("T")[0] + ". This build reconciles those derived check outputs and the checker fingerprint; it does not refetch histories. Run python analysis/check_bixbench_header.py --refresh to repeat the live check. worked_header_history_evidence.csv gives exact history URLs and counts. The original public-response fingerprints are in data/outline_verification/header_history_sources.json. Independent verification of this mechanism does not validate every audit classification."),
        ("Reported, not independently verified: variable-gene default", "WorkflowBench task-05, Galaxy, GPT-5.6 Luna replicate 1 and DeepSeek V4 Pro replicate 1 are named in narrative statement C34. That statement reports an older variable-gene tool pre-filling the top 2,000 genes, overriding requested mean and dispersion cutoffs. The page-derived table reports failures of result 5 and downstream results. The history links and scorer outcomes are traceable, but the underlying job parameters and causal attribution have not been independently checked. Treat the override as a reported explanation, not an established mechanism. worked_gene_count_evidence.csv identifies the two histories. No invented job IDs or tool versions are supplied."),
        ("Established tool versus bespoke implementation", "On the WorkflowBench multiplex imaging task, Galaxy runs produced 70 of 81 required outputs correctly and direct-code runs 7 of 81 (Extended Data Fig. 2). In Supplementary Table 1, direct-code runs substituted other illumination-correction, stitching or segmentation methods, in some cases because a package would not install (statements C77 and C79), whereas the Galaxy histories record the installed imaging tools, their versions and parameters. These are page narratives, not an independent re-analysis of each run."),
        ("Retrospective inspection is not blinded validation", "All examples were inspected with knowledge of the accepted answer. They show that Galaxy histories contain evidence that can locate some errors; they do not show that a researcher without the ground truth would identify the correct attempt, how long that would take, or whether histories are easier to review than direct-code artifacts. Galaxy histories record computational operations, not the agent's full reasoning."),
        ("How to read the accompanying audit tables", "Supplementary Table 1 preserves all reported page statements and their ambiguity; an accompanying coverage sheet lists every frozen run and keeps causal adjudication unknown. Scorer symptoms are separate from causes. Supplementary Table 2 retains all 49 traced cases, with 45 classified and four unresolved in separate sheets. Knowledge/execution labels and history visibility reproduce one reviewer's audit, not a new blinded adjudication.")]
    note_page(pdf, "Supplementary Note 1 | Identifying analytical errors and comparing independent agent-generated analyses through Galaxy histories", sections, "note_1")
    stats = [
        ("Frozen cohort and score denominators", "WorkflowBench is the scored IWC long-chain export: ten tasks, three models, two conditions and three replicates (180 scored runs), not the older workflow-generation IWC cohort. Trial runs remain included and the frozen held-rerun list is empty. Its score is the proportion of required outputs passing each task's criteria, averaged with equal task weights, then equal model and replicate weights."),
        ("Token units and missingness", "Tokens are input plus output, with cached input counted once. BixBench and WorkflowBench provide individual-run measurements. CompBioBench provides aggregate totals and observed counts only: Galaxy 1,199 of 1,200 assigned runs; direct code 1,200 of 1,200. Ratios divide pooled observed total tokens, with missing usage left missing. Outcome token summaries are descriptive and model-confounded."),
        ("Table scope", "Supplementary Table 1 contains 92 overlapping narrative statements from the WorkflowBench task pages, not 92 independent runs or a complete causal census; unmentioned installation failures, substitutions or parameter mistakes are unknown, not absent. Supplementary Table 2 retains 49 traced BixBench cases, 45 classified and four unresolved; 34 classified cases have a correct attempt by the same model. Its Galaxy execution subset has 12 cases, seven judged identifiable from the history. Only the header example has the independent history-dataset check described above."),
        ("Reproduction and disclosure", "Build with python analysis/build_agent_workbench_supplement.py and check with python analysis/verify_agent_workbench_package.py --rebuild. inputs.csv records LF-normalized SHA-256 fingerprints of every input. Tool: Cortex Code; model: claude-opus-5-5. Panel headings revised with Codex (GPT-6). Labels were prepared with AI assistance and await author review.")]
    note_page(pdf, "Supplementary methods | Scope and provenance", stats, "methods")
    text = "# Supplementary Note 1 | Identifying analytical errors and comparing independent agent-generated analyses through Galaxy histories\n\n" + "\n\n".join("## " + heading + "\n\n" + paragraph for heading, paragraph in sections)
    text += "\n\n# Statistical and provenance notes\n\n" + "\n\n".join("## " + heading + "\n\n" + paragraph for heading, paragraph in stats) + "\n"
    (OUT / "supplementary_notes.md").write_text(text, encoding="utf8")
    workbook(OUT / "worked_history_evidence.xlsx", {"attempt_comparison": pair, "header_check": header, "gene_count_reported": gene,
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
        ("worked_history_evidence.xlsx", "attempt_comparison", "history_attempt_comparison", "Correct and incorrect Galaxy attempts at one BixBench task by one model", "Answers as reported; history URLs; audit evidence text"),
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
    (OUT / "README.md").write_text('''# Supplementary information

Supplementary material for the manuscript in `manuscript/`.

## Deliverables

- [Supplementary information PDF](supplementary_information.pdf): Supplementary Fig. 1 (token consumption), Supplementary Fig. 2 (token development across interface-engineering stages), Supplementary Fig. 3 (replicate-level accuracy), Supplementary Fig. 4 (interactive cards of the Galaxy plugin), Supplementary Note 1 (identifying analytical errors and comparing independent attempts through Galaxy histories) and a scope and provenance note.
- [Supplementary tables](Supplementary_Tables.xlsx): Supplementary Table 1 (computational failure modes on WorkflowBench), Supplementary Table 2 (classification and inspectability of BixBench failures) and the worked-history evidence behind Supplementary Note 1. An `index` sheet gives each sheet's purpose, units and source.
- [Supplementary Table 3](supplementary_table_3.xlsx): the nine tools of the Galaxy MCP server and its comparison with the community galaxy-mcp server, both read from source code. Written by `analysis/build_brief_figures.py`, also as `supplementary_table_3_mcp_tools.csv` and `supplementary_table_3_community_comparison.csv`.
- The same tables as CSV files and as the three source workbooks they are assembled from.
- [Supplementary Fig. 1](../../figures/agent_workbench_supplement/figS1_tokens/figS1_tokens.pdf) , [Supplementary Fig. 2](../../figures/agent_workbench_supplement/figS2_token_development/figS2_token_development.pdf) and [Supplementary Fig. 3](../../figures/agent_workbench_supplement/figS3_replicates/figS3_replicates.pdf) as PDF, SVG and PNG, each with a source workbook. [Supplementary Fig. 4](../../figures/galaxy_plugin/output/figS4_plugin_cards.pdf) as PDF, SVG and PNG, built from the card crops and provenance in `figures/galaxy_plugin/cards/`.
- [Legend](figure_legends.md), [notes as text](supplementary_notes.md), [input fingerprints](inputs.csv) and [build checks](verification.json).

## Rebuild

From the repository root:

```sh
python analysis/build_agent_workbench_figures.py
python analysis/build_agent_workbench_supplement.py
python analysis/verify_agent_workbench_package.py --rebuild
```

## Evidence limits

WorkflowBench is the multi-step `iwc/long-chain` cohort, with equal task weights.
CompBioBench token values are published aggregates, not run-level measurements.
Table 1 statements overlap and do not assign causes to individual runs; unassessed mechanisms are unknown, not absent.
Table 2 reproduces a single-reviewer audit and keeps the four unresolved cases separately.
The header example in Note 1 was checked independently against public history datasets; the gene-count default is a reported explanation that was not independently verified.
All Note 1 examples were inspected retrospectively with knowledge of the answer; they are not blinded validation.

Generated with Cortex Code, model claude-opus-5-5; labels and text await author review.
''', encoding="utf8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    data, tokens, runs, summaries, pooled, source, comp, symptoms = inputs_and_tables()
    causes, header = audit_tables(data, runs, symptoms)
    with PdfPages(OUT / "supplementary_information.pdf", metadata={"Title": "Supplementary information", "Creator": TOOL, "CreationDate": None, "ModDate": None}) as pdf:
        legend1 = token_figure(tokens, summaries, pooled, source, comp, pdf)
        legend2 = stages_figure(pdf)
        legend3 = replicate_figure(pdf)
        legend4 = plugin_cards_figure(pdf)
        notes(pdf, causes, header, runs)
        pages = pdf.get_pagecount()
        assert pages == 7, pages
    consolidated_tables()
    package_readme()
    (OUT / "figure_legends.md").write_text("# Supplementary Fig. 1 | Token consumption by benchmark and condition\n\n" + legend1
        + "\n\n# Supplementary Fig. 2 | Interface engineering reduced token usage in the Galaxy condition\n\n" + legend2
        + "\n\n# Supplementary Fig. 3 | Replicate-level accuracy by model and execution condition\n\n" + legend3
        + "\n\n# Supplementary Fig. 4 | Interactive cards of the Galaxy plugin\n\n" + legend4 + "\n", encoding="utf8")
    INPUTS.update([Path(__file__).resolve(), ROOT / "analysis/benchmark_records.py", ROOT / "analysis/site_data.py",
        ROOT / "analysis/verify_outline_claims.py", ROOT / "figures/agent_workbench/plot_style.py"])
    csv(pd.DataFrame([dict(path=path.relative_to(ROOT).as_posix(),
        sha256=hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest(), hash_policy="LF-normalized bytes")
        for path in sorted(INPUTS)]), OUT / "inputs.csv")
    checks = dict(status="passed", workflow_runs=len(runs), individual_token_measurements=len(tokens),
        workflow_page_statements=len(causes), bixbench_traced=49, bixbench_classified=45, bixbench_unresolved=4,
        header_checked_histories=len(header), supplementary_pdf_pages=pages,
        verification="Frozen hashes and counts; independent existing header-check outputs; table crosswalks; token coverage and totals; workbook round trips",
        limitations=["Narrative causes not independently adjudicated", "Header histories not refetched by this build",
            "CompBioBench run-level token distributions unavailable", "Visual page review must be performed separately"],
        tool="Cortex Code", model="claude-opus-5-5")
    (OUT / "verification.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf8")
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
