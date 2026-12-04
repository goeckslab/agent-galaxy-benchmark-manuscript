"""Extract the original embedded chart PNGs, without rendering or changing the deck.

Run from any directory. The large local PPTX is not required for figure rebuilds
and must not be committed. Fail closed if its identity or slide mapping changes.
"""
from __future__ import annotations

import hashlib
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DECK = ROOT / "figures/_template/BioDataClub_2026.pptx"
DECK_SHA256 = "885ec46ba7991d3e4d7a016be79b8e99d21b709530809b536b3d884ce240c44f"
REFERENCES = {
    15: ("image28.png", "fe6b077fd2192b9730dd6490927c155cc0857038c1878ab4370471e166ca203d"),
    20: ("image32.png", "3d848bc61cbff0798ab8ba609c7e84f39d05cc2e05b51f57cd7872d062c5ce24"),
}


def main():
    assert hashlib.sha256(DECK.read_bytes()).hexdigest() == DECK_SHA256, "Unexpected reference deck"
    folder = ROOT / "figures/agent_workbench/design_reference"
    folder.mkdir(parents=True, exist_ok=True)
    with ZipFile(DECK) as archive:
        for slide, (filename, expected) in REFERENCES.items():
            relationships = ElementTree.fromstring(archive.read(f"ppt/slides/_rels/slide{slide}.xml.rels"))
            assert any(entry.attrib["Type"].endswith("/image") and
                       PurePosixPath(entry.attrib["Target"]).name == filename for entry in relationships)
            payload = archive.read(f"ppt/media/{filename}")
            assert hashlib.sha256(payload).hexdigest() == expected
            (folder / f"slide{slide}.png").write_bytes(payload)
            print(f"PASS: slide {slide} -> {filename}, byte-exact PNG")
    assert hashlib.sha256(DECK.read_bytes()).hexdigest() == DECK_SHA256


if __name__ == "__main__":
    main()
