"""Regenerate the Brief Communication figures."""
import runpy
from pathlib import Path
root = Path(__file__).resolve().parents[4]
runpy.run_path(str(root / "analysis/build_brief_figures.py"), run_name="__main__")
