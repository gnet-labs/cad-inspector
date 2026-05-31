"""Open-entity detection.

Four check families, all tolerance-driven:

  gap                an open contour endpoint that nearly meets another open
                     endpoint (loop almost closes but doesn't)
  dangling           an open endpoint with no neighbour anywhere near it
  unclosed_polyline  a POLYLINE/LWPOLYLINE whose 'closed' flag is false
  self_intersection  an entity that crosses itself, or two entities whose
                     interiors cross (not merely touch at a shared endpoint)

The connectivity graph (endpoints clustered within tolerance) is the
authoritative signal for whether the overall shape is closed: every endpoint
of a properly closed profile is shared by >=2 entities, so any degree-1 node
is an open end.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Optional

from shapely.geometry import LineString
from shapely.strtree import STRtree

from .geometry import Drawing, Primitive, Point


@dataclass
class Finding:
    type: str                       # gap | dangling | unclosed_polyline | self_intersection
    x: float
    y: float
    detail: str
    layer: str
    handles: list[str]
    gap_size: Optional[float] = None

    def as_dict(self) -> dict:
        d = asdict(self)
        d["x"] = round(self.x, 4)
        d["y"] = round(self.y, 4)
        if self.gap_size is not None:
            d["gap_size"] = round(self.gap_size, 5)
        return d


@dataclass
class Report:
    is_open: bool
    tolerance: float
    counts: dict
    findings: list[Finding]
    entity_count: int
    bbox: tuple[float, float, float, float]

    def as_dict(self) -> dict:
        return {
            "is_open": self.is_open,
            "verdict": "OPEN" if self.is_open else "CLOSED",
            "tolerance": self.tolerance,
            "entity_count": self.entity_count,
            "counts": self.counts,
            "bbox": [round(v, 4) for v in self.bbox],
            "findings": [f.as_dict() for f in self.findings],
        }


@dataclass
class _Node:
    cx: float
    cy: float
    endpoints: list[tuple[Point, Primitive]]


def _cluster_endpoints(open_eps: list[tuple[Point, Primitive]], tol: float) -> list[_Node]:
    """Greedy spatial clustering: merge endpoints within `tol` of a node centroid."""
    nodes: list[_Node] = []
    for pt, prim in open_eps:
        placed = False
        for n in nodes:
            if math.hypot(pt[0] - n.cx, pt[1] - n.cy) <= tol:
                n.endpoints.append((pt, prim))
                k = len(n.endpoints)
                n.cx += (pt[0] - n.cx) / k
                n.cy += (pt[1] - n.cy) / k
                placed = True
                break
        if not placed:
            nodes.append(_Node(pt[0], pt[1], [(pt, prim)]))
    return nodes


def detect(drawing: Drawing, tolerance: float) -> Report:
    tol = max(tolerance, 1e-9)
    diag = drawing.diagonal or 1.0
    # "gap" vs "dangling": another open end within this window => almost-closed loop
    near_window = max(diag * 0.05, tol * 50)

    findings: list[Finding] = []

    # ---- gather open endpoints (start/end of geometrically-open primitives) ----
    open_eps: list[tuple[Point, Primitive]] = []
    for p in drawing.primitives:
        if p.start is not None:
            open_eps.append((p.start, p))
        if p.end is not None:
            open_eps.append((p.end, p))

    nodes = _cluster_endpoints(open_eps, tol)
    open_nodes = [n for n in nodes if len(n.endpoints) == 1]

    # ---- checks 1 & 2: gaps / dangling endpoints ----
    for n in open_nodes:
        pt, prim = n.endpoints[0]
        # nearest *other* open node
        nearest = None
        for m in open_nodes:
            if m is n:
                continue
            d = math.hypot(n.cx - m.cx, n.cy - m.cy)
            if nearest is None or d < nearest:
                nearest = d
        if nearest is not None and nearest <= near_window:
            findings.append(Finding(
                type="gap",
                x=pt[0], y=pt[1],
                detail=f"{prim.dxftype} endpoint {nearest:.4g} from nearest open end (> {tol:g} tolerance)",
                layer=prim.layer, handles=[prim.handle], gap_size=nearest,
            ))
        else:
            findings.append(Finding(
                type="dangling",
                x=pt[0], y=pt[1],
                detail=f"{prim.dxftype} free endpoint with no neighbour within {near_window:.4g}",
                layer=prim.layer, handles=[prim.handle], gap_size=nearest,
            ))

    # ---- check 3: unclosed polylines (declared open) ----
    # node lookup so we can tell whether each polyline end actually connects
    def _degree(pt: Point) -> int:
        for n in nodes:
            if math.hypot(pt[0] - n.cx, pt[1] - n.cy) <= tol:
                return len(n.endpoints)
        return 0

    for p in drawing.primitives:
        if p.dxftype not in ("LWPOLYLINE", "POLYLINE"):
            continue
        if p.declared_closed or p.closed_geom:
            continue
        s, e = p.points[0], p.points[-1]
        gap = math.hypot(e[0] - s[0], e[1] - s[1])
        connected = _degree(s) >= 2 and _degree(e) >= 2
        mid = ((s[0] + e[0]) / 2, (s[1] + e[1]) / 2)
        note = "ends join neighbours" if connected else "ends are free"
        findings.append(Finding(
            type="unclosed_polyline",
            x=mid[0], y=mid[1],
            detail=f"{p.dxftype} closed flag = false; {note}; first/last vertex {gap:.4g} apart",
            layer=p.layer, handles=[p.handle], gap_size=gap,
        ))

    # ---- check 4: self-intersections & crossing entities ----
    lines: list[LineString] = []
    line_prims: list[Primitive] = []
    for p in drawing.primitives:
        if len(p.points) >= 2:
            ls = LineString(p.points)
            lines.append(ls)
            line_prims.append(p)
            if not ls.is_simple:
                c = ls.centroid
                findings.append(Finding(
                    type="self_intersection",
                    x=c.x, y=c.y,
                    detail=f"{p.dxftype} crosses itself",
                    layer=p.layer, handles=[p.handle],
                ))

    if len(lines) > 1:
        tree = STRtree(lines)
        seen: set[tuple[int, int]] = set()
        cross_count = 0
        for i, ls in enumerate(lines):
            for j in tree.query(ls):
                j = int(j)
                if j <= i:
                    continue
                key = (i, j)
                if key in seen:
                    continue
                seen.add(key)
                other = lines[j]
                if ls.crosses(other):
                    inter = ls.intersection(other)
                    cpt = inter.centroid if not inter.is_empty else ls.centroid
                    findings.append(Finding(
                        type="self_intersection",
                        x=cpt.x, y=cpt.y,
                        detail=f"{line_prims[i].dxftype} crosses {line_prims[j].dxftype}",
                        layer=line_prims[i].layer,
                        handles=[line_prims[i].handle, line_prims[j].handle],
                    ))
                    cross_count += 1
                    if cross_count >= 200:  # safety cap on pathological files
                        break
            if cross_count >= 200:
                break

    counts = {
        "gap": sum(1 for f in findings if f.type == "gap"),
        "dangling": sum(1 for f in findings if f.type == "dangling"),
        "unclosed_polyline": sum(1 for f in findings if f.type == "unclosed_polyline"),
        "self_intersection": sum(1 for f in findings if f.type == "self_intersection"),
    }
    # Verdict: the shape is "open" if any true open ends exist, or an unclosed
    # polyline whose ends are genuinely free. Self-intersections are reported
    # but do not by themselves make a closed profile "open".
    free_unclosed = any(
        f.type == "unclosed_polyline" and "free" in f.detail for f in findings
    )
    is_open = counts["gap"] > 0 or counts["dangling"] > 0 or free_unclosed

    return Report(
        is_open=is_open,
        tolerance=tolerance,
        counts=counts,
        findings=findings,
        entity_count=len(drawing.primitives),
        bbox=drawing.bbox,
    )
