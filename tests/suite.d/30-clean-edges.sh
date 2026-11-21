# tests/suite.d/30-clean-edges.sh: sourced by tests/run_suite.sh (SUITE_MAIN=1), or run alone
if [ -z "${SUITE_MAIN:-}" ]; then
  . "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"; L="$F/lib"; T="$F/out/tests_v2"; mkdir -p "$T"; pass=0; fail=0
  ok() { echo "PASS  $1"; pass=$((pass+1)); }; no() { echo "FAIL  $1  ($2)"; fail=$((fail+1)); }
  cd "$L"; _alone=1
fi
# Clean Edges: bed chamfer (b-rep for make parts, layer-exact mesh path for downloads), stand v2, remix finish
CE_D="$T/clean-edges"; rm -rf "$CE_D"; mkdir -p "$CE_D"; CE_M="$CE_D/m"; export CE_D CE_M
cd "$L"

# CE1 mesh chamfer known answers on a 40x40x10 block (c 0.4, step 0.1): width at z=0.05 39.30, 0.35 39.90, 0.5 40.00; volume removed 12.72
"$CAD" - "$CE_D" <<'PY' && ok "CE1 mesh chamfer on a 40x40x10 block: widths 39.30/39.90/40.00, 12.72 mm3 removed, bbox same, 1 component" || no "CE1 mesh chamfer" "known answers differ"
import sys, numpy as np; sys.path.insert(0, '.')
import meshkit as mk, finish
M = mk.box(-20, -20, 0, 20, 20, 10)
O, i = finish.mesh_bed_chamfer(M, 0.4, step=0.1)
def width(Mf, z):
    P = np.concatenate([np.asarray(p) for p in Mf.slice(z).to_polygons()]); return float(np.ptp(P[:, 0]))
for z, w in ((0.05, 39.30), (0.35, 39.90), (0.5, 40.00)):
    assert abs(width(O, z) - w) <= 0.02, (z, width(O, z))
exp = 0.1 * sum(160 * d - 4 * d * d for d in (.35, .25, .15, .05))
assert abs((M.volume() - O.volume()) - exp) <= 0.3, (M.volume() - O.volume(), exp)
assert np.allclose(M.bounding_box(), O.bounding_box(), atol=1e-6) and len(O.decompose()) == 1
mk.save(O, sys.argv[1] + "/ce1_out.stl"); mk.save(M, sys.argv[1] + "/ce1_in.stl")
PY

# CE2 holes get it too: 6.00 mm through-hole -> 6.70 at z=0.05, 6.00 at z=0.5
"$CAD" - <<'PY' && ok "CE2 hole rims: 6.00 mm hole is 6.70 at z=0.05 and 6.00 at z=0.5" || no "CE2 hole chamfer" "known answers differ"
import sys, numpy as np; sys.path.insert(0, '.')
import meshkit as mk, finish
M = mk.box(-20, -20, 0, 20, 20, 10) - mk.cyl(3.0, -1, 11, seg=96)
O, i = finish.mesh_bed_chamfer(M, 0.4)
def hole_d(Mf, z):
    for p in Mf.slice(z).to_polygons():
        P = np.asarray(p)
        if abs(P[:, 0].min()) < 10 and np.ptp(P[:, 0]) < 20: return float(np.ptp(P[:, 0]))
assert abs(hole_d(O, 0.05) - 6.70) <= 0.05 and abs(hole_d(O, 0.5) - 6.00) <= 0.05, (hole_d(O, 0.05), hole_d(O, 0.5))
PY

# CE3 overhangs untouched: T shape -> volume above z=0.4 identical, bbox identical
"$CAD" - <<'PY' && ok "CE3 T shape: volume above z=0.4 identical (+-0.01 mm3), bbox identical" || no "CE3 overhang" "volume above 0.4 changed"
import sys, numpy as np; sys.path.insert(0, '.')
import meshkit as mk, finish
T = mk.box(-5, -5, 0, 5, 5, 20) + mk.box(-20, -5, 16, 20, 5, 20)
O, i = finish.mesh_bed_chamfer(T, 0.4)
above = lambda Mf: float(Mf.trim_by_plane([0, 0, 1], 0.4).volume())
assert abs(above(O) - above(T)) <= 0.01, (above(O), above(T))
assert np.allclose(T.bounding_box(), O.bounding_box(), atol=1e-6)
PY

# CE4 thin-spot guard: a 0.6 mm fin on the bed stays; thin_spots_kept == 1
"$CAD" - <<'PY' && ok "CE4 thin-spot guard: 0.6 mm fin keeps its first layer (within 10 %), thin_spots_kept == 1" || no "CE4 thin spot" "fin was thinned"
import sys; sys.path.insert(0, '.')
import meshkit as mk, finish
M = mk.box(-10, -10, 0, 10, 10, 5) + mk.box(15, -10, 0, 15.6, 10, 5)
O, i = finish.mesh_bed_chamfer(M, 0.4)
fin = lambda Mf: float(Mf.slice(0.05).decompose()[-1].area()) if False else sum(c.area() for c in Mf.slice(0.05).decompose() if c.area() < 20)
assert i["thin_spots_kept"] == 1, i
assert abs(fin(O) - fin(M)) <= 0.1 * fin(M), (fin(O), fin(M))
PY

# CE5/CE6 remix finish CLI on CE1's block: JSON inset 0.35, ~12.7 mm3, PNG 800x800; second run = changed false, no new file, exit 0; --force re-applies
cp "$CE_D/ce1_in.stl" "$CE_D/blk.stl"
"$CAD" remix.py "$CE_D/blk.stl" finish > "$CE_D/blk1.json" 2> "$CE_D/blk1.err"; CE_RC1=$?
"$CAD" - "$CE_D" $CE_RC1 <<'PY' && ok "CE6 remix finish: first_layer_inset_mm 0.35, ~12.7 mm3 removed, <in>_finish.png 800x800, exit 0" || no "CE6 remix finish" "see $CE_D/blk1.json"
import sys, json
from PIL import Image
d = sys.argv[1]; j = json.load(open(d + "/blk1.json"))
assert sys.argv[2] == "0" and j["changed"] and abs(j["first_layer_inset_mm"] - 0.35) <= 0.03 and abs(j["volume_removed_mm3"] - 12.7) <= 0.3, j
assert Image.open(d + "/blk_finish.png").size == (800, 800)
PY
cp "$CE_D/blk_finish.stl" "$CE_D/blk2.stl"; before=$(ls -1 "$CE_D" | grep -c '^blk2_')
"$CAD" remix.py "$CE_D/blk2.stl" finish > "$CE_D/log_blk2.json" 2>&1; CE_RC2=$?; after=$(ls -1 "$CE_D" | grep -c '^blk2_')
"$CAD" remix.py "$CE_D/blk2.stl" finish --force --no-png > "$CE_D/log_blk3.json" 2>&1; CE_RC3=$?
"$CAD" - "$CE_D" $CE_RC2 $CE_RC3 $before $after <<'PY' && ok "CE5 remix finish is idempotent: already chamfered -> changed false, no new file, exit 0; --force re-applies" || no "CE5 idempotent" "see $CE_D/log_blk2.json"
import sys, json
d = sys.argv[1]; a = json.load(open(d + "/log_blk2.json")); b = json.load(open(d + "/log_blk3.json"))
assert sys.argv[2] == "0" and a["changed"] is False and "nothing changed" in a["summary"], a
assert sys.argv[4] == sys.argv[5], "a file was written"
assert sys.argv[3] == "0" and b["changed"] is True, b
PY

# CE7 make box slide + press: check.ok, outer width at z=0.05 smaller than at z=1.0 by 0.7, finish.method brep, STEP = STL volume; --no-finish equal widths
for CE_LID in slide press; do MOLD3D_OUT="$CE_M" "$CAD" make.py box 80 60 40 --lid $CE_LID > "$CE_D/box_$CE_LID.log" 2>&1; done
MOLD3D_OUT="$CE_M/raw" "$CAD" make.py box 80 60 40 --lid slide --no-finish > "$CE_D/box_raw.log" 2>&1
"$CAD" - "$CE_M/make" <<'PY' && ok "CE7 make box slide+press: check ok, bed width 0.70 smaller than at z=1, method brep, STEP = STL volume; --no-finish = equal widths" || no "CE7 box" "see $CE_D/box_*.log"
import sys, json, numpy as np, trimesh
from build123d import import_step
d = sys.argv[1]
def width(path, z):
    t = trimesh.load(path); s = t.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1]); return float(np.ptp(s.vertices[:, 0]))
for lid in ("slide", "press"):
    f = f"{d}/box_80x60x40_{lid}"; m = json.load(open(f + "/make.json"))
    assert m["check"]["ok"] is True and m["finish"]["method"] == "brep", (lid, m["check"], m["finish"])
    assert "0.4 mm bed chamfer" in m["recipe"], m["recipe"]
    dw = width(f + "/box.stl", 1.0) - width(f + "/box.stl", 0.05)
    assert abs(dw - 0.7) <= 0.1, (lid, dw)
    vs = import_step(f + "/box.step").volume; vm = trimesh.load(f + "/box.stl").volume
    assert abs(vs - vm) / vm < 0.005, (lid, vs, vm)
raw = f"{d}/../raw/make/box_80x60x40_slide/box.stl"
assert abs(width(raw, 1.0) - width(raw, 0.05)) < 0.02
PY

# CE8 keychain 1c/2c on CLEAN: base top 3.00, text bottom 3.00, no overlap, 1c/2c volume within 1 %, base narrower at z=0.05
MOLD3D_OUT="$CE_M" "$CAD" make.py keychain CLEAN --colors 1 > "$CE_D/kc1.log" 2>&1; MOLD3D_OUT="$CE_M" "$CAD" make.py keychain CLEAN --colors 2 > "$CE_D/kc2.log" 2>&1
"$CAD" - "$CE_M/make" <<'PY' && ok "CE8 keychain CLEAN 1c/2c: base top 3.00 = text bottom 3.00, overlap < 0.01, volumes within 1 %, bed edge chamfered" || no "CE8 keychain" "see $CE_D/kc*.log"
import sys, json, numpy as np, trimesh
d = sys.argv[1]; base = trimesh.load(d + "/keychain_CLEAN_2c/base.stl"); text = trimesh.load(d + "/keychain_CLEAN_2c/text.stl")
assert abs(base.bounds[1][2] - 3.0) < 0.01 and abs(text.bounds[0][2] - 3.0) < 0.01, (base.bounds, text.bounds)
assert base.intersection(text, engine="manifold").volume < 0.01
one = trimesh.load(d + "/keychain_CLEAN/keychain.stl"); assert abs(base.volume + text.volume - one.volume) / one.volume < 0.01
w = lambda t, z: float(np.ptp(t.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1]).vertices[:, 0]))
assert w(base, 0.05) < w(base, 1.0) - 0.5, (w(base, 0.05), w(base, 1.0))
m = json.load(open(d + "/keychain_CLEAN/make.json")); assert m["finish"]["method"] == "brep", m["finish"]
PY

# CE9 stand v2 (iPhone Air, 65 deg)
MOLD3D_OUT="$CE_M" "$CAD" make.py stand --device "iPhone Air" > "$CE_D/stand.log" 2>&1
"$CAD" - "$CE_M/make/stand_iPhoneAir_65deg" <<'PY' && ok "CE9 stand v2: 1 solid, slot 10.64 (section), back face 65 deg, bed chamfered, make.json keys unchanged" || no "CE9 stand" "see $CE_D/stand.log"
import sys, json, math, numpy as np, trimesh
d = sys.argv[1]; t = trimesh.load(d + "/stand.stl")
assert len(t.split(only_watertight=False)) == 1 and t.is_watertight
def crossings(z, x=20.0):                                   # y values where the section at height z crosses the plane x = 20 (clear of the cable notch)
    s = t.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1]); ys = []
    for seg in s.discrete:
        for p, q in zip(seg[:-1], seg[1:]):
            if (p[0] - x) * (q[0] - x) < 0:
                ys.append(p[1] + (x - p[0]) / (q[0] - p[0]) * (q[1] - p[1]))
    return sorted(ys)
def gap(z):
    ys = crossings(z); return ys[2] - ys[1]                 # lip back face -> support front face
g = 2 * gap(7.0) - gap(9.0)                                # the two straight faces, extended down to the base top (z = 5)
assert abs(g - 10.64) <= 0.1, g
fn, fa = t.face_normals, t.area_faces
sel = (fn[:, 1] > 0.8) & (fn[:, 2] < -0.2) & (fa > 50.0)          # the big flat back face of the support (fillet slivers are tiny)
nv = (fn[sel] * fa[sel][:, None]).sum(0); nv /= np.linalg.norm(nv)
ang = float(np.degrees(np.arccos(-nv[2]))); assert abs(ang - 65.0) <= 0.5, ang
w = lambda z: float(np.ptp(t.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1]).vertices[:, 1]))
assert w(0.05) < w(1.0) - 0.5, (w(0.05), w(1.0))
m = json.load(open(d + "/make.json")); assert {"slot_mm", "angle_deg", "device"} <= set(m) and m["finish"]["method"] == "brep" and m["slot_mm"] == 10.64, m
PY

# CE10 preflight still GO on every finished make output
MOLD3D_OUT="$CE_M" "$CAD" make.py sign HI --colors 1 > "$CE_D/sign.log" 2>&1
MOLD3D_OUT="$CE_M" "$CAD" make.py holder --dims 60x30x20 > "$CE_D/holder.log" 2>&1
for CE_A in "box 80 60 40 --lid slide" "box 80 60 40 --lid press" "keychain CLEAN --colors 1" "sign HI --colors 1" "holder --dims 60x30x20" "stand --device iPhone\ Air"; do
  eval MOLD3D_OUT="$CE_M/raw" "$CAD" make.py $CE_A --no-finish > /dev/null 2>&1
done
"$CAD" - "$CE_M/make" "$CE_D" <<'PY' && ok "CE10 preflight: keychain, sign, holder, stand GO; box/lids no worse than --no-finish (v2.5.0 boxes are CAUTION: 2.0 mm walls)" || no "CE10 preflight" "see $CE_D/pf_*.json"
import sys, json, subprocess, os
d, o = sys.argv[1], sys.argv[2]
files = [f"{d}/box_80x60x40_slide/box.stl", f"{d}/box_80x60x40_slide/lid.stl", f"{d}/box_80x60x40_press/box.stl", f"{d}/box_80x60x40_press/lid.stl",
         f"{d}/keychain_CLEAN/keychain.stl", f"{d}/sign_HI/sign.stl", f"{d}/holder_screws/holder.stl", f"{d}/stand_iPhoneAir_65deg/stand.stl"]
rank = {"GO": 0, "CAUTION": 1, "GO+SUPPORTS": 1, "NO-GO": 3}
def verdict(f, j):
    subprocess.run([sys.executable, "preflight.py", f, "--json", j], capture_output=True); r = json.load(open(j)); return r["verdict"], r["supports"] if "supports" in r else None
bad = []
for i, f in enumerate(files):
    v, sup = verdict(f, f"{o}/pf_{i}.json")
    raw = os.path.join(d, "..", "raw", "make", os.path.relpath(f, d))
    v0, _ = verdict(raw, f"{o}/pf0_{i}.json")                  # the --no-finish part: finishing must never make a verdict worse
    if rank[v] > rank[v0] or (v != "GO" and not os.path.basename(f).startswith("box") and not os.path.basename(f).startswith("lid")):
        bad.append((os.path.basename(os.path.dirname(f)), os.path.basename(f), v, "was", v0))
assert not bad, bad
PY

# CE11 template still builds and passes its own check
BLENDER=none "$F/bin/forge" run "$F/templates/part_b123d.py" --name tpl_ce --no-render > "$CE_D/tpl.log" 2>&1; CE_RC=$?
[ $CE_RC = 0 ] && ok "CE11 template part_b123d.py (bed_chamfer from finish.py): forge run exit 0" || no "CE11 template" "rc=$CE_RC, see $CE_D/tpl.log"
cd "$L"
if [ -n "${_alone:-}" ]; then echo; echo "$(basename "$0"): $pass passed, $fail failed"; [ $fail -eq 0 ]; exit $?; fi
