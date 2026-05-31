"""Extract renderable/analyzable geometry from a DXF modelspace.

CAD profiles are 2D but are not always drawn in the XY plane — a profile
exported from a 3D model (or sketched on another datum) commonly lands in the
XZ or YZ plane, or an arbitrary tilted plane. We therefore:

  1. pull every curve entity as WCS 3D points,
  2. find the plane the geometry actually lives in (drop a near-constant axis,
     else PCA), and
  3. project everything into that plane's 2D frame.

Each entity becomes a `Primitive`: a flattened 2D polyline plus its open
endpoints (None when the entity is inherently closed).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import ezdxf
from ezdxf import path as ezpath
from ezdxf.math import OCS

Point = tuple[float, float]

FLATTEN_DISTANCE = 0.1   # chord error (drawing units) when flattening curves
CIRCLE_SEGMENTS = 120
CLOSE_EPS = 1e-6         # start==end closer than this => inherently closed

_PATH_TYPES = {"LINE", "ARC", "ELLIPSE", "LWPOLYLINE", "POLYLINE", "SPLINE"}


@dataclass
class Primitive:
    handle: str
    dxftype: str
    layer: str
    points: list[Point]          # flattened 2D polyline (projected)
    closed_geom: bool            # start coincides with end
    declared_closed: bool        # source 'closed' flag (polylines only)
    start: Optional[Point]
    end: Optional[Point]


@dataclass
class Drawing:
    primitives: list[Primitive] = field(default_factory=list)
    bbox: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    plane: str = "XY"

    @property
    def diagonal(self) -> float:
        minx, miny, maxx, maxy = self.bbox
        return math.hypot(maxx - minx, maxy - miny)


def _circle_points_wcs(e) -> list[tuple[float, float, float]]:
    ocs = OCS(e.dxf.extrusion)
    c = e.dxf.center
    r = e.dxf.radius
    out = []
    for i in range(CIRCLE_SEGMENTS + 1):
        a = 2 * math.pi * i / CIRCLE_SEGMENTS
        p = ocs.to_wcs((c.x + r * math.cos(a), c.y + r * math.sin(a), c.z))
        out.append((p.x, p.y, p.z))
    return out


def _entity_points_3d(e) -> Optional[tuple[list[tuple[float, float, float]], bool]]:
    """Return (wcs_points, inherently_closed) or None to skip the entity."""
    t = e.dxftype()
    if t == "CIRCLE":
        return _circle_points_wcs(e), True
    if t not in _PATH_TYPES:
        return None
    try:
        p = ezpath.make_path(e)
        pts = [(v.x, v.y, v.z) for v in p.flattening(FLATTEN_DISTANCE)]
    except Exception:
        return None
    if len(pts) < 2:
        return None
    return pts, False


def _make_projector(all_pts: np.ndarray):
    """Return (project_fn, plane_label). Drops a near-constant axis to keep
    axis-aligned drawings upright; falls back to PCA for tilted planes."""
    spans = all_pts.max(axis=0) - all_pts.min(axis=0)
    biggest = max(spans.max(), 1e-12)
    drop = int(np.argmin(spans))
    if spans[drop] <= 1e-4 * biggest:        # essentially planar & axis-aligned
        keep = [i for i in range(3) if i != drop]
        label = {0: "YZ", 1: "XZ", 2: "XY"}[drop]
        return (lambda p: (float(p[keep[0]]), float(p[keep[1]]))), label
    # arbitrary plane -> PCA onto the two dominant directions
    centroid = all_pts.mean(axis=0)
    _, _, vt = np.linalg.svd(all_pts - centroid, full_matrices=False)
    basis = vt[:2]
    return (lambda p: tuple(float(x) for x in (np.asarray(p, float) - centroid) @ basis.T)), "PCA"


def extract(doc) -> Drawing:
    msp = doc.modelspace()

    raw: list[tuple] = []  # (handle, type, layer, pts3d, inherently_closed, declared_closed)
    cloud: list[tuple[float, float, float]] = []
    for e in msp:
        res = _entity_points_3d(e)
        if res is None:
            continue
        pts3d, inherent = res
        t = e.dxftype()
        declared = bool(getattr(e, "closed", False)) if t in ("LWPOLYLINE", "POLYLINE") else inherent
        raw.append((
            getattr(e.dxf, "handle", "?") or "?", t, getattr(e.dxf, "layer", "0"),
            pts3d, inherent, declared,
        ))
        cloud.extend(pts3d)

    drawing = Drawing()
    if not cloud:
        return drawing

    project, drawing.plane = _make_projector(np.asarray(cloud, dtype=float))

    xs: list[float] = []
    ys: list[float] = []
    for handle, t, layer, pts3d, inherent, declared in raw:
        pts = [project(p) for p in pts3d]
        s, en = pts[0], pts[-1]
        gap = math.hypot(en[0] - s[0], en[1] - s[1])
        closed_geom = inherent or gap <= CLOSE_EPS
        drawing.primitives.append(Primitive(
            handle=handle, dxftype=t, layer=layer, points=pts,
            closed_geom=closed_geom, declared_closed=declared,
            start=None if closed_geom else s,
            end=None if closed_geom else en,
        ))
        xs += [p[0] for p in pts]
        ys += [p[1] for p in pts]

    if xs and ys:
        drawing.bbox = (min(xs), min(ys), max(xs), max(ys))
    return drawing


def load(path: str) -> Drawing:
    return extract(ezdxf.readfile(path))
