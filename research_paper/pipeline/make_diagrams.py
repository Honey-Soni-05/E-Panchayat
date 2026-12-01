# -*- coding: utf-8 -*-
"""Figures 1 and 2, drawn with plain matplotlib primitives so the output is
reproducible from this file alone. Labels avoid dash punctuation, in keeping
with the house rules applied to the prose."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon, Circle, FancyArrowPatch

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
plt.rcParams["font.family"] = "DejaVu Sans"

NAVY, LIGHT, GREY, DARK, ACCENT, WHITE = (
    "#1f3a5f", "#eaf1f8", "#5a5a5a", "#1a1a1a", "#8a2b2b", "#ffffff")


def box(ax, xy, w, h, text, fc=LIGHT, ec=NAVY, fs=9.3, weight="normal", lw=1.3, zorder=3):
    x, y = xy
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0.02,rounding_size=0.06",
                                linewidth=lw, edgecolor=ec, facecolor=fc, zorder=zorder))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=fs, color=DARK, weight=weight, zorder=zorder + 1)


def diamond(ax, center, w, h, text, fs=9.3):
    x, y = center
    ax.add_patch(Polygon([(x, y + h / 2), (x + w / 2, y), (x, y - h / 2), (x - w / 2, y)],
                         closed=True, facecolor="#fdf1e6", edgecolor="#8a5a1e",
                         linewidth=1.3, zorder=3))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, color=DARK, zorder=4)


def arrow(ax, p1, p2, label=None, color=GREY, lw=1.3, label_off=(0.08, 0.05)):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=13,
                                 color=color, linewidth=lw, zorder=2,
                                 shrinkA=0, shrinkB=0))
    if label:
        ax.text((p1[0] + p2[0]) / 2 + label_off[0], (p1[1] + p2[1]) / 2 + label_off[1],
                label, fontsize=9.5, color=color, ha="left", va="center",
                style="italic", zorder=5)


# ── Figure 1: layered architecture ──────────────────────────────────────────
fig, ax = plt.subplots(figsize=(6.6, 6.25))
ax.set_xlim(0, 10); ax.set_ylim(2.85, 12.65); ax.axis("off")

# Cloud deployment band: everything below it runs on hosted infrastructure.
box(ax, (0.35, 11.95), 9.3, 0.62,
    "CLOUD DEPLOYMENT:  client and API on Render,  PostgreSQL managed by Supabase",
    fc="#eef3fa", ec="#6b7f99", fs=7.9, weight="bold")

box(ax, (0.6, 10.75), 8.8, 1.0,
    "Client Layer  (static site on Render)\nReact + TypeScript + Vite + Tailwind CSS\n21 screens, bilingual English and Marathi",
    fc="#dfeaf6", fs=9.0, weight="bold")
arrow(ax, (5.0, 10.75), (5.0, 10.35), label="HTTPS, JWT bearer token")

box(ax, (0.6, 9.35), 8.8, 1.0,
    "API Layer  (container on Render):  FastAPI REST, 71 endpoints\nRole-based access control with per-village scoping on every query",
    fc="#c9def0", fs=8.8, weight="bold")
arrow(ax, (5.0, 9.35), (5.0, 8.90))

services = ["Eligibility\nEngine\n(rule-based)", "Retrieval and\nGraph Service", "Grievance\nClassifier\n(keyword rules)",
            "Scheme and\nTranscript\nReaders", "Audit\nMiddleware"]
sx, sy, sw, sh, gap = 0.55, 6.55, 1.66, 2.1, 0.12
for i, s in enumerate(services):
    box(ax, (sx + i * (sw + gap), sy), sw, sh, s, fs=8.0)
box(ax, (0.35, 6.25), 9.3, 2.65, "", fc="none", ec="#9aa7b5", lw=1.0, fs=1)
ax.text(0.55, 8.72, "Service / Business-Logic Layer", fontsize=8.6, color=GREY, style="italic")
arrow(ax, (3.0, 6.25), (3.0, 5.95))

box(ax, (0.6, 5.05), 4.1, 0.9, "PostgreSQL\n(managed by Supabase)", fc="#dfeaf6", fs=8.6, weight="bold")

ax.plot([5.15, 5.15], [3.62, 6.28], linestyle=(0, (5, 3)), color=ACCENT, linewidth=1.6, zorder=2)
ax.text(5.30, 4.83, "privacy boundary", fontsize=7.8, color=ACCENT, style="italic",
        ha="left", va="center")
arrow(ax, (7.6, 6.25), (7.6, 5.95), color=ACCENT)
box(ax, (5.55, 5.05), 4.1, 0.9,
    "External model API (third-party cloud)\ngeneration and embeddings:\nvillage facts, and the question",
    fc="#f6e3e3", ec=ACCENT, fs=8.2, weight="bold")

box(ax, (0.6, 3.05), 9.1, 1.28,
    "Never transmitted: resident names, income, social category, BPL status, ration\n"
    "card, disability assessment, document contents, or any eligibility verdict naming\n"
    "a resident. Entitlement is decided locally by the rule engine, not by the model.\n"
    "The question itself does cross, so one describing a resident is not withheld.",
    fc="#fbf6ea", ec="#8a6d1e", fs=8.0)

plt.tight_layout()
plt.savefig(OUT_DIR + "/fig1_architecture.png", dpi=300, bbox_inches="tight", facecolor="white")
plt.close()
print("fig1 done")

# ── Figure 2: answering a query ─────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(6.6, 8.7))
ax.set_xlim(0, 10); ax.set_ylim(-2.3, 13.2); ax.axis("off")

CX, GAP = 4.7, 0.55
y = 12.75

ax.add_patch(Circle((CX, y), 0.20, facecolor=NAVY, edgecolor=NAVY, zorder=3))
ax.text(CX + 0.35, y, "A signed-in officer or citizen\nasks a question",
        ha="left", va="center", fontsize=9.6)

y -= 0.20 + GAP
arrow(ax, (CX, y + GAP), (CX, y + 0.35))
box(ax, (CX - 2.4, y - 0.35), 4.8, 0.7, "Resolve role and village scope", fs=10.0)

y -= 0.35 + GAP
arrow(ax, (CX, y + GAP), (CX, y - 0.6 + 1.25 / 2))
y -= 0.6
diamond(ax, (CX, y), 4.6, 1.25, "Question names\na resident?", fs=9.5)

arrow(ax, (CX + 2.3, y), (CX + 2.65, y), label="yes", label_off=(-0.55, 0.22))
box(ax, (CX + 2.65, y - 0.52), 2.55, 1.04, "Keyword search\nonly; nothing is\nsent anywhere",
    fc="#f6e3e3", ec=ACCENT, fs=8.7)

y -= 0.625 + GAP
arrow(ax, (CX, y + GAP), (CX, y + 0.35), label="no", label_off=(0.20, 0.0))
box(ax, (CX - 2.8, y - 0.35), 5.6, 0.7, "Retrieve candidate records\n(scoped before ranking)", fs=9.7)

y -= 0.35 + GAP
arrow(ax, (CX, y + GAP), (CX, y + 0.35))
box(ax, (CX - 3.0, y - 0.35), 6.0, 0.7, "Rank by meaning across linked records\n(the question itself is embedded externally)", fs=8.8)

y -= 0.35 + GAP
arrow(ax, (CX, y + GAP), (CX, y - 0.6 + 1.25 / 2))
y -= 0.6
diamond(ax, (CX, y), 4.6, 1.25, "Retrieved set names\none resident?", fs=9.5)

box_gap, box_w = 0.35, 2.55
bx = CX + 2.3 + box_gap
arrow(ax, (CX + 2.3, y), (bx, y), label="yes", label_off=(-0.55, 0.22))
box(ax, (bx, y - 0.52), box_w, 1.04, "Answer from a\ntemplate; no\ngeneration call",
    fc="#f6e3e3", ec=ACCENT, fs=8.7)

y -= 0.625 + GAP
arrow(ax, (CX, y + GAP), (CX, y - 0.6 + 1.2 / 2), label="no", label_off=(0.20, 0.0))
y -= 0.6
diamond(ax, (CX, y), 4.4, 1.2, "Model configured\nand reachable?", fs=9.3)

bx = CX + 2.2 + box_gap
arrow(ax, (CX + 2.2, y), (bx, y), label="no", label_off=(-0.5, 0.20))
box(ax, (bx, y - 0.50), box_w, 1.00, "Answer from\nretrieved records,\nplain language", fc="#eef2f6", fs=8.7)

y -= 0.6 + GAP
arrow(ax, (CX, y + GAP), (CX, y + 0.35), label="yes", label_off=(0.20, 0.0))
box(ax, (CX - 2.7, y - 0.35), 5.4, 0.7, "Build prompt from non-personal\nfacts only, with system instructions", fs=9.3)

y -= 0.35 + GAP
arrow(ax, (CX, y + GAP), (CX, y + 0.35))
box(ax, (CX - 2.0, y - 0.35), 4.0, 0.7, "Call external model", fs=9.8)

y -= 0.35 + GAP
arrow(ax, (CX, y + GAP), (CX, y - 0.6 + 1.15 / 2))
y -= 0.6
diamond(ax, (CX, y), 3.6, 1.15, "Call\nsucceeds?", fs=9.5)

bx = CX + 1.8 + box_gap
arrow(ax, (CX + 1.8, y), (bx, y), label="no", label_off=(-0.5, 0.20))
box(ax, (bx, y - 0.50), box_w, 1.00, "Retry twice with\nback-off, then fall\nback to records", fc="#eef2f6", fs=8.5)

y -= 0.575 + GAP
arrow(ax, (CX, y + GAP), (CX, y + 0.35), label="yes", label_off=(0.20, 0.0))
box(ax, (CX - 2.4, y - 0.35), 4.8, 0.7, "Return generated answer\nwith cited source records", fs=9.3)

y -= 0.35 + GAP
arrow(ax, (CX, y + GAP), (CX, y + 0.30))
y -= 0.30
ax.add_patch(Circle((CX, y), 0.22, facecolor=WHITE, edgecolor=NAVY, linewidth=1.8, zorder=3))
ax.add_patch(Circle((CX, y), 0.09, facecolor=NAVY, edgecolor=NAVY, zorder=4))

plt.tight_layout()
plt.savefig(OUT_DIR + "/fig2_activity.png", dpi=300, bbox_inches="tight", facecolor="white")
plt.close()
print("fig2 done")
