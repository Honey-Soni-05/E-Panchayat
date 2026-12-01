# -*- coding: utf-8 -*-
"""Figure 3: the life of a development work, from a resident's request to the
asset it leaves behind. Stages, the money entries that move them, and the two
points at which a human must decide. No dash punctuation in any label."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Polygon

OUT = os.path.dirname(os.path.abspath(__file__))
plt.rcParams["font.family"] = "DejaVu Sans"

NAVY, LIGHT, GREY, DARK = "#1f3a5f", "#eaf1f8", "#5a5a5a", "#1a1a1a"
MONEY, MONEY_E = "#f3efe2", "#8a6d1e"
HUMAN, HUMAN_E = "#fdf1e6", "#8a5a1e"
CITIZEN, CITIZEN_E = "#e8f1e8", "#3d6b3d"
ASSET, ASSET_E = "#f6e3e3", "#8a2b2b"


def box(ax, x, y, w, h, text, fc=LIGHT, ec=NAVY, fs=8.6, weight="normal"):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0.02,rounding_size=0.05",
                                linewidth=1.25, edgecolor=ec, facecolor=fc, zorder=3))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=fs, color=DARK, zorder=4, weight=weight)


def arr(ax, p1, p2, color=GREY, lw=1.25):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=13,
                                 color=color, linewidth=lw, zorder=2,
                                 shrinkA=0, shrinkB=0))


fig, ax = plt.subplots(figsize=(6.5, 6.55))
ax.set_xlim(0, 10)
ax.set_ylim(1.55, 14.45)
ax.axis("off")

CX = 3.5          # main lifecycle column
RX = 7.75         # annotation column
BW, BH = 4.0, 0.66
GAP = 0.46

stages = [
    ("Resident request\n(“twenty more streetlights”)", CITIZEN, CITIZEN_E,
     "classifier marks it a\ndevelopment request and\nreads the quantity"),
    ("proposed", LIGHT, NAVY, "related complaints grouped;\npriority rises with the number\nof residents, never the caste\nor income of them"),
    ("verified", HUMAN, HUMAN_E, "officer confirms on the\nground. A decision, with a\nreason where it closes a door"),
    ("approved", HUMAN, HUMAN_E, "Panchayat decides. May cite a\nGram Sabha resolution"),
    ("budget_requested", MONEY, MONEY_E, "entering the estimate and the\namount asked for is itself\nthe step"),
    ("budget_approved", MONEY, MONEY_E, "sanctioned amount recorded\nagainst a funding source"),
    ("funds_received", MONEY, MONEY_E, "an officer recording that the\nmoney arrived, not this system\nmoving it"),
    ("in_progress", LIGHT, NAVY, "units done and amounts spent\nrecorded as the work proceeds"),
    ("completed", LIGHT, NAVY, "physical and financial progress\ncompared; a gap between them\nis flagged for review"),
    ("Asset recorded\nand placed on the map", ASSET, ASSET_E,
     "future complaints attach to\nthe asset, giving it a\nmaintenance history"),
]

y = 14.3
positions = []
for i, (label, fc, ec, note) in enumerate(stages):
    h = BH + (0.22 if i in (0, 9) else 0)
    weight = "bold" if i in (0, 9) else "normal"
    box(ax, CX - BW / 2, y - h, BW, h, label, fc=fc, ec=ec,
        fs=8.8 if i in (0, 9) else 8.6, weight=weight)
    positions.append((y - h / 2, y - h))
    ax.text(RX, y - h / 2, note, ha="left", va="center", fontsize=9.4,
            color=GREY, style="italic", zorder=4)
    if i < len(stages) - 1:
        arr(ax, (CX, y - h), (CX, y - h - GAP))
    y = y - h - GAP

# Legend
lx, ly = 0.15, 2.42
for i, (lbl, fc, ec) in enumerate([
        ("resident", CITIZEN, CITIZEN_E), ("officer decision", HUMAN, HUMAN_E),
        ("money entry", MONEY, MONEY_E), ("system state", LIGHT, NAVY),
        ("asset", ASSET, ASSET_E)]):
    ax.add_patch(FancyBboxPatch((lx + i * 1.95, ly), 0.3, 0.22,
                                boxstyle="round,pad=0.01,rounding_size=0.03",
                                linewidth=1.0, edgecolor=ec, facecolor=fc, zorder=3))
    ax.text(lx + i * 1.95 + 0.38, ly + 0.11, lbl, fontsize=8.6, va="center", color=DARK)

ax.text(5.0, 1.95,
        "Stages cannot be skipped: a work cannot start before its funds are recorded as received,\n"
        "and spending cannot be entered against a work that has not started.",
        ha="center", va="center", fontsize=8.6, color=GREY, style="italic")

plt.tight_layout()
plt.savefig(OUT + "/fig3_works.png", dpi=300, bbox_inches="tight", facecolor="white")
plt.close()
print("fig3 done")

from PIL import Image
im = Image.open(OUT + "/fig3_works.png")
print("size", im.size, "aspect", round(im.size[1] / im.size[0], 4))
