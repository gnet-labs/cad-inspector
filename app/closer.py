"""Produce a cleaned DXF with detected gaps closed within tolerance.

Gap distances are measured in the profile's own plane (same projection the
detector uses), but bridge lines are added in true WCS 3D so the cleaned file
stays consistent with the original — important for profiles drawn in the XZ/YZ
or a tilted plane.

Only genuinely *open* endpoints (degree-1 in the connectivity graph, i.e. not
already shared with another entity) are bridged, and only to their mutually
nearest partner within `close_tol`. That prevents wiring an open end to an
unrelated nearby corner.
"""
from __future__ import annotations

import math

import numpy as np
import ezdxf

from .geometry import _entity_points_3d, _make_projector

Point = tuple[float, float]


def _cluster_degree(points: list[Point], tol: float) -> list[tuple[Point, int]]:
    """Greedy clustering; returns (centroid, count) per cluster."""
    nodes: list[list] = []  # [cx, cy, count]
    for x, y in points:
        for n in nodes:
            if math.hypot(x - n[0], y - n[1]) <= tol:
                n[2] += 1
                n[0] += (x - n[0]) / n[2]
                n[1] += (y - n[1]) / n[2]
                break
        else:
            nodes.append([x, y, 1])
    return [((n[0], n[1]), n[2]) for n in nodes]


def close_gaps(dxf_path: str, out_path: str, tol: float, close_tol: float) -> dict:
    doc = ezdxf.readfile(dxf_path)
    msp = doc.modelspace()

    cloud: list[tuple[float, float, float]] = []
    per_entity = []  # (entity, pts3d, inherent)
    for e in msp:
        res = _entity_points_3d(e)
        if res is None:
            continue
        pts3d, inherent = res
        per_entity.append((e, pts3d, inherent))
        cloud.extend(pts3d)
    if not cloud:
        doc.saveas(out_path)
        return {"bridges_added": 0, "polylines_closed": 0, "close_tolerance": close_tol}

    project, _ = _make_projector(np.asarray(cloud, dtype=float))

    if "CLOSED_GAPS" not in doc.layers:
        doc.layers.add("CLOSED_GAPS", color=1)  # red

    flagged = 0
    endpoints = []   # (proj2d, wcs3d, entity)
    all_proj: list[Point] = []
    for e, pts3d, inherent in per_entity:
        t = e.dxftype()
        if inherent or (t in ("LWPOLYLINE", "POLYLINE") and getattr(e, "closed", False)):
            continue
        s3, e3 = pts3d[0], pts3d[-1]
        s2, e2 = project(s3), project(e3)
        if math.hypot(e2[0] - s2[0], e2[1] - s2[1]) <= 1e-9:
            continue
        if t in ("LWPOLYLINE", "POLYLINE"):
            d = math.hypot(e2[0] - s2[0], e2[1] - s2[1])
            if 0 < d <= close_tol:
                try:
                    e.close(True)
                    flagged += 1
                    continue
                except Exception:
                    pass
        endpoints.append((s2, s3, e))
        endpoints.append((e2, e3, e))
        all_proj.append(s2)
        all_proj.append(e2)

    # Degree per cluster; an endpoint is "open" only if its cluster has degree 1.
    clusters = _cluster_degree(all_proj, tol)

    def _degree(p: Point) -> int:
        for c, deg in clusters:
            if math.hypot(p[0] - c[0], p[1] - c[1]) <= tol:
                return deg
        return 0

    open_eps = [ep for ep in endpoints if _degree(ep[0]) == 1]

    # mutually-nearest pairing within close_tol
    n = len(open_eps)
    nearest = [-1] * n
    for i in range(n):
        bd, bj = None, -1
        for j in range(n):
            if j == i or open_eps[j][2] is open_eps[i][2]:
                continue
            d = math.hypot(open_eps[i][0][0] - open_eps[j][0][0],
                           open_eps[i][0][1] - open_eps[j][0][1])
            if 0 < d <= close_tol and (bd is None or d < bd):
                bd, bj = d, j
        nearest[i] = bj

    bridges = 0
    used = [False] * n
    for i in range(n):
        j = nearest[i]
        if j >= 0 and not used[i] and not used[j] and nearest[j] == i:
            msp.add_line(open_eps[i][1], open_eps[j][1], dxfattribs={"layer": "CLOSED_GAPS"})
            used[i] = used[j] = True
            bridges += 1

    doc.saveas(out_path)
    return {"bridges_added": bridges, "polylines_closed": flagged, "close_tolerance": close_tol}
