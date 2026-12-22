"""Build the two Brief Communication figures from the frozen benchmark records.

Run: python analysis/build_brief_figures.py

Figure 1 (fig1_platform) shows the technical work: the request and return paths from the
researcher through the agent, MCP server and Galaxy to the history, with the plugin (a), the
exchanges during one analysis step (b) and the token-engineering stages (c).
Supplementary Table 3 (supplement/agent_workbench/supplementary_table_3.xlsx) lists the
server's tools and compares it with the community galaxy-mcp server.
Figure 2 (fig2_benchmark) shows the benchmarks: study design (a), accuracy by benchmark and
model (b), error classes (c), correct attempts out of three (d) and the records of three public
Galaxy histories of one BixBench question, where one attempt diverged (e).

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
FIG1_HEIGHT, FIG2_HEIGHT = 116, 188
TOOL = "Cortex Code; openai-gpt-6-astra"
COLORS = {sd.GALAXY: "#152D78", sd.CUSTOM: "#6498CE"}
MODEL_STYLES = {"GPT-5.5": ("#2D7CD0", "o"), "GPT-5.6 Sol": ("#DA4B48", "s"),
                "GPT-5.6 Luna": ("#139A78", "^"), "DeepSeek V4 Pro": ("#D69B00", "D")}
PALE, GUIDE = "#EFF3F8", "#DFE4EB"
PLATFORM_BORDER, GALAXY_FILL = "#8298B5", "#E3EEF9"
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
    plate.panel(2, 4, "a", "How AI agents run analyses in Galaxy")
    top, height = 11.5, 18
    researcher, system, galaxy, history = 2, 35.5, 121.5, 154
    researcher_end, system_end, right = 25.5, 111.5, 178
    plugin_agent, agent_server = 59, 84.5  # centres of the two dotted dividers
    inset = 2
    outer_top, outer_height = top - inset, height + 2 * inset
    forward, back = top + 6, top + 12

    plate.box(researcher, top, researcher_end - researcher, height, color=PALE, edge=GUIDE, round_mm=1)
    plate.box(system, outer_top, system_end - system, outer_height, color=PALE, edge=border, round_mm=1)
    plate.box(galaxy, outer_top, right - galaxy, outer_height, color=GALAXY_FILL, edge=border, round_mm=1)
    plate.box(history, top, right - inset - history, height, color="white", edge=border, round_mm=1)

    # Leave gaps in the dotted dividers for the two exchanges across each boundary.
    for x, gap in ((plugin_agent, .85), (agent_server, 3.3)):
        for start, end in ((outer_top + .9, forward - gap), (forward + .85, back - .85),
                           (back + gap, outer_top + outer_height - .9)):
            layer_divider(plate, x, start, end)

    for x, title, body, footer in [
        (researcher + 2, "Researcher", "Asks for an analysis\nReviews the history", ""),
        (system + 2, "Galaxy plugin", "Hosted service\nShows chat cards", "Claude, ChatGPT"),
        (plugin_agent + 5.5, "AI agent", "Plans each step\nCalls MCP tools", "Guided by skills"),
        (agent_server + 5.5, "MCP server", "Checks and submits\nWaits and verifies", "This work (b, c)"),
        (galaxy + 2, "Galaxy", "Runs each job\n~11,000 tools + UDTs", "usegalaxy.org"),
        (history + 1.5, "History", "Tools, parameters\nInputs, outputs", "Inspect · share · rerun"),
    ]:
        plate.text(x, top + 3.2, title, weight="bold", fontsize=7, color=blue)
        plate.text(x, top + 9, body, fontsize=6, linespacing=1.35)
        if footer:
            plate.text(x, top + 15.3, footer, fontsize=5.5, color=style.MUTED)

    for start, end, request, response in [
        (researcher_end, system, "asks", "reports"),
        (plugin_agent - 4, plugin_agent + 4, "", ""),
        (agent_server - 4, agent_server + 4, "calls", "replies"),
        (system_end, galaxy, "submits", "returns"),
        (history - 9, history, "records", None),
    ]:
        middle = (start + end) / 2
        plate.arrow(start + .5, forward, end - .5, forward, color=blue)
        if request:
            plate.text(middle, forward - 1.8, request, ha="center", fontsize=5.5)
        if response is not None:
            plate.arrow(end - .5, back, start + .5, back, dashed=True, color=blue)
            if response:
                plate.text(middle, back + 1.9, response, ha="center", fontsize=5.5)

    # Direct access bypasses the optional plugin. Review starts at the nested history.
    user_x = (researcher + researcher_end) / 2
    agent_x = (plugin_agent + agent_server) / 2
    history_x = (history + right - inset) / 2
    over, under = 7.45, 35.2
    plate.line(user_x, over, agent_x, over, color=blue, lw=.7)
    plate.arrow(user_x, over, user_x, top - .2, color=blue)
    plate.arrow(agent_x, over, agent_x, outer_top - .1, color=blue)
    plate.line(history_x, top + height, history_x, under, color=blue, lw=.7)
    plate.line(history_x, under, user_x, under, color=blue, lw=.7)
    plate.arrow(user_x, under, user_x, top + height + .2, color=blue)
    for x, y, text in [
        ((user_x + agent_x) / 2, over, "Direct access without the plugin"),
        ((history_x + user_x) / 2, under, "Review the history in Galaxy or in chat via the plugin"),
    ]:
        plate.text(x, y, text, ha="center", fontsize=6,
                   bbox=dict(facecolor="white", edgecolor="none", pad=2.5))


def stages_panel(plate, stages):
    """Slide-inspired trajectories, retaining separate models and evidence classes."""
    plate.panel(2, 4, "c", "Lower token usage on BixBench")
    for index, (model, (color, marker)) in enumerate(MODEL_STYLES.items()):
        left, top = 5 + (index % 2) * 48, 9 + (index // 2) * 4
        plate.mark(left, top, marker, color, color, size=4.8)
        plate.text(left + 3, top, model, fontsize=6.2)
    ax = plate.axes(13, 19, 87, 39)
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


def sequence_panel(plate):
    """Follow one predefined tool from discovery to the server's reply."""
    blue = COLORS[sd.GALAXY]
    plate.panel(2, 4, "b", "One analysis step in Galaxy")
    plate.arrow(44.5, 3.2, 49.7, 3.2, color=blue)
    plate.text(50.8, 3.2, "Request", fontsize=5.5)
    plate.arrow(65.9, 3.2, 60.7, 3.2, dashed=True, color=blue)
    plate.text(67, 3.2, "Reply", fontsize=5.5)

    # Keep the layer boundary and the separate Galaxy box from panel a.
    lanes = {"agent": 14.5, "server": 39.5, "galaxy": 64.5}
    plate.box(2, 7, 50, 6, color=PALE, edge=PLATFORM_BORDER, round_mm=.8)
    plate.box(57, 7, 15, 6, color=GALAXY_FILL, edge=PLATFORM_BORDER, round_mm=.8)
    layer_divider(plate, 27, 7.7, 12.3)
    for name, title in [("agent", "AI agent"), ("server", "MCP server"), ("galaxy", "Galaxy")]:
        x = lanes[name]
        plate.text(x, 10, title, ha="center", fontsize=7, weight="bold", color=blue)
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
        plate.arrow(start + step, y, end - step, y, dashed=end < start, color=blue)
        offset = 3 if "\n" in label else 1.75
        plate.text((start + end) / 2, y - offset, label, ha="center", fontsize=6, linespacing=1.2)


def figure1(stages):
    return assemble("fig1_platform", FIG1_HEIGHT, [
        ("a", 0, 0, 180, 40, integration_panel, ()),
        ("b", 0, 41, 74, 75, sequence_panel, ()),
        ("c", 76, 41, 104, 75, stages_panel, (stages,)),
    ])


def design_panel(plate, design, scores):
    """Figure 2a: models x execution conditions x benchmarks x attempts, after the authors' design sketch.

    Every count comes from the cohort table (design) and the score table; the model left out of a benchmark is
    read from the scores, not typed. Model markers and colors match Fig. 1c, condition colors match panels b and d.
    """
    blue, light = COLORS[sd.GALAXY], COLORS[sd.CUSTOM]
    plate.panel(3, 4, "a", "Study design")
    models = list(MODEL_STYLES)
    assert models == list(f.MODELS) and design.conditions.eq(2).all() and design.replicates.nunique() == 1
    tested = scores.groupby("benchmark").model.apply(lambda names: set(names) - {"Pooled"})
    untested = {benchmark: set(models) - names for benchmark, names in tested.items() if set(models) - names}
    assert list(untested) == ["WorkflowBench"] and design.set_index("benchmark").models.to_dict() == {
        benchmark: len(models) - len(untested.get(benchmark, ())) for benchmark in design.benchmark}
    starred = set().union(*untested.values())
    attempts = int(design.replicates.iloc[0])
    top, bottom, header = 13, 32, 10
    columns = [(3, 34, f"{len(models)} models"), (43, 44, "2 execution conditions"),
               (93, 38, f"{len(design)} benchmarks"), (137, 40, f"{attempts} attempts")]
    for left, _, title in columns:
        plate.text(left, header, title, fontsize=7, weight="bold", color=blue)
    # Multiplication signs drawn as lines: text is capped at 8 pt, which makes "×" too small to read as an operator.
    for x in [39.5, 89.5, 133.5]:
        y, arm = (top + bottom) / 2 if x < 130 else top + 3.6, 1.15
        plate.line(x - arm, y - arm, x + arm, y + arm, color=blue, lw=1.6)
        plate.line(x - arm, y + arm, x + arm, y - arm, color=blue, lw=1.6)
    # Models, with their Fig. 1c markers.
    step = (bottom - top + 1) / len(models)
    for index, model in enumerate(models):
        y = top + index * step
        color, marker = MODEL_STYLES[model]
        plate.box(3, y, 34, step - 1, color=PALE, round_mm=.8)
        plate.mark(6.2, y + (step - 1) / 2, marker, color, color, size=4.2)
        plate.text(9.2, y + (step - 1) / 2, model + ("*" if model in starred else ""), fontsize=6.5, weight="bold")
    # Execution conditions, with a screen for Galaxy and a code glyph for custom code.
    height = (bottom - top - 1) / 2
    for index, (condition, label, note) in enumerate([(sd.GALAXY, "Galaxy", "Jobs on usegalaxy.org"),
                                                     (sd.CUSTOM, "Custom code", "Local workspace")]):
        y, color = top + index * (height + 1), COLORS[condition]
        plate.box(43, y, 44, height, color=PALE, round_mm=.8)
        if condition == sd.GALAXY:
            plate.box(46, y + 1.7, 7.5, 4.6, color="white", edge=color, lw=1, round_mm=.5)
            plate.line(49.75, y + 6.3, 49.75, y + 7.4, color=color, lw=1.2)
            plate.line(47.9, y + 7.5, 51.6, y + 7.5, color=color, lw=1.2)
        else:  # a "</>" glyph the size of the screen icon, drawn as lines
            middle, half = y + height / 2, 2.1
            for tip, back in [(46.2, 48.4), (53.3, 51.1)]:
                plate.line(back, middle - half, tip, middle, color=color, lw=1.3)
                plate.line(tip, middle, back, middle + half, color=color, lw=1.3)
            plate.line(50.4, middle - half - .3, 49.1, middle + half + .3, color=color, lw=1.3)
        plate.text(56, y + 3.3, label, fontsize=7.5, weight="bold", color=color)
        plate.text(56, y + 6.6, note, fontsize=5.5, color=style.MUTED)
    # Benchmarks with their task counts.
    step = (bottom - top + 1) / len(design)
    for index, row in enumerate(design.itertuples()):
        y = top + index * step
        plate.box(93, y, 38, step - 1, color=PALE, round_mm=.8)
        plate.text(95, y + 2.1, row.benchmark, fontsize=6.5, weight="bold", color=blue)
        plate.text(95, y + 4.5, f"{row.tasks} tasks", fontsize=5.5, color=style.MUTED)
    # Attempts per task, then the total.
    plate.box(137, top, 40, 7.2, color=PALE, round_mm=.8)
    plate.text(157, top + 3.6, "per task, model and condition", ha="center", fontsize=6)
    plate.arrow(157, top + 7.6, 157, top + 11)
    plate.box(137, top + 11.4, 40, bottom - top - 11.4, color=blue, round_mm=.8)
    plate.text(157, (top + 11.4 + bottom) / 2, f"{design.assigned_runs.sum():,} attempts", ha="center",
               fontsize=8, weight="bold", color="white")
    if starred:
        plate.text(3, bottom + 2.6, f"*Not tested on {', '.join(sorted(untested))}", fontsize=5.5, color=style.MUTED)


def accuracy_panel(plate, scores):
    """Figure 2b: accuracy by benchmark for each model and all models together."""
    top = 4
    plate.panel(3, top, "b", "Accuracy by model and benchmark")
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


def errors_panel(plate, classes):
    """Figure 2c: knowledge and execution errors by condition, across the full panel width.

    The count of Galaxy execution errors found in the histories (7 of 12) is reported in the text and
    Supplementary Table 2, not drawn here.
    """
    top = 4
    plate.panel(3, top, "c", "BixBench error types")
    for x, color, label in [(122, style.KNOWLEDGE, "Knowledge error"), (150, style.EXECUTION, "Execution error")]:
        plate.mark(x, top, "s", color, color, size=4)
        plate.text(x + 2.4, top, label, fontsize=style.TICK)
    ax = plate.axes(32, top + 5, 144, 10)
    for ypos, condition in enumerate(f.CONDITIONS):
        block = classes[classes.condition.eq(condition)].set_index("category")
        start = 0
        for category, color in [("Knowledge", style.KNOWLEDGE), ("Execution", style.EXECUTION)]:
            count = int(block.loc[category, "runs"])
            ax.barh(ypos, count, left=start, height=.62, color=color, linewidth=0)
            ax.text(start + count / 2, ypos, str(count), color="white" if category == "Execution" else INK,
                    va="center", ha="center", fontsize=style.LABEL)
            start += count
    totals = classes[classes.category.ne("Unresolved")].groupby("condition").runs.sum()
    ax.set_yticks([0, 1], [f"{LABELS[c]} (n = {totals[c]})" for c in f.CONDITIONS])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(0, 25)
    ax.set_xticks([0, 6, 12, 18, 24], [0, 6, 12, 18, 24])
    ax.set_xlabel("Classified failures (count)")
    ax.set_ylim(1.6, -.6)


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
            # Every segment carries its count. A count goes inside its segment when it fits (51 mm axis,
            # about 1.1 mm per 5.5 pt digit); otherwise just outside, above the Galaxy bar or below the
            # custom-code bar, so labels never sit between the two bars of a benchmark.
            if count:
                fits = share * 51 / 100 >= 1.1 * len(str(count)) + .8
                outside = -.58 if condition == sd.GALAXY else .58
                distribution.text(start + share / 2, ypos if fits else ypos + outside, str(count),
                                  ha="center", va="center", fontsize=5.5,
                                  color="white" if index == 3 and fits else INK)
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


def minus(value):
    """Typeset a number with a true minus sign."""
    return str(value).replace("-", "−")


def history_table(history):
    """Fig. 2e rows: the verified bix-28-q3 records from history_example(), with the shared input and the reference.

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
    table = history.sort_values("replicate").assign(input_item=20, accepted_answer=accepted[0], panel="e")
    assert table.tool_version.nunique() == 1
    return table.reset_index(drop=True)


def history_panel(plate, history):
    """Figure 2e: one question in three Galaxy histories; shaded cells occur only in the incorrect attempt."""
    plate.panel(3, 4, "e", "Histories show where one attempt diverged")
    first = history.iloc[0]
    plate.text(3, 9.5, f"{first.task} · median PhyKIT long-branch score · {first.model}, Galaxy · reference "
               f"{minus(first.accepted_answer)} · same input (history item {first.input_item}) and PhyKIT "
               f"{first.tool_version} in all three", fontsize=style.NOTE, color=style.MUTED)
    columns = [(3, 20, "History"), (25, 44, "PhyKIT, verbose"), (71, 44, "PhyKIT rerun, verbose = false"),
               (117, 32, "Reported answer"), (151, 26, "Reference grade")]
    for left, _, title in columns:
        plate.text(left + 1.5, 14.2, title, fontsize=style.TICK, weight="bold", color=COLORS[sd.GALAXY])
    for index, attempt in enumerate(history.itertuples()):
        top = 16.8 + index * 5
        rerun = pd.notna(attempt.nonverbose_value)
        cells = [f"Attempt {attempt.replicate}",
                 f"{attempt.verbose_values} per-taxon scores, median {minus(f'{attempt.verbose_median:.3f}')}",
                 f"one value, {attempt.nonverbose_value:.4f}" if rerun else "not run",
                 minus(attempt.reported), attempt.grade.capitalize()]
        for column, ((left, width, _), text) in enumerate(zip(columns, cells)):
            plate.box(left, top, width, 4.2, color=DIFFERS if rerun and column >= 2 else PALE)
            plate.text(left + 1.5, top + 2.1, text, fontsize=style.TICK,
                       color=style.MUTED if text == "not run" else INK)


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
    revised = path.stem in {"fig1_platform", "fig1_platform_a", "fig1_platform_b"}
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
    return assemble("fig2_benchmark", FIG2_HEIGHT, [
        ("a", 0, 0, 180, 36, design_panel, (tables["design"], tables["scores"])),
        ("b", 0, 37, 180, 43, accuracy_panel, (tables["scores"],)),
        ("c", 0, 81, 180, 27, errors_panel, (tables["classification"],)),
        ("d", 0, 109, 180, 45, repeats_panel, (tables["repeat"],)),
        ("e", 0, 155, 180, 33, history_panel, (tables["history_e"],)),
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
    creator = f"{TOOL} / Codex (GPT-6), panels a and b" if figure_number == 1 else TOOL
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
    repeat = tables["repeat"][tables["repeat"].benchmark.isin(f.REPEAT_BENCHMARKS)].assign(panel="d")
    history = history_table(tables["history"])
    tables["history_e"] = history
    # Fig. 2e must show the same records as the earlier, separately built history example.
    previous = pd.read_csv(f.OUT / "fig2_interface/dataset/history_example.csv").set_index("replicate").sort_index()
    pd.testing.assert_frame_equal(history.set_index("replicate")[["verbose_values", "verbose_median", "nonverbose_value"]],
                                  previous[["verbose_values", "verbose_median", "nonverbose_value"]], check_dtype=False)
    assert history.grade.tolist() == previous.grade.tolist() and history.history_url.tolist() == previous.history_url.tolist()
    write_tables("fig2_benchmark", dict(source_data=pd.concat([tables["design"].assign(panel="a"),
                 tables["scores"].assign(panel="b"), tables["classification"].assign(panel="c"), repeat, history],
                 ignore_index=True),
                 study_design=tables["design"].assign(panel="a"), scores=tables["scores"].assign(panel="b"),
                 classifications=tables["classification"].assign(panel="c"),
                 repeat_diagnostics=repeat, history_example=history),
                 "a: attempts by benchmark; b: accuracy (BixBench reviewed acceptance, CompBioBench official points, "
                 "WorkflowBench required outputs passed); c: classified BixBench failures; d: correct attempts out of three; "
                 "e: records from three public Galaxy histories of bix-28-q3 (GPT-5.6 Sol), retrieved 2026-12-02")
    report = figure1(stages) + figure2(tables)
    (f.OUT / "brief_verification.json").write_text(json.dumps(dict(figures=report,
        checked="all plotted numeric metrics unchanged from previous source tables; headline claims; all panel and assembled PDF sizes, embedded fonts, text overlap and PNG resolution",
        visual_review="Automated checks do not establish visual quality; inspect output PNGs",
        tool="Cortex Code", model="openai-gpt-6-astra"), indent=2) + "\n", encoding="utf8")
    print("PASS:", ", ".join(r["figure"] for r in report))


if __name__ == "__main__":
    main()
