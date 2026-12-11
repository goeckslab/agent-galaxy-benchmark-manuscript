"""Regenerate the two aligned main figures and verify their source data."""
import runpy
import sys
from pathlib import Path
root = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(root / "analysis"))
runpy.run_path(str(root / "analysis/build_agent_workbench_figures.py"), run_name="__main__")
