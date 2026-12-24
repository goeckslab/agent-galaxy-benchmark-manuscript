# Main-figure design references

These are the original embedded chart PNGs, not screenshots or renders of the complete slides, extracted unchanged from the local `figures/_template/BioDataClub_2026.pptx`.
The original PPTX remains unchanged and must not be committed; it is not needed to rebuild the publication figures.
Its SHA-256 is `885ec46ba7991d3e4d7a016be79b8e99d21b709530809b536b3d884ce240c44f`.

| Slide | Embedded graphic | Publication mapping | SHA-256 (raw bytes) |
| --- | --- | --- | --- |
| 15 | `ppt/media/image28.png` -> `slide15.png` | Figure 2c: horizontal accuracy ranges, benchmark/condition rows, filled single circle, open majority triangle, open correct-once square, direct values, 50-100 axis | `fe6b077fd2192b9730dd6490927c155cc0857038c1878ab4370471e166ca203d` |
| 20 | `ppt/media/image32.png` -> `slide20.png` | Figure 2d: five-category log-y timeline, model colors/markers, shaded MCP band and 1x baseline | `3d848bc61cbff0798ab8ba609c7e84f39d05cc2e05b51f57cd7872d062c5ce24` |

Re-extract with `python analysis/extract_agent_workbench_references.py` when the original local deck is available.
The script checks the deck digest, slide-to-image relationships and output digests, and never modifies the deck.
The main `inputs.csv` fingerprints both extracted PNGs as raw bytes, this mapping and the extraction script.
The pre-existing `slide14.png` is not used by this redesign and is left untouched.

The graphics guide design, not numerical ground truth.
Figure 2c uses frozen reconstructed-key CompBioBench diagnostics, explicitly not official points; BixBench and WorkflowBench retain their verified endpoints and weighting.
Figure 2d replaces the stale DeepSeek slide ratio with the frozen 3.30x value, distinguishes approximate author-reported ~20x/~8x from reproduced measurements, and adds the measured 5.48x prompt-and-skills rerun without inventing stages.
Condition is encoded by row and dark/light blue in Figure 2c; shape encodes the correctness diagnostic, not condition.
Figure 1 uses dark/light blue plus circle/square condition keys; Figure 2b uses dark/light for knowledge/execution categories, keyed separately.
Supplement colors are unchanged and have their own documented condition semantics.

The current tool image reader returns placeholders, so this redesign's visual fidelity is not independently signed off.
