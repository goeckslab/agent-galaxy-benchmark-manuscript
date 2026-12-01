# Agent workbench main figures

Separate figure package aligned with `manuscript/manual_outline.md`; the historical benchmark-results package is not modified.

- [Figure 1](fig1_performance/output/fig1_performance.pdf): workbench, design and performance ([legend](fig1_performance/legend.md)).
- [Figure 2](fig2_interface/output/fig2_interface.pdf): imaging, failure classification, repeated attempts and development ([legend](fig2_interface/legend.md)).
- Each figure includes PDF, editable-text SVG and 450-dpi PNG at 180-mm width, plus an independently rendered PDF preview, CSV source tables and a figure-specific Excel workbook.
- `inputs.csv` fingerprints every frozen or derived numerical source and relevant builder/loader, plus the byte-exact extracted design-reference images. `verification.json` records executed numerical and artwork checks.
- [Design reference mapping](design_reference/README.md): slide 15 supplies Figure 2c geometry/encoding; slide 20 supplies Figure 2d geometry/model styles. Extract images with `python analysis/extract_agent_workbench_references.py` when the original local deck is available; rebuilding the figures only needs the extracted images. The large original PPTX is unchanged and is not a deliverable.
- Main condition plots use dark/light blue; Figure 2b instead uses dark/light for failure categories, explicitly keyed on the plot. Supplement colors remain unchanged and encode their own documented condition semantics.

## Rebuild

From the repository root, run `python analysis/build_agent_workbench_figures.py` (or either figure's `code/make_figure.py`). Requires repository Python packages plus numpy, openpyxl, beautifulsoup4 and pymupdf. Re-running creates only this package. To rerun the upstream numerical and ground-truth spot checks separately, use `python analysis/verify_outline_claims.py`; that command updates `data/outline_verification/`, not the historical figures.

## Interpretation limits

WorkflowBench is the multi-step `iwc/long-chain` cohort. Score intervals are recomputed from condition scores; existing paired-difference intervals are not reused as score error bars. Official CompBioBench scores have no paired intervals. Equal-task WorkflowBench weighting is used throughout. The audit includes 45 classified and four unresolved cases. Majority/oracle correctness uses ground truth, not deployable consensus. Token-development accuracy is stage-specific and historically scored, not harmonized to current reviewed labels; compact-reply accuracy is unavailable. Historical Sol MCP 136/150 is transcribed and differs from the currently frozen raw count of 135. See the complete legends and source workbook for these distinctions. No statistical equivalence or controlled optimization ablation is claimed.

## Build and review status

The current redesign session requested both reference images and rendered outputs through the image reader, which returned image placeholders rather than visible artwork. Reference provenance is verified byte-for-byte against the local deck and artwork is checked automatically; visual fidelity and final publication review remain unverified. Earlier package review is not sign-off on this redesign. Final author review and supplementary versus Extended Data placement remain pending.

The historical manuscript build was attempted with Quarto 1.1.189 and fails at `manuscript/figure-formats.lua:4` because `quarto.doc.is_format` is unavailable. Historical Quarto files and source metadata remain unchanged. The historical outline verifier also encounters a Windows integer-dtype assertion despite equal compared counts; the independent package validator repeats the relevant numerical and ground-truth checks. Run `python analysis/verify_agent_workbench_package.py --rebuild` for package validation. See the [supplement README](../../supplement/agent_workbench/README.md) for deliverables and evidence limits. This package does not establish manuscript build success or submission readiness.

Each figure workbook begins with a `read_me` sheet identifying the figure, endpoints, units, uncertainty, legend and source fingerprints; the same metadata is exported as CSV.

Generated using Cortex Code, model `openai-gpt-6-astra`.
