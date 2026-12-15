"""Build the two Brief Communication figures from the frozen benchmark records.

Run: python analysis/build_brief_figures.py

Figure 1 (fig1_platform) shows the technical work: the agent, plugin, MCP server and Galaxy
integration (a), the token-engineering stages (b) and the MCP functions (c).
Figure 2 (fig2_benchmark) shows the benchmarks: study design (a), accuracy by benchmark and
model (b), error classes (c) and correct attempts out of three (d).

Every plotted number comes from build_agent_workbench_figures.prepare() and prepare_stages(),
which recompute the values from the frozen export and reconcile them with
data/outline_verification before anything is drawn.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_agent_workbench_figures as f
from benchmark_records import records
import site_data as sd

style = f.style
INK, GRID = f.INK, f.GRID
LABELS = {sd.GALAXY: "Galaxy", sd.CUSTOM: "Custom code"}
FIG1_HEIGHT, FIG2_HEIGHT = 114, 140
TOOL = "Cortex Code; openai-gpt-6-astra"
COLORS = {sd.GALAXY: "#152D78", sd.CUSTOM: "#6498CE"}
MODEL_STYLES = {"GPT-5.5": ("#2D7CD0", "o"), "GPT-5.6 Sol": ("#DA4B48", "s"),
                "GPT-5.6 Luna": ("#139A78", "^"), "DeepSeek V4 Pro": ("#D69B00", "D")}
PALE, GUIDE = "#EFF3F8", "#DFE4EB"
ATTEMPTS = ["#EDF0F4", "#C8DCF0", "#79ABD5", COLORS[sd.GALAXY]]


class Panel:
    """Draw the same physical-size panel on its own or in the assembled plate."""

    def __init__(self, plate, left=0, top=0):
        self.plate, self.left, self.top = plate, left, top

    def text(self, x, y, text, **kwargs):
        return self.plate.text(x + self.left, y + self.top, text, **kwargs)

    def panel(self, x, y, letter, heading):
        self.plate.panel(x + self.left, y + self.top, letter, heading)

    def axes(self, x, y, width, height):
        return self.plate.axes(x + self.left, y + self.top, width, height)

    def box(self, x, y, width, height, **kwargs):
        return self.plate.box(x + self.left, y + self.top, width, height, **kwargs)

    def line(self, x1, y1, x2, y2, **kwargs):
        self.plate.line(x1 + self.left, y1 + self.top, x2 + self.left, y2 + self.top, **kwargs)

    def arrow(self, x1, y1, x2, y2, **kwargs):
        self.plate.arrow(x1 + self.left, y1 + self.top, x2 + self.left, y2 + self.top, **kwargs)

    def mark(self, x, y, marker, edge, face, **kwargs):
        self.plate.mark(x + self.left, y + self.top, marker, edge, face, **kwargs)

# Draft function list for Fig. 1c, taken from the slide "Galaxy Plugins for Agent Interfaces" and
# the interface changes recorded in manuscript/outline.md. Authors must confirm it against the release.
MCP_FUNCTIONS = [
    ("Find tools", "search_tools_by_name", "Search installed tools"),
    ("Prepare inputs", "get_tool_input_template", "Fields and formats a tool needs"),
    ("Run jobs", "run_tool", "Submit, wait, return resolved parameters"),
    ("Inspect results", "show_history, job details", "Histories, datasets and jobs"),
    ("Add tools", "user defined tools", "Checked before they run"),
]
STAGE_TICKS = ["Baseline", "Initial\nprompts", "Refined\nprompts", "MCP", "Compact\nreplies", "Longer\nwaits"]


def condition_key(plate, x, y):
    for offset, condition in [(0, sd.GALAXY), (18, sd.CUSTOM)]:
        plate.mark(x + offset, y, f.MARKERS[condition], COLORS[condition], COLORS[condition], size=4.2)
        plate.text(x + offset + 2.4, y, LABELS[condition], fontsize=style.TICK)


def integration_panel(plate):
    """Compact execution path with a distinct history feedback path."""
    plate.panel(2, 4, "a", "Agent and workbench integration")
    for left, width, title, body in [
            (2, 41, "Agent client", "Plan analysis\nChoose tools and parameters"),
            (51, 42, "Galaxy MCP + skills", "Discover tools and prepare inputs\nSubmit jobs and inspect results"),
            (101, 36, "Galaxy", "Community and user defined tools\nManaged computation"),
            (145, 33, "Analysis history", "Inputs and tool versions\nParameters and outputs")]:
        plate.box(left, 7, width, 21, color=PALE, edge=GUIDE, round_mm=1)
        plate.text(left + 2.5, 11, title, weight="bold", fontsize=7, color=COLORS[sd.GALAXY])
        plate.text(left + 2.5, 17, body, fontsize=6, linespacing=1.35)
    plate.box(4, 21, 37, 5.5, color="white", edge=COLORS[sd.GALAXY], round_mm=.6)
    plate.text(22.5, 23.75, "Galaxy plugin · history in chat", ha="center", fontsize=6,
               color=COLORS[sd.GALAXY])
    plate.text(53.5, 24, "Agent instructions + tool calls", fontsize=5.5, color=style.MUTED)
    plate.text(103.5, 24, "usegalaxy.org", fontsize=5.5, color=style.MUTED)
    plate.text(147.5, 24, "Inspect · rerun · share", fontsize=5.5, color=style.MUTED)
    for start, end, both in [(43, 51, True), (93, 101, True), (137, 145, False)]:
        plate.arrow(start, 17, end, 17, both=both, color=COLORS[sd.GALAXY])
    plate.line(161, 28, 161, 31, color=COLORS[sd.GALAXY])
    plate.line(161, 31, 22.5, 31, color=COLORS[sd.GALAXY])
    plate.arrow(22.5, 31, 22.5, 26.5, color=COLORS[sd.GALAXY])
    plate.text(92, 34, "Shared history for researcher review", ha="center", fontsize=6,
               color=COLORS[sd.GALAXY])


def stages_panel(plate, stages):
    """Slide-inspired trajectories, retaining separate models and evidence classes."""
    plate.panel(2, 4, "b", "Lower token overhead")
    for index, (model, (color, marker)) in enumerate(MODEL_STYLES.items()):
        left, top = 5 + (index % 2) * 52, 9 + (index // 2) * 4
        plate.mark(left, top, marker, color, color, size=4.8)
        plate.text(left + 3, top, model, fontsize=6.2)
    ax = plate.axes(13, 19, 94, 39)
    ax.axvspan(2.58, 3.42, color=PALE, zorder=0)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GUIDE, lw=.5)
    ax.axhline(1, color="#9A7136", linestyle=(0, (4, 3)), lw=.8)
    ax.text(-.22, 1.1, "Custom code = 1×", fontsize=5.5, color=style.MUTED)
    ax.text(3, 26, "MCP", ha="center", fontsize=6, color=style.MUTED)
    for model, (color, marker) in MODEL_STYLES.items():
        block = stages[stages.model.eq(model)].sort_values("order")
        for index in range(len(block) - 1):
            segment = block.iloc[index:index + 2]
            ax.plot(segment.plot_x, segment.ratio, color=color, lw=1.2,
                    linestyle=":" if segment.approximate.any() else "-", zorder=2)
        for row in block.itertuples():
            ax.plot(row.plot_x, row.ratio, marker=marker, ms=5.5, color=color,
                    mfc="white" if row.approximate else color, mew=.9, linestyle="none", zorder=4)
            offset, align = (0, 6), "center"
            if row.stage == "MCP execution":
                offset, align = {"GPT-5.5": ((-3, -10), "right"),
                                 "GPT-5.6 Sol": ((-6, 5), "right"),
                                 "GPT-5.6 Luna": ((5, 5), "left"),
                                 "DeepSeek V4 Pro": ((8, 4), "left")}[model]
            label = f"~{row.ratio:.0f}×" if row.approximate else f"{row.ratio:.2f}×"
            ax.annotate(label, (row.plot_x, row.ratio), xytext=offset, textcoords="offset points",
                        ha=align, va="bottom", fontsize=6, weight="bold", color=color, zorder=5)
    ax.set_yscale("log")
    ax.set_ylim(.85, 35)
    ax.set_xlim(-.4, 5.4)
    ax.set_yticks([1, 2, 5, 10, 20], ["1×", "2×", "5×", "10×", "20×"])
    ax.minorticks_off()
    ax.set_xticks(range(6), STAGE_TICKS, fontsize=5.5)
    ax.set_ylabel("Galaxy / custom code tokens", fontsize=6)
    ax.spines[["left", "bottom"]].set_visible(False)
    plate.mark(4, 68, "o", style.MUTED, "white", size=4)
    plate.text(7, 68, "Open markers are approximate reports", fontsize=5.5, color=style.MUTED)
    plate.text(2, 72, "Sequential stages, not a controlled ablation", fontsize=5.5, color=style.MUTED)


def functions_panel(plate):
    """Aligned capability rows instead of oversized cards."""
    plate.panel(2, 4, "c", "MCP functions")
    for index, (task, name, purpose) in enumerate(MCP_FUNCTIONS):
        top = 8 + index * 11.6
        plate.text(2, top + 1.5, f"{index + 1:02}", color=COLORS[sd.CUSTOM], fontsize=7, weight="bold")
        plate.text(8, top + 1.5, task, fontsize=6.5, weight="bold", color=COLORS[sd.GALAXY])
        plate.text(8, top + 5, name, fontsize=5.5, color=COLORS[sd.GALAXY])
        plate.text(8, top + 8.2, purpose, fontsize=5.5, color=style.MUTED)
        plate.line(8, top + 10.3, 62, top + 10.3, color=GUIDE)
    plate.text(2, 70, "Function list awaits release confirmation", fontsize=5.5, color=style.MUTED)


def figure1(stages):
    return assemble("fig1_platform", FIG1_HEIGHT, [
        ("a", 0, 0, 180, 38, integration_panel, ()),
        ("b", 0, 39, 112, 75, stages_panel, (stages,)),
        ("c", 116, 39, 64, 75, functions_panel, ()),
    ])


def design_panel(plate, design):
    """Dense design strip; counts are taken directly from the cohort table."""
    plate.panel(3, 5, "a", "Study design")
    for index, row in enumerate(design.itertuples()):
        left = 3 + index * 40
        plate.box(left, 8, 38, 12, color=PALE, round_mm=.8)
        plate.text(left + 2, 11, row.benchmark, fontsize=6, weight="bold", color=COLORS[sd.GALAXY])
        plate.text(left + 2, 15, f"{row.tasks} tasks · {row.models} models · {row.assigned_runs:,} runs", fontsize=5.5)
        plate.text(left + 2, 18, "GPT-5.5 not tested" if row.models == 3 else "All four models", fontsize=5.5, color=style.MUTED)
    plate.arrow(122, 14, 128, 14)
    plate.text(131, 10, "Galaxy and custom code", fontsize=6, weight="bold")
    plate.text(131, 14, "3 attempts · one agent harness", fontsize=5.5)
    plate.text(131, 18, f"{design.assigned_runs.sum():,} total attempts", fontsize=6, weight="bold",
               color=COLORS[sd.GALAXY])


def accuracy_panel(plate, scores):
    """Figure 2b: accuracy by benchmark for each model and all models together."""
    top = 4
    plate.panel(3, top, "b", "Accuracy by model and benchmark")
    condition_key(plate, 138, top - .5)
    labels = [*f.MODELS, "Pooled"]
    rows = {label: index for index, label in enumerate(f.MODELS)} | {"Pooled": 4.45}
    for left, benchmark, axis_label, lower, ticks in [
            (31, "BixBench-Verified-50", "Correct answers (%)", 60, [60, 80, 100]),
            (81, "CompBioBench", "Official score (%)", 80, [80, 90, 100]),
            (131, "WorkflowBench", "Required outputs passed (%)", 10, [10, 40, 70, 100])]:
        plate.text(left + 22.5, top + 5, benchmark, ha="center", fontsize=style.TICK, weight="bold")
        ax = plate.axes(left, top + 7.5, 45, 24)
        block = scores[scores.benchmark.eq(benchmark)]
        ax.set_axisbelow(True)
        ax.grid(axis="x", color=GUIDE, lw=.4)
        ax.axhspan(3.85, 4.95, color=PALE, zorder=0)
        for label in labels:
            if label not in set(block.model):
                ax.text((lower + 100) / 2, rows[label], "Not tested", ha="center", va="center", fontsize=style.NOTE, color=style.MUTED)
                continue
            for offset, condition in [(-.17, sd.GALAXY), (.17, sd.CUSTOM)]:
                row = block[block.model.eq(label) & block.condition.eq(condition)].iloc[0]
                size = 4.6 if label == "Pooled" else 3.8
                if pd.notna(row.lower_95):
                    ax.errorbar(row.score, rows[label] + offset, xerr=[[row.score - row.lower_95], [row.upper_95 - row.score]],
                                fmt=f.MARKERS[condition], color=COLORS[condition], markersize=size, capsize=0,
                                elinewidth=style.LW_ERROR, markeredgewidth=0)
                else:
                    ax.plot(row.score, rows[label] + offset, marker=f.MARKERS[condition], color=COLORS[condition],
                            markersize=size, markeredgewidth=0, linestyle="none")
        ax.axhline(3.72, color=GRID, linewidth=style.LW_SEPARATOR)
        ax.set_ylim(4.95, -.55)
        # Focused ranges reduce empty plot area without hiding any interval.
        assert block.lower_95.dropna().ge(lower).all()
        assert block.score.ge(lower).all()
        ax.set_xlim(lower, 100)
        ax.set_xticks(ticks)
        names = [f.DISPLAY_MODEL[label] for label in labels] if left == 31 else [""] * len(labels)
        ax.set_yticks([rows[label] for label in labels], names)
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.set_xlabel(axis_label)


def errors_panel(plate, classes):
    """Figure 2c: knowledge and execution errors, and Galaxy execution errors visible in the history."""
    top = 4
    plate.panel(3, top, "c", "BixBench error types")
    for x, color, label in [(116, style.KNOWLEDGE, "Knowledge error"), (140, style.EXECUTION, "Execution error")]:
        plate.mark(x, top, "s", color, color, size=4)
        plate.text(x + 2.4, top, label, fontsize=style.TICK)
    ax = plate.axes(32, top + 5, 77, 10)
    for ypos, condition in enumerate(f.CONDITIONS):
        block = classes[classes.condition.eq(condition)].set_index("category")
        start = 0
        for category, color in [("Knowledge", style.KNOWLEDGE), ("Execution", style.EXECUTION)]:
            count = int(block.loc[category, "runs"])
            ax.barh(ypos, count, left=start, height=.55, color=color, linewidth=0)
            ax.text(start + count / 2, ypos, str(count), color="white" if category == "Execution" else INK,
                    va="center", ha="center", fontsize=style.TICK)
            start += count
    totals = classes[classes.category.ne("Unresolved")].groupby("condition").runs.sum()
    ax.set_yticks([0, 1], [f"{LABELS[c]} (n = {totals[c]})" for c in f.CONDITIONS])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(0, 25)
    ax.set_xticks([0, 6, 12, 18, 24], [0, 6, 12, 18, 24])
    ax.set_xlabel("Classified failures (count)")
    ax.set_ylim(1.6, -.6)
    galaxy = classes[classes.category.eq("Execution") & classes.condition.eq(sd.GALAXY)]
    shown, total = int(galaxy.visible_in_history.item()), int(galaxy.runs.item())
    plate.text(116, top + 6, f"{shown}/{total} execution errors identified in histories",
               fontsize=style.TICK, color=style.G, weight="bold", linespacing=1.3)
    inspect = plate.axes(116, top + 10.5, 60, 3.4)
    inspect.barh(0, shown, color=style.G, height=1, linewidth=0)
    inspect.barh(0, total - shown, left=shown, color=GRID, height=1, linewidth=0)
    inspect.text(shown / 2, 0, "Identified", color="white", ha="center", va="center", fontsize=style.NOTE)
    inspect.text(shown + (total - shown) / 2, 0, "Not identified", ha="center", va="center", fontsize=style.NOTE)
    inspect.set_xlim(0, total)
    inspect.set_ylim(-.5, .5)
    inspect.axis("off")
    plate.text(116, top + 18, "Retrospective review with reference answers", fontsize=style.NOTE,
               color=style.MUTED, linespacing=1.3)


def repeats_panel(plate, repeat):
    """Observed repeat counts beside reference-based bounds, not a validation trial."""
    plate.panel(3, 4, "d", "Correct attempts out of three")
    plate.text(43, 8, "Correct attempts", fontsize=5.5)
    for index, color in enumerate(ATTEMPTS):
        left = 64 + index * 7
        plate.mark(left, 8, "s", style.NEUTRAL if index == 0 else color, color, size=4)
        plate.text(left + 2, 8, str(index), fontsize=5.5)
    for left, top, marker, text in [(111, 3, "o", "Single attempt"), (146, 3, "^", "At least 2 correct"),
                                   (111, 8, "s", "Any correct"), (146, 8, "D", "Best whole run")]:
        plate.mark(left, top, marker, INK, INK if marker == "o" else "white", size=4)
        plate.text(left + 2.5, top, text, fontsize=5.5)
    distribution = plate.axes(43, 12, 51, 23)
    metrics = plate.axes(111, 12, 65, 23)
    positions = [("BixBench-Verified-50", sd.GALAXY, 0), ("BixBench-Verified-50", sd.CUSTOM, 1),
                 ("WorkflowBench", sd.GALAXY, 2.5), ("WorkflowBench", sd.CUSTOM, 3.5)]
    for benchmark, condition, ypos in positions:
        row = repeat[repeat.benchmark.eq(benchmark) & repeat.condition.eq(condition)].iloc[0]
        counts = [int(row[f"correct_{index}"]) for index in range(4)]
        assert sum(counts) == row.groups
        start = 0
        for index, count in enumerate(counts):
            share = 100 * count / row.groups
            distribution.barh(ypos, share, left=start, height=.65, color=ATTEMPTS[index],
                              edgecolor="white", linewidth=.4)
            if index in (0, 3):
                distribution.text(start + share / 2, ypos, str(count), ha="center", va="center",
                                  fontsize=5.5, color="white" if index == 3 else INK)
            start += share
        distribution.text(102, ypos, f"n={row.groups}", va="center", fontsize=5.5, color=style.MUTED)
        page_y = 12 + 23 * (ypos + .6) / 4.7
        plate.text(39, page_y, LABELS[condition], ha="right", fontsize=6, color=COLORS[condition])
        metrics.hlines(ypos, row.single, row.oracle, color=COLORS[condition], alpha=.28, lw=3)
        for key, marker in [("single", "o"), ("majority", "^"), ("oracle", "s"), ("best_run", "D")]:
            value = row.get(key, np.nan)
            if pd.notna(value):
                metrics.plot(value, ypos, marker=marker, color=COLORS[condition], ms=4.2,
                             mfc=COLORS[condition] if key == "single" else "white", mew=.8,
                             linestyle="none", zorder=3)
        for value, offset, align in [(row.single, -7, "right"), (row.oracle, 6, "left")]:
            metrics.annotate(f"{value:.1f}", (value, ypos), xytext=(offset, 0), textcoords="offset points",
                             ha=align, va="center", fontsize=5.5, weight="bold", color=COLORS[condition])
    for name, ypos in [("BixBench", .5), ("WorkflowBench", 3)]:
        plate.text(3, 12 + 23 * (ypos + .6) / 4.7, name, fontsize=6, weight="bold")
    for ax in [distribution, metrics]:
        ax.set_ylim(4.1, -.6)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
    distribution.set_xlim(0, 100)
    distribution.set_xticks([0, 50, 100])
    distribution.set_xlabel("Groups (%)", fontsize=6)
    metrics.set_xlim(50, 100)
    metrics.set_xticks([50, 60, 70, 80, 90, 100])
    metrics.grid(axis="x", color=GUIDE, lw=.4)
    metrics.set_axisbelow(True)
    metrics.set_xlabel("Correctness (%)", fontsize=6)
    # The caption, not the plotting area, explains the reference-based selection bounds.


def save_artwork(plate, path):
    """Keep panel exports at exactly the same physical scale as assembled figures."""
    from matplotlib.text import Text
    path.parent.mkdir(parents=True, exist_ok=True)
    plate.fig.canvas.draw()
    renderer = plate.fig.canvas.get_renderer()
    for artist in plate.fig.findobj(Text):
        if artist.get_visible() and artist.get_text():
            box = artist.get_window_extent(renderer)
            assert box.x0 >= -1 and box.y0 >= -1 and box.x1 <= plate.fig.bbox.x1 + 1 and box.y1 <= plate.fig.bbox.y1 + 1, artist.get_text()
            assert 5.5 <= artist.get_fontsize() <= 8, artist.get_text()
    stamp = datetime(2026, 12, 12, tzinfo=timezone.utc)
    plate.fig.savefig(path.with_suffix(".pdf"), metadata={"Creator": TOOL, "CreationDate": stamp, "ModDate": stamp})
    plate.fig.savefig(path.with_suffix(".svg"), metadata={"Date": "2026-12-12", "Creator": TOOL})
    plate.fig.savefig(path.with_suffix(".png"), dpi=450)
    style.plt.close(plate.fig)


def assemble(name, height, specifications):
    plate = f.Plate(height)
    reports = []
    for letter, left, top, width, panel_height, draw, arguments in specifications:
        draw(Panel(plate, left, top), *arguments)
        single = f.Plate(panel_height, width=width)
        draw(Panel(single), *arguments)
        path = f.OUT / name / "output" / "panels" / f"{name}_{letter}"
        save_artwork(single, path)
        reports.append(verify_artwork(path, width, panel_height))
    path = f.OUT / name / "output" / name
    save_artwork(plate, path)
    reports.append(verify_artwork(path, 180, height))
    return reports


def figure2(tables):
    return assemble("fig2_benchmark", FIG2_HEIGHT, [
        ("a", 0, 0, 180, 22, design_panel, (tables["design"],)),
        ("b", 0, 23, 180, 43, accuracy_panel, (tables["scores"],)),
        ("c", 0, 67, 180, 27, errors_panel, (tables["classification"],)),
        ("d", 0, 95, 180, 45, repeats_panel, (tables["repeat"],)),
    ])


LEGENDS = {
    "fig1_platform": """# Figure 1 | Galaxy extensions for agent analyses

**a,** How the parts connect. The agent selects tools and parameters and interprets the outputs. The Galaxy MCP server and skills pass its requests to Galaxy. Galaxy runs each job and records inputs, parameters and outputs in a history. A plugin shows that history in the agent's chat window. **b,** Tokens used with Galaxy relative to custom code on BixBench-Verified-50 across development stages, by model. Open symbols and dotted links are approximate reports from the developers. Filled symbols are measured over 50 or 150 runs. Stages are sequential, not a controlled ablation. **c,** Functions the Galaxy MCP server gives the agent, grouped by task. The list is a draft for author confirmation.
""",
    "fig2_benchmark": """# Figure 2 | Agents are as accurate through Galaxy as with custom code, and histories show where answers need checking

**a,** Study design with three benchmarks, two conditions, four models and three attempts per task and condition (3,780 attempts). GPT-5.5 was not tested on WorkflowBench. **b,** Accuracy by benchmark for each model and for all models together. Blue, Galaxy. Orange, custom code. Bars show 95% bootstrap intervals over BixBench data capsules or WorkflowBench tasks. CompBioBench has no interval because it publishes no grades for single questions. **c,** Causes of 45 incorrect BixBench attempts, and the Galaxy execution errors visible in the history. One reviewer assigned all labels after the fact, knowing the accepted answers. **d,** Number of correct attempts out of three for each question or output and model. Markers show the score of one attempt and the upper limits reached if a correct attempt were always chosen.
""",
}


def write_tables(name, sheets, endpoints):
    folder = f.OUT / name
    dataset = folder / "dataset"
    dataset.mkdir(parents=True, exist_ok=True)
    # The manuscript is the single source for captions and visual encoding descriptions.
    source = (f.ROOT / "manuscript/results.qmd").read_text(encoding="utf8")
    captions = re.findall(r"!\[(.*?)\]\(\.\./figures/agent_workbench/([^/]+)/output/[^)]+\)\{[^}]+\}", source, re.S)
    caption = next(text for text, figure in captions if figure == name)
    title, body = caption.split("\n", 1)
    figure_number = 1 if name == "fig1_platform" else 2
    legend = f"# Figure {figure_number} | {title.strip('*')}\n\n{body}\n"
    read_me = pd.DataFrame([
        {"field": "figure", "value": legend.splitlines()[0].lstrip("# ")},
        {"field": "endpoints", "value": endpoints},
        {"field": "legend", "value": "../legend.md"},
        {"field": "source_data", "value": "source_data.csv"},
        {"field": "builder", "value": "analysis/build_brief_figures.py"},
        {"field": "tool_model", "value": TOOL},
    ])
    sheets = {"read_me": read_me, **sheets}
    for label, table in sheets.items():
        table.to_csv(dataset / f"{label}.csv", index=False, lineterminator="\n", float_format="%.12g")
    with pd.ExcelWriter(dataset / f"{name}_source_data.xlsx", engine="openpyxl") as writer:
        for label, table in sheets.items():
            table.to_excel(writer, sheet_name=label[:31], index=False)
        writer.book.properties.creator = TOOL
    (folder / "legend.md").write_text(legend, encoding="utf8")
    code = folder / "code"
    code.mkdir(exist_ok=True)
    (code / "make_figure.py").write_text('"""Regenerate the Brief Communication figures."""\n'
        'import runpy\nfrom pathlib import Path\n'
        'root = Path(__file__).resolve().parents[4]\n'
        'runpy.run_path(str(root / "analysis/build_brief_figures.py"), run_name="__main__")\n', encoding="utf8")


def verify_artwork(path, width, height):
    import pymupdf as fitz
    from PIL import Image
    name = path.name
    document = fitz.open(path.with_suffix(".pdf"))
    page = document[0]
    f.same([page.rect.width, page.rect.height], np.array([width, height]) / 25.4 * 72, f"{name} PDF size", atol=.001)
    assert all(document.extract_font(font[0])[3] for font in page.get_fonts()), "unembedded font"
    assert not page.get_images(), "unexpected raster in PDF"
    spans = [span for block in page.get_text("dict")["blocks"] if "lines" in block
             for line in block["lines"] for span in line["spans"] if span["text"].strip()]
    for index, first in enumerate(spans):
        for second in spans[index + 1:]:
            overlap = fitz.Rect(first["bbox"]) & fitz.Rect(second["bbox"])
            assert overlap.width <= 1 or overlap.height <= 2, (name, first["text"], second["text"])
    document.close()
    with Image.open(path.with_suffix(".png")) as preview:
        assert preview.info["dpi"][0] >= 449
    return dict(figure=name, width_mm=width, height_mm=height, embedded_fonts=True, text_overlaps=0, png_dpi=450)


def main():
    tables = f.prepare()
    data, _, usage, _ = records()
    stages, reviewed = f.prepare_stages(data, usage)
    # Compare every plotted metric to the previous source tables, not just headline values.
    for actual, path, keys, columns in [
        (tables["scores"], f.OUT / "fig1_performance/dataset/source_data.csv",
         ["benchmark", "model", "condition"], ["score", "lower_95", "upper_95", "runs"]),
        (tables["classification"], f.OUT / "fig2_interface/dataset/classifications.csv",
         ["condition", "category"], ["runs", "visible_in_history"]),
        (tables["repeat"], f.OUT / "fig2_interface/dataset/repeat_diagnostics.csv",
         ["benchmark", "condition"], ["single", "majority", "oracle", "best_run", "groups",
                                     "correct_0", "correct_1", "correct_2", "correct_3"]),
        (stages, f.ROOT / "figures/agent_workbench_supplement/figS2_token_development/source_data.csv",
         ["model", "stage"], ["ratio", "correct", "galaxy_runs", "custom_runs"]),
    ]:
        reference = pd.read_csv(path).set_index(keys).sort_index()[columns]
        current = actual.set_index(keys).sort_index()[columns]
        pd.testing.assert_frame_equal(current, reference, check_dtype=False, check_exact=False,
                                      rtol=1e-9, atol=1e-9)
    # Values quoted in the main text; stop if the data no longer support them.
    sol = stages[stages.model.eq("GPT-5.6 Sol")].set_index("stage")
    f.same(sol.loc[["MCP execution", "Longer waits"], "ratio"].round(2), [3.45, 1.53], "Sol token ratios in text")
    f.same(sol.loc[["MCP execution", "Longer waits"], "correct"], [136, 137], "Sol stage accuracy in text")
    scores = tables["scores"]
    pooled = scores[scores.model.eq("Pooled")].set_index(["benchmark", "condition"]).score.round(1)
    f.same(pooled.loc[[("BixBench-Verified-50", sd.GALAXY), ("BixBench-Verified-50", sd.CUSTOM),
                       ("CompBioBench", sd.GALAXY), ("CompBioBench", sd.CUSTOM),
                       ("WorkflowBench", sd.GALAXY), ("WorkflowBench", sd.CUSTOM)]],
           [89.5, 88.3, 87.0, 86.8, 67.5, 58.7], "pooled accuracy in text")

    functions = pd.DataFrame(MCP_FUNCTIONS, columns=["task", "function", "purpose"]).assign(
        panel="c", evidence_status="draft from slide and manuscript/outline.md; authors to confirm")
    write_tables("fig1_platform", dict(source_data=stages.assign(panel="b"), development_stages=stages,
                 current_reviewed_accuracy=reviewed, mcp_functions=functions),
                 "a: conceptual diagram, no data; b: Galaxy/custom code token ratio by stage and model; c: function list, no data")
    repeat = tables["repeat"][tables["repeat"].benchmark.isin(f.REPEAT_BENCHMARKS)].assign(panel="d")
    write_tables("fig2_benchmark", dict(source_data=pd.concat([tables["design"].assign(panel="a"),
                 tables["scores"].assign(panel="b"), tables["classification"].assign(panel="c"), repeat], ignore_index=True),
                 study_design=tables["design"].assign(panel="a"), scores=tables["scores"].assign(panel="b"),
                 classifications=tables["classification"].assign(panel="c"),
                 repeat_diagnostics=repeat),
                 "a: attempts by benchmark; b: accuracy (BixBench reviewed acceptance, CompBioBench official points, "
                 "WorkflowBench required outputs passed); c: classified BixBench failures; d: correct attempts out of three")
    report = figure1(stages) + figure2(tables)
    (f.OUT / "brief_verification.json").write_text(json.dumps(dict(figures=report,
        checked="all plotted numeric metrics unchanged from previous source tables; headline claims; all panel and assembled PDF sizes, embedded fonts, text overlap and PNG resolution",
        visual_review="Automated checks do not establish visual quality; inspect output PNGs",
        tool="Cortex Code", model="openai-gpt-6-astra"), indent=2) + "\n", encoding="utf8")
    print("PASS:", ", ".join(r["figure"] for r in report))


if __name__ == "__main__":
    main()
