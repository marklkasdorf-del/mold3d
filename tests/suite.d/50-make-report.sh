# tests/suite.d/50-make-report.sh: sourced by tests/run_suite.sh (SUITE_MAIN=1), or run alone
if [ -z "${SUITE_MAIN:-}" ]; then
  . "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"; L="$F/lib"; T="$F/out/tests_v2"; mkdir -p "$T"; pass=0; fail=0
  ok() { echo "PASS  $1"; pass=$((pass+1)); }; no() { echo "FAIL  $1  ($2)"; fail=$((fail+1)); }
  cd "$L"; _alone=1
fi
# 2.9.0 part C: desk-sign --stand, slide-box wall, report quirks (units, multi-piece Checks row, assembled size)
MR="$T/make-report"; rm -rf "$MR"; mkdir -p "$MR"; export MR
cd "$L"

# MR1 slide box at the DEFAULT wall: wall 3.0 in the recipe, skin outside the groove >= 1.2 mm, report has no thin-wall issue
MOLD3D_OUT="$MR/a" "$CAD" make.py box 94 54 34 > "$MR/a.log" 2>&1
"$CAD" - "$MR/a/make/box_94x54x34_slide" <<'PY' && ok "MR1 slide box default wall: recipe walls 3.0, side skin in the groove band >= 1.2 mm (1.6 expected), outer 100 wide" || no "MR1 slide wall" "see $MR/a.log"
import sys, json, numpy as np, trimesh
d = sys.argv[1]
mk = json.load(open(d + "/make.json")); assert "walls 3.0 mm" in mk["recipe"], mk["recipe"]
assert abs(mk["outer_mm"][0] - 100.0) < 0.01, mk["outer_mm"]
m = trimesh.load(d + "/box.stl"); zg = 2 + 34 + 1.0       # inside the groove band
p, _ = m.section(plane_origin=[0, 0, zg], plane_normal=[0, 0, 1]).to_2D()
widths = sorted(float(q.bounds[2] - q.bounds[0]) for q in p.polygons_full)
assert len(widths) == 2 and min(widths) >= 1.2 - 1e-6 and abs(min(widths) - 1.6) < 0.05, widths
PY
"$F/bin/forge" report "$MR/a/make/box_94x54x34_slide" --no-preview --json > "$MR/a.rep.json" 2>/dev/null
"$CAD" - "$MR/a.rep.json" <<'PY' && ok "MR1b slide box at default walls: Print Report verdict GO, no thin-wall issue on box or lid" || no "MR1b report" "see $MR/a.rep.json"
import sys, json
r = json.load(open(sys.argv[1]))
assert r["preflight"]["verdict"] == "GO", r["preflight"]["verdict"]
assert not [i for i in r["preflight"]["issues"] if i["code"] == "walls"], r["preflight"]["issues"]
PY

# MR2 --wall: honored (outer = inner + 2 wall), and a wall too thin for the groove warns in plain words
MOLD3D_OUT="$MR/b" "$CAD" make.py box 50 40 20 --wall 3.5 > "$MR/b.log" 2>&1
MOLD3D_OUT="$MR/c" "$CAD" make.py box 50 40 20 --wall 2.0 > "$MR/c.log" 2>&1
"$CAD" - "$MR" <<'PY' && ok "MR2 --wall 3.5 -> outer 57 wide; --wall 2.0 slide box warns about the thin skin and names the fix" || no "MR2 --wall" "see $MR/b.log $MR/c.log"
import sys, json
d = sys.argv[1]
mk = json.load(open(d + "/b/make/box_50x40x20_slide/make.json")); assert abs(mk["outer_mm"][0] - 57.0) < 0.01 and "walls 3.5 mm" in mk["recipe"], mk
log = open(d + "/c.log").read(); assert "skin" in log and "--wall 2.6" in log, log
PY

# MR3 sign --stand: one watertight body that stands (flat base on z=0, CoM over the base), plaque leans back 15 deg, preflight = no supports; default sign stays a flat plaque
MOLD3D_OUT="$MR/s" "$CAD" make.py sign MOLD3D --stand --colors 1 > "$MR/s.log" 2>&1
MOLD3D_OUT="$MR/f" "$CAD" make.py sign MOLD3D --colors 1 > "$MR/f.log" 2>&1
"$F/bin/forge" report "$MR/s/make/sign_stand_MOLD3D" --no-preview --json > "$MR/s.rep.json" 2>/dev/null
"$CAD" - "$MR" <<'PY' && ok "MR3 sign --stand: watertight, 140 wide, stands (z0 base, CoM inside base), plaque leans 15 deg, preflight supports OFF; default sign still flat 4.2 mm" || no "MR3 sign stand" "see $MR/s.log $MR/s.rep.json"
import sys, json, numpy as np, trimesh
d = sys.argv[1]
m = trimesh.load(d + "/s/make/sign_stand_MOLD3D/sign.stl")
assert m.is_watertight and len(m.split(only_watertight=False)) == 1
b = m.bounds; assert abs(b[0][2]) < 1e-3 and abs((b[1][0] - b[0][0]) - 140) < 0.1 and b[1][2] > 30, b
com = m.center_mass; assert abs(com[0]) < 1 and b[0][1] + 5 < com[1] < b[1][1] - 5, com   # inside the base footprint
# back face of the plaque = the big downward-facing, backward-leaning faces: normal (0, cos 15, -sin 15)
n, ar = m.face_normals, m.area_faces; sel = (n[:, 2] < -0.05) & (n[:, 2] > -0.6) & (n[:, 1] > 0.5)
assert ar[sel].sum() > 1500, ar[sel].sum()
import math; ang = math.degrees(math.atan2(-np.average(n[sel][:, 2], weights=ar[sel]), np.average(n[sel][:, 1], weights=ar[sel])))
assert abs(ang - 15) < 1.0, ang
r = json.load(open(d + "/s.rep.json")); assert r["preflight"]["supports"] == "off" and r["preflight"]["verdict"] in ("GO", "CAUTION"), r["preflight"]
f = trimesh.load(d + "/f/make/sign_MOLD3D/sign.stl"); assert abs(f.bounds[1][2] - 4.2) < 0.05, f.bounds
PY

# MR4 report units: load/weight values print in kg (or the unit given), never "0 mm"
"$CAD" - <<'PY' && ok "MR4 Assumed row units: cup weight -> kg, force -> N, tilt -> deg, explicit unit wins, lengths stay mm, old 'assumed' list still works" || no "MR4 units" "assumed row units wrong"
import sys; sys.path.insert(0, '.')
import spec_lib, report
spec = {"fit": {"cup weight": {"mm": 0, "source": "ASSUMED"}, "pull force": {"value": 20, "source": "ASSUMED"},
                "desk corner radius": {"mm": 0, "source": "ASSUMED"}, "lid tilt": {"mm": 12, "source": "ASSUMED"},
                "bag": {"value": 3, "unit": "kg", "source": "ASSUMED"}, "payload": {"kg": 0.8, "source": "ASSUMED"}}, "assumed": ["hook height"]}
a = report.read_assumed(spec)
assert a["cup weight"] == "0 kg" and a["pull force"] == "20 N" and a["lid tilt"] == "12 deg", a
assert a["desk corner radius"] == "0 mm" and a["bag"] == "3 kg" and a["payload"] == "0.8 kg" and a["hook height"] == "", a
txt = spec_lib.fit_summary(spec)[1]; assert "cup weight 0 kg" in txt and "cup weight 0 mm" not in txt, txt
rep = {"name": "x", "preflight": {"verdict": "GO", "supports": "off", "issues": []}, "watch_for": [], "files": {"stl": "/x.stl"}, "assumed": a}
md = report.markdown(rep); assert "cup weight 0 kg" in md and "cup weight 0 mm" not in md, md
PY

# MR5 multi-piece design (box + lid): Checks row exists (the generator's own checks), a failed check fails the report (exit 4)
"$F/bin/forge" report "$MR/a/make/box_94x54x34_slide" --no-preview > "$MR/a.rep.txt" 2>/dev/null
grep -q "| Checks | ✅ 3 of 3 green" "$MR/a.rep.txt" && ok "MR5 multi-piece Print Report has a Checks row (3 of 3 green: no overlap, slides out, jams if lifted)" || no "MR5 checks row" "see $MR/a.rep.txt"
rm -rf "$MR/bad"; cp -R "$MR/a/make/box_94x54x34_slide" "$MR/bad"; rm -f "$MR/bad/report.json"
"$CAD" - "$MR/bad/make.json" <<'PY'
import sys, json
j = json.load(open(sys.argv[1])); j["check"]["slide_out_worst_mm3"] = 5.0; json.dump(j, open(sys.argv[1], "w"))
PY
"$F/bin/forge" report "$MR/bad" --no-preview > "$MR/bad.rep.txt" 2>/dev/null; MR_RC=$?
[ $MR_RC = 4 ] && grep -q "| Checks | ❌ 2 of 3" "$MR/bad.rep.txt" && ok "MR5b a failed generator check shows ❌ 2 of 3 in the Checks row and exits 4" || no "MR5b failing check" "rc=$MR_RC, see $MR/bad.rep.txt"

# MR6 multi-piece report shows the assembled size (assembled.stl), keeps the plate layout as its own row
"$CAD" - "$MR/a.rep.json" "$MR/a/make/box_94x54x34_slide/assembled.stl" "$MR/a.rep.txt" <<'PY' && ok "MR6 multi-piece report: size = assembled.stl extents (about 100 x 60 x 40), plate layout (about 206 wide) in its own row" || no "MR6 assembled size" "see $MR/a.rep.json"
import sys, json, trimesh
r = json.load(open(sys.argv[1])); e = trimesh.load(sys.argv[2]).extents
assert all(abs(a - b) < 0.1 for a, b in zip(r["bbox_mm"], e)), (r["bbox_mm"], e)
assert abs(r["bbox_mm"][0] - 100) < 1 and r["plate_bbox_mm"][0] > 180, r
txt = open(sys.argv[3]).read(); assert " assembled" in txt.splitlines()[0] and "| Plate |" in txt, txt
PY
cd "$L"
if [ -n "${_alone:-}" ]; then echo; echo "$(basename "$0"): $pass passed, $fail failed"; [ $fail -eq 0 ]; exit $?; fi
