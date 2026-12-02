"""Independently validate the manual-outline artwork and evidence package offline.

Run python analysis/verify_agent_workbench_package.py [--rebuild].
The optional rebuild checks byte-identical numerical CSV exports. This verifier
never updates the historical package or its immutable source manifests.
Automated artwork checks cannot substitute for a visual publication review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from xml.etree import ElementTree

import numpy as np
import pandas as pd
import pymupdf
from openpyxl import load_workbook
from PIL import Image

from benchmark_records import ROOT, SOURCES, records
import site_data as sd

MAIN = ROOT / "figures/agent_workbench"
SUPP = ROOT / "supplement/agent_workbench"
SF = ROOT / "figures/agent_workbench_supplement"
G, C = sd.GALAXY, sd.CUSTOM
DRAWS, SEED = 200_000, 20261028


def read(path):
    return pd.read_csv(path)


def close(actual, expected):
    np.testing.assert_allclose(actual, expected, atol=1e-8, rtol=1e-10, equal_nan=True)


def bootstrap(scores, cluster_ids):
    """Resample complete independent units, then average their original tasks."""
    units = [np.asarray(scores)[np.asarray(cluster_ids) == cluster]
             for cluster in sorted(set(cluster_ids))]
    samples = np.random.default_rng(SEED).integers(len(units), size=(DRAWS, len(units)))
    sums = np.array([unit.sum() for unit in units])
    sizes = np.array([len(unit) for unit in units])
    return np.quantile(sums[samples].sum(axis=1) / sizes[samples].sum(axis=1), [.025, .975])


def raw_workflow():
    frozen = json.loads((sd.SITE / "iwc/long-chain/data/results.json").read_text(encoding="utf8"))
    assert frozen["held_reruns"] == []
    runs, outputs = [], []
    for task in frozen["items"]:
        for run in task["runs"]:
            key = dict(task=task["id"], model=sd.LC_MODEL[run["model"]],
                       condition=sd.LC_CONDITION[run["condition"]], replicate=run["replicate"])
            labels = run["score"]["results"]
            runs.append(dict(**key, score=sum(label["passed"] for label in labels) / len(labels),
                             passed=sum(label["passed"] for label in labels), denominator=len(labels),
                             tokens=run["tokens_input"] + run["tokens_output"]))
            outputs.extend(dict(**key, output=label["name"], passed=int(label["passed"])) for label in labels)
    return pd.DataFrame(runs), pd.DataFrame(outputs)


def test_scores_and_intervals(data, official, workflow):
    plotted = read(MAIN / "fig1_performance/dataset/source_data.csv")
    clusters = read(SOURCES / "bixbench_task_clusters.csv").set_index("task_id").cluster
    assert len(plotted) == 28
    for row in plotted.itertuples():
        if row.benchmark == "CompBioBench":
            selected = official[official.condition.eq(row.condition)]
            if row.model != "Pooled":
                selected = selected[selected.model.eq(row.model)]
            close(row.score, selected.official_pct.mean())
            assert pd.isna(row.lower_95) and pd.isna(row.upper_95)
            assert row.endpoint == "official submission points"
            continue
        selected = (data[data.benchmark.eq("BixBench")].rename(columns={"item_score": "score"})
                    if row.benchmark == "BixBench-Verified-50" else workflow)
        selected = selected[selected.condition.eq(row.condition)]
        if row.model != "Pooled":
            selected = selected[selected.model.eq(row.model)]
        scores = selected.groupby("task").score.mean().sort_index() * 100
        close(row.score, scores.mean())
        unit_ids = clusters.loc[scores.index] if row.benchmark.startswith("BixBench") else scores.index
        close([row.lower_95, row.upper_95], bootstrap(scores, unit_ids))
        assert row.lower_95 <= row.score <= row.upper_95
        assert "condition score" in row.interval_basis
    # Unequal output denominators must not silently change task weighting.
    assert workflow.groupby("task").denominator.first().nunique() > 1
    pooled_outputs = workflow.groupby("condition")[["passed", "denominator"]].sum()
    output_weighted = pooled_outputs.passed / pooled_outputs.denominator * 100
    equal_tasks = workflow.groupby(["task", "condition"]).score.mean().groupby("condition").mean() * 100
    assert not np.allclose(output_weighted, equal_tasks)


def test_imaging_and_repeats(data, outputs):
    imaging = read(MAIN / "fig2_interface/dataset/imaging.csv").set_index("condition")
    labels = outputs[outputs.task.eq("task-09")].groupby("condition").passed.agg(["sum", "size"])
    close(imaging.loc[[G, C], ["correct", "required"]], labels.loc[[G, C], ["sum", "size"]])
    close(labels.loc[[G, C], ["sum", "size"]], [[70, 81], [7, 81]])
    repeat = read(MAIN / "fig2_interface/dataset/repeat_diagnostics.csv")
    assert len(repeat) == 6
    for row in repeat.itertuples():
        if row.benchmark != "WorkflowBench":
            benchmark = "BixBench" if row.benchmark.startswith("BixBench") else "CompBioBench"
            block = data[data.benchmark.eq(benchmark) & data.condition.eq(row.condition)]
            groups = block.groupby(["task", "model"]).item_score.agg(["sum", "size"])
        else:
            groups = outputs[outputs.condition.eq(row.condition)].groupby(["task", "model", "output"]).passed.agg(["sum", "size"])
        assert groups["size"].eq(3).all()
        metrics = pd.DataFrame({"single": groups["sum"] / 3, "majority": groups["sum"].ge(2), "oracle": groups["sum"].ge(1)})
        expected = metrics.groupby("task").mean().mean() * 100
        close([row.single, row.majority, row.oracle], expected)
        assert row.groups == len(groups) and row.all_failed == groups["sum"].eq(0).sum()
    comp = repeat[repeat.benchmark.eq("CompBioBench")].set_index("condition").loc[[G, C]]
    close(comp[["single", "majority", "oracle"]], [[86.583333333333, 87.5, 92.5], [88.25, 89.75, 96]])
    assert comp.endpoint.str.contains("NOT official").all()
    points = read(MAIN / "fig2_interface/dataset/repeat_points.csv")
    assert len(points) == 12 and points.evidence_status.notna().all()
    assert set(points.benchmark) == {"BixBench-Verified-50", "WorkflowBench"}
    actual = points.pivot(index=["benchmark", "condition"], columns="metric", values="accuracy_pct")
    close(actual[["single", "majority", "oracle"]], repeat.set_index(["benchmark", "condition"]).loc[actual.index, ["single", "majority", "oracle"]])
    assert points.groupby("metric").marker.first().to_dict() == {
        "single": "filled circle", "majority": "open triangle", "oracle": "open square"}


def test_token_measurements(usage, workflow):
    source = read(SF / "figS1_tokens/source_data.csv")
    comp = source[source.benchmark.eq("CompBioBench")]
    assert len(comp) == 8 and comp.task.isna().all() and comp.replicate.isna().all()
    assert comp.measurement_level.str.contains("aggregate").all()
    expected = usage[usage.benchmark.eq("CompBioBench")].groupby(["model", "condition"])[["assigned", "observed", "total_tokens"]].sum()
    actual = comp.set_index(["model", "condition"]).sort_index()
    close(actual[["assigned", "observed", "total_tokens"]], expected.loc[actual.index])
    close(actual.tokens, actual.total_tokens / actual.observed)
    assert comp.groupby("condition")["observed"].sum().to_dict() == {G: 1199, C: 1200}
    individual = source[source.measurement_level.eq("individual run")]
    assert len(individual) == 1380
    keys = ["task", "model", "condition", "replicate"]
    measured = individual[individual.benchmark.eq("WorkflowBench")].set_index(keys).sort_index()
    close(measured.tokens, workflow.set_index(keys).loc[measured.index, "tokens"])
    bix = json.loads((sd.SITE / "bixbench/data/results.json").read_text(encoding="utf8"))
    expected_bix = []
    for task in bix["items"]:
        for experiment, conditions in task["results"].items():
            config = bix["experiments"][experiment]
            if config.get("superseded"):
                continue
            for condition, runs in conditions.items():
                for run in runs:
                    expected_bix.append(dict(task=task["item_id"], model=sd.BIX_MODEL[config["configuration"]["model"]],
                        condition=sd.BIX_CONDITION[condition], replicate=run["replicate"],
                        tokens=run["usage"]["input_tokens"] + run["usage"]["output_tokens"]))
    measured = individual[individual.benchmark.eq("BixBench")].set_index(keys).sort_index()
    close(measured.tokens, pd.DataFrame(expected_bix).set_index(keys).loc[measured.index, "tokens"])


def test_audit_evidence():
    audit = read(SUPP / "supplementary_table_2_bixbench_audit.csv")
    unresolved = read(SUPP / "supplementary_table_2_unresolved.csv")
    assert len(audit) == 49 and len(unresolved) == 4
    assert audit.classification_status.value_counts().to_dict() == {"classified": 45, "unresolved": 4}
    assert unresolved.broad_category.eq("Unclear").all()
    assert audit[audit.classification_status.eq("classified")].another_attempt_correct.sum() == 34
    source = read(ROOT / "data/error_taxonomy/bixbench_agent_failures_traced.csv")
    keys = ["task", "model", "condition", "replicate"]
    pd.testing.assert_frame_equal(audit[keys + ["broad_category"]].sort_values(keys).reset_index(drop=True),
                                  source[keys + ["broad_category"]].sort_values(keys).reset_index(drop=True))
    coverage = read(SUPP / "supplementary_table_1_run_coverage.csv")
    assert len(coverage) == 180 and coverage.causal_adjudication.str.startswith("unknown").all()
    causes = read(SUPP / "supplementary_table_1_workflow_evidence.csv")
    assert len(causes) == 92 and causes.evidence_status.str.contains("not independently").all()
    assert causes.missingness_rule.str.contains("unknown, not absent").all()
    gene = read(SUPP / "worked_gene_count_evidence.csv")
    assert len(gene) == 2 and gene.cause_id.eq("C34").all()
    assert gene.evidence_status.str.contains("not independently verified").all()
    header = read(SUPP / "worked_header_history_evidence.csv")
    assert len(header) == 3 and header.independently_counted_removed.eq(19159).all()
    failed = header[header.status.eq("fail")]
    close(failed[["filtered_data_rows", "filtered_physical_lines"]], [[19159, 19160], [19159, 19160]])


def test_accuracy_vintages(data, usage):
    stages = read(SF / "figS2_token_development/source_data.csv")
    assert len(stages) == 9
    measured = stages[~stages.approximate]
    close(measured.ratio, (measured.galaxy_tokens / measured.galaxy_runs) / (measured.custom_tokens / measured.custom_runs))
    reported = stages[stages.approximate].sort_values("order")
    close(reported.ratio, [20, 8])
    assert reported.stage.tolist() == ["Baseline", "Prompt and skills"]
    assert reported.evidence_status.eq("approximate author-reported; not run-reproduced").all()
    assert reported[["correct", "accuracy_pct", "galaxy_tokens", "custom_tokens", "galaxy_runs", "custom_runs"]].isna().all().all()
    rounds = read(ROOT / "data/token_optimization_rounds.csv").set_index("slug")
    close(reported.ratio, rounds.loc[["baseline", "round1"], "ratio_reported"])
    assert reported.source.tolist() == rounds.loc[["baseline", "round1"], "source"].tolist()
    mcp = stages[stages.stage.eq("MCP execution")].set_index("model")
    assert set(mcp.index) == set(sd.MODELS)
    close(mcp.loc[sd.MODELS, "ratio"].round(2), [2.81, 3.45, 6.29, 3.30])
    totals = usage[usage.benchmark.eq("BixBench")].groupby(["model", "condition"]).total_tokens.sum().unstack()
    close(mcp.loc[totals.index, "ratio"], totals[G]/totals[C])
    close(stages[stages.stage.eq("Prompt and skills") & ~stages.approximate].ratio, [446.7/81.5])
    close(stages[stages.stage.isin(["Compact replies", "Longer waits"])].sort_values("order").ratio.round(2), [2.42, 1.53])
    assert stages.evidence_status.notna().all() and stages.source.notna().all()
    missing = stages[stages.stage.eq("Compact replies")]
    assert len(missing) == 1 and missing.correct.isna().all() and missing.accuracy_pct.isna().all()
    assert missing.galaxy_runs.item() == 50
    assert stages[stages.stage.eq("Prompt and skills") & ~stages.approximate].correct.item() == 139
    sol = stages[stages.model.eq("GPT-5.6 Sol") & stages.stage.eq("MCP execution")]
    assert sol.correct.item() == 136 and sol.accuracy_evidence.str.contains("differs").all()
    current = data[data.benchmark.eq("BixBench") & data.model.eq("GPT-5.6 Sol") & data.condition.eq(G)]
    assert current.raw_status.eq("pass").sum() == 135 and current.item_score.sum() == 139
    assert stages.comparison_limit.str.contains("not a controlled ablation").all()


def test_fingerprints():
    for manifest in [MAIN / "inputs.csv", SUPP / "inputs.csv"]:
        inputs = read(manifest)
        assert inputs.path.is_unique
        assert "data/site/iwc/long-chain/data/results.json" in set(inputs.path)
        for row in inputs.itertuples():
            assert row.hash_policy in {"LF-normalized bytes", "raw bytes"}
            payload = (ROOT / row.path).read_bytes()
            if row.hash_policy == "LF-normalized bytes":
                payload = payload.replace(b"\r\n", b"\n")
            assert hashlib.sha256(payload).hexdigest() == row.sha256, row.path
    from extract_agent_workbench_references import REFERENCES
    main_inputs = read(MAIN / "inputs.csv").set_index("path")
    for slide, (_, expected) in REFERENCES.items():
        path = f"figures/agent_workbench/design_reference/slide{slide}.png"
        assert main_inputs.loc[path, "sha256"] == expected
        assert main_inputs.loc[path, "hash_policy"] == "raw bytes"


def test_reference_plot_contract():
    from unittest.mock import patch
    import build_agent_workbench_figures as builder
    directory = MAIN / "fig2_interface/dataset"
    tables = {key: read(directory / filename) for key, filename in {
        "imaging": "imaging.csv", "classification": "classifications.csv",
        "repeat": "repeat_diagnostics.csv", "history": "history_example.csv"}.items()}
    captured = []
    with patch.object(builder, "save_figure", side_effect=lambda plate, name: captured.append(plate)):
        builder.figure2(tables)
    plate, = captured
    try:
        imaging, audit, inspect, distribution, metrics = plate.fig.axes
        assert not [patch for ax in plate.fig.axes for patch in ax.patches if patch.get_hatch()], "patterned fills"
        close([bar.get_width() for bar in inspect.patches], [7, 5])
        close(metrics.get_xlim(), [50, 100])
        expected = tables["repeat"].set_index(["benchmark", "condition"])
        order = [("BixBench-Verified-50", G), ("BixBench-Verified-50", C), ("WorkflowBench", G), ("WorkflowBench", C)]
        lines = iter(metrics.lines)
        for benchmark, condition in order:
            row = expected.loc[(benchmark, condition)]
            names = ["single", "majority", "oracle"] + (["best_run"] if benchmark == "WorkflowBench" else [])
            for metric, marker in zip(names, ["o", "^", "s", "D"]):
                line = next(lines)
                assert line.get_marker() == marker
                close(line.get_xdata(), [row[metric]])
                assert line.get_color() == builder.COLORS[condition]
                assert line.get_markerfacecolor() == (builder.COLORS[condition] if metric == "single" else "white")
        assert next(lines, None) is None
        widths = iter(distribution.patches)
        for benchmark, condition in order:
            row = expected.loc[(benchmark, condition)]
            for index in range(4):
                close(next(widths).get_width(), 100 * row[f"correct_{index}"] / row.groups)
        close(expected.loc[("WorkflowBench", G), "correct_0"], 34)
        close(expected.loc[("WorkflowBench", C), "correct_0"], 74)
        text = " ".join(text.get_text() for text in plate.fig.texts)
        for phrase in ["7/12 Galaxy execution errors identifiable from histories", "Groups (%), unweighted",
                       "Oracle scores use reference grades and are not selection methods", "Proposed history-based validation",
                       "Not experimentally evaluated", "Reference grade: incorrect", "single value 146.3023",
                       "retrospective reference grades", "not the agent's full reasoning"]:
            assert phrase in text or phrase in {label.get_text() for ax in plate.fig.axes for label in [ax.xaxis.label]}, phrase
        for index in range(1, 4):
            assert f"Attempt {index} · Galaxy history" in text
        history = tables["history"]
        assert history.grade.tolist() == ["incorrect", "correct", "correct"]
        assert history.history_url.str.startswith("https://usegalaxy.org/histories/view?id=").all()
        source = read(directory / "source_data.csv")
        assert source.evidence_status.notna().all() and source.source.notna().all()
        assert source[source.panel.eq("c")].shape[0] == 14
        best = source[source.metric.eq("best_run")].set_index("condition").accuracy_pct
        close(best.loc[[G, C]], expected.loc[[("WorkflowBench", G), ("WorkflowBench", C)], "best_run"])
        legend = (MAIN / "fig2_interface/legend.md").read_text(encoding="utf8")
        assert legend.startswith("# Figure 2 | Galaxy histories expose analytical failures and provide a basis for validating agent-generated analyses")
        for phrase in ["not majority voting", "oracle upper bounds", "not an experimentally evaluated human validation procedure",
                       "Supplementary Fig. 2", "86.5% Galaxy", "83.0% Galaxy", "retrospective reference grades"]:
            assert phrase in legend, phrase
    finally:
        builder.plt.close(plate.fig)

    stages = read(SF / "figS2_token_development/source_data.csv")
    close(stages.plot_x.round(0), stages.order.map(builder.STAGE_X))
    plate = builder.Plate(82)
    try:
        timeline = builder.draw_stages(plate, stages, 12)
        assert timeline.get_yscale() == "log"
        assert [tick.get_text() for tick in timeline.get_xticklabels()] == builder.STAGES
        baseline, = [line for line in timeline.lines if line.get_linestyle() == "--"]
        close(baseline.get_ydata(), [1, 1])
        for model, (color, marker) in builder.MODEL_STYLES.items():
            rows = stages[stages.model.eq(model)].sort_values("order")
            points = [line for line in timeline.lines if line.get_marker() == marker and line.get_color() == color and len(line.get_xdata())]
            for line in points:
                approximate = line.get_markerfacecolor() == "white"
                expected_rows = rows[rows.approximate.eq(approximate)]
                close(line.get_xdata(), expected_rows.plot_x)
                close(line.get_ydata(), expected_rows.ratio)
            assert sum(len(line.get_xdata()) for line in points) == len(rows)
            connectors = [line for line in timeline.lines
                          if line.get_color() == color and line.get_linestyle() in {":", "-"}]
            assert len(connectors) == len(rows) - 1
            for index, connector in enumerate(connectors):
                segment = rows.iloc[index:index + 2]
                close(connector.get_xdata(), segment.plot_x)
                close(connector.get_ydata(), segment.ratio)
                assert connector.get_linestyle() == (":" if segment.approximate.any() else "-")
        assert timeline.get_ylabel() == "Galaxy/direct-code token ratio"
        labels = {text.get_text() for text in timeline.texts if text.get_text()}
        assert {"~20x", "~8x", "5.48x", "2.81x", "3.45x", "6.29x", "3.30x", "2.42x", "1.53x",
                "Primary experiments", "Direct code (1x)"} == labels
        assert "DeepSeek V4 Pro 3.30x" in builder.STAGES_LEGEND and "dotted links" in builder.STAGES_LEGEND
        legends = (SUPP / "figure_legends.md").read_text(encoding="utf8")
        assert "# Supplementary Fig. 2 |" in legends and builder.STAGES_LEGEND in legends
        assert "# Supplementary Fig. 3 |" in legends
    finally:
        builder.plt.close(plate.fig)
    replicates = read(SF / "figS3_replicates/source_data.csv")
    assert set(replicates.benchmark) == {"BixBench-Verified-50", "CompBioBench", "WorkflowBench"}
    assert replicates.groupby(["benchmark", "model", "condition"]).size().eq(3).all()


def compare_sheet(sheet, frame):
    values = list(sheet.values)
    assert values[0] == tuple(frame.columns), sheet.title
    assert len(values) == len(frame) + 1, sheet.title
    exported = pd.DataFrame(values[1:], columns=values[0])
    for column in frame:
        if pd.api.types.is_numeric_dtype(frame[column]):
            close(pd.to_numeric(exported[column]).astype(float), frame[column].astype(float))
        else:
            assert exported[column].fillna("").astype(str).tolist() == frame[column].fillna("").astype(str).tolist(), (sheet.title, column)


def test_workbooks():
    mapping = {
        "supplementary_table_1.xlsx": {"page_statements": "supplementary_table_1_workflow_evidence.csv", "run_coverage": "supplementary_table_1_run_coverage.csv", "output_symptoms": "supplementary_table_1_output_symptoms.csv"},
        "supplementary_table_2.xlsx": {"all_traced": "supplementary_table_2_bixbench_audit.csv", "unresolved": "supplementary_table_2_unresolved.csv"},
        "worked_history_evidence.xlsx": {"attempt_comparison": "worked_attempt_comparison.csv", "header_check": "worked_header_history_evidence.csv", "gene_count_reported": "worked_gene_count_evidence.csv"},
    }
    books = sorted([*MAIN.rglob("*.xlsx"), *SUPP.glob("*.xlsx"), *SF.rglob("*.xlsx")])
    assert len(books) == 9
    for path in books:
        book = load_workbook(path, read_only=True, data_only=False)
        for sheet in book:
            assert all(cell.data_type != "f" for row in sheet for cell in row), (path, sheet.title)
            if MAIN in path.parents:
                compare_sheet(sheet, read(path.parent / f"{sheet.title}.csv"))
            elif path.name in mapping and sheet.title in mapping[path.name]:
                compare_sheet(sheet, read(SUPP / mapping[path.name][sheet.title]))
            elif sheet.title in {"measurements", "leave_one_task_out", "development_stages", "replicate_scores"}:
                compare_sheet(sheet, read(path.parent / "source_data.csv"))
            elif sheet.title == "classified":
                audit = read(SUPP / "supplementary_table_2_bixbench_audit.csv")
                compare_sheet(sheet, audit[audit.classification_status.eq("classified")])
        book.close()


def test_packaging_metadata():
    for name, identity in [("fig1_performance", "Figure 1"), ("fig2_interface", "Figure 2")]:
        directory = MAIN / name / "dataset"
        metadata = read(directory / "read_me.csv").set_index("field").value.to_dict()
        assert metadata["figure"].startswith(identity)
        assert metadata["endpoints"] and metadata["units"] and metadata["uncertainty"]
        for field in ["legend", "source_data", "source_fingerprints"]:
            assert (directory / metadata[field]).is_file(), (name, field)
        book = load_workbook(directory / f"{name}_source_data.xlsx", read_only=True)
        assert book.sheetnames[0] == "read_me"
        book.close()
    book = load_workbook(SUPP / "Supplementary_Tables.xlsx", read_only=True, data_only=False)
    index = pd.DataFrame(list(book["index"].values)[1:], columns=list(book["index"].values)[0])
    assert index.sheet.is_unique
    assert set(index.sheet) == set(book.sheetnames) - {"index"}
    assert index[["purpose", "units", "source_workbook", "source_sheet"]].notna().all().all()
    assert set(index.source_workbook) == {"supplementary_table_1.xlsx", "supplementary_table_2.xlsx", "worked_history_evidence.xlsx"}
    for filename in index.source_workbook.unique():
        source = load_workbook(SUPP / filename, read_only=True)
        assert set(index.loc[index.source_workbook.eq(filename), "source_sheet"]) == set(source.sheetnames)
        source.close()
    for row in index.itertuples():
        source = load_workbook(SUPP / row.source_workbook, read_only=True, data_only=False)
        values = list(source[row.source_sheet].values)
        compare_sheet(book[row.sheet], pd.DataFrame(values[1:], columns=values[0]))
        source.close()
    book.close()
    text = (SUPP / "README.md").read_text(encoding="utf8")
    assert "Supplementary_Tables.xlsx" in text and "author review" in text


def test_artwork():
    paths = sorted([*MAIN.rglob("*.pdf"), *SF.rglob("*.pdf"), SUPP / "supplementary_information.pdf"])
    assert len(paths) == 6
    pages_checked = 0
    for path in paths:
        with pymupdf.open(path) as doc:
            assert len(doc) == (6 if path.name == "supplementary_information.pdf" else 1)
            for page_number, page in enumerate(doc):
                pages_checked += 1
                assert abs(page.rect.width * 25.4 / 72 - 180) < .001
                assert page.rect.height * 25.4 / 72 <= 247
                assert page.get_fonts() and not page.get_images()
                assert all(doc.extract_font(font[0])[3] for font in page.get_fonts())
                spans = [span for block in page.get_text("dict")["blocks"] if "lines" in block
                         for line in block["lines"] for span in line["spans"] if span["text"].strip()]
                for index, span in enumerate(spans):
                    bounds = pymupdf.Rect(span["bbox"])
                    assert page.rect.contains(bounds), (path.name, page_number, span["text"], bounds)
                    assert span["size"] >= 5, (path.name, span)
                    if MAIN in path.parents:
                        assert span["size"] <= 8.01
                    for second in spans[index + 1:]:
                        overlap = bounds & pymupdf.Rect(second["bbox"])
                        assert overlap.width <= 1 or overlap.height <= 2, (path.name, page_number, span["text"], second["text"])
    for directory in [MAIN / "fig1_performance/output", MAIN / "fig2_interface/output", SF / "figS1_tokens", SF / "figS2_token_development", SF / "figS3_replicates"]:
        for path in directory.glob("*.svg"):
            root = ElementTree.parse(path).getroot()
            assert root.findall(".//{http://www.w3.org/2000/svg}text")
            assert not root.findall(".//{http://www.w3.org/2000/svg}image")
            with Image.open(path.with_suffix(".png")) as image:
                assert image.info["dpi"][0] >= 449 and image.width >= 180 / 25.4 * 300
    assert pages_checked == 11


def test_independent_ground_truth(data):
    annotation = json.loads((SOURCES / "hg38_gencode_v49.json").read_text())
    sequence = json.loads((SOURCES / "hg38_promoter_sequence.json").read_text())
    transcript, = [entry for entry in annotation["wgEncodeGencodeCompV49"]
                   if entry["name"].split(".")[0] == "ENST00000269305"]
    assert transcript["strand"] == "-" and transcript["chrom"] == sequence["chrom"] == "chr17"
    start, end = transcript["txEnd"] - 99, transcript["txEnd"] + 500
    assert (sequence["start"] + 1, sequence["end"]) == (start, end)
    dna = sequence["dna"].upper()
    gc_count = dna.count("G") + dna.count("C")
    comp = json.loads((sd.SITE / "compbiobench/data/paper_results.json").read_text())
    assert comp["items"]["compute-gccontent-promoter-q1"]["reference"] == f"17;{start};{end};-;{len(dna)};{gc_count};{gc_count / len(dna):.2f}"
    columns = ["gene", "base_mean", "log2_fold_change", "se", "wald_stat", "p", "adjusted_p"]
    significant = [set(pd.read_csv(SOURCES / f"wf002_{kind}_deseq2.tsv", sep="\t", names=columns)
                       .query("adjusted_p < .05").gene) for kind in ["run", "reference"]]
    expected = json.loads((ROOT / "data/outline_verification/verification.json").read_text())["independent_spot_checks"]
    assert len(significant[0]) == expected["run_significant_genes"]
    assert len(significant[1]) == expected["reference_significant_genes"]
    assert len(significant[0] & significant[1]) == expected["shared_significant_genes"]
    bix = json.loads((sd.SITE / "bixbench/data/results.json").read_text())
    task = next(item for item in bix["items"] if item["item_id"] == "bix-45-q1")
    accepted = list(map(float, task["accepted_answers"]))
    runs = data[data.benchmark.eq("BixBench") & data.task.eq("bix-45-q1")]
    assert len(runs) == expected["phykit_answers_regraded"]
    assert runs.answer.map(lambda answer: any(abs(float(answer) - value) <= .05 * value for value in accepted)).eq(runs.status.eq("pass")).all()


def test_registry():
    registry = read(ROOT / "figures/figures.csv")
    assert registry.figure_id.is_unique
    entries = registry[registry.figure_id.str.startswith("agent_workbench_")]
    assert len(entries) == 5
    assert entries.kind.value_counts().to_dict() == {"main": 2, "supplementary": 3}
    for row in entries.itertuples():
        assert (ROOT / row.script).is_file() and (ROOT / row.source_data).is_file()


def numerical_hashes():
    return {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for folder in [MAIN, SUPP, SF] for path in folder.rglob("*.csv")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args()
    if args.rebuild:
        before = numerical_hashes()
        for name in ["build_agent_workbench_figures.py", "build_agent_workbench_supplement.py"]:
            subprocess.run([sys.executable, str(ROOT / "analysis" / name)], check=True, cwd=ROOT)
        assert before == numerical_hashes(), "Numerical CSV exports changed during rebuild"
        print(f"PASS: deterministic rebuild ({len(before)} CSV files)")
    data, official, usage, _ = records()
    workflow, outputs = raw_workflow()
    tests = [
        (test_scores_and_intervals, (data, official, workflow)),
        (test_imaging_and_repeats, (data, outputs)),
        (test_token_measurements, (usage, workflow)),
        (test_audit_evidence, ()), (test_accuracy_vintages, (data, usage)),
        (test_fingerprints, ()), (test_reference_plot_contract, ()), (test_workbooks, ()), (test_packaging_metadata, ()), (test_artwork, ()),
        (test_independent_ground_truth, (data,)), (test_registry, ()),
    ]
    for test, arguments in tests:
        test(*arguments)
        print(f"PASS: {test.__name__}")
    print(f"PASS: {len(tests)} focused checks; 11 PDF pages including 3 repeated supplement plates")
    print("Limits: automated checks are not visual sign-off; reported causal audit labels are not independently adjudicated.")


if __name__ == "__main__":
    main()
