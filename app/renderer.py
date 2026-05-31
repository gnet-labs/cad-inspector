"""Render the part to a PNG with open entities circled."""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle

from .geometry import Drawing
from .detector import Report

# Colour per finding type
_COLORS = {
    "gap": "#e63946",            # red
    "dangling": "#f3722c",       # orange
    "unclosed_polyline": "#9d4edd",  # purple
    "self_intersection": "#1d9bf0",  # blue
}
_LABELS = {
    "gap": "Gap in loop",
    "dangling": "Dangling endpoint",
    "unclosed_polyline": "Unclosed polyline",
    "self_intersection": "Self-intersection",
}


def render(drawing: Drawing, report: Report, out_path: str) -> str:
    fig, ax = plt.subplots(figsize=(11, 11))
    ax.set_aspect("equal")

    for p in drawing.primitives:
        xs = [pt[0] for pt in p.points]
        ys = [pt[1] for pt in p.points]
        ax.plot(xs, ys, color="#222222", linewidth=0.9, solid_capstyle="round")

    minx, miny, maxx, maxy = drawing.bbox
    diag = drawing.diagonal or 1.0
    radius = max(diag * 0.02, 1e-6)

    used_types: set[str] = set()
    for f in report.findings:
        color = _COLORS.get(f.type, "#e63946")
        ax.add_patch(Circle((f.x, f.y), radius, fill=False, edgecolor=color, linewidth=2.0, zorder=5))
        used_types.add(f.type)

    # Legend (only for types actually present)
    if used_types:
        handles = [
            plt.Line2D([0], [0], marker="o", markerfacecolor="none",
                       markeredgecolor=_COLORS[t], markersize=10, linestyle="none",
                       label=f"{_LABELS[t]} ({report.counts.get(t, 0)})")
            for t in ("gap", "dangling", "unclosed_polyline", "self_intersection")
            if t in used_types
        ]
        ax.legend(handles=handles, loc="upper right", fontsize=9, framealpha=0.9)

    pad = diag * 0.05 if diag else 1.0
    ax.set_xlim(minx - pad, maxx + pad)
    ax.set_ylim(miny - pad, maxy + pad)
    ax.axis("off")
    title = "OPEN ENTITIES FOUND" if report.is_open else "CLOSED ✓"
    ax.set_title(title, fontsize=15, fontweight="bold",
                 color="#e63946" if report.is_open else "#2a9d8f")

    fig.tight_layout()
    fig.savefig(out_path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    return out_path
