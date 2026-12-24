# Galaxy plugin (Supplementary Fig. 4)

Supplementary Fig. 4 shows the plugin's interactive cards in a chat: a run-status card (a), a history card (b)
and a dataset card (c). The frames come from the public demonstration video "Install and run a first analysis"
in the [galaxy-hosted-plugin README](https://github.com/galaxyproject/galaxy-hosted-plugin#install-and-run-a-first-analysis),
in which Claude runs a yeast RNA-seq analysis on usegalaxy.org.

- `scripts/extract_frames.ps1` extracts frames from a video with the Windows media API (no external decoder).
- `scripts/crop_cards.py` crops the three cards and writes `cards/provenance.json` (video asset, SHA-256, frame
  times and crop boxes).
- `cards/` holds the crops used by the figure (committed).
- `output/` holds Supplementary Fig. 4 as PDF, SVG and 450 dpi PNG, written by
  `analysis/build_agent_workbench_supplement.py`, which checks the crops against `cards/provenance.json`.
- `videos/` and `frames/` hold the three demonstration videos and the extracted frames. Both are git-ignored.

## Rebuild

1. Download the video from the README into `videos/first_analysis.mp4`. GitHub serves README videos through a
   short-lived signed link in the rendered README. The expected SHA-256 is in `cards/provenance.json`.
2. From the repository root:

```sh
powershell -File figures/galaxy_plugin/scripts/extract_frames.ps1 -Video figures/galaxy_plugin/videos/first_analysis.mp4 -OutDir figures/galaxy_plugin/frames -Times "97,99,101" -Width 2560
python figures/galaxy_plugin/scripts/crop_cards.py
python analysis/build_agent_workbench_supplement.py
```

The frames were inspected for personal data before cropping. None is visible: no names, e-mail addresses or
keys. The benchmark runs did not use the plugin.

Frames extracted and figure built with Claude Code, model `claude-opus-5-5`.
