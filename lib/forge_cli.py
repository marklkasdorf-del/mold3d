#!/usr/bin/env python3
"""forge <run|doctor|preflight|export|report|...> ...   (see bin/forge --help)
run <part_file> [--lane b123d|scad|bpy] [--spec spec.json] [--name N] [--no-render] [--section z=5] [--ref img] [--eevee]
  -> ./mold3d/<name>/{<name>.stl, views/, sheet.png, verify.json, REPORT.md, src.*, iter_NN/}. Exit 1 on FAIL."""
import argparse, json, os, shutil, subprocess, sys, shlex, time, io, contextlib, difflib
HERE = os.path.dirname(os.path.abspath(__file__))
FORGE = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import forge_env
import verify_lib as V

CAD_PY = forge_env.CAD_PY
# Designs go to ./mold3d/<name>/ in the directory forge was started from (override: $MOLD3D_OUT).
# Exported so every child process (which runs with cwd=lib/) writes to the same place.
os.environ["MOLD3D_OUT"] = forge_env.OUT
OPENSCAD = forge_env.find_openscad() or "openscad"

HINTS = {
    "watertight": "Mesh has holes. bpy: union operands with solver EXACT / fix text via forge_bpy.text(); b123d: check Solid is valid (part.is_valid); scad: remove coplanar faces (add 0.01 overlap in unions/differences).",
    "winding": "Flipped faces: recalc normals (bpy: bmesh recalc_face_normals) or rebuild the offending boolean.",
    "normals_outward": "Mesh is inside-out: flip normals / check the boolean operand order.",
    "non_empty": "Part has ~no volume: a boolean deleted it. Print volumes before/after each boolean; operands must share one coordinate frame.",
    "components": "Disconnected bodies. Overlap unions by ~0.01-0.1 mm so they fuse, or set spec components to the intended count (multi-part plates).",
    "bed_fit": "Too big for the bed: scale, split into parts with alignment keys, or rotate to fit.",
    "supports": "Reduce overhangs: re-orient, add chamfers (<=45 deg) instead of flat ceilings, or split the part so flat faces sit on the bed.",
    "min_wall": "Thicken the listed regions (>=1.2 mm for 0.4 nozzle; 2 mm for strength) at the cluster locations.",
    "spec_bbox": "Dimensions differ from spec: check units (1 unit = 1 mm), scale and which axis is which.",
    "spec_volume": "Volume outside expected range: a boolean probably dropped/duplicated geometry.",
    "render": "Previews are off (Blender didn't start). Everything else works. If Blender is installed and crashed (exit 139) inside a sandbox, re-run outside it.",
    "bed_contact": "Little surface on the bed: add a flat base/brim or flip the part so its biggest flat face is z-min.",
}


def lane_of(path, forced):
    if forced: return forced
    ext = os.path.splitext(path)[1].lower()
    if ext == ".scad": return "scad"
    if ext == ".py":
        txt = open(path).read()
        if "import bpy" in txt or "from bpy" in txt or "forge_bpy" in txt: return "bpy"
        if "build123d" in txt: return "b123d"
    sys.exit(f"forge: cannot infer lane for {path}; pass --lane b123d|scad|bpy")


def run_lane(lane, part, out_stl, parts_dir, log):
    env = dict(os.environ, FORGE_OUT_STL=out_stl, FORGE_PARTS_DIR=parts_dir, FORGE_LIB=os.path.join(FORGE, "lib"))
    env["PYTHONPATH"] = os.path.join(FORGE, "lib") + os.pathsep + env.get("PYTHONPATH", "")
    if lane == "scad" and not forge_env.find_openscad():
        sys.exit("forge: the OpenSCAD lane is off (OpenSCAD isn't installed). Everything else works. Install OpenSCAD or set OPENSCAD=/path, or use the b123d lane.")
    if lane == "b123d": cmd = [CAD_PY, part]
    elif lane == "scad": cmd = [OPENSCAD, "--backend=Manifold", "-o", out_stl, part]
    else: cmd = [os.path.join(FORGE, "bin", "blender_py"), part]
    print("forge: lane", lane, "->", " ".join(shlex.quote(c) for c in cmd))
    p = subprocess.run(cmd, env=env, cwd=os.path.dirname(os.path.abspath(part)), capture_output=True, text=True, timeout=900)
    open(log, "w").write(f"$ {' '.join(cmd)}\nrc={p.returncode}\n--- stdout\n{p.stdout}\n--- stderr\n{p.stderr}")
    if p.returncode != 0:
        tail = (p.stdout + p.stderr)[-1500:]
        hint = "\nHINT: Blender crashes at startup inside some agent sandboxes (no GPU access); re-run outside the sandbox." if p.returncode in (139, -11, -6, 134) or "sandbox" in tail.lower() else ""
        sys.exit(f"forge: part script FAILED (rc={p.returncode}). Log {log}\n{tail}{hint}")
    if not os.path.exists(out_stl) or os.path.getsize(out_stl) == 0:
        sys.exit(f"forge: part script exited 0 but wrote no STL at $FORGE_OUT_STL ({out_stl}). Export to os.environ['FORGE_OUT_STL'].")


def next_iter(d):
    n = [int(x[5:]) for x in os.listdir(d) if x.startswith("iter_") and x[5:].isdigit()] if os.path.isdir(d) else []
    return (max(n) + 1) if n else 1


def cmd_run(a):
    part = os.path.abspath(a.part)
    if not os.path.exists(part): sys.exit(f"forge: no such part file {part}")
    if a.ref: a.ref = os.path.abspath(a.ref)
    lane = lane_of(part, a.lane)
    name = a.name or os.path.splitext(os.path.basename(part))[0]
    od = os.path.join(forge_env.OUT, name); os.makedirs(od, exist_ok=True)
    for stale in ("views", "parts"): shutil.rmtree(os.path.join(od, stale), ignore_errors=True)
    for f in ("sheet.png", "verify.json", "REPORT.md"):
        if os.path.exists(os.path.join(od, f)): os.remove(os.path.join(od, f))
    stl = os.path.join(od, name + ".stl"); parts = os.path.join(od, "parts")
    if os.path.exists(stl): os.remove(stl)
    os.makedirs(parts, exist_ok=True)
    if a.spec and not os.path.isfile(a.spec): sys.exit(f"forge: no such spec file {os.path.abspath(a.spec)}")
    spec = json.load(open(a.spec)) if a.spec else {}
    if a.spec and os.path.abspath(a.spec) != os.path.join(od, "spec.json"): shutil.copy(a.spec, os.path.join(od, "spec.json"))   # forge report reads `assumed` from here
    run_lane(lane, part, stl, parts, os.path.join(od, "build.log"))
    try:
        sys.argv = ["clean", stl]
        import clean_stl; clean_stl.clean(stl)
    except Exception as e:
        print("forge: clean step failed (continuing, verify will tell):", e)
    res = V.verify(stl, spec, spec_dir=os.path.dirname(os.path.abspath(a.spec)) if a.spec else None)
    rows = res["checks"]
    # --- render
    render_ok = True
    if not a.no_render:
        summ = os.path.join(od, "_summary.txt")
        open(summ, "w").write("\n".join([f"{name}  [{res['status']}]  lane={lane}"] + [f"[{r['status']:4}] {r['name']}: {str(r['value'])[:30]}" for r in rows]))
        rc = [os.path.join(FORGE, "bin", "render"), stl, od, "--summary", summ]
        if a.section: rc += ["--section", a.section]
        if a.ref: rc += ["--ref", a.ref]
        if a.eevee: rc += ["--eevee"]
        if forge_env.find_blender():
            p = subprocess.run(rc, capture_output=True, text=True)
            open(os.path.join(od, "render.log"), "w").write(p.stdout + p.stderr)
            render_ok = p.returncode == 0 and os.path.exists(os.path.join(od, "sheet.png"))
        else:
            p = None; render_ok = False
        if os.path.exists(summ): os.remove(summ)
        if not render_ok:
            try:                                      # Blender off / crashed: Quick View still gives a picture (never a FAIL row)
                import quickview, trimesh
                m = trimesh.load(stl, force="mesh")
                quickview.sheet([(m, quickview.SLOT[1])], os.path.join(od, "sheet.png"), name, [float(x) for x in m.extents])
                rows.append(V.row("render", "PASS", None, "quick view (Blender off here); full annotated views need Blender"))
            except Exception as e:
                rows.append(V.row("render", "WARN", None, "previews are off (Blender isn't installed or didn't start, Quick View failed: %s). Everything else works. See %s/render.log" % (type(e).__name__, od)))
                if p: print(p.stdout[-800:], p.stderr[-800:])
    V.plain_rows(rows, spec)
    res["status"] = "FAIL" if any(r["status"] == "FAIL" for r in rows) else ("WARN" if any(r["status"] == "WARN" for r in rows) else "PASS")
    res["summary"] = {"green": sum(1 for r in rows if r["status"] == "PASS"), "total": len(rows), "not_green": [r["plain"] for r in rows if r["status"] != "PASS"]}
    res["lane"] = lane; res["name"] = name
    json.dump(res, open(os.path.join(od, "verify.json"), "w"), indent=1, default=str)
    # --- report
    L = [f"# forge report: {name}", "", f"**{res['status']}** | lane `{lane}` | bbox {res['info']['bbox_mm']} mm | vol {res['info']['volume_mm3']} mm3 | ~{res['info']['mass_g_pla']} g PLA", "",
         f"## Checks: {res['summary']['green']} of {res['summary']['total']} green", ""]
    for r in rows: L.append(f"- {r['status']}  {r['plain']}")
    L += ["", "<details><summary>numbers</summary>", "", "| check | status | value | detail |", "|---|---|---|---|"]
    for r in rows: L.append(f"| {r['name']} | {r['status']} | {r['value']} | {r['detail']} |")
    L.append("</details>")
    L += ["", "## Next step"]
    bad = [r for r in rows if r["status"] in ("FAIL", "WARN")]
    if not bad:
        L.append("All numeric checks pass. Now LOOK at `sheet.png` (Read it): does it match the intent (shape, hole positions, text legible, orientation)? Numbers catch print-ruining defects, renders catch coarse ones.")
    for r in bad:
        L.append(f"- **{r['status']} {r['name']}**: {HINTS.get(r['name'], r['detail'])}")
    if res["status"] != "FAIL":
        L.append("- Still view `sheet.png` / `views/*.png` before declaring done; use `--section z=<mm>` to inspect cavities.")
    L += ["", f"Files: `{stl}`, `{od}/sheet.png`, `{od}/views/`, `{od}/build.log`. Re-run: `forge/bin/forge run {part}" + (f" --spec {a.spec}" if a.spec else "") + f" --name {name}`"]
    open(os.path.join(od, "REPORT.md"), "w").write("\n".join(L) + "\n")
    # --- source + history
    shutil.copy(part, os.path.join(od, "src" + os.path.splitext(part)[1]))
    n = next_iter(od); it = os.path.join(od, f"iter_{n:02d}"); os.makedirs(it)
    for f in os.listdir(od):
        if f.startswith("iter_"): continue
        s = os.path.join(od, f); d = os.path.join(it, f)
        shutil.copytree(s, d) if os.path.isdir(s) else shutil.copy2(s, d)
    print("\n".join(L))
    print(f"\nforge: {res['status']}  (iteration {n}, saved {it})")
    sys.exit(1 if res["status"] == "FAIL" else 0)


def _doctor_body():
    ok = True
    def chk(label, good, fix="", required=True, off=None):
        nonlocal ok
        if off and not good and not required:
            print(f"  [optional] {off}\n        to turn it on: {fix}")
        else:
            print(f"  [{'ok' if good else ('MISSING' if required else 'optional')}] {label}" + ("" if good else f"\n        fix: {fix}"))
        if required: ok &= bool(good)
    import printer
    print("forge doctor")
    print(f"  [info] FORGE_ROOT={FORGE}")
    pr = printer.load()
    print(f"  [info] printer: {pr['name']}  bed {pr['bed']}  nozzle {pr['nozzle']}  (forge printer: thresholds + sources)")
    bl = forge_env.find_blender()
    chk("Blender (renders, showcase, heatmaps)", bl, "install Blender 4.x/5.x (https://www.blender.org) or set BLENDER=/path/to/blender", required=False,
        off="Renders, previews and heatmaps are off (Blender isn't installed). Everything else works.")
    if bl:
        p = subprocess.run([bl, "-b", "--python-expr", "import bpy;print('BLV',bpy.app.version_string)"], capture_output=True, text=True)
        good = "BLV" in p.stdout
        chk("Blender runs headless" + (" (" + p.stdout.split("BLV")[1].split()[0] + ")" if good else f" (exit {p.returncode})"), good,
            "exit 139/-11 usually means an agent sandbox is hiding the GPU: run this command outside the sandbox" if p.returncode in (139, -11, -6, 134) else "run Blender manually once; check OS security prompts", required=False)
    chk("openscad (only for the scad lane)", forge_env.find_openscad(), "install OpenSCAD 2021+ (a Manifold-backend nightly is best) or set OPENSCAD=...", required=False,
        off="The OpenSCAD part lane is off (OpenSCAD isn't installed). Everything else works.")
    chk(f"CAD python: {CAD_PY}", os.path.exists(CAD_PY), "python3.12 -m venv .venv-cad && .venv-cad/bin/pip install -r requirements-cad.txt")
    if os.path.exists(CAD_PY):
        p = subprocess.run([CAD_PY, "-c", "import build123d,trimesh,numpy,scipy,PIL;print(build123d.__version__)"], capture_output=True, text=True)
        chk("build123d + trimesh + numpy + scipy + pillow importable " + p.stdout.strip(), p.returncode == 0, "pip install -r requirements-cad.txt")
        p = subprocess.run([CAD_PY, "-c", "import manifold3d,shapely,pxr,cv2,skimage,fast_simplification,lxml,networkx;print('ok')"], capture_output=True, text=True)
        chk("CAD stack (manifold3d, usd-core, opencv, scikit-image, lxml, networkx ...)", "ok" in p.stdout, "pip install -r requirements-cad.txt")
    ai = forge_env.AI_PY
    have_ai = os.path.exists(ai) and ai != CAD_PY
    chk(f"AI python (text3d / looks): {ai}", have_ai, "python3.12 -m venv .venv-ai && .venv-ai/bin/pip install -r requirements-ai.txt", required=False,
        off="Text-to-3D and Looks Score are off (the AI environment isn't installed). Everything else works.")
    hub = os.path.join(os.environ.get("HF_HOME") or os.path.expanduser("~/.cache/huggingface"), "hub")
    for rid in ("models--SimianLuo--LCM_Dreamshaper_v7", "models--tencent--Hunyuan3D-2mini", "models--openai--clip-vit-base-patch32"):
        chk(f"model downloaded: {rid.split('--', 1)[1]}", os.path.isdir(os.path.join(hub, rid)), "downloaded on first `forge text3d` / `forge looks` run (see THIRD_PARTY_NOTICES.md for licenses)", required=False)
    hy = os.path.join(HERE, "text3d", "Hunyuan3D-2")
    chk("Hunyuan3D-2 source checkout (lib/text3d/Hunyuan3D-2)", os.path.isdir(hy), "git clone https://github.com/Tencent-Hunyuan/Hunyuan3D-2 lib/text3d/Hunyuan3D-2   (only for `forge text3d`)", required=False)
    chk("ffmpeg (showcase videos)", shutil.which("ffmpeg"), "install ffmpeg", required=False,
        off="Showcase videos are off (ffmpeg isn't installed). Everything else works.")
    _sl = printer.slicer()
    print("  [info] slicer:", (f"{_sl.get('app') or 'slicer'} on {_sl.get('host') or 'this machine'} (forge gcode gives print time, grams and a gcode file)" if _sl and _sl.get("bin")
          else "none set up. Print time and grams are off; everything else works (see reference/gcode.md)"))
    fj = os.path.join(FORGE, "knowledge", "fit.json")
    print("  [info] fit.json:", "calibrated" if os.path.exists(fj) else "NOT calibrated yet -> print the Fit Card (forge mech build fitcard)")
    print("\n" + ("all required dependencies present" if ok else "some required dependencies missing (see fixes above)"))
    print("note: Blender / OpenSCAD / GPU (MPS, CUDA) steps can crash inside agent sandboxes; run them outside one.")
    return ok


DOCTOR_TTL = 24 * 3600


def _doctor_cache_path():
    base = os.environ.get("MOLD3D_CACHE") or os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mold3d")
    return os.path.join(base, "doctor.json")


def cmd_doctor(a):
    """Full check takes ~20 s (it launches Blender), so a passing result is cached for 24 h. --fresh forces a re-check."""
    cp = _doctor_cache_path()
    key = {"root": FORGE, "cad_py": CAD_PY, "blender": os.environ.get("BLENDER", ""), "printer": os.environ.get("FORGE_PRINTER", "")}
    if not a.fresh:
        try:
            c = json.load(open(cp))
            age = time.time() - c["time"]
            if c.get("key") == key and c.get("ok") and 0 <= age < DOCTOR_TTL:
                print(c["text"], end="")
                print(f"\n(cached result from {int(age // 60)} min ago, good for 24 h. Re-check: forge doctor --fresh)")
                sys.exit(0)
        except (OSError, ValueError, KeyError, TypeError):
            pass
    buf = io.StringIO()
    class Tee:
        def write(self, t): buf.write(t); return sys.__stdout__.write(t)
        def flush(self): sys.__stdout__.flush()
    with contextlib.redirect_stdout(Tee()):
        ok = _doctor_body()
    if ok:
        try:
            os.makedirs(os.path.dirname(cp), exist_ok=True)
            json.dump({"time": time.time(), "ok": True, "key": key, "text": buf.getvalue()}, open(cp, "w"))
        except OSError:
            pass
    sys.exit(0 if ok else 1)


def cmd_topo(rest):
    """forge topo part.step [--face sN.fM | --near=x,y,z | --edges]: addressable faces/holes + plain-English features (lib/topo.py)."""
    sys.exit(subprocess.run([CAD_PY, os.path.join(HERE, "topo.py")] + rest).returncode)


def cmd_parts_find(rest):
    """forge parts-find "M3 socket head 12" [--download] [--limit N]: search the step.parts catalog (screws, bearings, motors, boards)."""
    sys.exit(subprocess.run([CAD_PY, os.path.join(HERE, "step_parts.py")] + rest).returncode)


def cmd_step2stl(rest):
    """forge step2stl in.step [out.stl]: convert a (downloaded) STEP into an STL dummy for `verify --assembly` / `--move-*` fit checks."""
    if not rest: sys.exit("usage: forge step2stl in.step [out.stl]")
    src = os.path.abspath(rest[0]); dst = os.path.abspath(rest[1]) if len(rest) > 1 else os.path.splitext(src)[0] + ".stl"
    code = ("import sys;from build123d import import_step,export_stl;s=import_step(sys.argv[1]);bb=s.bounding_box();"
            "export_stl(s,sys.argv[2],tolerance=0.01,angular_tolerance=0.1);print('wrote',sys.argv[2],'bbox mm',[round(v,2) for v in bb.size],'min',[round(v,2) for v in bb.min])")
    sys.exit(subprocess.run([CAD_PY, "-c", code, src, dst]).returncode)


def cmd_movecheck(rest):
    """forge movecheck model.stl|3mf [--json out]: bodies, per-joint min gap, fuse-risk area (<0.2 mm), overhang %. Same check for human + Max models."""
    sys.exit(subprocess.run([CAD_PY, os.path.join(HERE, "movecheck.py")] + rest).returncode)


def cmd_grade(rest):
    """forge grade attempt.stl truth.stl [--json out]: pose-free voxel IoU + chamfer/h95 mm vs a ground-truth mesh (e.g. step.parts STEP->STL)."""
    sys.exit(subprocess.run([CAD_PY, os.path.join(HERE, "grade.py")] + rest).returncode)


HG_PY = forge_env.AI_PY


def _cad(script, rest, cwd=None):
    sys.exit(subprocess.run([CAD_PY, os.path.join(HERE, script)] + rest, cwd=cwd or HERE).returncode)


def cmd_mech(rest):
    """forge mech list | build <name> [k=v..] | test [names]: MechKit verified print-in-place mechanisms."""
    sys.exit(subprocess.run([CAD_PY, "-m", "mechkit.cli"] + rest, cwd=HERE).returncode)


def cmd_heat(rest):
    """forge heat model.stl: preflight risk heatmap (red = needs support) rendered by Blender."""
    if not rest: sys.exit("usage: forge heat model.stl")
    stl = os.path.abspath(rest[0]); ply = os.path.splitext(stl)[0] + "_heat.ply"; png = os.path.splitext(stl)[0] + "_heat.png"
    subprocess.run([CAD_PY, os.path.join(HERE, "preflight.py"), stl, "--heat", ply])
    r = subprocess.run([os.path.join(FORGE, "bin", "blender_py"), os.path.join(HERE, "heat_render.py"), ply, png], capture_output=True)
    print("heat ->", png.replace(".png", "_iso.png"), png.replace(".png", "_under.png")); sys.exit(r.returncode)


# ---------------------------------------------------------------- argument handling
# Every sub-script runs with cwd=lib/, so a path the user typed relative to THEIR folder must be made absolute first.
FILE_EXT = (".stl", ".3mf", ".step", ".stp", ".obj", ".ply", ".glb", ".usdz", ".json", ".jpg", ".jpeg", ".png", ".heic", ".pdf", ".py", ".scad", ".gcode")
PATH_FLAGS = ("--out", "--output", "-o", "--parts", "--spec", "--ref", "--dst", "--json")   # values are paths even if they don't exist yet
INPUT_CMDS = ("contents", "verify", "preflight", "flexify", "ar", "split", "heat", "export", "report", "view", "remix", "showcase", "looks", "movecheck", "topo", "photofit", "plate", "step2stl", "mount", "gcode", "review", "fix")


def absargs(cmd, rest):
    """Make every path argument absolute (relative to the caller's cwd); fail plainly if an input file is missing."""
    out, flag_val = [], False
    first_input = True
    piece_val = False
    for x in rest:
        if flag_val:
            out.append(os.path.abspath(x)); flag_val = False; continue
        if piece_val:                                  # --piece NAME=a.stl@1,b.stl@2: each part path relative to the caller
            name, _, parts = x.partition("=")
            out.append(name + "=" + ",".join(os.path.abspath(f) + ("@" + s if s else "") for f, _, s in (t.partition("@") for t in parts.split(","))))
            piece_val = False; continue
        if x == "--piece":
            out.append(x); piece_val = True; continue
        if x in PATH_FLAGS and not (cmd == "fix" and x == "--json"):   # fix --json is a plain switch
            out.append(x); flag_val = True; continue
        if x.startswith("-") and "=" in x and x.split("=", 1)[0] in PATH_FLAGS:
            k, v = x.split("=", 1); out.append(k + "=" + os.path.abspath(v)); continue
        if x.startswith("-"):
            out.append(x); continue
        if cmd == "view" and "@" in x:                 # other.stl@2: the part path relative to the caller, @slot kept
            f, _, sl = x.rpartition("@")
            out.append(os.path.abspath(f) + "@" + sl); continue
        looks_like_path = os.sep in x or x.lower().endswith(FILE_EXT)
        if cmd in INPUT_CMDS and x.lower().endswith(FILE_EXT) and not os.path.exists(x) and (first_input or cmd == "plate"):
            sys.exit(f"forge {cmd}: file not found: {os.path.abspath(x)}  (paths are relative to {os.getcwd()})")
        if os.path.exists(x) and (looks_like_path or (cmd in INPUT_CMDS and first_input)):
            out.append(os.path.abspath(x))
        else:
            out.append(x)
        first_input = False
    return out


COMMANDS = [
    ("Make something", [
        ("make", "box | keychain | sign | stand | holder | lithophane from your numbers (clearances from fit.json)"),
        ("mount", "init|card|measure-card|numbers|comb|result|build: photo of the spot -> a part that fits it"),
        ("remix", "<stl> text | keychain | magnets | thicken | fit-head | flat | mirror | scale | finish: upgrade a download"),
        ("plate", "<stl...> --fill | --copies N: pack the bed, per-item cost"),
        ("mech", "list | build <name> | test | ratio: verified print-in-place mechanisms (fitcard, gyro, planetary, balisong...)"),
        ("flexify", "<stl>: turn any creature mesh into a print-in-place flexi"),
        ("sculpt", "[out.stl]: SDF organic-body lane (gecko recipe)"),
        ("text3d", "\"idea\" [--base N] [--flexi] [--helmet]: local text-to-3D figure (needs the AI env)"),
        ("gridfinity", "bin | base: Gridfinity bins and baseplates to spec"),
        ("run", "<part.py|.scad> [--spec spec.json] [--name N]: build your own code-CAD part, verify, render"),
    ]),
    ("Will it print?", [
        ("verify", "<stl> [--spec spec.json]: every requirement as PASS/FAIL in plain words, 'N of N green'"),
        ("fix", "<stl|obj|glb> [--height MM|--size MM|--scale F] [--keep-pieces] [--no-orient]: any AI/downloaded mesh -> watertight, sized, no junk, best pose, verdict + 3MF"),
        ("preflight", "<stl> [--orient] [--slice]: verdict (GO / GO+SUPPORTS / NO-GO) and the supports decision"),
        ("heat", "<stl>: red/yellow support heatmap"),
        ("movecheck", "<stl|3mf>: bodies, per-joint gap, fuse risk"),
        ("split", "<stl>: cut a too-big model into bed-sized pieces with pins"),
        ("fit", "show | set <key> <mm> --from \"...\": the one clearance table for your printer"),
    ]),
    ("Hand off", [
        ("view", "<stl> [b.stl@2 ...] [--card]: quick picture (no Blender needed); --card = phone card"),
        ("gcode", "<dir|stl> [--drive] [--gif]: slice on your real slicer (stock profile), check the gcode, toolpath picture"),
        ("report", "<dir|stl>: the Print Report (verdict, gaps, time, files) plus the print-ready 3MF"),
        ("review", "<photo> [photo2 photo3] --json review.json [--design dir] | history [--card]: Moldy rates a photo of your print (1080x1350 card), logged for the next Print Report"),
        ("export", "<stl> [--supports on|off|auto] | --piece NAME=a.stl@1,b.stl@2 ...: 3MF with the supports checkbox (and colour parts) baked in"),
        ("contents", "<3mf> [--expect JSON]: what is really in the file (pieces, colours, supports, what shows from the top) vs what was asked"),
        ("ar", "<stl>: real-size AR preview (USDZ for iPhone/Vision Pro, GLB for Quest)"),
        ("showcase", "<dir|stl>: video + GIF + listing kit"),
    ]),
    ("Find real dimensions", [
        ("parts-find", "\"M3 socket head 12\" [--download]: look up screws, bearings, motors, boards"),
        ("step2stl", "<in.step> [out.stl]: STEP to STL dummy for fit checks"),
        ("photofit", "mat | <photo.jpg>: calibration mat, then an exact outline of an object from a photo"),
        ("topo", "<part.step>: addressable faces and holes"),
        ("looks", "<stl> --target \"x\": recognizability score (needs the AI env)"),
        ("grade", "<attempt.stl> <truth.stl>: shape match vs a reference mesh"),
    ]),
    ("Setup", [
        ("doctor", "[--fresh]: check the install (result cached for 24 h)"),
        ("printer", "[list | use <name>]: the active printer profile, every threshold with its source"),
    ]),
]


def print_help():
    print("forge: Mold3D command line.  usage: forge <command> [args]   (forge <command> --help for details)\n")
    for title, cmds in COMMANDS:
        print(title)
        for n, d in cmds:
            print(f"  {n:<11} {d}")
        print()
    print("Designs are written to ./mold3d/<name>/ in the folder you run forge from (set $MOLD3D_OUT to change).")
    print("Paths you type are relative to your current folder.")


ALL_CMDS = [n for _, cs in COMMANDS for n, _ in cs]


NEW = {
    "mech": cmd_mech,
    "fit": lambda r: _cad("fit.py", r or ["show"]),
    "printer": lambda r: _cad("printer.py", r or ["show"]),
    "flexify": lambda r: _cad("flexify.py", r),
    "preflight": lambda r: _cad("preflight.py", r),
    "fix": lambda r: _cad("fix.py", r),
    "verify": lambda r: _cad("verify_cli.py", r),
    "heat": cmd_heat,
    "report": lambda r: _cad("report.py", r),
    "view": lambda r: _cad("quickview.py", r),
    "export": lambda r: _cad("export3mf.py", r),
    "contents": lambda r: _cad("contents3mf.py", r),
    "text3d": lambda r: sys.exit(subprocess.run([os.path.join(HERE, "text3d", "text3d.sh")] + r).returncode),
    "ar": lambda r: _cad("ar.py", r),
    "showcase": lambda r: _cad("showcase.py", r),
    "gridfinity": lambda r: _cad("gridfinity.py", r),
    "photofit": lambda r: _cad("photofit.py", r),
    "split": lambda r: _cad("split.py", r),
    "sculpt": lambda r: _cad("sculpt.py", r),
    "looks": lambda r: sys.exit(subprocess.run([HG_PY, os.path.join(HERE, "looks.py")] + r, cwd=HERE).returncode),
    "remix": lambda r: _cad("remix.py", r),
    "gcode": lambda r: _cad("gcode.py", r),
    "review": lambda r: _cad("review.py", r),
    "make": lambda r: _cad("make.py", r),
    "mount": lambda r: _cad("mount.py", r),
    "plate": lambda r: _cad("plate.py", r),
    "topo": cmd_topo, "parts-find": cmd_parts_find, "step2stl": cmd_step2stl, "movecheck": cmd_movecheck, "grade": cmd_grade,
}


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help", "help"):
        print_help(); sys.exit(0)
    cmd = argv[0]
    if cmd in NEW:
        NEW[cmd](absargs(cmd, argv[1:]))
    elif cmd in ("run", "doctor"):
        ap = argparse.ArgumentParser(prog="forge " + cmd)
        if cmd == "run":
            ap.add_argument("part"); ap.add_argument("--lane", choices=["b123d", "scad", "bpy"]); ap.add_argument("--spec"); ap.add_argument("--name")
            ap.add_argument("--no-render", action="store_true"); ap.add_argument("--section"); ap.add_argument("--ref"); ap.add_argument("--eevee", action="store_true")
        else:
            ap.add_argument("--fresh", action="store_true", help="ignore the 24 h cache and re-check everything (slow: launches Blender)")
        a = ap.parse_args(argv[1:])
        cmd_run(a) if cmd == "run" else cmd_doctor(a)
    else:
        near = difflib.get_close_matches(cmd, ALL_CMDS, n=1)
        sys.exit(f"forge: unknown command '{cmd}'." + (f" Did you mean '{near[0]}'?" if near else "") + " Run `forge --help` for the list.")


if __name__ == "__main__":
    main()
