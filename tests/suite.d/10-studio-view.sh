# tests/suite.d/10-studio-view.sh: sourced by tests/run_suite.sh (SUITE_MAIN=1), or run alone
if [ -z "${SUITE_MAIN:-}" ]; then
  . "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"; L="$F/lib"; T="$F/out/tests_v2"; mkdir -p "$T"; pass=0; fail=0
  ok() { echo "PASS  $1"; pass=$((pass+1)); }; no() { echo "FAIL  $1  ($2)"; fail=$((fail+1)); }
  cd "$L"; _alone=1
fi
# Studio View (lib/quickview.py): feature lines, light, shadow, callouts, sheet, phone card
SV_D="$T/studio"; rm -rf "$SV_D"; mkdir -p "$SV_D"
"$CAD" - "$SV_D" <<'PY' && ok "SV1 open box top view shows rim, floor and groove: 4 line runs, inner ones at +-18/40 of the width" || no "SV1 open box top" "line runs differ"
import sys; sys.path.insert(0, '.'); import trimesh, numpy as np, quickview as qv
o = sys.argv[1]
a = trimesh.creation.box([40, 40, 20]); a.apply_translation([0, 0, 10])
b = trimesh.creation.box([36, 36, 20]); b.apply_translation([0, 0, 12])
box = a.difference(b, engine="manifold"); assert box.is_watertight
img = qv.render_view([(box, qv.SLOT[1])], "top", 400); img.save(o + "/sv1.png")
rgb = np.asarray(img.convert("RGB")).astype(int); L = np.asarray(img.convert("L")).astype(int)
fg = np.abs(rgb - np.array(qv.BG)).sum(2) > 30; xs = np.nonzero(fg[200])[0]; x0, x1 = xs.min(), xs.max(); W = x1 - x0 + 1
row = L[200]; rim = np.median(row[x0 + 8:x0 + 12])                       # inside the 2 mm rim (~18 px wide)
dark = row < rim - 40
runs = []; i = x0
while i <= x1:
    if dark[i]:
        j = i
        while j <= x1 and dark[j]: j += 1
        runs.append((i + j - 1) / 2); i = j
    else: i += 1
assert len(runs) == 4, runs
cx = (x0 + x1) / 2; want = [cx - W / 2, cx - 18 / 40 * W, cx + 18 / 40 * W, cx + W / 2]
assert all(abs(r - w) <= 4 for r, w in zip(runs, want)), (runs, want)
PY
"$CAD" - "$SV_D" <<'PY' && ok "SV2 hidden lines stay hidden: hidden cube corner clean, visible top-front edge has line pixels" || no "SV2 hidden lines" "line pixels in the wrong place"
import sys; sys.path.insert(0, '.'); import trimesh, numpy as np, quickview as qv
c = trimesh.creation.box([20, 20, 20]); c.apply_translation([0, 0, 10]); M = [(c, qv.SLOT[1])]
img = qv.render_view(M, "iso", 400); img.save(sys.argv[1] + "/sv2.png"); L = np.asarray(img.convert("L")).astype(int)
P = qv.view_transform(M, "iso", 400)
def hood(p):
    x, y = (int(round(q)) for q in p); return L[y - 3:y + 4, x - 3:x + 4]
# (the spec's corner (-10,10,0) projects onto the visible near vertical edge at x=200 in this iso camera, so it can never be clean;
#  test the midpoints of three HIDDEN edges that meet at that corner instead)
for q in ([-10, 0, 0], [0, 10, 0], [-10, 10, 10]):
    h = hood(P(q)); assert h.min() >= np.median(h) - 40, (q, h.min(), np.median(h))     # hidden edge: no line bleeds through
e = hood(P([0, -10, 20])); assert (e < np.median(L[L < 240]) - 40).sum() >= 3, "visible edge has no line"
PY
"$CAD" - "$SV_D" <<'PY' && ok "SV3 shadow only with shadow=True (>=6 luma under the part); default iso/top/front/side outside the silhouette == BG exactly" || no "SV3 shadow" "shadow leaks or is missing"
import sys; sys.path.insert(0, '.'); import trimesh, numpy as np, quickview as qv
from scipy.ndimage import binary_dilation
c = trimesh.creation.box([20, 20, 20]); c.apply_translation([0, 0, 10]); M = [(c, qv.SLOT[1])]; BG = np.array(qv.BG)
img = qv.render_view(M, "iso", 400, shadow=True); img.save(sys.argv[1] + "/sv3.png")
base = np.asarray(qv.render_view(M, "iso", 400)).astype(int)
sil = np.abs(base - BG).sum(2) > 30; ys = np.nonzero(sil.any(1))[0]; low = ys.max()
Ls = np.asarray(img.convert("L")).astype(int); band = Ls[low + 1:low + 21]
bgl = int(round(0.299 * BG[0] + 0.587 * BG[1] + 0.114 * BG[2]))
assert (band <= bgl - 6).any(), "no shadow under the part"
for v in ("iso", "top", "front", "side"):
    a = np.asarray(qv.render_view(M, v, 400)).astype(int); s = binary_dilation(np.abs(a - BG).sum(2) > 30, iterations=3)
    assert (a[~s] == BG).all(), (v, "pixels outside the silhouette differ from BG")
PY
"$CAD" - <<'PY' && ok "SV4 three-point light: the cube's three visible iso faces differ by >= 12 luma pairwise" || no "SV4 lighting" "faces too similar"
import sys; sys.path.insert(0, '.'); import trimesh, numpy as np, quickview as qv
c = trimesh.creation.box([20, 20, 20]); c.apply_translation([0, 0, 10]); M = [(c, qv.SLOT[1])]
L = np.asarray(qv.render_view(M, "iso", 400).convert("L")).astype(float); P = qv.view_transform(M, "iso", 400)
m = []
for pt in ([0, 0, 20], [0, -10, 10], [10, 0, 10]):          # centre of the top, front (-y) and right (+x) faces
    x, y = (int(round(q)) for q in P(pt)); m.append(L[y - 6:y + 7, x - 6:x + 7].mean())
assert all(abs(m[i] - m[j]) >= 12 for i in range(3) for j in range(i + 1, 3)), m
PY
"$CAD" - "$SV_D" <<'PY' && ok "SV5 sheet 1200x900: INK-ish callout pixels under the front silhouette; 82k-face sphere sheet < 10 s" || no "SV5 sheet" "callouts missing or too slow"
import sys, time; sys.path.insert(0, '.'); import trimesh, numpy as np, quickview as qv
from PIL import Image
o = sys.argv[1]; b = trimesh.creation.box([40, 20, 10]); b.apply_translation([0, 0, 5]); M = [(b, qv.SLOT[1])]
qv.sheet(M, o + "/sv5.png", "slab"); im = Image.open(o + "/sv5.png"); assert im.size == (1200, 900), im.size
a = np.asarray(im.convert("RGB")).astype(int)
pad = qv.panel_pad("front", [40, 20, 10], 18); P = qv.view_transform(M, "front", (400, 290), pad=pad)
pts = [P(p) for p in ([-20, 0, 0], [20, 0, 10])]
ybot = int(round(max(p[1] for p in pts))); x0, x1 = int(min(p[0] for p in pts)) + 800, int(max(p[0] for p in pts)) + 800; y0 = 290 + ybot
band = a[y0 + 2:y0 + 42, x0:x1 + 1]; ink = (np.abs(band - np.array(qv.INK)).sum(2) < 120).sum()
assert ink >= 20, ink
s = trimesh.creation.icosphere(6, 15); t = time.time(); qv.sheet([(s, qv.SLOT[1])], o + "/sphere.png", "sphere", [30, 30, 30]); dt = time.time() - t
assert Image.open(o + "/sphere.png").size == (1200, 900) and dt < 10, dt
PY
"$CAD" - "$SV_D" <<'PY' && ok "SV6 card 1080x1350 < 8 s: green chip for GO, amber for GO+SUPPORTS, red for NO-GO, nothing without info" || no "SV6 card" "chips wrong"
import sys, time; sys.path.insert(0, '.'); import trimesh, numpy as np, quickview as qv
from PIL import Image
o = sys.argv[1]; b = trimesh.creation.box([40, 20, 10]); b.apply_translation([0, 0, 5]); M = [(b, qv.SLOT[1])]
def has(a, c, tol=12): return (np.abs(a - np.array(c)).max(2) <= tol).sum() > 200
def band(info, name):
    t = time.time(); qv.card(M, f"{o}/{name}.png", "slab", None, info); dt = time.time() - t; im = Image.open(f"{o}/{name}.png")
    assert im.size == (1080, 1350) and dt < 8, (im.size, dt)
    y0, y1 = qv.CARD_CHIPS_BAND; return np.asarray(im.convert("RGB")).astype(int)[y0:y1]
g = band({"preflight": {"verdict": "GO", "supports": "off"}}, "sv6_go"); assert has(g, qv.GREEN) and not has(g, qv.AMBER) and not has(g, qv.RED)
a = band({"preflight": {"verdict": "GO+SUPPORTS", "supports": "on"}}, "sv6_sup"); assert has(a, qv.AMBER) and not has(a, qv.GREEN)
r = band({"preflight": {"verdict": "NO-GO"}}, "sv6_no"); assert has(r, qv.RED)
n = band(None, "sv6_none"); assert not (has(n, qv.GREEN) or has(n, qv.AMBER) or has(n, qv.RED)), "chips invented without info"
PY
SV_K="$T/studio/key"; rm -rf "$SV_K"; mkdir -p "$SV_K"
(cd "$L" && MOLD3D_OUT="$SV_K" "$CAD" make.py keychain "DUO" --colors 2 > "$SV_D/key.log" 2>&1)
"$CAD" - "$SV_D" "$SV_K" <<'PY' && ok "SV7 2-colour keychain card: orange > 1 % of object pixels, 2 legend swatches on the sheet" || no "SV7 colours" "see $SV_D/key.log"
import sys, os, glob; sys.path.insert(0, '.'); import trimesh, numpy as np, quickview as qv
from PIL import Image
o, kd = sys.argv[1], sys.argv[2]
base = glob.glob(kd + "/**/base.stl", recursive=True); text = glob.glob(kd + "/**/text.stl", recursive=True)
assert base and text, glob.glob(kd + "/**/*", recursive=True)
M = [(trimesh.load(base[0], force="mesh"), qv.SLOT[1]), (trimesh.load(text[0], force="mesh"), qv.SLOT[2])]
qv.card(M, o + "/sv7_card.png", "DUO"); a = np.asarray(Image.open(o + "/sv7_card.png").convert("RGB")).astype(int)
hero = a[:820]; obj = (np.abs(hero - np.array(qv.BG)).sum(2) > 30).sum()
org = ((hero[..., 0] > 180) & (hero[..., 1] > 70) & (hero[..., 1] < 150) & (hero[..., 2] < 90)).sum()
assert org > 0.01 * obj, (org, obj)
qv.sheet(M, o + "/sv7_sheet.png", "DUO"); s = np.asarray(Image.open(o + "/sv7_sheet.png").convert("RGB")).astype(int)[868:896, :400]
from scipy.ndimage import label
for k in (1, 2):
    lab, n = label((np.abs(s - np.array(qv.SLOT[k])).sum(2) == 0)); assert n >= 1, ("swatch", k)
PY
rm -rf "$SV_D/cli"; mkdir -p "$SV_D/cli"
"$CAD" - "$SV_D/cli" <<'PY'
import sys, json, trimesh; b = trimesh.creation.box([30, 20, 10]); b.export(sys.argv[1] + "/box.stl")
json.dump({"preflight": {"verdict": "GO", "supports": "off"}, "slice": {"print_time": "1h42m", "grams": 44.3}}, open(sys.argv[1] + "/report.json", "w"))
PY
(cd "$SV_D/cli" && "$CAD" "$L/quickview.py" box.stl --card --info report.json --out c.png > ok.log 2>&1); SV_RC1=$?
(cd "$SV_D/cli" && "$CAD" "$L/quickview.py" box.stl --card --info nope.json --out d.png > bad.log 2>&1); SV_RC2=$?
"$CAD" - "$SV_D/cli" "$SV_RC1" "$SV_RC2" <<'PY' && ok "SV8 CLI: --card --info exits 0 with a 1080x1350 card; a missing --info file = one plain line, exit 2, no traceback" || no "SV8 CLI" "rc/log differ"
import sys; from PIL import Image
d, r1, r2 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
assert r1 == 0 and Image.open(d + "/c.png").size == (1080, 1350), r1
t = open(d + "/bad.log").read().strip().splitlines(); assert r2 == 2 and len(t) == 1 and "Traceback" not in t[0], (r2, t)
PY
cd "$L"
if [ -n "${_alone:-}" ]; then echo; echo "$(basename "$0"): $pass passed, $fail failed"; [ $fail -eq 0 ]; exit $?; fi
