#!/usr/bin/env python3
"""fix: make ANY mesh (Meshy, Tripo, Hunyuan, a download) print-ready.  "Meshy makes it pretty, Mold3D makes it print."

    forge fix model.stl|obj|glb|3mf [--height MM | --size MM | --scale F] [--keep-pieces] [--no-orient] [--out DIR] [--json]

Six steps, each reported in one plain line:
  1 load     any STL / OBJ / GLB / 3MF, merged into one mesh (GLB is Y-up: turned upright)
  2 size     --height (tall) / --size (longest side) / --scale; with none, a model over 300 mm or under 5 mm is in the wrong units:
             it is scaled to 100 mm on its longest side and flagged ASSUMED
  3 junk     loose pieces under 1 % of the total volume are dropped (stray triangles, floating specks); --keep-pieces keeps them
  4 repair   watertight + manifold: merge vertices, drop degenerate/duplicate faces, fix normals, fill holes; if that is not enough
             the shape is rebuilt through a voxel remesh at 0.3 mm (the nozzle scale) so detail survives
  5 orient   the most stable pose: most bed contact, least support-needing overhang, centre of mass inside the footprint
             (stable poses + flat faces, scored with preflight's own numbers, the top three get the full preflight); --no-orient skips
  6 preflight  verdict on the result, then <name>_fixed.stl, the print-ready 3MF (supports box set), a Quick View and a report
Files go to <MOLD3D_OUT>/<name>/ (or --out DIR).  --height means tall as printed (set after the pose is chosen; with --no-orient, the model's own Z).  A detached detail under 1 % of the volume (letters floating over a sign) counts as junk:
use --keep-pieces for those."""
import argparse, json, math, os, sys, tempfile
import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

PITCH = 0.3          # mm: voxel size of the rebuild path (0.2-0.4 mm = a nozzle's worth of detail)
MAX_CELLS = 420      # never more than this many voxels along the longest side (memory)
JUNK_FRAC = 0.01
BIG_MM, SMALL_MM, ASSUME_MM = 300.0, 5.0, 100.0
RANK = {"GO": 0, "CAUTION": 1, "GO+SUPPORTS": 1, "NO-GO": 3}


def say(msg, quiet=False):
    print(msg, file=sys.stderr if quiet else sys.stdout, flush=True)


# ---------------------------------------------------------------- 1 load
def load(path):
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".stl", ".obj", ".glb", ".gltf", ".3mf", ".ply"):
        sys.exit(f"forge fix: I read STL, OBJ, GLB and 3MF files, not {ext or 'this'}")
    try:
        m = trimesh.load(path, force="mesh")
    except Exception as e:
        sys.exit(f"forge fix: could not read {path} ({e.__class__.__name__}: {e})")
    if not isinstance(m, trimesh.Trimesh) or len(m.faces) == 0:
        sys.exit(f"forge fix: {path} has no triangles to work with")
    if ext in (".glb", ".gltf"):                       # glTF is Y-up; printing is Z-up
        m.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
    return m


# ---------------------------------------------------------------- pieces
def piece_size(c):
    """size of a loose piece: its convex hull volume (a single stray triangle has none)."""
    try:
        return float(c.convex_hull.volume)
    except Exception:
        return 0.0


def drop_junk(m, frac=JUNK_FRAC):
    parts = m.split(only_watertight=False)
    if len(parts) < 2:
        return m, 0
    sz = np.array([piece_size(c) for c in parts])
    tot = sz.sum()
    keep = [i for i in range(len(parts)) if sz[i] >= frac * tot]
    if not keep:
        keep = [int(sz.argmax())]
    if len(keep) == len(parts):
        return m, 0
    out = trimesh.util.concatenate([parts[i] for i in keep])
    return out, len(parts) - len(keep)


# ---------------------------------------------------------------- 4 repair
def state(m):
    return {"watertight": bool(m.is_watertight and m.is_volume), "bodies": len(m.split(only_watertight=False)), "faces": int(len(m.faces))}


def tidy(m):
    m = m.copy()
    m.update_faces(m.nondegenerate_faces())
    m.update_faces(m.unique_faces())
    m.remove_unreferenced_vertices()
    m.merge_vertices()
    try:
        trimesh.repair.fix_inversion(m)
        trimesh.repair.fix_normals(m)
    except Exception:
        pass
    return m


def fan_fill(m):
    """close every open boundary loop with a fan around its centre (the voxel pass resolves any self-crossing)."""
    from collections import defaultdict
    f = np.asarray(m.faces)
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    key = np.sort(e, axis=1)
    _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    edges = e[cnt[inv.ravel()] == 1]
    if len(edges) == 0:
        return m
    nxt = defaultdict(list)
    for a, b in edges:
        nxt[int(a)].append(int(b))
    V = [np.asarray(m.vertices)]
    add_f, nv = [], len(m.vertices)
    seen = set()
    for a0 in list(nxt):
        while nxt[a0]:
            loop, a = [a0], a0
            while True:
                if not nxt[a]:
                    break
                b = nxt[a].pop()
                if b == a0:
                    break
                loop.append(b); a = b
                if len(loop) > len(edges) + 2:
                    break
            if len(loop) >= 3:
                c = np.asarray(m.vertices)[loop].mean(0)
                V.append(c[None]); ci = nv; nv += 1
                for i in range(len(loop)):
                    add_f.append([loop[(i + 1) % len(loop)], loop[i], ci])
    if not add_f:
        return m
    out = trimesh.Trimesh(np.vstack(V), np.vstack([f, np.array(add_f)]), process=False)
    return out


def voxel_rebuild(m, pitch=PITCH):
    """surface -> voxels -> close pinholes -> fill -> smooth -> marching cubes: always a closed, manifold shell."""
    from scipy import ndimage
    from skimage import measure
    pitch = max(pitch, float(max(m.extents)) / MAX_CELLS)
    v = m.voxelized(pitch)
    mat = ndimage.binary_closing(np.pad(v.matrix, 3), structure=ndimage.generate_binary_structure(3, 2), iterations=2)
    mat = ndimage.binary_fill_holes(mat)
    mat = ndimage.gaussian_filter(mat.astype(np.float32), 0.8)
    verts, faces, _, _ = measure.marching_cubes(mat, 0.5)
    verts = (verts - 3) * pitch + np.asarray(v.transform)[:3, 3]
    out = trimesh.Trimesh(verts, faces[:, ::-1])
    trimesh.repair.fix_normals(out)
    if out.volume < 0:
        out.invert()
    return out, pitch


def manifold_ok(m):
    try:
        import meshkit as mk
        mk.tm2mf(m)
        return True
    except Exception:
        return False


def repair(m, pitch=PITCH):
    """-> (mesh, how) where how is 'already watertight' | 'cleaned and holes filled' | 'rebuilt by voxel remesh at X mm'."""
    t = tidy(m)
    if t.is_watertight and t.is_volume and manifold_ok(t):
        return t, "already watertight, cleaned"
    trimesh.repair.fill_holes(t)
    if t.is_watertight and t.is_volume and manifold_ok(t):
        return t, "cleaned and holes filled"
    t2, p = voxel_rebuild(fan_fill(t), pitch)
    return t2, f"rebuilt by voxel remesh at {p:.2f} mm"


# ---------------------------------------------------------------- 5 orient
def _axis_rot(down):
    """rotation matrix that turns the unit vector `down` into -Z."""
    d = np.asarray(down, float); d /= np.linalg.norm(d)
    z = np.array([0, 0, -1.0])
    v = np.cross(d, z); c = float(d @ z)
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k * (1 / (1 + c))


def candidate_poses(t):
    """rotations (3x3) worth trying: as authored, the six axis lays, stable poses, and the biggest flat hull faces."""
    downs = [np.array([0, 0, -1.0])] + [np.array(a, float) for a in ((0, 0, 1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))]
    try:
        hull = t.convex_hull
        order = np.argsort(-np.array([hull.area_faces[f].sum() for f in hull.facets])) if len(hull.facets) else []
        for i in list(order)[:14]:
            downs.append(-hull.facets_normal[i])
        big = np.argsort(-hull.area_faces)[:10]
        for i in big:
            downs.append(-hull.face_normals[i])
    except Exception:
        pass
    try:
        for T in trimesh.poses.compute_stable_poses(t, n_samples=1)[0][:10]:
            downs.append(np.asarray(T)[2, :3] * -1)         # model-space direction that ends up pointing down
    except Exception:
        pass
    out = []
    for d in downs:
        d = d / np.linalg.norm(d)
        if all(float(d @ o) < 0.999 for o, _ in out):
            out.append((d, _axis_rot(d)))
    return out


def orient(t, bed, quiet=False, final_check=True):
    """returns (rotated+dropped mesh, info). Scores every candidate cheaply with preflight.pose_metrics, then runs the full preflight
    on the best three and keeps the one whose verdict is best (ties: the cheap score)."""
    import preflight
    cands = []
    for d, R in candidate_poses(t):
        m = preflight.pose_metrics(t, R, tol=1.0, nz=0.85)       # a scanned/AI 'flat' face is wavy: count the bottom mm
        ex = sorted(m["extents"][:2])
        fits = ex[1] <= bed[1] and ex[0] <= bed[0] and m["height"] <= bed[2]
        tip = 0.0 if m["com_margin_mm"] >= 3 else (3 - m["com_margin_mm"]) * 3 if m["com_margin_mm"] > -999 else 400
        score = (min(m["contact_mm2"], 3000) ** 0.5) * 8 - m["overhang_mm2"] * 0.05 - m["height"] * 0.3 - tip - (0 if fits else 1e6)
        cands.append({"R": R, "d": d, "m": m, "score": score, "fits": fits})
    cands.sort(key=lambda c: -c["score"])
    best = None
    for c in (cands[:4] if final_check else cands[:1]):
        pose, c["cut"] = flatten(place(t, c["R"]))
        c["mesh"] = pose
        if final_check:
            tmp = os.path.join(tempfile.mkdtemp(), "pose.stl"); pose.export(tmp)
            R_, _ = preflight.analyse(tmp)
            c["verdict"], c["pf"] = R_["verdict"], R_
        else:
            c["verdict"] = "GO"
        key = (RANK[c["verdict"]], -c["score"])
        if best is None or key < best[0]:
            best = (key, c)
    c = best[1]
    ident = float(c["d"] @ np.array([0, 0, -1.0])) > 0.999
    info = {"moved": not ident, "contact_mm2": round(c["m"]["contact_mm2"], 1), "overhang_mm2": round(c["m"]["overhang_mm2"], 1),
            "height_mm": round(float(c["mesh"].extents[2]), 1), "com_margin_mm": round(c["m"]["com_margin_mm"], 1), "tried": len(cands),
            "pose_verdict": c["verdict"], "flattened_mm": c["cut"]}
    return c["mesh"], info


def flatten(t, steps=(0.2, 0.4, 0.6, 0.8, 1.0, 1.4, 2.0)):
    """AI meshes have wavy or rounded 'flat' bases that touch the bed in a few specks. If the first layer is much smaller than the
    section 3 mm up, shave the base by the smallest cut (<= 2 mm) that gives a solid first layer (or the cut that helps most).
    -> (mesh, mm shaved)."""
    try:
        import meshkit as mk
        M = mk.tm2mf(t)
        area = lambda z: float(M.slice(z).area())
        ref, a0 = area(3.0), area(0.1)
        if ref <= 0 or a0 >= 0.6 * ref:
            return t, 0.0
        areas = {d: area(d + 0.1) for d in steps}
        good = [d for d in steps if areas[d] >= 0.6 * ref]
        d = good[0] if good else max(steps, key=lambda k: areas[k])
        if areas[d] < 2 * a0:
            return t, 0.0
        return place(mk.mf2tm(M.trim_by_plane([0, 0, 1], d).translate([0, 0, -d]))), d
    except Exception:
        return t, 0.0


def place(t, R=None):
    m = t.copy()
    if R is not None:
        m.apply_transform(np.vstack([np.hstack([R, np.zeros((3, 1))]), [0, 0, 0, 1]]))
    lo, hi = m.bounds
    m.apply_translation([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    return m


# ---------------------------------------------------------------- main
def run(a):
    import printer, preflight
    quiet = bool(a.json)
    P = lambda s: say(s, quiet)
    if not os.path.isfile(a.model):
        sys.exit(f"forge fix: no such file {a.model}")
    stem = os.path.splitext(os.path.basename(a.model))[0]
    out_dir = os.path.abspath(a.out) if a.out else os.path.join(os.environ.get("MOLD3D_OUT") or os.path.join(os.getcwd(), "mold3d"), stem)
    os.makedirs(out_dir, exist_ok=True)
    R = {"input": os.path.abspath(a.model), "steps": {}}
    bed = printer.bed()

    # 1 load
    m = load(a.model)
    s0 = state(m)
    R["steps"]["load"] = {"faces": s0["faces"], "bodies": s0["bodies"], "watertight": s0["watertight"], "extents_mm": [round(float(x), 2) for x in m.extents]}
    P(f"1 load     {os.path.basename(a.model)}: {s0['faces']:,} faces, {s0['bodies']} loose piece(s), {'watertight' if s0['watertight'] else 'NOT watertight'}, "
      f"{m.extents[0]:.1f} x {m.extents[1]:.1f} x {m.extents[2]:.1f} units")

    # 2 size (measured on the model WITHOUT its loose junk, so a stray speck far away cannot skew the size; junk is reported at step 3)
    junk = 0
    if not a.keep_pieces:
        m, junk = drop_junk(m)
    longest = float(max(m.extents))
    assumed = False
    if a.height and not a.no_orient:                   # tall AFTER the best pose is chosen: set at the end of step 5
        f = ASSUME_MM / longest; how = f"--height {a.height:g} mm tall (applied once the print pose is chosen, step 5)"
    elif a.height:
        f = a.height / max(float(m.extents[2]), 1e-9); how = f"--height {a.height:g} mm tall (the model's own up axis, since --no-orient)"
    elif a.size:
        f = a.size / longest; how = f"--size {a.size:g} mm on the longest side"
    elif a.scale:
        f = a.scale; how = f"--scale {a.scale:g}"
    elif longest > BIG_MM or longest < SMALL_MM:
        f = ASSUME_MM / longest; assumed = True
        how = f"ASSUMED size: it was {longest:g} units on its longest side (wrong units), so I scaled it to {ASSUME_MM:g} mm; pass --height/--size to set the real size"
    else:
        f = 1.0; how = f"kept as is ({longest:.1f} mm longest side looks like real millimetres)"
    m.apply_scale(f)
    R["steps"]["size"] = {"scale": f, "assumed": assumed, "longest_mm": round(float(max(m.extents)), 2), "note": how}
    P(f"2 size     {how} -> {m.extents[0]:.1f} x {m.extents[1]:.1f} x {m.extents[2]:.1f} mm")

    # 3 junk
    if a.keep_pieces:
        P("3 junk     --keep-pieces: every loose piece kept")
    else:
        P(f"3 junk     dropped {junk} loose piece(s) under {JUNK_FRAC * 100:g} % of the volume" if junk else "3 junk     no loose junk found")
    R["steps"]["junk"] = {"removed": junk, "kept_pieces": bool(a.keep_pieces)}

    # 4 repair
    before = state(m)
    m, how = repair(m)
    if "voxel" in how and not a.keep_pieces:
        m, j2 = drop_junk(m); junk += j2; R["steps"]["junk"]["removed"] = junk
    after = state(m)
    R["steps"]["repair"] = {"how": how, "before": before, "after": after}
    P(f"4 repair    {how}: watertight {'yes' if before['watertight'] else 'no'} -> {'yes' if after['watertight'] else 'NO'}, "
      f"bodies {before['bodies']} -> {after['bodies']}, faces {before['faces']:,} -> {after['faces']:,}")

    # 5 orient
    if a.no_orient:
        m = place(m)
        R["steps"]["orient"] = {"skipped": True}
        P("5 orient    --no-orient: kept the pose, dropped to the bed")
    else:
        m, oi = orient(m, bed, quiet)
        R["steps"]["orient"] = oi
        P(f"5 orient    {'turned to' if oi['moved'] else 'kept'} the most stable pose (best of {oi['tried']} tried): bed contact {oi['contact_mm2']:.0f} mm2, "
          f"overhang {oi['overhang_mm2']:.0f} mm2, {oi['height_mm']:.1f} mm tall, centre of mass {oi['com_margin_mm']:.1f} mm inside the footprint"
          + (f"; shaved {oi['flattened_mm']:g} mm off the wavy base for a solid first layer" if oi["flattened_mm"] else ""))
        if a.height:
            m.apply_scale(a.height / float(m.extents[2]))
            R["steps"]["size"].update({"scale": f * a.height / oi["height_mm"], "longest_mm": round(float(max(m.extents)), 2)})
            P(f"           sized to {a.height:g} mm tall -> {m.extents[0]:.1f} x {m.extents[1]:.1f} x {m.extents[2]:.1f} mm")

    # 6 preflight + files
    stl = os.path.join(out_dir, f"{stem}_fixed.stl")
    m.export(stl)
    pf, _ = preflight.analyse(stl)
    R["steps"]["preflight"] = {k: pf.get(k) for k in ("verdict", "supports", "supports_text", "bbox_mm", "volume_cm3", "contact_mm2", "bodies")}
    R["steps"]["preflight"]["issues"] = [{"level": i["level"], "code": i["code"], "msg": i["msg"], "fix": i.get("fix")} for i in pf["issues"]]
    files = {"stl": stl}
    if pf["verdict"] != "NO-GO":
        import export3mf
        on = pf["supports"] == "on"
        f3 = os.path.join(out_dir, f"{stem}_fixed" + ("_SUPPORTS-ON.3mf" if on else "_SUPPORTS-OFF.3mf"))
        export3mf.write_3mf(stl, f3, on); files["3mf"] = f3
    try:
        import quickview
        png = os.path.join(out_dir, f"{stem}_fixed_view.png")
        quickview.sheet([(m, quickview.SLOT[1])], png, stem + " (fixed)"); files["view"] = png
    except Exception as e:
        R["steps"]["view_error"] = repr(e)[:120]
    bx = pf["bbox_mm"]
    P(f"6 preflight [{pf['verdict']}] {bx[0]:g} x {bx[1]:g} x {bx[2]:g} mm, {pf['volume_cm3']} cm3; {pf['supports_text']}")
    for i in pf["issues"]:
        P(f"           {i['level']}: {i['msg']}" + (f"  (fix: {i['fix']})" if i.get("fix") else ""))
    if "3mf" not in files:
        P("           no 3MF written: preflight says NO-GO, so there is no safe supports setting yet (see the issues above)")

    fixed = []
    if not before["watertight"] and after["watertight"]:
        fixed.append("made it watertight")
    if junk:
        fixed.append(f"removed {junk} loose piece(s)")
    if a.height:
        fixed.append(f"sized it to {a.height:g} mm tall")
    elif assumed or a.size or a.scale:
        fixed.append(f"sized it to {max(m.extents):.0f} mm")
    if R["steps"].get("orient", {}).get("moved"):
        fixed.append("turned it to its best print pose")
    summary = f"Fixed: {', '.join(fixed) if fixed else 'nothing needed changing'}. Verdict {pf['verdict']}."
    R.update({"verdict": pf["verdict"], "supports": pf["supports"], "files": files, "summary": summary, "out_dir": out_dir,
              "final_mm": [round(float(x), 1) for x in m.extents]})
    rep = os.path.join(out_dir, f"{stem}_fix.txt")
    with open(rep, "w") as fh:
        fh.write(f"forge fix report: {os.path.basename(a.model)}\n{summary}\n\n" + json.dumps(R["steps"], indent=1) + "\n")
    files["report"] = rep
    with open(os.path.join(out_dir, f"{stem}_fix.json"), "w") as fh:
        json.dump(R, fh, indent=1)
    P(summary)
    P("files:\n  " + "\n  ".join(files.values()))
    if a.json:
        print(json.dumps(R))
    return 3 if pf["verdict"] == "NO-GO" else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="forge fix", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--height", type=float, help="final printed height in mm")
    g.add_argument("--size", type=float, help="final length of the longest side in mm")
    g.add_argument("--scale", type=float, help="multiply by this")
    ap.add_argument("--keep-pieces", action="store_true", help="do not drop small loose pieces")
    ap.add_argument("--no-orient", action="store_true", help="keep the pose (just drop it to the bed)")
    ap.add_argument("--out", help="folder for the files (default <MOLD3D_OUT>/<name>)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON (progress lines go to stderr)")
    sys.exit(run(ap.parse_args(argv)))


if __name__ == "__main__":
    main()
