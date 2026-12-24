"""Build the two Brief Communication figures from the frozen benchmark records.

Run: python analysis/build_brief_figures.py

Figure 1 (fig1_platform) shows the technical work: the request and return paths from the
researcher through the agent, MCP server and Galaxy to the history, with the plugin (a), the
exchanges during one analysis step (b) and the token-engineering stages (c).
Supplementary Table 3 (supplement/agent_workbench/supplementary_table_3.xlsx) lists the
server's tools and compares it with the community galaxy-mcp server.
Figure 2 (fig2_benchmark) shows the benchmarks: study design (a), pooled score differences (b),
error composition (c), three public Galaxy histories for one BixBench question (d)
and correct attempts out of three (e).

Every plotted number comes from build_agent_workbench_figures.prepare() and prepare_stages(),
which recompute the values from the frozen export and reconcile them with
data/outline_verification before anything is drawn.
"""
from __future__ import annotations

import ast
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
from verify_outline_claims import SEED, submission_interval, submission_score_interval

style = f.style
INK, GRID = f.INK, f.GRID
LABELS = {sd.GALAXY: "Galaxy", sd.CUSTOM: "Custom code"}
FIG1_HEIGHT, FIG2_HEIGHT = 110, 150
TOOL = "Cortex Code; openai-gpt-6-astra"
COLORS = {sd.GALAXY: "#152D78", sd.CUSTOM: "#A64414"}
MODEL_STYLES = {"GPT-5.5": ("#2D7CD0", "o"), "GPT-5.6 Sol": ("#DA4B48", "s"),
                "GPT-5.6 Luna": ("#139A78", "^"), "DeepSeek V4 Pro": ("#D69B00", "D")}
PALE, GUIDE = "#EFF3F8", "#DFE4EB"
PLATFORM_BORDER, GALAXY_FILL = "#8298B5", "#E3EEF9"
MCP_FILL, MCP_STROKE = "#8BD5CF", "#006B68"
ATTEMPTS = ["#EDF0F4", "#C8DCF0", "#79ABD5", COLORS[sd.GALAXY]]
DIFFERS = f.DIFFERS
HISTORY_EXPORT = f.ROOT / "figures/agent_workbench/sources/bix28_q3_sol_histories.json"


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

# Supplementary Table 3 compares the community galaxy-mcp server with the benchmark's MCP server, read from
# source code on 2026-12-15. Community: github.com/galaxyproject/galaxy-mcp main branch (485 commits after
# v1.12.0), python/src/galaxy_mcp/server.py (run_tool and run_user_tool docstrings, _preflight_tool_inputs) and
# tool_inputs.py. This work: Galaxy_benchmark commit 9da2d8c68 (2026-10-07),
# token_improvment/hf_batch/protocol/galaxy_execute_mcp.py (run_tool_and_wait: tools build validation and
# parameter comparison before submission, wait_for_jobs, _parameter_provenance_summary after the run;
# run_udt_and_wait) and galaxy_wait_mcp.py. The nine registered tools are listed in Methods.
MCP_COMPARISON = [
    ("Run a tool", "Submits, then the\nagent polls state", "Submits and waits\nin one call"),
    ("Before\nsubmission", "Checks inputs\nagainst tool schema", "Galaxy resolves the\nrequest, a mismatch\nblocks submission"),
    ("After the run", "Agent reads the\njob record", "Compares parameters\nused with request"),
    ("Own code\n(UDTs)", "Create, run, then\npoll", "Check, create, run\nand wait in one call"),
    ("Scope", "Broad API, incl.\nworkflows, pages", "9 tools to run and\ncheck analysis steps"),
]
COMPARISON_SOURCE = ("community: galaxyproject/galaxy-mcp main branch read 2026-12-15 (server.py run_tool, run_user_tool, "
                     "_preflight_tool_inputs; tool_inputs.py); this work: Galaxy_benchmark commit 9da2d8c68, "
                     "galaxy_execute_mcp.py and galaxy_wait_mcp.py")
SERVER_SOURCE = "Galaxy_benchmark commit 9da2d8c68, token_improvment/hf_batch/protocol/"
# Fig. 1b groups exchanges for one predefined tool. Find combines search and inspection.
# Verify shows the job details the server reads, including the final poll's saved job record.
# Each row gives the phase, y in mm, sender, receiver (None for a note), label and source.
MCP_SEQUENCE = [
    ("Find", 17.6, "agent", "server", "Find a tool", "search_galaxy_tools, inspect_galaxy_tool"),
    ("Find", 17.6, "server", "galaxy", "Fetch tool details",
     "galaxy.tools.get_tools, galaxy.tools.build, galaxy.tools.show_tool"),
    ("Find", 22.5, "galaxy", "server", "Tools and input fields", "search_tool_list, inspect_tool_schema"),
    ("Find", 22.5, "server", "agent", "Tool options", "search_galaxy_tools, inspect_galaxy_tool: compact replies"),
    ("Check", 28.6, "agent", "server", "Tool and inputs", "run_galaxy_tool_and_wait: tool_id, tool_inputs"),
    ("Check", 28.6, "server", "galaxy", "Build the job", "run_tool_and_wait: build_tool before submission"),
    ("Check", 33.5, "galaxy", "server", "Parameter values", "_validation_parameter_summary"),
    ("Check", 36.9, "server", None, "Server blocks jobs with errors or changed values",
     "run_tool_and_wait: validation_failed or validation_parameter_mismatch"),
    ("Run", 43.8, "server", "galaxy", "Submit and track job", "submit_tool (galaxy.tools.run_tool), wait_for_jobs"),
    ("Run", 45.3, "agent", None, "The agent waits\nfor results", "run_galaxy_tool_and_wait: blocking call"),
    ("Run", 48.6, "galaxy", "server", "Job complete", "wait_for_jobs: poll galaxy.jobs.show_job until completion"),
    ("Verify", 54.7, "server", "galaxy", "Read job record",
     "run_galaxy_tool_and_wait: galaxy.jobs.show_job(full_details=True), galaxy.datasets.show_dataset"),
    ("Verify", 59.5, "galaxy", "server", "Inputs and parameters", "run_tool_and_wait: full_jobs, wait_result"),
    ("Verify", 62.9, "server", None, "Server checks the job record against the request",
     "_provenance_summary, _parameter_provenance_summary"),
    ("Reply", 69.7, "galaxy", None, "Galaxy keeps the run\nin its history", "Galaxy history of the job"),
    ("Reply", 72.4, "server", "agent", "Status, checks and\noutput previews", "run_tool_and_wait: summary, inline_outputs"),
]
# Supplementary Table 3: the nine tools the agent sees, read from the same commit.
MCP_TOOLS = [
    ("Find", "search_galaxy_tools", "A search term naming a package, tool family, operation or metric",
     "Searches the live tool list (GET /api/tools?q=, tools.get_tools)", "A short ranked list of matching tools",
     "galaxy_execute_mcp.py: search_galaxy_tools, search_tool_list"),
    ("Find", "inspect_galaxy_tool", "Tool ID, optional history, fields of interest and branch selections",
     "Builds the tool form in the history and reads its inputs and outputs (tools.build, tools.show_tool)",
     "A compact live schema of up to 80 fields, narrowed to the requested fields and branches, with unchanged repeat replies abbreviated",
     "galaxy_execute_mcp.py: inspect_galaxy_tool, inspect_tool_schema"),
    ("Inspect", "inspect_galaxy_history", "History ID, optional name or extension filter",
     "Reads the history contents (histories.show_history)", "A compact list of up to 20 matching datasets",
     "galaxy_execute_mcp.py: inspect_galaxy_history, history_inventory"),
    ("Inspect", "peek_galaxy_dataset", "History and dataset IDs", "Reads the dataset record (datasets.show_dataset)",
     "A preview of up to 12,000 characters and column metadata", "galaxy_execute_mcp.py: peek_galaxy_dataset, dataset_preview"),
    ("Inspect", "inspect_archive_inventory", "A workspace path, or Galaxy dataset and history IDs, with optional filters",
     "For a Galaxy dataset, checks that it belongs to the history and is ready, then downloads it (datasets.show_dataset, datasets.download_dataset)",
     "A compact list of archive members with a sample of matches", "galaxy_execute_mcp.py: inspect_archive_inventory"),
    ("Stage", "stage_workspace_file", "History ID, workspace path, optional name and datatype",
     "Uploads the file (tools.upload_file) and waits until the dataset is ready or fails", "The upload outcome",
     "galaxy_execute_mcp.py: stage_workspace_file, stage_file_and_wait"),
    ("Check and run", "run_galaxy_tool_and_wait", "History ID, tool ID and inputs",
     "By default asks Galaxy to build the job from the request (tools.build) and refuses it on an error or a changed parameter. "
     "Then submits it (tools.run_tool), checks the job every 10 s until it finishes (jobs.show_job), compares the input datasets "
     "and parameters used with the request and waits until the outputs are ready",
     "Status, job states, check results, output dataset references and output previews",
     "galaxy_execute_mcp.py: run_galaxy_tool_and_wait, run_tool_and_wait"),
    ("Run own code", "run_galaxy_udt_and_wait", "History ID, a user-defined tool definition, inputs and optional workspace files",
     "Uploads workspace inputs, checks the definition, resolves a quay.io container tag to its digest and creates the tool "
     "(unprivileged_tools.create_user_tool). Then submits, waits and checks as above, without the build step",
     "As above, plus the container resolution", "galaxy_execute_mcp.py: run_galaxy_udt_and_wait, run_udt_and_wait"),
    ("Wait", "wait_for_galaxy_jobs", "Job IDs", "Checks the jobs every 10 s until they finish, without resubmitting them (jobs.show_job)",
     "Final job states", "galaxy_wait_mcp.py: wait_for_galaxy_jobs, wait_for_jobs"),
]
STAGE_TICKS = ["Baseline", "Initial\nprompts", "Refined\nprompts", "MCP", "Compact\nreplies", "Longer\nwaits"]


def condition_key(plate, x, y):
    for offset, condition in [(0, sd.GALAXY), (18, sd.CUSTOM)]:
        plate.mark(x + offset, y, f.MARKERS[condition], COLORS[condition], COLORS[condition], size=4.2)
        plate.text(x + offset + 2.4, y, LABELS[condition], fontsize=style.TICK)


def layer_divider(plate, x, start, end):
    """Use the same dotted boundary between interface layers in both panels."""
    with style.plt.rc_context({"lines.dash_capstyle": "round"}):
        plate.line(x, start, x, end, color="#526D93", lw=1, style=(0, (.02, 2.16)))


def integration_panel(plate):
    """Show the three layers of the agent interface and the history kept by Galaxy."""
    blue, border = COLORS[sd.GALAXY], PLATFORM_BORDER
    plate.panel(2, 4, "a", "Overview of computational biomedical analysis with AI agents and Galaxy")
    top, height = 11.5, 18
    researcher, system, galaxy, history = 2, 35.5, 121.5, 154
    researcher_end, system_end, right = 25.5, 111.5, 178
    plugin_agent, agent_server = 61, 86  # centres of the two dotted dividers
    inset = 2
    outer_top, outer_height = top - inset, height + 2 * inset
    forward, back = top + 6, top + 12

    plate.box(researcher, top, researcher_end - researcher, height, color=PALE, edge=GUIDE, round_mm=1)
    # A shared top rule marks both contributions even when the diagram is printed in grayscale.
    frame = plate.box(system, outer_top, system_end - system, outer_height, color="none", edge=border, round_mm=1)
    frame.set_zorder(1)
    for start, stop, fill in [(system, plugin_agent, MCP_FILL),
                              (plugin_agent, agent_server, PALE),
                              (agent_server, system_end, MCP_FILL)]:
        plate.box(start, outer_top, stop - start, outer_height, color=fill).set_clip_path(frame)
        if start != plugin_agent:
            plate.box(start, outer_top, stop - start, .85, color="#193758").set_clip_path(frame)
    plate.box(galaxy, outer_top, right - galaxy, outer_height, color=GALAXY_FILL, edge=border, round_mm=1)
    plate.box(history, top, right - inset - history, height, color="white", edge=border, round_mm=1)

    for x in (plugin_agent, agent_server):
        layer_divider(plate, x, outer_top + .9, outer_top + outer_height - .9)

    for x, title, body, footer in [
        (researcher + 2, "Researcher", "Asks for an analysis\nReviews the history", ""),
        (system + 2, "Galaxy plugin", "Hosted service\nShows chat cards", "AI agent chat"),
        (plugin_agent + 2.5, "AI agent", "Plans each step\nUses MCP tools", "Guided by skills"),
        (agent_server + 2.5, "MCP server", "Checks and submits\nWaits and verifies", ""),
        (galaxy + 2, "Galaxy", "Runs each job\n~11,000 tools + UDTs", "usegalaxy.org"),
        (history + 1.5, "History", "Tools, parameters\nInputs, outputs", "Inspect · share · rerun"),
    ]:
        plate.text(x, top + 3.2, title, weight="bold", fontsize=7, color=INK)
        plate.text(x, top + 9, body, fontsize=6, linespacing=1.35)
        if footer:
            plate.text(x, top + 15.3, footer, fontsize=5.5, color="#404040")

    for start, end, request, response in [
        (researcher_end, system, "asks", "reports"),
        (system_end, galaxy, "submits", "returns"),
        (history - 9, history, "records", None),
    ]:
        middle = (start + end) / 2
        plate.arrow(start + .5, forward, end - .5, forward, color=blue)
        plate.text(middle, forward - 1.8, request, ha="center", fontsize=5.5)
        if response is not None:
            plate.arrow(end - .5, back, start + .5, back, dashed=True, color=blue)
            plate.text(middle, back + 1.9, response, ha="center", fontsize=5.5)


def stages_panel(plate, stages):
    """Slide-inspired trajectories, retaining separate models and evidence classes."""
    plate.panel(2, 4, "c", "Galaxy-to-custom-code token ratio on BixBench across interface-engineering stages")
    for index, (model, (color, marker)) in enumerate(MODEL_STYLES.items()):
        left, top = 5 + (index % 2) * 48, 9 + (index // 2) * 4
        plate.mark(left, top, marker, color, color, size=4.8)
        plate.text(left + 3, top, model, fontsize=6.2)
    plate.mark(78, 9, "o", style.MUTED, "white", size=4)
    plate.text(81, 9, "Approximate reports", fontsize=6.2, color=style.MUTED)
    ax = plate.axes(13, 19, 87, 47)
    # A 40% tint of the interface teal keeps labels and markers clear at print size.
    from matplotlib.colors import to_rgb
    band = tuple(.6 + .4 * channel for channel in to_rgb(MCP_FILL))
    ax.axvspan(2.58, 3.42, facecolor=band, edgecolor="none", zorder=0)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GUIDE, lw=.5)
    ax.axhline(1, color="#9A7136", linestyle=(0, (4, 3)), lw=.8)
    ax.text(-.22, 1.1, "Custom code = 1×", fontsize=5.5, color=style.MUTED)
    ax.text(3, 26, "MCP", ha="center", fontsize=6, weight="bold", color=INK)
    for model, (color, marker) in MODEL_STYLES.items():
        block = stages[stages.model.eq(model)].sort_values("order")
        for index in range(len(block) - 1):
            segment = block.iloc[index:index + 2]
            ax.plot(segment.plot_x, segment.ratio, color=color, lw=1.2,
                    linestyle=":" if segment.approximate.any() else "-", zorder=2)
        for row in block.itertuples():
            offset, align = (0, 6), "center"
            label_color = color
            if row.stage == "MCP execution":
                # Keep the model hues but darken the four labels that cross the teal band.
                label_color = {"GPT-5.5": "#123D7B", "GPT-5.6 Sol": "#852320",
                               "GPT-5.6 Luna": "#005141", "DeepSeek V4 Pro": "#654300"}[model]
                offset, align = {"GPT-5.5": ((-3, -10), "right"),
                                 "GPT-5.6 Sol": ((0, 4), "center"),
                                 "GPT-5.6 Luna": ((0, 4), "center"),
                                 "DeepSeek V4 Pro": ((8, 4), "left")}[model]
            ax.plot(row.plot_x, row.ratio, marker=marker, ms=5.5, color=color,
                    mfc="white" if row.approximate else color, mec=label_color,
                    mew=.5 if row.stage == "MCP execution" else .9, linestyle="none", zorder=4)
            label = f"~{row.ratio:.0f}×" if row.approximate else f"{row.ratio:.2f}×"
            ax.annotate(label, (row.plot_x, row.ratio), xytext=offset, textcoords="offset points",
                        ha=align, va="bottom", fontsize=6, weight="bold", color=label_color, zorder=5)
    ax.set_yscale("log")
    ax.set_ylim(.85, 35)
    ax.set_xlim(-.4, 5.4)
    ax.set_yticks([1, 2, 5, 10, 20], ["1×", "2×", "5×", "10×", "20×"])
    ax.minorticks_off()
    ax.set_xticks(range(6), STAGE_TICKS, fontsize=5.5)
    ax.set_ylabel("Galaxy / custom code tokens", fontsize=6)
    ax.spines[["left", "bottom"]].set_visible(False)


def mcp_arrow(plate, start, end, y):
    """Match the server fill with a darker edge for contrast on the white page."""
    from matplotlib.patches import FancyArrowPatch
    from matplotlib.patheffects import withStroke

    page = plate.plate
    h = 1 - (y + plate.top) / page.height
    x0, x1 = (start + plate.left) / page.width, (end + plate.left) / page.width
    arrow = FancyArrowPatch((x0, h), (x1, h), transform=page.fig.transFigure, arrowstyle="-|>",
                            color=MCP_FILL, mutation_scale=5.5, linewidth=.52, shrinkA=0, shrinkB=0,
                            linestyle=(0, (4.2, 4.0)) if end < start else "-",
                            path_effects=[withStroke(linewidth=1.25, foreground=MCP_STROKE)])
    page.fig.add_artist(arrow)


def sequence_panel(plate):
    """Follow one predefined tool from discovery to the server's reply."""
    blue = COLORS[sd.GALAXY]
    plate.panel(2, 4, "b", "Calls in one analysis step")
    plate.arrow(44.5, 3.2, 49.7, 3.2, color=blue)
    plate.text(50.8, 3.2, "Request", fontsize=5.5)
    plate.arrow(65.9, 3.2, 60.7, 3.2, dashed=True, color=blue)
    plate.text(67, 3.2, "Reply", fontsize=5.5)

    # Keep the layer boundary and the separate Galaxy box from panel a.
    lanes = {"agent": 14.5, "server": 39.5, "galaxy": 64.5}
    frame = plate.box(2, 7, 50, 6, color="none", edge=PLATFORM_BORDER, round_mm=.8)
    frame.set_zorder(1)
    plate.box(2, 7, 25, 6, color=PALE).set_clip_path(frame)
    plate.box(27, 7, 25, 6, color=MCP_FILL).set_clip_path(frame)
    plate.box(27, 7, 25, .65, color="#193758").set_clip_path(frame)
    plate.box(57, 7, 15, 6, color=GALAXY_FILL, edge=PLATFORM_BORDER, round_mm=.8)
    layer_divider(plate, 27, 7.7, 12.3)
    for name, title in [("agent", "AI agent"), ("server", "MCP server"), ("galaxy", "Galaxy")]:
        x = lanes[name]
        plate.text(x, 10, title, ha="center", fontsize=7, weight="bold", color=INK)
        plate.line(x, 13, x, 73.3, color="#BCCBDE", lw=.55)

    # The two checks have an extra line for the server's decision.
    phases = dict.fromkeys(row[0] for row in MCP_SEQUENCE)
    edges = [13, 24.1, 39.8, 50.4, 65.8, 74]
    for number, (phase, top, bottom) in enumerate(zip(phases, edges[:-1], edges[1:], strict=True), 1):
        if number > 1:
            plate.line(2, top, 72, top, color=GUIDE, lw=.45)
        middle = (top + bottom) / 2
        plate.text(2, middle, str(number), fontsize=6, color=blue, weight="bold")
        plate.text(4.7, middle, phase, fontsize=6, color=blue, weight="bold")

    for _, y, sender, receiver, label, _ in MCP_SEQUENCE:
        start = lanes[sender]
        if receiver is None:
            if sender == "server":
                plate.text(start, y, label, ha="center", fontsize=5.5,
                           bbox=dict(facecolor=PALE, edgecolor=PLATFORM_BORDER, lw=.45, boxstyle="round,pad=.34"))
            else:
                x = (start + lanes["server"]) / 2
                plate.text(x, y, label, ha="center", fontsize=5.5, linespacing=1.3, color=style.MUTED)
            continue
        end = lanes[receiver]
        step = .45 if end > start else -.45
        # Server requests to Galaxy and server replies to the agent share one teal.
        if sender == "server":
            mcp_arrow(plate, start + step, end - step, y)
        else:
            plate.arrow(start + step, y, end - step, y, dashed=end < start, color=blue)
        offset = 3 if "\n" in label else 1.75
        plate.text((start + end) / 2, y - offset, label, ha="center", fontsize=6, linespacing=1.2)


def figure1(stages):
    return assemble("fig1_platform", FIG1_HEIGHT, [
        ("a", 0, 0, 180, 34, integration_panel, ()),
        ("b", 0, 35, 74, 75, sequence_panel, ()),
        ("c", 76, 35, 104, 75, stages_panel, (stages,)),
    ])


def design_panel(plate, design, scores):
    """Figure 2a: models x execution conditions x benchmarks x attempts, after the authors' design sketch.

    Every count comes from the cohort table (design) and the score table; the model left out of a benchmark is
    read from the scores, not typed. Model markers and colors match Fig. 1c, condition colors match panels b, c and e.
    """
    blue = COLORS[sd.GALAXY]
    plate.panel(3, 4, "a", "Overview of the experimental design")
    models = list(MODEL_STYLES)
    assert models == list(f.MODELS) and design.conditions.eq(2).all() and design.replicates.nunique() == 1
    tested = scores.groupby("benchmark").model.apply(lambda names: set(names) - {"Pooled"})
    untested = {benchmark: set(models) - names for benchmark, names in tested.items() if set(models) - names}
    assert list(untested) == ["WorkflowBench"] and design.set_index("benchmark").models.to_dict() == {
        benchmark: len(models) - len(untested.get(benchmark, ())) for benchmark in design.benchmark}
    attempts = int(design.replicates.iloc[0])
    top, bottom, header = 10.8, 29, 8
    columns = [(3, 34, f"{len(models)} models"), (43, 44, "2 execution conditions"),
               (93, 38, f"{len(design)} benchmarks"), (137, 40, f"{attempts} attempts")]
    for left, _, title in columns:
        plate.text(left, header, title, fontsize=7, weight="bold", color=blue)
    # Multiplication signs drawn as lines: text is capped at 8 pt, which makes "×" too small to read as an operator.
    for x in [39.5, 89.5, 133.5]:
        y, arm = (top + bottom) / 2, .95
        plate.line(x - arm, y - arm, x + arm, y + arm, color=blue, lw=.95)
        plate.line(x - arm, y + arm, x + arm, y - arm, color=blue, lw=.95)
    # Models, with their Fig. 1c markers.
    step = (bottom - top + 1) / len(models)
    for index, model in enumerate(models):
        y = top + index * step
        color, marker = MODEL_STYLES[model]
        plate.box(3, y, 34, step - 1, color=PALE, round_mm=.8)
        plate.mark(6.2, y + (step - 1) / 2, marker, color, color, size=4.2)
        plate.text(9.2, y + (step - 1) / 2, model, fontsize=6.5, weight="bold")
    # Execution conditions, with a screen for Galaxy and a code glyph for custom code.
    height = (bottom - top - 1) / 2
    for index, (condition, label, note) in enumerate([(sd.GALAXY, "Galaxy", "Jobs on usegalaxy.org"),
                                                     (sd.CUSTOM, "Custom code", "Local workspace")]):
        y, color = top + index * (height + 1), COLORS[condition]
        plate.box(43, y, 44, height, color=PALE, round_mm=.8)
        if condition == sd.GALAXY:
            plate.box(46, y + 1.7, 7.5, 4.6, color="white", edge=color, lw=1, round_mm=.5)
            plate.line(49.75, y + 6.3, 49.75, y + 7.4, color=color, lw=.9)
            plate.line(47.9, y + 7.5, 51.6, y + 7.5, color=color, lw=.9)
        else:  # a "</>" glyph the size of the screen icon, drawn as lines
            middle, half = y + height / 2, 2.1
            for tip, back in [(46.2, 48.4), (53.3, 51.1)]:
                plate.line(back, middle - half, tip, middle, color=color, lw=1)
                plate.line(tip, middle, back, middle + half, color=color, lw=1)
            plate.line(50.4, middle - half - .3, 49.1, middle + half + .3, color=color, lw=1)
        plate.text(56, y + 2.8, label, fontsize=7, weight="bold", color=color)
        plate.text(56, y + 6.1, note, fontsize=5.5, color=style.MUTED)
    # Benchmarks with their task counts.
    step = (bottom - top + 1) / len(design)
    for index, row in enumerate(design.itertuples()):
        y = top + index * step
        plate.box(93, y, 38, step - 1, color=PALE, round_mm=.8)
        plate.text(95, y + 1.55, row.benchmark, fontsize=6.5, weight="bold", color=blue)
        cohort = f"{row.tasks} tasks · {row.models} models"
        if row.benchmark in untested:
            cohort += f" (excl. {', '.join(sorted(untested[row.benchmark]))})"
        plate.text(95, y + 4.05, cohort, fontsize=5.5, color=style.MUTED)
    # Attempts per task, then the total.
    plate.box(137, top, 40, 7.2, color=PALE, round_mm=.8)
    plate.text(157, top + 3.6, "per task, model and condition", ha="center", fontsize=6)
    plate.arrow(157, top + 7.6, 157, top + 11)
    plate.box(137, top + 11.4, 40, bottom - top - 11.4, color=blue, round_mm=.8)
    plate.text(157, (top + 11.4 + bottom) / 2, f"{design.assigned_runs.sum():,} total attempts", ha="center",
               fontsize=7, weight="bold", color="white")


def model_scores_panel(plate, scores):
    """Figure 2 detail: accuracy by benchmark for each model and all models together."""
    top = 4
    plate.panel(3, top, "", "All three models scored higher with Galaxy on WorkflowBench (95% bootstrap intervals)")
    condition_key(plate, 138, top - .5)
    labels = [*f.MODELS, "Pooled"]
    rows = {label: index for index, label in enumerate(f.MODELS)} | {"Pooled": 4.45}
    for left, benchmark, axis_label, lower, ticks in [
            # BixBench and CompBioBench share a 70-100% axis so they can be compared directly; WorkflowBench
            # scores spread too widely for that range and keep their own.
            (31, "BixBench-Verified-50", "Correct answers (%)", 70, [70, 80, 90, 100]),
            (81, "CompBioBench", "Official score (%)", 70, [70, 80, 90, 100]),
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


def benchmark_comparisons(tables):
    """Select the prespecified endpoints and reconcile the omission analysis with the task scores."""
    expected = tables["paired_differences"]
    rows = []
    for benchmark, endpoint, name in [
            ("BixBench", "reviewed acceptance", "BixBench-Verified-50"),
            ("CompBioBench", "official points", "CompBioBench"),
            ("IWC multi-step", "acc", "WorkflowBench")]:
        group = expected[expected.benchmark.eq(benchmark) & expected.endpoint.eq(endpoint)
                         & expected.model.eq("Pooled")]
        assert len(group) == 1
        rows.append(group.assign(benchmark=name, panel="b", source="data/outline_verification/performance.csv"))
    effects = pd.concat(rows, ignore_index=True)
    f.same(effects.galaxy - effects.custom_code, effects.difference, "score differences in percentage points")
    # Use the original resampling units. The separate submission bootstrap is unpaired.
    runs = tables["score_runs"]
    capsules = tables["clusters"].set_index("task_id").cluster
    for row in effects.itertuples():
        if row.benchmark == "CompBioBench":
            bounds = submission_interval(tables["official_submissions"])
        else:
            # The released BixBench analysis draws all four individual model bootstraps before pooling.
            subset = runs[runs.benchmark.eq(row.benchmark)]
            bix = row.benchmark == "BixBench-Verified-50"
            rng = np.random.default_rng(SEED)
            for model in ([*f.MODELS, "Pooled"] if bix else ["Pooled"]):
                block = subset if model == "Pooled" else subset[subset.model.eq(model)]
                scores = block.pivot_table(index="task", columns="condition", values="score") * 100
                ids = capsules.loc[scores.index] if bix else None
                bounds = f.interval(scores[sd.GALAXY] - scores[sd.CUSTOM], ids, rng)
        f.same(bounds, [row.lower_95, row.upper_95], f"{row.benchmark} interval for the pooled difference")
    assert (effects.lower_95 < 0).all() and (effects.upper_95 > 0).all()
    assert effects.loc[effects.difference.idxmax(), "benchmark"] == "WorkflowBench"

    imaging = tables["imaging"].task.unique()
    assert len(imaging) == 1
    path = "data/outline_verification/multistep_leave_one_out.csv"
    # Not plotted. Supports the omission estimate quoted in Results and Methods.
    sensitivity = pd.read_csv(f.ROOT / path).assign(panel="text", benchmark="WorkflowBench", source=path)
    sensitivity["imaging_omitted"] = sensitivity.omitted_task.eq(imaging[0])
    tasks = runs[runs.benchmark.eq("WorkflowBench")].groupby(["task", "condition"]).score.mean().unstack()
    assert set(tasks.index) == set(sensitivity.omitted_task) and sensitivity.imaging_omitted.sum() == 1
    for row in sensitivity.itertuples():
        means = tasks.drop(row.omitted_task).mean() * 100
        f.same([means[sd.GALAXY], means[sd.CUSTOM], means[sd.GALAXY] - means[sd.CUSTOM]],
               [row.galaxy, row.custom_code, row.difference], "leave-one-task-out differences")
    return effects, sensitivity


def classified_failures(tables):
    """Use classified attempts as the denominator within each condition. Retain unresolved counts separately."""
    classes = tables["classification"].copy().assign(panel="c")
    resolved = classes.category.ne("Unresolved")
    totals = classes[resolved].groupby("condition").runs.sum()
    classes["classified_total"] = classes.condition.map(totals)
    classes["classified_pct"] = (100 * classes.runs / classes.classified_total).where(resolved)
    f.same(classes.groupby("condition").classified_pct.sum(), [100, 100], "classified percentages")
    audit = tables["audit"]
    missing = audit[audit.subcategory.eq("No answer returned")]
    assert missing.broad_category.eq("Execution environment").all()
    classes["no_answer"] = np.where(classes.category.eq("Execution"),
                                    classes.condition.map(missing.condition.value_counts()).fillna(0), 0)
    return classes


def accuracy_panel(plate, effects):
    """Compare pooled scores in one row per benchmark, with numerical confidence limits."""
    plate.panel(3, 4, "b", "Agent scores by benchmark and execution condition, pooled across models")
    plate.text(4, 8.8, "Benchmark", weight="bold")
    plate.text(37, 8.8, "Outcome", weight="bold")
    columns = [(78, sd.GALAXY), (103, sd.CUSTOM)]
    for x, condition in columns:
        plate.text(x, 8.8, LABELS[condition] + " (%)", color=COLORS[condition], weight="bold", ha="center")
    plate.text(130.5, 8.8, "Difference (pp)", ha="center", weight="bold")
    plate.text(161, 8.8, "95% CI (pp)", ha="center", weight="bold")
    plate.line(3, 11.3, 177, 11.3, color=PLATFORM_BORDER, lw=.45)
    plate.box(3, 22.9, 174, 5.8, color=PALE)
    units = {"BixBench-Verified-50": "Correct answers", "CompBioBench": "Official score",
             "WorkflowBench": "Required outputs passed"}
    for index, row in enumerate(effects.itertuples()):
        y = 14.2 + 5.8 * index
        plate.text(4, y, row.benchmark, weight="bold", fontsize=6.3)
        plate.text(37, y, units[row.benchmark], color=style.MUTED, fontsize=6)
        for (x, condition), value in zip(columns, (row.galaxy, row.custom_code)):
            plate.text(x, y, f"{value:.2f}", ha="center", color=COLORS[condition], fontsize=6.5)
        plate.text(130.5, y, minus(f"{row.difference:+.2f}"), ha="center", weight="bold", fontsize=6.6)
        plate.text(161, y, minus(f"{row.lower_95:.2f} to {row.upper_95:.2f}"), ha="center", fontsize=6.3)


def header_counts():
    """Verify the line count against the independent data-row count in both failed attempts (Results text only)."""
    source = "data/outline_verification/header_history_check.csv"
    rows = pd.read_csv(f.ROOT / source)
    failed = rows[rows.status.eq("fail")].copy().assign(panel="text", source=source)
    assert len(failed) == 2 and failed.retained_header.eq(True).all()
    assert failed.independently_counted_removed.nunique() == 1
    f.same(failed.independently_counted_removed, failed.filtered_data_rows, "independent recount")
    f.same(failed.filtered_data_rows + 1, failed.filtered_physical_lines, "retained header")
    f.same(failed.filtered_physical_lines, failed.line_count_output, "line counter")
    f.same(failed.line_count_output, failed.submitted_answer, "reported line count")
    return failed


def errors_panel(plate, classes):
    """Compare execution and knowledge shares among classified failures in each condition."""
    teal, slate = "#006F6B", "#DCE4ED"
    plate.panel(3, 4, "c", "Classification of agent errors on BixBench by execution condition")
    for index, condition in enumerate(f.CONDITIONS):
        block = classes[classes.condition.eq(condition)].set_index("category")
        y = 10.5 + 8.5 * index
        total = int(block.loc["Execution", "classified_total"])
        plate.text(3, y - 1.4, LABELS[condition], weight="bold", color=COLORS[condition], fontsize=6.4)
        plate.text(3, y + 1.55, f"{total} classified errors", color=style.MUTED, fontsize=5.5)
        left = 29
        for category, fill, text in [("Execution", teal, "white"), ("Knowledge", slate, INK)]:
            count = int(block.loc[category, "runs"])
            pct = block.loc[category, "classified_pct"]
            width = (177 - 29) * pct / 100
            plate.box(left, y - 3.4, width, 6.8, color=fill)
            plate.text(left + width / 2, y, f"{count} {category.lower()} ({pct:.0f}%)", weight="bold",
                       ha="center", color=text, fontsize=6.5)
            left += width


def repeats_panel(plate, repeat):
    """Unweighted group counts on the left and reference-based scores on the right."""
    plate.panel(3, 4, "e", "Consistency of outcomes across three attempts on BixBench and WorkflowBench")
    plate.text(3, 8.8, "Benchmark", weight="bold")
    plate.text(25, 8.8, "Condition", weight="bold")
    plate.text(43, 8.8, "Correct attempts per group", weight="bold", fontsize=5.8)
    for index, color in enumerate(ATTEMPTS):
        x = 73.5 + index * 6.4
        plate.mark(x, 8.8, "s", style.NEUTRAL if index == 0 else color, color, size=3.7)
        plate.text(x + 1.7, 8.8, str(index), fontsize=5.8)
    plate.text(102, 8.8, "Groups", weight="bold", ha="center", fontsize=5.8)
    # Three score columns share the space right of the divider (108 to 177 mm) equally.
    metrics = [("single", 119.5, "Per attempt"), ("majority", 142.5, "≥2 correct"),
               ("oracle", 165.5, "≥1 correct")]
    for _, x, name in metrics:
        plate.text(x, 8.8, name + " (%)", weight="bold", ha="center", fontsize=5.5)
    plate.line(3, 11, 177, 11, color=PLATFORM_BORDER, lw=.45)
    plate.line(3, 23.9, 177, 23.9, color=GUIDE, lw=.5)
    plate.line(108, 6.5, 108, 33, color=PLATFORM_BORDER, lw=.45)
    for pair, benchmark in enumerate(f.REPEAT_BENCHMARKS):
        mid = 17.6 + 11.2 * pair
        plate.text(3, mid, benchmark.split("-")[0], weight="bold")
        for i, condition in enumerate(f.CONDITIONS):
            row = repeat[repeat.benchmark.eq(benchmark) & repeat.condition.eq(condition)].iloc[0]
            counts = [int(row[f"correct_{j}"]) for j in range(4)]
            assert sum(counts) == row.groups
            y = mid - 2.25 + i * 4.5
            plate.text(25, y, LABELS[condition], color=COLORS[condition])
            left = 43
            for j, count in enumerate(counts):
                width = 52 * count / row.groups
                plate.box(left, y - 1.75, width, 3.5, color=ATTEMPTS[j], edge="white", lw=.3)
                fits = width >= 1.1 * len(str(count)) + .8
                y_label = y if fits else y + (-2.95 if i == 0 else 2.95)
                plate.text(left + width / 2, y_label, str(count), ha="center", fontsize=5.5,
                           color="white" if fits and j == 3 else INK)
                left += width
            plate.text(102, y, str(row.groups), ha="center", color=style.MUTED)
            for key, x, _ in metrics:
                value = row[key]
                plate.text(x, y, f"{value:.1f}" if pd.notna(value) else "–",
                           ha="center", weight="bold" if key == "oracle" else "normal")


def minus(value):
    """Typeset a number with a true minus sign."""
    return str(value).replace("-", "−")


def history_table(history):
    """Fig. 2d rows: the verified bix-28-q3 records from history_example(), with the shared input and the reference.

    history_example() already checks the per-taxon medians, the non-verbose value and the grades against the
    frozen export and the reviewed results. Here the input item and the accepted answer are read, not typed.
    """
    export = json.loads(HISTORY_EXPORT.read_text(encoding="utf8"))
    branch = [r for r in export["records"] if r["operation"]["metric"] == "long_branch_score"]
    inputs = {r["name"].rsplit(" ", 1)[-1] for r in branch}
    assert inputs == {"20"}, inputs  # every long-branch run in all three histories read history item 20
    assert {r["replicate"] for r in branch} == {1, 2, 3}
    bix = json.loads((f.ROOT / "data/site/bixbench/data/results.json").read_text(encoding="utf8"))
    item = next(entry for entry in bix["items"] if entry["item_id"] == "bix-28-q3")
    accepted = item["accepted_answers"]
    accepted = ast.literal_eval(accepted) if isinstance(accepted, str) else list(accepted)
    assert accepted == ["-30.4551"], accepted
    table = history.sort_values("replicate").assign(input_item=20, accepted_answer=accepted[0], panel="d")
    assert table.tool_version.nunique() == 1
    return table.reset_index(drop=True)


def history_panel(plate, history):
    """Show the common per-taxon median and isolate the extra run and the reported value."""
    plate.panel(3, 4, "d", "Analysis steps in the Galaxy histories of three attempts at one BixBench question")
    first = history.iloc[0]
    plate.text(177, 3.2, f"{first.task}  ·  {first.model}  ·  Reference {minus(first.accepted_answer)}",
               ha="right", fontsize=6, color=style.MUTED)
    columns = [(3, 19, "Attempt"), (23, 52, "PhyKIT with verbose output"),
               (76, 42, "Rerun without verbose output"), (119, 31, "Reported answer"), (151, 26, "Grade")]
    for left, _, title in columns:
        plate.text(left + 1.5, 8.8, title, weight="bold", color=COLORS[sd.GALAXY])
    for index, attempt in enumerate(history.itertuples()):
        top = 11 + index * 4.6
        rerun = pd.notna(attempt.nonverbose_value)
        cells = [str(attempt.replicate),
                 f"{attempt.verbose_values} per-taxon scores, median {minus(f'{attempt.verbose_median:.5f}')}",
                 f"Single value {attempt.nonverbose_value:.4f}" if rerun else "No rerun",
                 minus(attempt.reported), attempt.grade.capitalize()]
        for column, ((left, width, _), text) in enumerate(zip(columns, cells)):
            plate.box(left, top, width, 4, color=DIFFERS if rerun and column >= 2 else PALE)
            plate.text(left + 1.5, top + 2, text, color=style.MUTED if text == "No rerun" else INK,
                       weight="bold" if rerun and column in [2, 3] else "normal")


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
    revised = (path.stem.startswith("fig2_benchmark")
               or path.stem.startswith("fig1_platform"))
    modified = datetime(2026, 12, 22, tzinfo=timezone.utc) if revised else stamp
    creator = "Codex (GPT-6)" if revised else TOOL
    plate.fig.savefig(path.with_suffix(".pdf"), metadata={"Creator": creator, "CreationDate": stamp, "ModDate": modified})
    plate.fig.savefig(path.with_suffix(".svg"), metadata={"Date": modified.date().isoformat(), "Creator": creator})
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
    reports = assemble("fig2_benchmark", FIG2_HEIGHT, [
        ("a", 0, 0, 180, 31, design_panel, (tables["design"], tables["scores"])),
        ("b", 0, 32, 180, 30, accuracy_panel, (tables["effects"],)),
        ("c", 0, 63, 180, 24, errors_panel, (tables["classes"],)),
        ("d", 0, 88, 180, 26, history_panel, (tables["history_d"],)),
        ("e", 0, 115, 180, 35, repeats_panel, (tables["repeat"],)),
    ])
    # Preserve model-level resolution separately from the pooled contrast in panel b.
    detail = f.Plate(43)
    model_scores_panel(Panel(detail), tables["scores"])
    path = f.OUT / "fig2_benchmark/output/detail/fig2_benchmark_by_model"
    save_artwork(detail, path)
    reports.append(verify_artwork(path, 180, 43))
    return reports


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
    creator = (f"{TOOL} / Codex (GPT-6), panels a and b" if figure_number == 1
               else "Codex (GPT-6) / Claude Code (claude-opus-5-5), source-data labels")
    legend = f"# Figure {figure_number} | {title.strip('*')}\n\n{body}\n"
    read_me = pd.DataFrame([
        {"field": "figure", "value": legend.splitlines()[0].lstrip("# ")},
        {"field": "endpoints", "value": endpoints},
        {"field": "legend", "value": "../legend.md"},
        {"field": "source_data", "value": "source_data.csv"},
        {"field": "builder", "value": "analysis/build_brief_figures.py"},
        {"field": "tool_model", "value": creator},
    ])
    sheets = {"read_me": read_me, **sheets}
    for label, table in sheets.items():
        table.to_csv(dataset / f"{label}.csv", index=False, lineterminator="\n", float_format="%.12g")
    with pd.ExcelWriter(dataset / f"{name}_source_data.xlsx", engine="openpyxl") as writer:
        for label, table in sheets.items():
            table.to_excel(writer, sheet_name=label[:31], index=False)
        writer.book.properties.creator = creator
    (folder / "legend.md").write_text(legend, encoding="utf8")
    code = folder / "code"
    code.mkdir(exist_ok=True)
    (code / "make_figure.py").write_text('"""Regenerate the Brief Communication figures."""\n'
        'import runpy\nfrom pathlib import Path\n'
        'root = Path(__file__).resolve().parents[4]\n'
        'runpy.run_path(str(root / "analysis/build_brief_figures.py"), run_name="__main__")\n', encoding="utf8")


def supplementary_table_3():
    """Write the server's tools and its comparison with the community server, both read from source code."""
    folder = f.ROOT / "supplement/agent_workbench"
    tools = pd.DataFrame(MCP_TOOLS, columns=["step", "tool", "agent_provides", "server_and_galaxy",
                                             "returns_to_agent", "read_from"])
    tools["read_from"] = SERVER_SOURCE + tools.read_from
    comparison = pd.DataFrame(MCP_COMPARISON, columns=["step", "community_galaxy_mcp", "this_work"]).replace(
        "\n", " ", regex=True).assign(evidence_status="read from source code", source=COMPARISON_SOURCE)
    read_me = pd.DataFrame([
        {"field": "title", "value": "Supplementary Table 3 | Tools of the Galaxy MCP server and comparison with the community galaxy-mcp server"},
        {"field": "tools", "value": "The nine tools the agent sees, what the agent provides, what the server does with Galaxy "
                                    "(BioBlend or Galaxy API calls in parentheses) and what returns to the agent."},
        {"field": "saved_evidence", "value": "Every call saves the Galaxy responses and the tool's own summary as JSON files in a "
                                             "new folder under run_trace/ in the agent's workspace, with the API key removed."},
        {"field": "compact_replies", "value": "In the full server, run replies include output previews of up to 64 KiB per output "
                                              "and 128 KiB per reply for up to 12 outputs. In the compact variant "
                                              "(galaxy_execute_mcp_blocking.py, six tools), run replies keep job IDs, states and "
                                              "check results, cap previews at 4 KiB per output and 8 KiB per reply and mark unchanged outputs."},
        {"field": "comparison", "value": "Community galaxy-mcp main branch read on 2026-12-15, 485 commits after release 1.12.0."},
        {"field": "version", "value": "Final server, Galaxy_benchmark commit 9da2d8c68 (2026-10-07). The main benchmark used an "
                                      "earlier version (Methods)."},
        {"field": "builder", "value": "analysis/build_brief_figures.py"},
        {"field": "tool_model", "value": "Claude Code; claude-opus-5-5"},
    ])
    tools.to_csv(folder / "supplementary_table_3_mcp_tools.csv", index=False, lineterminator="\n")
    comparison.to_csv(folder / "supplementary_table_3_community_comparison.csv", index=False, lineterminator="\n")
    with pd.ExcelWriter(folder / "supplementary_table_3.xlsx", engine="openpyxl") as writer:
        for label, table in [("read_me", read_me), ("mcp_tools", tools), ("community_comparison", comparison)]:
            table.to_excel(writer, sheet_name=label, index=False)
        writer.book.properties.creator = "Claude Code; claude-opus-5-5"


def add_compbiobench_intervals(scores, official):
    """Fig. 2b: CompBioBench intervals over complete runs, written into the score table in place.

    CompBioBench publishes one official score per complete run of 100 questions and no per-question grades, so
    its intervals resample the three runs of each model and condition (verify_outline_claims.submission_score_interval)
    instead of questions. The difference interval quoted in the text comes from the same run resampling.
    """
    models = sorted(official.model.unique())
    rows = scores.index[scores.benchmark.eq("CompBioBench")]
    assert len(rows) == 2 * (len(models) + 1) and scores.loc[rows, "lower_95"].isna().all()
    for index in rows:
        row = scores.loc[index]
        selected = models if row.model == "Pooled" else [row.model]
        low, high = submission_score_interval(official, row.condition, selected, np.random.default_rng(SEED))
        runs = official[official.model.isin(selected) & official.condition.eq(row.condition)].official_pct
        f.same(runs.mean(), row.score, f"CompBioBench {row.model} {row.condition} score")
        if len(selected) == 1:
            f.same([low, high], [runs.min(), runs.max()], f"{row.model} {row.condition} interval spans its three runs")
        scores.loc[index, ["lower_95", "upper_95", "resampling_units"]] = [low, high, len(runs)]
        scores.loc[index, "interval_basis"] = ("condition score; percentile bootstrap over complete runs "
                                               "(3 official submissions per model and condition)")
    f.same(np.round(submission_interval(official), 1), [-1.2, 1.7], "CompBioBench difference interval in text")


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
    add_compbiobench_intervals(tables["scores"], tables["official_submissions"])
    # Values quoted in the main text; stop if the data no longer support them.
    sol = stages[stages.model.eq("GPT-5.6 Sol")].set_index("stage")
    f.same(sol.loc[["MCP execution", "Compact replies", "Longer waits"], "ratio"].round(2), [3.45, 2.42, 1.53],
           "Sol token ratios in text")
    audit = pd.read_csv(f.ROOT / "data/error_taxonomy/bixbench_agent_failures_traced.csv")
    classified = audit[audit.broad_category.ne("Unclear")]
    execution = classified[classified.broad_category.eq("Execution environment")]
    knowledge = classified[classified.broad_category.eq("Knowledge")]
    f.same([len(audit), len(classified), len(knowledge), len(execution)], [49, 45, 27, 18], "audit counts in text")
    f.same([classified.siblings_correct.gt(0).sum(), execution.siblings_correct.gt(0).sum()], [34, 17],
           "errors beside a correct attempt in text")
    f.same([knowledge.subcategory.isin(["Wrong biological or statistical concept", "Wrong parameter or threshold"]).sum(),
            execution.subcategory.isin(["Other data-handling slip", "Header row counted as data"]).sum()], [20, 9],
           "error subtypes in text")
    gpt55 = stages[stages.model.eq("GPT-5.5") & ~stages.approximate].set_index("stage")
    f.same(gpt55.loc[["Prompt and skills", "MCP execution"], "ratio"].round(2), [5.48, 2.81], "GPT-5.5 token ratios in text")
    mcp = stages[stages.stage.eq("MCP execution") & ~stages.approximate].ratio
    f.same([round(mcp.min(), 2), round(mcp.max(), 2)], [2.81, 6.29], "MCP-stage BixBench ratio range in text")
    f.same(stages.loc[stages.approximate, "ratio"], [20, 8], "developer estimates in text and Methods")
    f.same(sol.loc[["MCP execution", "Longer waits"], "correct"], [136, 137], "Sol stage accuracy in text")
    scores = tables["scores"]
    pooled = scores[scores.model.eq("Pooled")].set_index(["benchmark", "condition"]).score.round(1)
    f.same(pooled.loc[[("BixBench-Verified-50", sd.GALAXY), ("BixBench-Verified-50", sd.CUSTOM),
                       ("CompBioBench", sd.GALAXY), ("CompBioBench", sd.CUSTOM),
                       ("WorkflowBench", sd.GALAXY), ("WorkflowBench", sd.CUSTOM)]],
           [89.5, 88.3, 87.0, 86.8, 67.5, 58.7], "pooled accuracy in text")

    sequence = pd.DataFrame(MCP_SEQUENCE, columns=["phase", "y_mm", "sender", "receiver", "label", "read_from"]).assign(
        panel="b", evidence_status="read from source code", source=SERVER_SOURCE + "galaxy_execute_mcp.py")
    sequence["label"] = sequence.label.str.replace("\n", " ", regex=False)
    write_tables("fig1_platform", dict(source_data=stages.assign(panel="c"), development_stages=stages.assign(panel="c"),
                 current_reviewed_accuracy=reviewed, mcp_sequence=sequence),
                 "a: conceptual diagram, no data; b: grouped exchanges for one predefined tool (mcp_sequence.csv); "
                 "c: Galaxy/custom code token ratio by stage and model")
    supplementary_table_3()
    # Panel e no longer shows the WorkflowBench best run, so its source data leave it out.
    repeat = tables["repeat"][tables["repeat"].benchmark.isin(f.REPEAT_BENCHMARKS)].drop(columns="best_run").assign(panel="e")
    history = history_table(tables["history"])
    tables["history_d"] = history
    # Fig. 2d must show the same records as the earlier, separately built history example.
    previous = pd.read_csv(f.OUT / "fig2_interface/dataset/history_example.csv").set_index("replicate").sort_index()
    pd.testing.assert_frame_equal(history.set_index("replicate")[["verbose_values", "verbose_median", "nonverbose_value"]],
                                  previous[["verbose_values", "verbose_median", "nonverbose_value"]], check_dtype=False)
    assert history.grade.tolist() == previous.grade.tolist() and history.history_url.tolist() == previous.history_url.tolist()
    tables["effects"], tables["sensitivity"] = benchmark_comparisons(tables)
    tables["classes"] = classified_failures(tables)
    tables["header"] = header_counts()
    sheets = dict(study_design=tables["design"].assign(panel="a"), scores=tables["scores"].assign(panel="b"),
                  differences=tables["effects"], leave_one_out=tables["sensitivity"],
                  classifications=tables["classes"], header_counts=tables["header"],
                  history_example=history, repeat_diagnostics=repeat)
    source = pd.concat([table.assign(measure=key) for key, table in sheets.items()], ignore_index=True)
    write_tables("fig2_benchmark", dict(source_data=source, **sheets),
                 "a: attempts by benchmark; b: pooled scores, Galaxy minus custom code with 95% bootstrap intervals; "
                 "c: percentages among classified BixBench failures by condition; "
                 "d: three public Galaxy histories of bix-28-q3 (GPT-5.6 Sol); e: correct attempts out of three; "
                 "text (not plotted): WorkflowBench omission analysis (leave_one_out) and bix-52-q7 header counts "
                 "(header_counts); visible_in_history in classifications supports the 7 of 12 in Results")
    report = figure1(stages) + figure2(tables)
    (f.OUT / "brief_verification.json").write_text(json.dumps(dict(figures=report,
        checked="score differences, intervals, omissions, error shares, history counts and headline claims; all panel and assembled PDF sizes, embedded fonts, text overlap and PNG resolution",
        visual_review="Automated checks do not establish visual quality; inspect output PNGs",
        tool="Codex", model="GPT-6"), indent=2) + "\n", encoding="utf8")
    print("PASS:", ", ".join(r["figure"] for r in report))


if __name__ == "__main__":
    main()
