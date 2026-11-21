# Mold3D polish pass: every design ends with a picture and one file

Scope: **5 items, one focused build** (founder is on Pro). Later list at the bottom; don't start it.

Status: spec, ready to build. Builder: one Sonnet session. **Do not bump `version:`** (photo-to-fit bumps it to 2.5.0 separately). **Do not touch** `docs/specs/photo-to-fit.md`, `lib/photofit.py`, or the SKILL.md **Route** table.
Python: `/Users/bots/max-model-public/.venv-cad/bin/python` (`$CAD` in the suite). No new pip dependencies: numpy, PIL, trimesh, fast-simplification and build123d are already in `.venv-cad`. There is **no matplotlib** in the venv; don't add it.

## Evidence (what actually goes wrong today)
Checked 2026-11-19 in the agent sandbox (where the founder's sessions run):
- `forge make keychain HI && forge report …/keychain_HI` prints `preview.png is off (Blender didn't start here…)`. **No picture ever reaches the phone.** The only renderers are Blender-based: `bin/render` → `lib/render_views.py`, `lib/heat_render.py`, `lib/showcase_bpy.py`.
- `lib/forge_cli.py` `cmd_run` appends a **FAIL** `render` row when Blender fails, so `res["status"]="FAIL"` and **`forge run` exits 1 for a perfectly good part** in any sandbox. Every custom-lane iteration looks broken.
- `forge make box 30 20` → raw `ValueError: not enough values to unpack` traceback (`make.py` `main`: `W, D, H = (float(v) for v in a.args[:3])`). Same for `forge make keychain` with no text (`IndexError`) and `--dims 70x8` typos.
- No STEP output anywhere (`make.py` `save()` only calls `export_stl`), though every `make` part is an exact build123d solid.
- `make keychain`/`make sign` build one fused solid and say "pause at 3.0 mm and swap filament"; the Kobra X is **multicolour** and `export3mf.write_pieces` + `contents3mf` already do per-part filament slots, but no generator uses them.
- `forge make box …` writes `box.stl`, `lid.stl`, `assembled.stl` into one folder; `forge report <that folder>` exits with `3 STLs in …; pass the one you want`. The fast-lane box can't get a Print Report or a single 3MF.

## Items (numbered by impact; build order is below)

### 1. Friendly errors in `forge make` (S)
**Change** (`lib/make.py` only):
- In `main()`, before dispatch, validate positionals per command and fail with `ap.exit(2, msg)` (no traceback):
  - `box` needs 3 numbers: `forge make box needs W D H (inside size, mm), e.g. forge make box 80 60 40`
  - `keychain` / `sign` need text: `forge make keychain needs the text, e.g. forge make keychain "MARK"`
  - `lithophane` needs an existing image path: `forge make lithophane needs a photo, e.g. forge make lithophane me.jpg`
  - Non-numbers: `forge make box: "x" is not a number (mm)`.
- `holder --dims` / `stand --dims`: parse via one helper `parse_dims(s, n)` that accepts `x`/`X`/`*`/`×` and raises the same plain message with an example (`--dims 70x8` for stand = W x T, `--dims 60x30x20` for holder).
- `stand --device` unknown: keep the existing SystemExit but add the closest matches first (`difflib.get_close_matches(device, devices(), n=3, cutoff=0.4)`): `unknown device 'iphone air'. Did you mean: iPhone Air? …`. Make the lookup case-insensitive first (exact match on `.lower()` wins silently).
- `T()` font fallback: when `Arial Black` fails, print once to stderr `make: font "Arial Black" not found, using the default font` (it currently falls back silently, so letters change shape with no warning).
- Wrap the whole dispatch in `try/except (ValueError, KeyError, IndexError) as e: ap.exit(2, f"forge make {a.what}: {e}\n" + usage line)` as a backstop.

**Tests** (add after the existing `make.py keychain "TEST"` line in `tests/run_suite.sh`, same `ok`/`no` style):
```bash
# 6c make errors are one plain line + exit 2, never a traceback
e=$("$CAD" make.py box 30 20 2>&1); rc=$?; [ $rc = 2 ] && echo "$e" | grep -q "needs W D H" && ! echo "$e" | grep -q Traceback && ok "make box with 2 numbers -> plain 'needs W D H', exit 2" || no "make box errors" "rc=$rc: $e"
```

**Accept:** both pass; existing `make box` / `make keychain` suite lines unchanged and passing.

### 2. Quick View: a picture without Blender, wired into run + report (M, the big one)
**New file `lib/quickview.py`** (pure numpy + PIL + trimesh, no Blender, runs in any sandbox):
- `render_view(meshes, view, size=400, bg=(246,241,231)) -> PIL.Image`. `meshes` = list of `(trimesh.Trimesh, rgb)`. Views: `iso` (camera dir (1,-1,0.8)), `top` (+Z down), `front` (-Y), `side` (+X). Orthographic; fit the combined bbox with 6 % margin.
- Algorithm (painter's, simple and fast): concatenate faces; if > 80 000 faces, decimate with `fast_simplification.simplify` to 80 000 first; transform to view space; **back-face cull**; sort faces by mean depth (far → near); Lambert shade `0.35 + 0.65*max(0, n·L)` with L = normalized (0.4,-0.6,1.0) in world space, times the mesh rgb; draw with `ImageDraw.polygon(fill=…, outline=same fill)` (outline = fill hides hairline cracks). Supersample: draw at 2× and `resize(LANCZOS)` down.
- `sheet(meshes, out_png, title, dims_mm)`: 1200×900 PNG: hero `iso` 800×800 on the left, `top`/`front`/`side` 400×290 stacked right, a bottom strip with `title · W x D x H mm` (PIL default font is fine; use `ImageFont.load_default(size=28)` if available, else default). Warm-paper background (founder dislikes dark neon). Save as PNG, optimise, target < 400 KB.
- Default colours: slot 1 = (226,214,196) warm grey, slot 2 = (232,120,52) orange, slot 3 = (60,120,200), slot 4 = (70,160,90).
- CLI: `quickview.py <stl> [more.stl@slot ...] [--out preview.png] [--title T] [--json]` prints `{"png": path, "w":1200, "h":900, "faces": n, "seconds": t}` with `--json`.

**Wire in (exact spots):**
- `lib/report.py` `find_preview()`: keep "copy an existing render first". Then: if Blender is found, try `bin/render` as today; **on Blender missing OR failure OR exception, call `quickview.sheet([...], dst, name, bbox)` and return `dst, None`** (no "preview is off" note). Only if quickview itself raises, return the old note text. `--no-preview` still skips everything.
- `lib/forge_cli.py` `cmd_run()` render block: when `render_ok` is false, call `quickview.sheet([(mesh, slot1)], od/sheet.png, name, bbox)`. If that works: **no FAIL row**; append a `V.row("render", "PASS", None, "quick view (Blender off here); full annotated views need Blender")`. If quickview also fails: append the row as **WARN**, not FAIL (geometry checks decide the exit code, a missing picture must not).
- `bin/forge` help (`print_help` list in `forge_cli.py`, "Hand off" group): add `("view", "<stl> [b.stl@2 ...]: quick picture of a model (no Blender needed), writes preview.png")` and route `view` → `_cad("quickview.py", rest)` with `absargs`, output default `<stl dir>/<stem>_view.png`.

**SKILL.md (minimal, only in "## Finish every design with the Print Report"):** replace the sentence `If the notes say previews are off, there is no Blender: say so in one line, everything else still works.` with: `preview.png always exists now (Quick View when Blender is off). Send it with SendUserFile (or the channel's file tool) right after the report, every time.` Also in that section's last bullet keep "a picture". Add `forge view` one line to `reference/toolbox.md`. Nothing else in SKILL.md.

**Tests** (new block `# 8 quick view`, before the final tally):
```bash
# 8 quick view: no Blender needed; known silhouettes; run + report produce a picture with BLENDER=none
Q="$T/qv"; mkdir -p "$Q"
"$CAD" - "$Q" <<'PY' && ok "quickview: 40x20x10 box top aspect 2.00, front aspect 4.00 (+-4 %), iso shows 3 shades; sphere sheet 1200x900 < 10 s" || no "quickview" "known answers differ"
import sys, time; sys.path.insert(0, '.'); import trimesh, numpy as np, quickview as qv
o = sys.argv[1]; b = trimesh.creation.box([40, 20, 10]); b.apply_translation([0, 0, 5]); C = (226, 214, 196)
def fg_aspect(img):
    a = np.asarray(img.convert("RGB")).astype(int); m = np.abs(a - np.array([246, 241, 231])).sum(2) > 30
    ys, xs = np.nonzero(m); return (xs.max() - xs.min() + 1) / (ys.max() - ys.min() + 1)
assert abs(fg_aspect(qv.render_view([(b, C)], "top")) - 2.0) < 0.08
assert abs(fg_aspect(qv.render_view([(b, C)], "front")) - 4.0) < 0.16
a = np.asarray(qv.render_view([(b, C)], "iso").convert("L")); vals, cnt = np.unique(a[a < 240], return_counts=True)
assert (cnt > 0.03 * cnt.sum()).sum() >= 3, "iso view should show 3 differently lit faces"
s = trimesh.creation.icosphere(6, 15)                       # ~82k faces: exercises the decimation path
t = time.time(); qv.sheet([(s, C)], o + "/sphere.png", "sphere", [30, 30, 30]); dt = time.time() - t
from PIL import Image; im = Image.open(o + "/sphere.png"); assert im.size == (1200, 900) and dt < 10, (im.size, dt)
PY
BLENDER=none "$CAD" report.py "$T/rep/bridge30.stl" --fresh > "$Q/rep.log" 2>&1
[ -s "$T/rep/preview.png" ] && ! grep -q "preview.png is off" "$Q/rep.log" && ok "report with BLENDER=none still writes preview.png (Quick View), no 'previews are off' note" || no "report quick view" "see $Q/rep.log"
cat > "$Q/cube.py" <<'PY'
import os; from build123d import *
export_stl(Pos(0, 0, 5) * Box(20, 20, 10), os.environ["FORGE_OUT_STL"])
PY
(cd "$Q" && BLENDER=none MOLD3D_OUT="$Q/out" "$F/bin/forge" run cube.py --name cube > "$Q/run.log" 2>&1); rc=$?
[ $rc = 0 ] && [ -s "$Q/out/cube/sheet.png" ] && ! grep -q '"status": "FAIL"' "$Q/out/cube/verify.json" && ok "forge run with BLENDER=none: exit 0, sheet.png from Quick View, no FAIL row" || no "run quick view" "rc=$rc, see $Q/run.log"
```
(Note: `bin/render` must also respect `BLENDER=none`; if it doesn't, make `find_preview`/`cmd_run` skip `bin/render` when `forge_env.find_blender()` is None.)

**Accept:** all 3 pass (the known-answer block counts as 1); in the sandbox `forge make keychain HI && forge report mold3d/make/keychain_HI` prints the report **without** the "preview is off" note and `preview.png` is a readable 1200×900 image (Read it and check it looks like a keychain); `forge run` on a good part exits 0 with no Blender.

### 3. One report, one 3MF for multi-part makes (M)
**Change:**
- `lib/make.py` `save()` gains `pieces=None`: list of `{"name": str, "parts": [[part_name, file_key, slot], ...]}`, written to `make.json` as `"pieces"` with absolute STL paths. Default when not given: one piece per printable key, slot 1, **excluding `assembled`**. So `box` → pieces `box`, `lid`.
- `lib/report.py`:
  - `resolve()`: when a folder has no `<name>.stl` and >1 STL **and** `make.json` has `pieces`, return `(p, None)` plus the pieces list instead of exiting. Folders without `make.json` keep today's error message.
  - New `gather_pieces(a, out_dir, pieces)`: for each piece, concatenate its part meshes (trimesh) into `out_dir/_pieces/<piece>.stl`, run `get_preflight(out_dir/_pieces, that_stl, a.fresh, a.allow_tight)` (the subfolder keeps the parent's `*.stl` glob clean). Overall verdict = worst (NO-GO > GO+SUPPORTS > GO); `watch_for` = merged `top_issues` across pieces, prefixed with the piece name when > 1 piece. Unless NO-GO, write **one** 3MF with `export3mf.write_pieces([(name, [(pn, stl, slot)...])...], out, {name: supports_on}, title)` named `<folder>_SUPPORTS-OFF.3mf` / `_SUPPORTS-ON.3mf` (ON if any piece needs it; delete the stale opposite file as `make_3mf` does). Then run `contents3mf.inspect` + `compare` with `{"pieces": N, "filaments": number of distinct slots}` and put the plain result in `notes` if it doesn't match.
  - Preview: `quickview.sheet` with every part coloured by its slot (item 3 colours), pieces laid out side by side (offset each piece by previous bbox width + 10 mm in X).
  - `report.json` gains `"pieces": [{"name", "verdict", "supports"}]`. Markdown table shape unchanged; the header line uses the bbox of the whole plate; `Files` = the one 3MF.
  - Checks row: run `get_checks` per piece only if a spec exists for it; otherwise omit the row (don't invent).

**Test:**
```bash
# 7d make box folder (box + lid + assembled.stl) -> one report, 2 pieces, one 3MF that contents confirms
"$CAD" make.py box 80 60 40 --lid slide > /dev/null 2>&1
BD="$MOLD3D_OUT/make/box_80x60x40_slide"
"$CAD" report.py "$BD" --no-preview > "$T/boxrep.log" 2>&1; rc=$?
"$CAD" - "$BD" <<'PY' && [ $rc = 0 ] && ok "report on a make-box folder: 2 pieces (box, lid), one 3MF, contents matches" || no "multi-part report" "rc=$rc, see $T/boxrep.log"
import sys, glob, json; sys.path.insert(0, '.'); import contents3mf
d = sys.argv[1]; r = json.load(open(d + "/report.json"))
assert [p["name"] for p in r["pieces"]] == ["box", "lid"], r.get("pieces")
f3 = glob.glob(d + "/*_SUPPORTS-*.3mf"); assert len(f3) == 1, f3
c = contents3mf.inspect(f3[0]); assert len(c["pieces"]) == 2 and c["filaments"] == [1], c
PY
```
**Accept:** test passes; `forge report <single-STL folder>` output byte-identical in shape to today (all existing report tests still pass).

### 4. STEP next to every `make` part (S)
**Change:** `lib/make.py` `save()`: after each `export_stl`, also `export_step(s, f[:-4] + ".step")` in a `try` (failure = one warning line, never fails the make). Skip `assembled` and lithophane (mesh; own writer, leave alone). Add `"step_files"` to `make.json`. `lib/report.py` `gather()`: if `<stem>.step` exists set `files["step"]`; `markdown()` Files row appends `` · `<stem>.step` (CAD, for editing) ``. No new row.
**Test:**
```bash
# 6d make writes an exact STEP alongside: same volume as the STL within 0.5 %
"$CAD" - "$MOLD3D_OUT/make/keychain_TEST" <<'PY' && ok "make keychain also writes keychain.step (volume = STL within 0.5 %)" || no "make STEP" "missing or volume differs"
import sys, trimesh; from build123d import import_step
d = sys.argv[1]; vs = import_step(d + "/keychain.step").volume; vm = trimesh.load(d + "/keychain.stl").volume
assert abs(vs - vm) / vm < 0.005, (vs, vm)
PY
```
**Accept:** passes; a `make box 80 60 40` folder has `box.step`, `lid.step`, no `assembled.step`.

### 5. Two-colour keychains and signs for multicolour printers (M, needs item 3)
**Change** (`lib/make.py`): `--colors {1,2}`, default 2 when the active printer profile has more than one filament slot (read an existing key in `knowledge/printer.json`; if none, add `"filament_slots": 4` to the Kobra X profile and note it in `reference/toolbox.md`), else 1.
- `keychain(..., colors=2)`: `base` = plate+ring (z 0..plate_t), `text` = `Pos(0,0,plate_t) * extrude(sk, text_h)`; built exactly as today, NOT unioned. Folder `keychain_<TEXT>_2c/` (1-colour keeps `keychain_<TEXT>/keychain.stl`, unchanged). `save(..., pieces=[{"name":"keychain","parts":[["base","base",1],["text","text",2]]}])` plus `"expect": {"visible_from_top": ["text"]}` in `make.json` (item 3's `gather_pieces` merges it into the contents compare). Recipe: `flat, no supports; text prints on filament slot 2 (no pause needed)`.
- `sign(..., colors=2)`: `base` = plate with holes (slot 1), `text` = letters + border (slot 2), same format.
- Existing suite lines calling `make.py keychain "TEST"` (and item 4's test) must pass `--colors 1` so they keep testing the 1-colour path.

**Tests:**
```bash
# 6e two-colour keychain: base top = text bottom = 3.00 mm, no overlap, same volume as 1-colour; report 3MF has 2 slots, text visible from top
"$CAD" make.py keychain "DUO" --colors 1 > /dev/null 2>&1; "$CAD" make.py keychain "DUO" --colors 2 > /dev/null 2>&1
"$CAD" - "$MOLD3D_OUT/make" <<'PY' && ok "2-colour keychain: base top = text bottom = 3.00, overlap < 0.01 mm3, volume = 1-colour within 1 %" || no "2-colour keychain" "known answers differ"
import sys, trimesh
d = sys.argv[1]; base = trimesh.load(d + "/keychain_DUO_2c/base.stl"); text = trimesh.load(d + "/keychain_DUO_2c/text.stl")
assert abs(base.bounds[1][2] - 3.0) < 0.01 and abs(text.bounds[0][2] - 3.0) < 0.01, (base.bounds, text.bounds)
assert base.intersection(text, engine="manifold").volume < 0.01
one = trimesh.load(d + "/keychain_DUO/keychain.stl"); assert abs(base.volume + text.volume - one.volume) / one.volume < 0.01
PY
"$CAD" report.py "$MOLD3D_OUT/make/keychain_DUO_2c" --no-preview > "$T/duo.log" 2>&1
f=$(ls "$MOLD3D_OUT"/make/keychain_DUO_2c/*_SUPPORTS-OFF.3mf 2>/dev/null | head -1)
"$CAD" contents3mf.py "$f" --expect '{"pieces":1,"filaments":2,"visible_from_top":["text"]}' 2>&1 | grep -q "MATCHES THE ASK" && ok "2-colour keychain report -> one SUPPORTS-OFF 3MF, 2 slots, text visible from top" || no "2-colour 3MF" "see $T/duo.log"
```
**Accept:** both pass; `forge make keychain MARK` on the Kobra X profile gives the 2-colour folder by default; `preview.png` shows orange letters on a grey plate.

## Build order and checkpoints
1 errors (S) -> 4 STEP (S) -> 2 Quick View (M) -> 3 multi-part report (M) -> 5 two-colour (M, needs 3). After each item run only its new tests; run the **full suite once at the end** (~10 min; new tests add < 1 min). Done = everything that passed before still passes + the new PASS lines. If time runs short, stop after 3: item 5 is the clean cut, then 4.

## Leave alone
- SKILL.md Route table, frontmatter, `version:`; anything photo-to-fit (`photofit.py`, `docs/specs/photo-to-fit.md`).
- Blender pipeline (`render_views.py`, `annotate.py`, `showcase_bpy.py`, `heat_render.py`): Quick View is a fallback, not a replacement. When Blender works, its sheet still wins.
- `forge heat` (Blender-only): not in scope; it keeps its current "off" message.
- lithophane, gridfinity, remix, mechkit generators: no behaviour changes (keychain/sign only gain `--colors 2`) (mechkit folders already have one `<name>.stl`, so report is fine there).
- `preflight.py` thresholds, `export3mf.write_3mf` / `write_pieces` internals, `contents3mf` logic: reuse, don't edit.
- No new dependencies, no web page, no commits.

## Risks
- **Painter's-sort artefacts** on print-in-place meshes with interlocking bodies (wrong face on top in small spots). Acceptable for a phone preview; back-face culling + 2× supersample hides most. Don't build a z-buffer unless a test fails.
- **Speed**: PIL polygon calls are Python-level; the 80k-face decimation cap keeps a sheet (4 views) under ~10 s. If `fast_simplification` errors on a non-manifold mesh, fall back to drawing every face (slower, still correct).
- **`bin/render` and `BLENDER=none`**: `bin/render` calls `bin/blender_py` directly; confirm it fails fast (no 600 s timeout) when Blender is absent, or skip it when `find_blender()` is None.
- **Two-colour default flips `make keychain`/`sign` output** on multicolour profiles: existing suite lines need `--colors 1` (see item 5).
- **`report` multi-piece path** must not change single-STL behaviour: gate strictly on "no `<name>.stl` + >1 STL + `make.json` with `pieces`".

## Later (not this build)
- Quick View for `forge heat` (risk-coloured faces, no Blender) and `forge showcase` stills.
- Suite speed (~9 min): profile the slowest blocks (mechkit tests, flexify) and add a `--quick` mode.
- STEP from the `forge run` b123d lane (needs a template change in `templates/part_b123d.py`).
