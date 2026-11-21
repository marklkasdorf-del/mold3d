"""finish: designer edges as the default. venv: .venv-cad

  bed_chamfer(part)        b-rep: chamfer every bed-side edge (outer ring AND hole rims), 0.4 mm by default
  soften(part)             b-rep: round the top outer edges (cosmetic, 0.8 mm)
  mesh_bed_chamfer(M)      any mesh (downloads): layer-exact stepped chamfer in the bottom c mm, nothing above is touched
  has_bed_chamfer(M)       already chamfered? -> (bool, first-layer inset mm)

Why: the squashed first layer flares 0.2-0.5 mm (elephant foot): tight press lids, stiff slide lids, small holes at the bed.
Never a fillet at the bed (it overhangs < 45 deg). The size is fit.get("bed_chamfer") (per printer: forge fit set bed_chamfer ...).
"""
import math, os, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import fit

SOFTEN = 0.8          # mm, cosmetic top-edge radius (not a fit number)
THIN_LOSS = 0.60      # a bed polygon that would lose more than this share of its area in the first band is kept as is


# ------------------------------------------------------------------ b-rep
def bed_chamfer(part, c=None):
    """-> (Part, info). Chamfers every edge lying in the bed plane (z = bbox min). If OCC raises, retries once with only the
    edges longer than 2c, then falls back to mesh_bed_chamfer (returns a manifold3d Manifold, method 'mesh').
    The size is never shrunk silently."""
    from build123d import Axis, ShapeList, chamfer
    c = fit.get("bed_chamfer") if c is None else c
    z0 = part.bounding_box().min.Z
    edges = part.edges().filter_by_position(Axis.Z, z0 - 1e-3, z0 + 1e-3)
    if not len(edges) or c <= 0:
        return part, {"bed_chamfer_mm": c, "method": "skipped", "why": "no bed edges" if c > 0 else "chamfer 0"}
    why = ""
    try:
        return chamfer(edges, c), {"bed_chamfer_mm": c, "method": "brep", "why": ""}
    except Exception as e:
        why = f"all bed edges: {str(e)[:60]}"
    long_ = ShapeList([e for e in edges if e.length > 2 * c])
    if len(long_) and len(long_) < len(edges):
        try:
            return chamfer(long_, c), {"bed_chamfer_mm": c, "method": "brep", "why": f"{len(edges) - len(long_)} short edges left sharp ({why})"}
        except Exception as e:
            why += f"; long edges: {str(e)[:60]}"
    try:
        import meshkit as mk
        from build123d import export_stl
        fd, p = tempfile.mkstemp(suffix=".stl"); os.close(fd)
        export_stl(part, p, tolerance=0.01, angular_tolerance=0.08)
        M = mk.load_manifold(p); os.remove(p)
        M2, info = mesh_bed_chamfer(M, c)
        return M2, {"bed_chamfer_mm": c, "method": "mesh", "why": why, **{k: info[k] for k in ("thin_spots_kept",)}}
    except Exception as e:
        return part, {"bed_chamfer_mm": c, "method": "skipped", "why": f"{why}; mesh: {str(e)[:60]}"}


def soften(part, r=SOFTEN, where="top"):
    """-> (Part, info). Fillet the outer edges of the top face(s). A failure skips with a note (never a smaller radius)."""
    from build123d import Axis, GeomType, ShapeList, fillet
    z1 = part.bounding_box().max.Z
    faces = part.faces().filter_by_position(Axis.Z, z1 - 1e-3, z1 + 1e-3).filter_by(GeomType.PLANE)
    edges = ShapeList([e for f in faces for e in f.outer_wire().edges()])
    if not len(edges):
        return part, {"softened_mm": 0, "method": "skipped", "why": "no top edges"}
    try:
        return fillet(edges, r), {"softened_mm": r, "method": "brep", "why": ""}
    except Exception as e:
        return part, {"softened_mm": 0, "method": "skipped", "why": str(e)[:80]}


# ------------------------------------------------------------------ mesh
def _perimeter(cs):
    tot = 0.0
    for poly in cs.to_polygons():
        P = np.asarray(poly)
        tot += float(np.linalg.norm(P - np.roll(P, -1, axis=0), axis=1).sum())
    return tot


def _zmin(M):
    return float(M.bounding_box()[2])


def _holes(cs):
    """[(centre_xy, equivalent diameter)] of every inner loop of a cross section."""
    out = []
    for poly in cs.to_polygons():
        P = np.asarray(poly)
        a = 0.5 * float((P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]).sum())
        if a < 0:
            out.append((P.mean(0), 2 * math.sqrt(-a / math.pi)))
    return out


def holes_wider(before, after):
    """max growth (mm) of any hole's equivalent diameter between two cross sections (0 if none)."""
    hb, ha = _holes(before), _holes(after)
    g = 0.0
    for c, d in hb:
        if ha:
            j = int(np.argmin([np.linalg.norm(c - q[0]) for q in ha]))
            g = max(g, ha[j][1] - d)
    return round(g, 3)


def has_bed_chamfer(M, c=None):
    """-> (bool, inset_mm): compares the first layer (z0+0.05) to the outline c+0.2 above it."""
    c = fit.get("bed_chamfer") if c is None else c
    z0 = _zmin(M)
    lo, hi = M.slice(z0 + 0.05), M.slice(z0 + c + 0.2)
    if lo.is_empty() or hi.is_empty():
        return False, 0.0
    P = _perimeter(hi)
    inset = (hi.area() - lo.area()) / P if P > 0 else 0.0
    return bool(inset >= 0.6 * c), round(float(inset), 3)


def mesh_bed_chamfer(M, c=None, layer=None, step=0.1):
    """-> (Manifold, info). Layer-exact stepped chamfer: band k (of n = ceil(c/step)) loses an inset of c*(1-(k+0.5)/n)
    around every outline AND hole rim. Only material in the bottom c mm changes. Thin bed polygons are kept as is."""
    from manifold3d import CrossSection, JoinType, Manifold
    c = fit.get("bed_chamfer") if c is None else c
    layer = fit.get("layer") if layer is None else layer
    z0 = _zmin(M)
    n = max(1, math.ceil(c / step - 1e-9)); bh = c / n
    s0 = M.slice(z0 + bh / 2)
    if s0.is_empty():
        raise ValueError(f"the model doesn't sit on the bed (lowest point z={z0:.2f}); run forge remix <stl> flat first")
    # thin-spot guard: a bed polygon that would vanish under the first inset stays un-inset
    d0 = c * (1 - 0.5 / n)
    thin = CrossSection()
    kept = 0
    for comp in s0.decompose():
        a = comp.area()
        if a > 0 and (a - comp.offset(-d0, JoinType.Round).area()) / a > THIN_LOSS:
            thin = thin + comp; kept += 1
    thin_grown = thin.offset(0.05, JoinType.Round) if kept else None
    out = M
    for k in range(n):
        zk = z0 + (k + 0.5) * bh
        Sk = M.slice(zk)
        if Sk.is_empty():
            continue
        dk = c * (1 - (k + 0.5) / n)
        ring = Sk - Sk.offset(-dk, JoinType.Round)
        if kept:
            ring = ring - thin_grown
        if ring.is_empty():
            continue
        lo = z0 + k * bh - (1.0 if k == 0 else 1e-3)
        hi = z0 + (k + 1) * bh + 1e-3
        out = out - ring.extrude(hi - lo).translate([0, 0, lo])
    return out, {"chamfer_mm": c, "bands": n, "thin_spots_kept": kept, "volume_removed_mm3": round(float(M.volume() - out.volume()), 2)}


def first_layer(M, z=0.05):
    return M.slice(_zmin(M) + z)


def inset_measured(before, after, z=0.05):
    """mm the first layer moved in from the outline (area lost / perimeter)."""
    a, b = first_layer(before, z), first_layer(after, z)
    P = _perimeter(a)
    return round(float((a.area() - b.area()) / P), 3) if P > 0 else 0.0
