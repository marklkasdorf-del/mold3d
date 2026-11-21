#!/usr/bin/env python3
"""quickview ("Studio View"): a product-shot picture of a model with NO Blender (numpy + PIL + trimesh only). Works in any sandbox.

    forge view <stl> [more.stl@2 ...] [--out preview.png] [--title T] [--json]
    forge view <stl> [more.stl@2 ...] --card [--info report.json] [--out card.png]    # 1080x1350 phone card

Painter's algorithm, orthographic, back-face culled, three-point light, 2x supersampled. Feature lines (creases, open boundaries,
silhouettes) are depth-sorted into the same painter's pass as the faces, so hidden lines stay hidden. The iso hero gets a soft ground
shadow; the ortho panels of sheet()/card() get width/height callouts; card() adds a verdict chip and print time from a report.json.
Blender sheets still win when they work. Colour slots: 1 warm grey, 2 orange, 3 blue, 4 green (the filament slots of the 3MF).
"""
import argparse, json, os, re, sys, time
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BG = (246, 241, 231)
INK = (70, 62, 50)
SLOT = {1: (226, 214, 196), 2: (232, 120, 52), 3: (60, 120, 200), 4: (70, 160, 90)}
MAX_FACES = 80000
MAX_SEGS = 60000
CREASE_DEG = 30.0
VIEWS = {"iso": ((1.0, -1.0, 0.8), (0, 0, 1)), "top": ((0, 0, 1.0), (0, 1, 0)),
         "front": ((0, -1.0, 0), (0, 0, 1)), "side": ((1.0, 0, 0), (0, 0, 1))}
GREEN, AMBER, RED = (46, 140, 80), (214, 150, 30), (196, 52, 52)
CARD_SIZE = (1080, 1350)
CARD_CHIPS_BAND = (940, 1070)          # y range of the chips rows on card() (tests and callers can rely on it)
SLOT_NAMES = {1: "base", 2: "text", 3: "colour 3", 4: "colour 4"}


def _unit(*a):
    x = np.array(a, float)
    return x / np.linalg.norm(x)


_K, _F, _R = _unit(0.4, -0.6, 1.0), _unit(-0.7, -0.3, 0.4), _unit(0.2, 0.9, 0.3)


def _shade(n, v):
    """three-point light in world space (+ a soft highlight toward the camera) -> (n,) in [0,1]."""
    H = _K + v; H = H / np.linalg.norm(H)
    s = (0.32 + 0.52 * np.maximum(0, n @ _K) + 0.14 * np.maximum(0, n @ _F) + 0.10 * np.maximum(0, n @ _R)
         + 0.10 * np.maximum(0, n @ H) ** 24)
    return np.clip(s, 0, 1) ** 0.92


# ---------------------------------------------------------------- mesh prep (decimate, edge table, subdivide)
def _face_normals(V, F):
    tri = V[F]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(n, axis=1)
    return n / np.where(ln > 1e-12, ln, 1)[:, None], ln > 1e-12


def _edge_table(V, F):
    """one row per unique edge of the (decimated, NOT subdivided) mesh: endpoints, the two face normals, angle, kind.
    kind 0 = shared by exactly two faces; 1 = boundary / non-manifold (always a drawn line when its face is visible)."""
    if len(F) == 0:
        return None
    N, ok = _face_normals(V, F)
    E = np.stack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 1).reshape(-1, 2)
    fid = np.repeat(np.arange(len(F)), 3)
    key = np.sort(E, 1); k = key[:, 0].astype(np.int64) * len(V) + key[:, 1]
    order = np.argsort(k, kind="stable"); ks = k[order]
    starts = np.flatnonzero(np.r_[True, ks[1:] != ks[:-1]]); counts = np.diff(np.r_[starts, len(ks)])
    first = order[starts]; second = order[np.minimum(starts + 1, len(ks) - 1)]
    fa = fid[first]; fb = np.where(counts == 2, fid[second], fa)
    kind = (counts != 2).astype(np.int8)
    na, nb = N[fa], N[fb]
    good = ok[fa] & ok[fb]
    ang = np.degrees(np.arccos(np.clip((na * nb).sum(1), -1, 1)))
    ang = np.where(kind == 1, 180.0, ang)
    ends = key[first]
    return {"a": V[ends[:, 0]][good], "b": V[ends[:, 1]][good], "na": na[good], "nb": nb[good], "ang": ang[good], "kind": kind[good]}


def _decimate(meshes):
    """list of part dicts (V, F, rgb, V0, F0, edges) with the total face count capped at MAX_FACES (decimated proportionally).
    Edges are computed on the decimated mesh BEFORE subdivision (subdivision adds coplanar splits that must never draw)."""
    total = sum(len(m.faces) for m, _ in meshes)
    out = []
    for m, rgb in meshes:
        V, F = np.asarray(m.vertices, float), np.asarray(m.faces, int)
        if total > MAX_FACES and len(F) > 200:
            tgt = max(100, int(len(F) * MAX_FACES / total))
            try:
                import fast_simplification
                V2, F2 = fast_simplification.simplify(V.astype(np.float32), F.astype(np.int32), target_reduction=1.0 - tgt / len(F))
                if len(F2):
                    V, F = np.asarray(V2, float), np.asarray(F2, int)
            except Exception:
                pass                                              # non-manifold etc: draw every face (slower, still correct)
        out.append({"V": V, "F": F, "rgb": rgb, "V0": V, "F0": F, "edges": _edge_table(V, F)})
    return _subdivide(out)


def _subdivide(parts):
    """Painter's sort orders faces by mean depth, which fails for big flat faces next to small raised ones (letters on a plate).
    Chopping long edges makes every face small, so the mean-depth order is right. Capped so a sheet stays fast."""
    allv = np.vstack([p["V"] for p in parts]); diag = float(np.linalg.norm(allv.max(0) - allv.min(0))) or 1.0
    for p in parts:
        p["diag"] = diag
        try:
            import trimesh
            for div in (60, 30, 15):                              # coarser if it would explode the face count
                V2, F2 = trimesh.remesh.subdivide_to_size(p["V"], p["F"], max_edge=diag / div)
                if len(F2) <= 120000:
                    p["V"], p["F"] = np.asarray(V2, float), np.asarray(F2, int)
                    break
        except Exception:
            pass
    return parts


def _bounds(parts):
    lo = np.min([p["V0"].min(0) for p in parts], axis=0); hi = np.max([p["V0"].max(0) for p in parts], axis=0)
    return lo, hi


# ---------------------------------------------------------------- camera
class _Cam:
    """orthographic camera: world mm -> final px (S=1) or supersampled px (S=2)."""
    def __init__(self, view, size, lo, hi, shadow=False, pad=None):
        v, up = (np.array(x, float) for x in VIEWS[view]); self.v = v / np.linalg.norm(v)
        self.r = np.cross(up, self.v); self.r /= np.linalg.norm(self.r)
        self.u = np.cross(self.v, self.r)
        self.ctr = (lo + hi) / 2; self.lo, self.hi = lo, hi
        corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        if shadow:
            corners = np.vstack([corners, self.ground(corners), corners * [1, 1, 0] + [0, 0, lo[2]]])
        sx, sy = (corners - self.ctr) @ self.r, (corners - self.ctr) @ self.u
        dx, dy = max(sx.max() - sx.min(), 1e-6), max(sy.max() - sy.min(), 1e-6)
        self.w, self.h = size if isinstance(size, tuple) else (size, size)
        pl, pt, pr, pb = pad or (0, 0, 0, 0)
        iw, ih = self.w - pl - pr, self.h - pt - pb
        self.scale = min(iw / dx, ih / dy) / (1.06 if pad else 1.12)
        self.cx, self.cy = (sx.max() + sx.min()) / 2, (sy.max() + sy.min()) / 2
        self.ox, self.oy = pl + iw / 2, pt + ih / 2

    def ground(self, P):
        """shadow of world points on the plane z = lo_z, sheared along -K (not a perspective light)."""
        P = np.asarray(P, float)
        return P - _K * ((P[..., 2] - self.lo[2]) / _K[2])[..., None]

    def xy(self, P, S=1):
        Q = np.asarray(P, float) - self.ctr
        return np.stack([((Q @ self.r) - self.cx) * self.scale * S + self.ox * S, self.oy * S - ((Q @ self.u) - self.cy) * self.scale * S], -1)


def _edge_lines(p, cam, diag):
    """segments (m,2,3 world), depth bias applied by the caller, and colours for one part under this camera."""
    e = p["edges"]
    if e is None:
        return None
    v = cam.v
    fa, fb = e["na"] @ v > 1e-6, e["nb"] @ v > 1e-6
    sil = (fa != fb) & (e["kind"] == 0)
    thr = CREASE_DEG
    crease_all = (e["kind"] == 0) & (e["ang"] >= thr)
    organic = len(crease_all) >= 1000 and crease_all.mean() > 0.40                            # noisy organic mesh: silhouettes + open boundaries only
    crease = crease_all & (fa | fb) & (not organic)
    bnd = (e["kind"] == 1) & fa
    use = sil | crease | bnd
    if not use.any():
        return None
    a, b = e["a"][use], e["b"][use]
    sil_u = sil[use]
    sa = _shade(e["na"][use], v); sb = _shade(e["nb"][use], v)
    fa_u, fb_u = fa[use], fb[use]
    s = np.where(fa_u & fb_u, (sa + sb) / 2, np.where(fa_u, sa, sb))
    mult = np.where(sil_u, 0.30, 0.42)
    col = np.clip(np.array(p["rgb"], float)[None, :] * (s * mult)[:, None], 0, 255)
    return a, b, col, sil_u


def _segments(p, cam, diag):
    """split drawable edges into <= diag/60 segments; returns (P0, P1, colours). Capped at MAX_SEGS (shortest creases dropped first)."""
    L = _edge_lines(p, cam, diag)
    if L is None:
        return None
    a, b, col, sil = L
    seg = diag / 60
    ln = np.linalg.norm(b - a, axis=1)
    nseg = np.maximum(1, np.ceil(ln / seg)).astype(int)
    if nseg.sum() > MAX_SEGS:
        keep = sil.copy(); budget = MAX_SEGS - nseg[sil].sum()
        idx = np.flatnonzero(~sil); idx = idx[np.argsort(-ln[idx])]     # longest creases first
        cs = np.cumsum(nseg[idx]); idx = idx[cs <= max(budget, 0)]
        keep[idx] = True
        a, b, col, sil, ln, nseg = a[keep], b[keep], col[keep], sil[keep], ln[keep], nseg[keep]
        while nseg.sum() > MAX_SEGS and len(nseg):
            nseg = np.maximum(1, nseg // 2)
    grp = np.repeat(np.arange(len(a)), nseg)
    start = np.cumsum(nseg) - nseg
    j = np.arange(nseg.sum()) - start[grp]
    t0 = (j / nseg[grp])[:, None]; t1 = ((j + 1) / nseg[grp])[:, None]
    return a[grp] + (b[grp] - a[grp]) * t0, a[grp] + (b[grp] - a[grp]) * t1, col[grp]


def _shadow_masks(parts, cam, w, h, S):
    """(soft ground shadow, contact AO) as float arrays 0..1 at the supersampled canvas size."""
    q = 4; mw, mh = max(8, w * S // q), max(8, h * S // q)
    f = 1.0 / (q / S)                                             # final px -> mask px
    sh = Image.new("L", (mw, mh), 0); ao = Image.new("L", (mw, mh), 0)
    ds, da = ImageDraw.Draw(sh), ImageDraw.Draw(ao)
    lo_z = cam.lo[2]; tol = 0.6
    for p in parts:
        V, F = p["V0"], p["F0"]
        tri = V[F]
        G = cam.xy(cam.ground(tri)) * f                           # (n,3,2) mask px
        for poly in G.reshape(len(F), 6).tolist():
            ds.polygon(poly, fill=255)
        near = (tri[:, :, 2] < lo_z + tol).all(1)
        if near.any():
            A = cam.xy(tri[near] * [1, 1, 0] + [0, 0, lo_z]) * f
            for poly in A.reshape(len(A), 6).tolist():
                da.polygon(poly, fill=255); ds.polygon(poly, fill=140)
    sh = sh.filter(ImageFilter.GaussianBlur(10)); ao = ao.filter(ImageFilter.GaussianBlur(3))
    up = lambda m: np.asarray(m.resize((w * S, h * S), Image.BICUBIC), float) / 255.0
    return up(sh), up(ao)


def _draw(parts, view, size, bg, lo, hi, shadow=False, pad=None, base=None, lines=True):
    S = 2
    cam = _Cam(view, size, lo, hi, shadow=shadow, pad=pad)
    w, h = cam.w, cam.h; v = cam.v
    diag = parts[0]["diag"]
    if base is not None:
        img = base.convert("RGB").resize((w * S, h * S), Image.BILINEAR)
    else:
        img = Image.new("RGB", (w * S, h * S), bg)
    if shadow:
        m_sh, m_ao = _shadow_masks(parts, cam, w, h, S)
        d = np.clip(0.22 * m_sh + 0.35 * m_ao, 0, 0.6)[..., None]
        img = Image.fromarray(np.clip(np.asarray(img, float) * (1 - d), 0, 255).astype(np.uint8))
    dr = ImageDraw.Draw(img)
    polys, depths, cols = [], [], []
    for p in parts:
        V, F = p["V"], p["F"]
        P = V - cam.ctr
        tri = P[F]                                                # (n,3,3)
        n, ok = _face_normals(V, F)
        keep = ok & (n @ v > 1e-6)                                # back-face cull
        if not keep.any():
            continue
        tri, n = tri[keep], n[keep]
        polys.append(cam.xy(tri + cam.ctr, S)); depths.append((tri @ v).mean(1))
        cols.append(np.clip(np.array(p["rgb"], float)[None, :] * _shade(n, v)[:, None], 0, 255).astype(np.uint8))
    nf = 0
    if polys:
        poly = np.concatenate(polys); dep = np.concatenate(depths); col = np.concatenate(cols); nf = len(poly)
    segs_xy, segs_dep, segs_col = [], [], []
    if lines:
        bias = 0.004 * diag + 0.7 * diag / 60
        for p in parts:
            sg = _segments(p, cam, diag)
            if sg is None:
                continue
            s0, s1, c = sg
            segs_xy.append(np.concatenate([cam.xy(s0, S), cam.xy(s1, S)], 1))
            segs_dep.append((((s0 + s1) / 2 - cam.ctr) @ v) + bias); segs_col.append(c.astype(np.uint8))
    if nf or segs_xy:
        sxy = np.concatenate(segs_xy) if segs_xy else np.zeros((0, 4))
        sdep = np.concatenate(segs_dep) if segs_dep else np.zeros(0)
        scol = np.concatenate(segs_col) if segs_col else np.zeros((0, 3), np.uint8)
        alld = np.concatenate([dep, sdep]) if nf else sdep
        order = np.argsort(alld, kind="stable")                   # far -> near
        pl = poly.reshape(nf, 6).tolist() if nf else []
        pc = list(map(tuple, col.tolist())) if nf else []
        sl = sxy.tolist(); sc = list(map(tuple, scol.tolist()))
        poly_, line_ = dr.polygon, dr.line
        for i in order.tolist():
            if i < nf:
                poly_(pl[i], fill=pc[i], outline=pc[i])
            else:
                j = i - nf
                line_(sl[j], fill=sc[j], width=3)
    return img.resize((w, h), Image.LANCZOS), cam


def render_view(meshes, view, size=400, bg=BG, shadow=False):
    """meshes = [(trimesh.Trimesh, (r,g,b)), ...]; view in iso|top|front|side -> PIL.Image (size x size, or a (w,h) tuple).
    Feature lines and the three-point light always; the ground shadow only with shadow=True (iso); never callouts or gradients."""
    parts = _decimate(meshes)
    lo, hi = _bounds(parts)
    return _draw(parts, view, size, bg, lo, hi, shadow=shadow and view == "iso")[0]


def view_transform(meshes, view, size=400, shadow=False, pad=None):
    """world (x,y,z) mm -> pixel (x,y) of the image render_view / a sheet panel gives (for callers that draw on top)."""
    lo = np.min([np.asarray(m.vertices).min(0) for m, _ in meshes], axis=0); hi = np.max([np.asarray(m.vertices).max(0) for m, _ in meshes], axis=0)
    cam = _Cam(view, size, lo, hi, shadow=shadow and view == "iso", pad=pad)
    return lambda P: cam.xy(P)


# ---------------------------------------------------------------- text, callouts
def _font(px, bold=False):
    try:
        from annotate import font
        return font(px, bold)
    except Exception:
        pass
    try:
        return ImageFont.load_default(size=px)
    except Exception:
        return ImageFont.load_default()


def _num(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _tw(font, text):
    try:
        return int(font.getlength(text))
    except Exception:
        return len(text) * 10


def panel_pad(view, dims_mm, px=18):
    """(left, top, right, bottom) px a sheet/card ortho panel keeps free for its callouts."""
    f = _font(px, True)
    if view == "top":
        return (10, 10, 10, 10)
    top = 26 if px <= 18 else 12
    right = 10 + (14 + 10 + _tw(f, _num(dims_mm[2]) + " mm") + 4 if view == "front" else 0)
    return (10, top, right, 14 + 4 + px + 10)


def _callouts(img, cam, view, dims_mm, px=18):
    """width line under the silhouette (+ height line on the right for the front view); side shows the depth. INK at 60 % alpha."""
    if view not in ("front", "side"):
        return img
    f = _font(px, True)
    c = np.array([[x, y, z] for x in (cam.lo[0], cam.hi[0]) for y in (cam.lo[1], cam.hi[1]) for z in (cam.lo[2], cam.hi[2])])
    pts = cam.xy(c); x0, y0 = pts.min(0); x1, y1 = pts.max(0)
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    line = INK + (153,); solid = INK + (255,)
    yl = y1 + 12
    d.line([(x0, yl), (x1, yl)], fill=line, width=2); d.line([(x0, yl - 6), (x0, yl + 6)], fill=line, width=2); d.line([(x1, yl - 6), (x1, yl + 6)], fill=line, width=2)
    t = _num(dims_mm[0] if view == "front" else dims_mm[1]) + " mm"
    d.text(((x0 + x1) / 2 - _tw(f, t) / 2, yl + 6), t, fill=solid, font=f)
    if view == "front":
        xl = x1 + 14
        d.line([(xl, y0), (xl, y1)], fill=line, width=2); d.line([(xl - 6, y0), (xl + 6, y0)], fill=line, width=2); d.line([(xl - 6, y1), (xl + 6, y1)], fill=line, width=2)
        d.text((xl + 10, (y0 + y1) / 2 - px * 0.6), _num(dims_mm[2]) + " mm", fill=solid, font=f)
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def _gradient(w, h, bottom=0.96):
    """very soft vertical vignette: BG at the top, BG darkened 4 % at the bottom."""
    t = np.linspace(0, 1, h)[:, None, None] ** 1.5
    a = np.array(BG, float)[None, None, :] * (1 - (1 - bottom) * t)
    return Image.fromarray(np.broadcast_to(a, (h, w, 3)).astype(np.uint8))


def _slots(parts):
    names = {tuple(v): k for k, v in SLOT.items()}
    return sorted({names.get(tuple(p["rgb"]), 1) for p in parts})


def _dims(parts, dims_mm):
    lo, hi = _bounds(parts)
    return [float(x) for x in (dims_mm if dims_mm is not None else (hi - lo))]


def _panel(parts, view, size, lo, hi, dims, px):
    img, cam = _draw(parts, view, size, BG, lo, hi, pad=panel_pad(view, dims, px))
    return _callouts(img, cam, view, dims, px)


def _title_line(dr, x, y, title, dimtxt, size_t):
    fb, fr = _font(size_t, True), _font(size_t)
    dr.text((x, y), title, fill=INK, font=fb)
    dr.text((x + _tw(fb, title) + 16, y), "·  " + dimtxt, fill=INK, font=fr)


def sheet(meshes, out_png, title, dims_mm=None):
    """1200x900 PNG: hero iso (shadow, soft light) on the left, top/front/side with callouts stacked on the right, title strip."""
    parts = _decimate(meshes)
    lo, hi = _bounds(parts); dims = _dims(parts, dims_mm)
    canvas = Image.new("RGB", (1200, 900), BG); dr = ImageDraw.Draw(canvas)
    hero, _ = _draw(parts, "iso", (800, 800), BG, lo, hi, shadow=True, base=_gradient(800, 800))
    canvas.paste(hero, (0, 0))
    f = _font(16)
    for i, vw in enumerate(("top", "front", "side")):
        canvas.paste(_panel(parts, vw, (400, 290), lo, hi, dims, 18), (800, i * 290))
        dr.text((810, i * 290 + 8), vw, fill=INK, font=f)
        if i:
            dr.line([(800, i * 290), (1200, i * 290)], fill=(220, 212, 196), width=1)
    dr.line([(800, 0), (800, 870)], fill=(220, 212, 196), width=2)
    dr.line([(0, 800), (800, 800)], fill=(220, 212, 196), width=1)
    dimtxt = " x ".join(_num(v) for v in dims) + " mm"
    _title_line(dr, 24, 828, title, dimtxt, 28)
    slots = _slots(parts)
    if len(slots) > 1:
        x = 24; fs = _font(18)
        for s in slots:
            dr.rectangle([x, 874, x + 16, 890], fill=SLOT[s], outline=INK)
            lab = f"{s} {SLOT_NAMES.get(s, '')}"
            dr.text((x + 24, 872), lab, fill=INK, font=fs); x += 24 + _tw(fs, lab) + 26
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    canvas.save(out_png, optimize=True)
    return out_png


# ---------------------------------------------------------------- card
def _fmt_time(t):
    if t is None or t == "":
        return None
    if isinstance(t, (int, float)):
        m = int(round(float(t) / 60)); h, m = divmod(m, 60)
        return f"{h}h{m:02d}m" if h else f"{m}m"
    s = re.sub(r"\s*\d+\s*s\b", "", str(t)).replace(" ", "")
    return s or None


def chips_from_info(info, ncolours=1):
    """[(text, fill_rgb_or_None, outline_rgb_or_None)] built ONLY from what `info` (a report.json dict) says; nothing invented."""
    chips = []
    info = info if isinstance(info, dict) else {}
    pf = info.get("preflight") or {}
    verdict = str(pf.get("verdict") or "").upper().replace(" ", "")
    sup = str(pf.get("supports") or "").lower().strip()
    if verdict:
        if verdict in ("NO-GO", "NOGO", "FAIL", "NO_GO"):
            chips.append(("NO-GO", RED, None))
        elif "SUPPORT" in verdict or sup in ("on", "yes", "true", "auto", "needed"):
            chips.append(("GO + supports", AMBER, None))
        elif verdict in ("GO", "OK", "PASS"):
            chips.append(("GO · supports OFF" if sup in ("off", "no", "false") else "GO", GREEN, None))
        else:
            chips.append((verdict.title() if verdict != "CAUTION" else "CAUTION" + (" · supports OFF" if sup == "off" else ""), AMBER, None))
    sl = info.get("slice") or {}
    t = _fmt_time(sl.get("print_time")); g = sl.get("grams")
    if t or g:
        chips.append(("~" + " · ".join(x for x in (t, f"{float(g):.0f} g" if g not in (None, "") else None) if x), None, INK))
    if ncolours > 1:
        chips.append((f"{ncolours} colours", None, INK))
    if (info.get("fit") or {}).get("stamped"):
        chips.append(("NOT FIT-CHECKED", None, RED))
    return chips


def card(meshes, out_png, title, dims_mm=None, info=None):
    """1080x1350 phone card: shadowed hero iso, title + size, verdict/print/colour chips (only from `info`), top/front/side strip."""
    W, H = CARD_SIZE
    parts = _decimate(meshes)
    lo, hi = _bounds(parts); dims = _dims(parts, dims_mm)
    canvas = Image.new("RGB", (W, H), BG); dr = ImageDraw.Draw(canvas)
    HH = 820
    hero, _ = _draw(parts, "iso", (W, HH), BG, lo, hi, shadow=True, base=_gradient(W, HH, 1.0))
    canvas.paste(hero, (0, 0))
    dr.text((48, 826), title, fill=INK, font=_font(56, True))
    dr.text((48, 896), " x ".join(_num(v) for v in dims) + " mm", fill=INK, font=_font(32))
    chips = chips_from_info(info, len(_slots(parts)))
    fc = _font(30, True); x, y = 48, CARD_CHIPS_BAND[0] + 4
    for text, fill, outline in chips:
        wd = _tw(fc, text) + 44
        if x + wd > W - 48 and x > 48:
            x, y = 48, y + 62
        dr.rounded_rectangle([x, y, x + wd, y + 52], radius=26, fill=fill, outline=outline, width=3)
        dr.text((x + 22, y + 8), text, fill=(255, 255, 255) if fill else outline, font=fc)
        x += wd + 14
    tw_, th_ = 340, 260
    for i, vw in enumerate(("top", "front", "side")):
        canvas.paste(_panel(parts, vw, (tw_, th_), lo, hi, dims, 24), (15 + i * (tw_ + 15), H - th_ - 10))
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    canvas.save(out_png, optimize=True)
    return out_png


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stls", nargs="+", help="model.stl [other.stl@2 ...]  (@N = filament colour slot)")
    ap.add_argument("--out"); ap.add_argument("--title"); ap.add_argument("--json", action="store_true")
    ap.add_argument("--card", action="store_true", help="1080x1350 phone card instead of the 1200x900 sheet")
    ap.add_argument("--info", help="report.json: verdict / supports / print time chips on the card")
    a = ap.parse_args(argv)
    info = None
    if a.info:
        try:
            info = json.load(open(a.info))
        except (OSError, ValueError) as e:
            print(f"forge view: can't read --info {a.info} ({e.__class__.__name__}: {e})"); sys.exit(2)
    import trimesh
    t0 = time.time(); meshes = []
    for i, s in enumerate(a.stls):
        path, _, slot = s.partition("@")
        if not os.path.isfile(path):
            sys.exit(f"forge view: no such file {path}")
        m = trimesh.load(path, force="mesh")
        meshes.append((m, SLOT.get(int(slot) if slot.isdigit() else 1, SLOT[1])))
    first = os.path.abspath(a.stls[0].partition("@")[0])
    out = os.path.abspath(a.out) if a.out else os.path.splitext(first)[0] + ("_card.png" if a.card else "_view.png")
    title = a.title or os.path.splitext(os.path.basename(first))[0]
    if a.card:
        card(meshes, out, title, None, info)
    else:
        sheet(meshes, out, title)
    w, h = (1080, 1350) if a.card else (1200, 900)
    res = {"png": out, "w": w, "h": h, "faces": int(sum(len(m.faces) for m, _ in meshes)), "seconds": round(time.time() - t0, 2)}
    print(json.dumps(res) if a.json else f"quick view -> {out}")


if __name__ == "__main__":
    main()
