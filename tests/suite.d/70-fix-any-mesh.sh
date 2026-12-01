# tests/suite.d/70-fix-any-mesh.sh: sourced by tests/run_suite.sh (SUITE_MAIN=1), or run alone
if [ -z "${SUITE_MAIN:-}" ]; then
  . "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"; L="$F/lib"; T="$F/out/tests_v2"; mkdir -p "$T"; pass=0; fail=0
  ok() { echo "PASS  $1"; pass=$((pass+1)); }; no() { echo "FAIL  $1  ($2)"; fail=$((fail+1)); }
  cd "$L"; _alone=1
fi
# forge fix: any AI mesh -> print-ready. Inputs are generated here: a sphere (r 20 mm) with a cap punched out + 50 floating 1 mm cubes, all x1000
FX="$T/fix-any-mesh"; rm -rf "$FX"; mkdir -p "$FX"; export FX
cd "$L"
"$CAD" - "$FX" <<'PY'
import sys, numpy as np, trimesh
d = sys.argv[1]; rng = np.random.default_rng(7)
s = trimesh.creation.icosphere(subdivisions=4, radius=20.0)
keep = s.triangles_center[:, 2] < 0.7 * 20.0                      # punch a hole (the top cap, ~15 % of the area)
s = trimesh.Trimesh(s.vertices, s.faces[keep], process=True)
cubes = []
for i in range(50):
    c = trimesh.creation.box(extents=[1, 1, 1]); a = rng.uniform(0, 2 * np.pi); r = rng.uniform(30, 60)
    c.apply_translation([r * np.cos(a), r * np.sin(a), rng.uniform(-15, 15)]); cubes.append(c)
m = trimesh.util.concatenate([s] + cubes); m.apply_scale(1000.0)
m.export(d + "/broken.stl")
b = trimesh.creation.box(extents=[60, 40, 10])                      # a plain box, lying tilted on a corner
b.apply_transform(trimesh.transformations.euler_matrix(0.35, 0.5, 0.2)); b.export(d + "/tilted_box.stl")
PY
FIXJ() { "$F/bin/forge" fix "$@" --json 2>/dev/null; }

# FX1 no size given: 40000-unit sphere -> ASSUMED 100 mm, 50 junk cubes dropped, hole closed, watertight, files written, exit 0
"$F/bin/forge" fix "$FX/broken.stl" --out "$FX/o1" > "$FX/o1.log" 2>&1; FX_RC=$?
"$CAD" - "$FX" $FX_RC <<'PY' && ok "FX1 broken sphere (hole + 50 cubes, x1000): exit 0, ASSUMED 100 mm flagged, 50 pieces dropped, watertight, STL+3MF+view+report written" || no "FX1 forge fix broken sphere" "see $FX/o1.log"
import sys, os, json, trimesh
d = sys.argv[1]; assert sys.argv[2] == "0", "exit " + sys.argv[2]
j = json.load(open(d + "/o1/broken_fix.json")); log = open(d + "/o1.log").read()
assert j["steps"]["size"]["assumed"] is True and "ASSUMED" in log, log
assert abs(j["steps"]["size"]["longest_mm"] - 100.0) <= 1.5, j["steps"]["size"]
assert j["steps"]["junk"]["removed"] == 50, j["steps"]["junk"]
assert j["steps"]["repair"]["before"]["watertight"] is False and j["steps"]["repair"]["after"]["watertight"] is True, j["steps"]["repair"]
t = trimesh.load(d + "/o1/broken_fixed.stl"); assert t.is_watertight and t.is_volume and len(t.split(only_watertight=False)) == 1
assert abs(max(t.extents) - 100.0) <= 1.5 and abs(t.bounds[0][2]) < 1e-3
for f in ("broken_fixed.stl", "broken_fixed_view.png", "broken_fix.txt", "broken_fix.json"): assert os.path.getsize(d + "/o1/" + f) > 100, f
assert any(f.startswith("broken_fixed_SUPPORTS-") and f.endswith(".3mf") for f in os.listdir(d + "/o1")), os.listdir(d + "/o1")
assert j["verdict"] in ("GO", "CAUTION", "GO+SUPPORTS"), j["verdict"]
PY

# FX2 --size 60 honoured exactly (longest side 60 +-0.5), not flagged ASSUMED
"$F/bin/forge" fix "$FX/broken.stl" --size 60 --out "$FX/o2" > "$FX/o2.log" 2>&1; FX_RC=$?
"$CAD" - "$FX" $FX_RC <<'PY' && ok "FX2 --size 60: longest side 60 +-0.5, watertight, not flagged ASSUMED" || no "FX2 --size" "see $FX/o2.log"
import sys, json, trimesh
d = sys.argv[1]; assert sys.argv[2] == "0"
t = trimesh.load(d + "/o2/broken_fixed.stl"); j = json.load(open(d + "/o2/broken_fix.json"))
assert abs(max(t.extents) - 60.0) <= 0.5 and t.is_watertight, t.extents
assert j["steps"]["size"]["assumed"] is False and "ASSUMED" not in open(d + "/o2.log").read()
PY

# FX3 --height 30 is the printed height (z extent 30 +-0.3), --scale 0.0005 gives 20 mm; --keep-pieces keeps the cubes as bodies
"$F/bin/forge" fix "$FX/broken.stl" --height 30 --out "$FX/o3" > "$FX/o3.log" 2>&1; FX_RC=$?
"$F/bin/forge" fix "$FX/broken.stl" --scale 0.0005 --out "$FX/o3s" > "$FX/o3s.log" 2>&1; FX_RC2=$?
"$F/bin/forge" fix "$FX/broken.stl" --size 100 --keep-pieces --no-orient --out "$FX/o3k" > "$FX/o3k.log" 2>&1; FX_RC3=$?
"$CAD" - "$FX" $FX_RC $FX_RC2 $FX_RC3 <<'PY' && ok "FX3 --height 30 -> 30 mm tall; --scale 0.0005 -> 20 mm; --keep-pieces keeps the 50 cubes" || no "FX3 height/scale/keep" "see $FX/o3*.log"
import sys, json, trimesh
d = sys.argv[1]; assert sys.argv[2:5] == ["0", "0", "0"], sys.argv[2:5]
t = trimesh.load(d + "/o3/broken_fixed.stl"); assert abs(t.extents[2] - 30.0) <= 0.3, t.extents
t = trimesh.load(d + "/o3s/broken_fixed.stl"); assert abs(max(t.extents) - 20.0) <= 0.5, t.extents   # the sphere is 40 mm across x 0.5 -> 20
j = json.load(open(d + "/o3k/broken_fix.json")); assert j["steps"]["junk"]["removed"] == 0 and j["steps"]["junk"]["kept_pieces"] is True, j["steps"]["junk"]
t = trimesh.load(d + "/o3k/broken_fixed.stl"); assert len(t.split(only_watertight=False)) >= 40, len(t.split(only_watertight=False))
PY

# FX4 orientation: a 60x40x10 box lying tilted on a corner ends flat on its big face (10 mm tall, contact ~2400 mm2); --no-orient keeps it tilted
"$F/bin/forge" fix "$FX/tilted_box.stl" --out "$FX/o4" > "$FX/o4.log" 2>&1; FX_RC=$?
"$F/bin/forge" fix "$FX/tilted_box.stl" --no-orient --out "$FX/o4n" > "$FX/o4n.log" 2>&1
"$CAD" - "$FX" $FX_RC <<'PY' && ok "FX4 tilted 60x40x10 box: lies on its big face (10.0 mm tall, bed contact >= 2300 mm2), not flagged ASSUMED; --no-orient stays tilted" || no "FX4 orientation" "see $FX/o4.log"
import sys, json, trimesh
d = sys.argv[1]; assert sys.argv[2] == "0"
j = json.load(open(d + "/o4/tilted_box_fix.json")); t = trimesh.load(d + "/o4/tilted_box_fixed.stl")
assert abs(t.extents[2] - 10.0) <= 0.1 and abs(t.bounds[0][2]) < 1e-3, t.extents
assert j["steps"]["orient"]["moved"] is True and j["steps"]["preflight"]["contact_mm2"] >= 2300, (j["steps"]["orient"], j["steps"]["preflight"])
assert j["steps"]["size"]["assumed"] is False and j["verdict"] == "GO", j["verdict"]
n = trimesh.load(d + "/o4n/tilted_box_fixed.stl"); assert n.extents[2] > 20, n.extents
PY

# FX5 --json prints one JSON object on stdout (progress goes to stderr); forge --help lists fix; a missing file / unreadable type fails plainly
FIXJ "$FX/tilted_box.stl" --out "$FX/o5" > "$FX/o5.json"; FX_RC=$?
"$F/bin/forge" fix "$FX/nope.stl" > "$FX/o5b.log" 2>&1; FX_RC2=$?
echo hi > "$FX/x.txt"; "$F/bin/forge" fix "$FX/x.txt" > "$FX/o5c.log" 2>&1; FX_RC3=$?
"$F/bin/forge" --help > "$FX/help.txt" 2>&1
"$CAD" - "$FX" $FX_RC $FX_RC2 $FX_RC3 <<'PY' && ok "FX5 --json is pure JSON on stdout (exit 0); help lists fix; missing file and .txt exit non-zero with a plain message" || no "FX5 json/help/errors" "see $FX/o5*.log"
import sys, json
d = sys.argv[1]; j = json.load(open(d + "/o5.json")); assert j["verdict"] == "GO" and sys.argv[2] == "0"
assert sys.argv[3] != "0" and sys.argv[4] != "0"
assert "no such file" in open(d + "/o5b.log").read() or "not found" in open(d + "/o5b.log").read()
assert "fix " in open(d + "/help.txt").read()
PY
cd "$L"
if [ -n "${_alone:-}" ]; then echo; echo "$(basename "$0"): $pass passed, $fail failed"; [ $fail -eq 0 ]; exit $?; fi
