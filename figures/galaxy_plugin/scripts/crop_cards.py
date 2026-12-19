"""Crop the Galaxy plugin's interactive cards from frames of its public demonstration video.

Supplementary Fig. 4 shows three cards from the video "Install and run a first analysis" in the
galaxyproject/galaxy-hosted-plugin README. Videos and frames are git-ignored (figures/galaxy_plugin/videos/
and frames/); the crops in cards/ are committed.

1. Download the video from the README into figures/galaxy_plugin/videos/first_analysis.mp4 (GitHub serves it
   through a short-lived signed link in the rendered README).
2. Extract frames at 97, 99 and 101 s, 2560 px wide, with the Windows media API:
   powershell -File figures/galaxy_plugin/scripts/extract_frames.ps1 -Video figures/galaxy_plugin/videos/first_analysis.mp4 -OutDir figures/galaxy_plugin/frames -Times "97,99,101" -Width 2560
3. Run: python figures/galaxy_plugin/scripts/crop_cards.py

The crops and their provenance are written to figures/galaxy_plugin/cards/, which
analysis/build_agent_workbench_supplement.py reads and checks.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

PLUGIN = Path(__file__).resolve().parents[1]
OUT = PLUGIN / "cards"
VIDEO = {
    "title": "Install and run a first analysis",
    "readme": "https://github.com/galaxyproject/galaxy-hosted-plugin#install-and-run-a-first-analysis",
    "asset": "https://github.com/user-attachments/assets/73e3d7d0-0d66-4c52-be39-4d5b3fd44571",
    "duration_s": 118.3,
    "retrieved": "2026-12-17",
}
# (output name, frame time in s, crop box left, top, right, bottom in a 2560 x 1440 frame, what the card shows)
CARDS = [
    ("run_status_card", 97, (952, 145, 2248, 822), "Run-status card for a DESeq2 job on usegalaxy.org"),
    ("history_card", 99, (933, 160, 2268, 1038), "History card for 'Yeast RNA-seq: from counts to plots'"),
    ("dataset_card", 101, (933, 222, 2268, 1250), "Dataset card showing 'Volcano Plot on dataset 6: PDF'"),
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(video: Path, frames: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    records = []
    for name, seconds, box, content in CARDS:
        frame = frames / f"{video.stem}_{seconds:05.1f}s.jpg".replace(".", ",", 1)
        if not frame.is_file():
            frame = frames / f"{video.stem}_{seconds:05.1f}s.jpg"
        with Image.open(frame) as image:
            assert image.size == (2560, 1440), image.size
            crop = image.convert("RGB").crop(box)
        target = OUT / f"{name}.png"
        crop.save(target, optimize=True)
        records.append(dict(file=target.name, frame_time_s=seconds, crop_box_px=list(box), frame_size_px=[2560, 1440],
                            content=content, sha256=sha256(target)))
    provenance = dict(video={**VIDEO, "sha256": sha256(video)}, cards=records,
                      extraction="Windows.Media.Editing.MediaComposition.GetThumbnailAsync, nearest frame, 2560 px wide "
                                 "(figures/galaxy_plugin/scripts/extract_frames.ps1)",
                      checked="Inspected by eye for personal data: none visible (no names, e-mail addresses or keys).")
    (OUT / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf8")
    print(json.dumps(provenance, indent=2))


if __name__ == "__main__":
    arguments = [Path(value) for value in sys.argv[1:]]
    main(*(arguments or [PLUGIN / "videos/first_analysis.mp4", PLUGIN / "frames"]))
