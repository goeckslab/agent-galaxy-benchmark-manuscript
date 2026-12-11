"""Shared artwork specification for the manuscript figures, at final publication size.

All dimensions are millimetres measured from the top left of the page; fonts are
points at 100% scale. Figures are built at their printed size (Nature Methods:
maximum width 180 mm) and never rescaled after drawing.
"""
import os
from io import BytesIO
from pathlib import Path

os.environ.setdefault("SOURCE_DATE_EPOCH", "1793145600")

import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
import matplotlib.pyplot as plt
import pandas as pd
from PIL import Image

MM = 25.4
WIDTH = 180

# Execution conditions (Okabe-Ito blue and vermilion; colour-vision-deficiency safe).
G = "#0072B2"
C = "#D55E00"
INK = "#222222"
MUTED = "#555555"
NEUTRAL = "#8A8A8A"
GRID = "#D9D9D9"
PALE = "#E8F2F8"
CONDITION_MARKERS = ("o", "s")  # Galaxy circle, direct code square

# Error categories (Figure 2b) and correct-attempt counts (Figure 2c) use their own scales.
KNOWLEDGE = "#A6A6A6"
EXECUTION = "#9B83B4"
ATTEMPTS = ["#ECECEC", "#C6DBEF", "#6BAED6", "#08519C"]

# Model identity (interface-development figure only).
MODEL_STYLES = {"GPT-5.5": ("#0072B2", "o"), "GPT-5.6 Sol": ("#D55E00", "s"),
                "GPT-5.6 Luna": ("#009E73", "^"), "DeepSeek V4 Pro": ("#CC79A7", "D")}
MODELS = list(MODEL_STYLES)
BENCH = ["BixBench", "CompBioBench", "IWC"]

# Font sizes (pt) and line widths (pt).
PANEL = 8
HEADING = 7
LABEL = 6.5
TICK = 6
NOTE = 5.5
LW_AXIS = .6
LW_ERROR = .7
LW_LINK = .6
LW_ARROW = .7
LW_OUTLINE = .6
LW_REFERENCE = .6
LW_SEPARATOR = .35

faces = {entry.name for entry in font_manager.fontManager.ttflist}
font = next((name for name in ("Arial", "Helvetica", "Liberation Sans") if name in faces), None)
# Refuse silent substitution: Liberation Sans is metric-compatible with Arial and used only where Arial is absent.
if font is None:
    raise RuntimeError("Arial, Helvetica or Liberation Sans is required for publication artwork")
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": [font], "font.size": TICK,
    "text.color": INK, "axes.labelcolor": INK, "axes.labelsize": LABEL, "axes.labelweight": "normal",
    "axes.titlesize": HEADING, "axes.titleweight": "normal", "axes.edgecolor": INK, "axes.linewidth": LW_AXIS,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": False, "axes.unicode_minus": True,
    "axes.facecolor": "white", "figure.facecolor": "white",
    "xtick.color": INK, "ytick.color": INK, "xtick.labelsize": TICK, "ytick.labelsize": TICK,
    "xtick.major.width": LW_AXIS, "ytick.major.width": LW_AXIS, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
    "xtick.minor.size": 0, "ytick.minor.size": 0, "xtick.major.pad": 2, "ytick.major.pad": 2,
    "legend.frameon": False, "legend.fontsize": TICK, "lines.linewidth": LW_LINK, "lines.markersize": 4,
    "lines.solid_capstyle": "round", "hatch.linewidth": .5,
    "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none", "svg.hashsalt": "galaxy-december-2026",
    "savefig.facecolor": "white", "savefig.transparent": False, "savefig.dpi": 450, "figure.dpi": 150,
})


def data(script, filename="source_data.csv"):
    return pd.read_csv(Path(script).resolve().parents[1] / "dataset" / filename)


def mm_to_inches(width_mm, height_mm):
    return width_mm / MM, height_mm / MM


class Plate:
    """Lay out panels in millimetres measured from the top left of the final page."""
    def __init__(self, height, width=WIDTH):
        self.height = height
        self.width = width
        self.fig = plt.figure(figsize=mm_to_inches(width, height))

    def axes(self, left, top, width, height):
        return self.fig.add_axes([left / self.width, 1 - (top + height) / self.height,
                                  width / self.width, height / self.height])

    def text(self, x, y, label, **kwargs):
        options = {"va": "center", "fontsize": TICK, **kwargs}
        return self.fig.text(x / self.width, 1 - y / self.height, label, **options)

    def panel(self, x, y, letter, heading=None):
        """Panel label (8 pt bold lowercase) with an optional 7 pt sentence-case heading at a fixed offset."""
        if letter:
            self.text(x, y, letter, fontsize=PANEL, weight="bold", va="baseline")
        if heading:
            self.text(x + 4.2 if letter else x, y, heading, fontsize=HEADING, va="baseline")

    # Backwards-compatible name.
    heading = panel

    def line(self, x1, y1, x2, y2, color=GRID, lw=LW_SEPARATOR, style="-"):
        self.fig.add_artist(Line2D([x1 / self.width, x2 / self.width],
                            [1 - y1 / self.height, 1 - y2 / self.height],
                            transform=self.fig.transFigure, color=color, linewidth=lw, linestyle=style))

    def mark(self, x, y, marker, edge, face, size=3.6):
        self.fig.add_artist(Line2D([x / self.width], [1 - y / self.height], marker=marker,
                                   markersize=size, markeredgecolor=edge, markerfacecolor=face,
                                   markeredgewidth=.8, linestyle="none", transform=self.fig.transFigure))

    def box(self, x, y, w, h, color=PALE, edge="none", lw=LW_OUTLINE, round_mm=0):
        if round_mm:
            patch = FancyBboxPatch((x / self.width, 1 - (y + h) / self.height), w / self.width, h / self.height,
                                   boxstyle=f"round,pad=0,rounding_size={round_mm / self.width}",
                                   transform=self.fig.transFigure, facecolor=color, edgecolor=edge, linewidth=lw, zorder=0)
        else:
            patch = Rectangle((x / self.width, 1 - (y + h) / self.height), w / self.width, h / self.height,
                              transform=self.fig.transFigure, facecolor=color, edgecolor=edge, linewidth=lw, zorder=0)
        self.fig.add_artist(patch)
        return patch

    def arrow(self, x1, y1, x2, y2, both=False, dashed=False, color=MUTED, lw=LW_ARROW):
        self.fig.add_artist(FancyArrowPatch((x1 / self.width, 1 - y1 / self.height),
                            (x2 / self.width, 1 - y2 / self.height), transform=self.fig.transFigure,
                            arrowstyle="<|-|>" if both else "-|>", mutation_scale=5.5, linewidth=lw, color=color,
                            linestyle=(0, (2.5, 1.5)) if dashed else "-", shrinkA=0, shrinkB=0))

    def save(self, script):
        folder = Path(script).resolve().parents[1]
        out = folder / "output"
        out.mkdir(exist_ok=True)
        for extension in ("pdf", "svg"):
            path = out / f"{folder.name}.{extension}"
            self.fig.savefig(path, format=extension)
        # Convert the raster in memory so the deliverable is opened for writing only once.
        with BytesIO() as buffer:
            self.fig.savefig(buffer, dpi=450, format="png")
            buffer.seek(0)
            with Image.open(buffer) as img:
                img.convert("RGB").save(out / f"{folder.name}.png", dpi=(450, 450))
        plt.close(self.fig)


def clean_axis(ax, x=True, y=True):
    """Thin spines, no grid; hide the axis lines that a panel does not use."""
    ax.spines["left"].set_visible(y)
    ax.spines["bottom"].set_visible(x)
    if not y:
        ax.tick_params(axis="y", length=0)
    if not x:
        ax.tick_params(axis="x", length=0)
    ax.grid(False)


def xgrid(ax):
    ax.grid(axis="x", color=GRID, lw=LW_SEPARATOR)
    ax.set_axisbelow(True)
