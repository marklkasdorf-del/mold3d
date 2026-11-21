# Studio View: every picture that reaches his phone looks designed, not debug output

Scope: **one file (`lib/quickview.py`) plus its tests, one focused build** (branch `studio-view`, one Sonnet session, a few hours). Part of the Saturday plan (`docs/specs/SATURDAY-PLAN.md`).
Python: `/Users/bots/max-model-public/.venv-cad/bin/python` (`$CAD`). No new dependencies (numpy, PIL, trimesh, fast-simplification, scipy are in `.venv-cad`; no matplotlib, no Blender).

## Why (Mark's terms)
Mark uses Mold3D from his phone and only ever sees the images it sends. On baby-mac Blender can't start, so **every** picture he gets is Quick View, and Quick View was built as a fallback: flat Lambert shading, no edges, no shadow. Rendered 2026-11-21 from his own make outputs: the 80x60x40 slide box's **top view is one featureless beige rectangle** (rim, floor and lid groove all face up, so they get the same shade and vanish), the front view can't show the groove, and the iPhone Air stand reads as a cardboard cutout. The part might be great; the picture says "debug output". Studio View turns the same pipeline into images that look like product shots: crisp feature lines (hidden lines hidden), a soft ground shadow, three-point light, dimension callouts on the side views, filament colours, and a new **phone card** (1080x1350) with the verdict chip and print time. Same speed class, no Blender, works in any sandbox, and every number on the image comes from the mesh or the report it was given.

## Evidence (checked 2026-11-21)
- `forge view out/make/box_80x60x40_slide/box.stl`: top panel = a single flat rectangle; the iso shows the box but edges between same-facing faces disappear (rim vs. floor); no ground contact cue, so parts look like they float.
- `lib/quickview.py` (160 lines): painter's sort on subdivided faces, back-face cull, `0.35 + 0.65·max(0, n·L)` shading, 2x supersample. Callers: `report._quick` / `report.find_preview` (`preview.png`), `forge_cli.cmd_run` (`sheet.png`), `forge view`. All use `sheet(meshes, out_png, title, dims_mm)` and `SLOT`; `gather_pieces` uses `SLOT`.
- Suite block **12b** pins the current contract: `render_view(...)` on a 40x20x10 box → top aspect 2.00 and front aspect 4.00 (foreground = pixels differing from `(246,241,231)` by > 30 in RGB sum), iso shows ≥ 3 shades each ≥ 3 % of the object pixels, an 82k-face sphere `sheet()` is 1200x900 in < 10 s, `report` and `forge run` with `BLENDER=none` produce a picture. **All of 12b must still pass unchanged.**

## User flow
Nothing new to type. Every route that already sends `preview.png` / `sheet.png` now sends the studio look. New, for the phone:
- `forge view <stl> [b.stl@2 ...] --card [--info report.json] [--out card.png]` → a 1080x1350 card. After the merge, `forge report` also writes `card.png` next to `preview.png` and SKILL.md says to send `card.png` (integration step wires that; this branch only provides `card()`).
Mark sees: the part big and lit like a product shot sitting on its shadow, the name, real size in mm, a green `GO · supports OFF` chip (amber for supports, red for NO-GO), `~1h42m · 44 g` when a slice exists, and a strip of top/front/side views with the width and height drawn on.

## API contract (keep these exactly; other branches and report.py depend on them)
- Module constants `BG`, `INK`, `SLOT` keep their names and values (`SLOT` 1..4 colours unchanged; the flash-drive branch imports `BG` / `INK`).
- `render_view(meshes, view, size=400, bg=BG) -> PIL.Image`: same signature. Defaults now include feature lines and the new lighting; **no shadow, no gradient, no callouts** in `render_view` for `top|front|side` (so 12b's aspect and bg tests hold). For `iso` add the shadow only when `shadow=True` (new kwarg, default False) so 12b's iso shade test is unaffected.
- `sheet(meshes, out_png, title, dims_mm=None)`: same signature, still **1200x900**, studio look (layout below).
- New `card(meshes, out_png, title, dims_mm=None, info=None) -> out_png`, 1080x1350.
- `main()` gains `--card` and `--info PATH`; existing flags unchanged.

## Build items (in order; run only the new test after each)

### 1. Feature lines with hidden-line removal (the big one)
- Compute edges **on the decimated mesh, before subdivision** (subdivision adds coplanar splits that must never draw): `trimesh` `face_adjacency`, `face_adjacency_angles`, `face_adjacency_edges`. A **crease** = adjacency angle ≥ 30°; a **boundary** edge = used by one face only (open meshes). Per view, a **silhouette** edge = adjacency pair where one face is front-facing and the other back-facing.
- Each drawable edge is split into segments of length ≤ the subdivision size (`diag/60`, same as `_subdivide`), each segment with its own mean depth **biased toward the camera by 0.4 % of the bbox diagonal**, and drawn *inside the same painter's pass* as the faces (merge segment and face primitives into one depth-sorted list: faces as polygons, segments as `ImageDraw.line(width=3)` at 2x supersample). Result: a nearer face painted later covers hidden edges; visible edges sit on top of their own faces.
- Line colour = the adjacent visible face's shaded colour × 0.42 (dark of the same hue, never pure black); silhouette lines × 0.30.
- Vectorise everything except the final draw loop. Cap drawn segments at 60k (drop the shortest creases first) so the 82k-face sphere still meets 12b's < 10 s.

### 2. Lighting
Replace `0.35 + 0.65·max(0, n·L)` with a three-point model in world space, values clipped to [0, 1] then × slot colour:
`0.32 ambient + 0.52·max(0, n·K) + 0.14·max(0, n·F) + 0.10·max(0, n·R) + 0.10·max(0, n·H)^24` with key `K=(0.4,-0.6,1.0)`, fill `F=(-0.7,-0.3,0.4)`, rim `R=(0.2,0.9,0.3)` (all normalised), `H` = half-vector of K and the view direction (a soft highlight). Then a mild gamma (`c**0.92`). Flat faces of different orientation must stay clearly different (12b's 3-shade test).

### 3. Ground shadow (iso hero only)
- Contact shadow: rasterise every face's projection onto the ground plane `z = lo_z` along `-K` (sheared, not a perspective light), in the iso camera's screen space at 1/4 resolution, into an L mask; Gaussian blur radius 10 px (`ImageFilter.GaussianBlur`), composite at 22 % darkness *before* drawing faces.
- Ambient occlusion fake: a second mask from faces within 0.6 mm of `lo_z` only, blur 3 px, 35 % darkness. Gives the "sitting on the table" line.
- The frame fit (`ext * 1.12`) must include the shadow's extent so it never clips.

### 4. Dimension callouts on the ortho panels of `sheet()` and `card()`
- Front panel: a width line under the silhouette with end ticks and `84 mm` text; a height line right of it with `45.9 mm`. Side panel: the depth. Top panel: none (keeps it clean). Numbers = `dims_mm` if given, else the mesh bbox, formatted `f"{v:.1f}".rstrip("0").rstrip(".")`. Lines in `INK` at 60 % alpha, 2 px, text 18 px (sheet) / 24 px (card).
- Callouts only on `sheet()`/`card()` panels, never in bare `render_view`.

### 5. `sheet()` restyle (1200x900, same layout grid)
- Left 800x800: iso hero with shadow on `BG`, a very soft vertical vignette (top `BG`, bottom `BG` darkened 4 %) behind the hero only.
- Right column: top / front / side panels (400x290) with feature lines and callouts, panel label in `INK` 16 px, hairline separators.
- Title strip: `title` in bold 28 px (`annotate.font(28, True)`, fall back to `_font`), then `·  84 x 64 x 45.9 mm` regular; if more than one slot colour is present, a legend of small swatches `1 base  2 text`.

### 6. `card()` for the phone (1080x1350)
- Hero iso with shadow: 1080x860 at the top.
- Title: bold 56 px, left-aligned at x 48; under it `84 x 64 x 45.9 mm` 32 px.
- Chips row (rounded rects, 30 px text, only from `info`, **never invented**): verdict chip — `GO · supports OFF` green `(46,140,80)`, `GO + supports` amber `(214,150,30)`, `NO-GO` red `(196,52,52)` (white text); print chip `~1h42m · 44 g` in `INK` outline when `info` has a slice; colours chip `2 colours` when > 1 slot is drawn; `NOT FIT-CHECKED` red outline chip when `info.fit.stamped`.
- Bottom strip: top / front / side thumbnails (3 x 340x260) with callouts.
- `info` accepted shapes: a `report.json` dict (read `preflight.verdict`, `preflight.supports`, `slice.print_time`, `slice.grams`, `fit.stamped`) or `None` (no chips). `--info path.json` loads it.
- Budget: < 8 s for the sphere test mesh; < 4 s for a make box.

### 7. Optional polish if time remains (clean cut)
Painter's sort artefacts on interlocking print-in-place bodies (CYCLO-11): try sorting by the face's *nearest* vertex depth for faces whose depth range exceeds 2 % of the diagonal; keep it only if the CYCLO-11 hero visibly improves (Read the PNG) and all tests stay green.

## Files
- Modify: `lib/quickview.py` only.
- Create: `tests/suite.d/10-studio-view.sh`.
- Do not touch: `lib/report.py`, `lib/forge_cli.py`, `lib/annotate.py` (import `font` from it, don't edit it), `tests/run_suite.sh`, `SKILL.md`, `README.md`, `.claude-plugin/*`, the Blender pipeline (`render_views.py`, `showcase_bpy.py`, `heat_render.py`).

## Acceptance tests (`tests/suite.d/10-studio-view.sh`)
Fragment format from SATURDAY-PLAN.md (runnable alone: `bash tests/suite.d/10-studio-view.sh`). Also run suite block 12b by hand before finishing (copy its block into a scratch file and run it): it must pass unchanged. Known answers, all on generated meshes:
```bash
# SV1 the open box shows its cavity from the top (fails on v2.5.0 Quick View): outer 40x40x20, wall 2, floor 2 (manifold box minus inner box from z=2).
#     render_view(top, size=400): along the centre row, pixels darker than the rim face shade by >= 40 luma form 4 line runs
#     (outer left, inner left, inner right, outer right); the inner runs sit at x = 200 -/+ (18/40 * fitted width) within 4 px
# SV2 hidden lines stay hidden: 20 mm cube, iso, size 400. The hidden back-bottom corner (-10, +10, 0) projects inside the silhouette:
#     its 7x7 neighbourhood has no pixel darker than the face shades there by >= 40 luma. The visible top-front edge midpoint (0,-10,20)
#     has >= 3 such line pixels in its 7x7 neighbourhood
# SV3 shadow only where asked: render_view(cube, iso, shadow=True): the 20 px band below the silhouette's lowest point contains pixels
#     >= 6 luma darker than BG; render_view(cube, iso) (default) and top/front/side: every pixel outside the silhouette (dilated 3 px) == BG exactly
# SV4 lighting: the cube's three visible iso faces have three different mean shades, each pair >= 12 luma apart
# SV5 sheet: 1200x900; front panel has INK-ish callout pixels (|rgb - INK| sum < 120) in the 40 px band under the silhouette; 82k-face sphere sheet < 10 s
# SV6 card: 1080x1350 < 8 s; info {"preflight":{"verdict":"GO","supports":"off"}} -> green chip pixels (46,140,80 +-12) in the chips band;
#     verdict GO+SUPPORTS -> amber; info None -> chips band has no green/amber/red pixels
# SV7 colours: card of the 2-colour keychain parts (make.py keychain "DUO" --colors 2; base.stl@1, text.stl@2) -> orange-ish pixels
#     (r > 180, 70 < g < 150, b < 90) are > 1 % of the object pixels; the title strip shows 2 legend swatches
# SV8 CLI: forge view (via "$CAD" quickview.py) box.stl --card --info report.json --out c.png -> exit 0, c.png 1080x1350;
#     a missing --info file -> one plain line, exit 2, no traceback
```
Write each as a `"$CAD" - <<'PY' … PY` block with asserts (helpers: luma = PIL `convert("L")`; silhouette mask = `abs(rgb - BG).sum(2) > 30`). Fragment < 90 s.

## Demo on his stuff (save under `out/demo-studio/`; Read every PNG yourself)
Before/after pairs: render **before** with `git show main:lib/quickview.py > $TMPDIR/quickview_v250.py` (import it under another name), **after** with the branch version, same meshes:
1. `out/make/box_80x60x40_slide/box.stl` (make it first if missing): `box_before.png`, `box_after.png`.
2. `make stand --device "iPhone Air"`: `stand_before.png`, `stand_after.png`.
3. His download `~/3dprint/downloads/1697922-lightweight-anycubic-kobra-x-poop-bucket/Lightweight poop bucket X.stl` and `~/3dprint/downloads/15353-trivenger-boomerang/trivenger_right_92pct.stl`: before/after each.
4. `examples/cyclo11/cyclo11.stl`: after only, plus `cyclo11_card.png` with `--info examples/cyclo11/report.json`.
5. `compare.png`: a 2-column grid (before | after) of 1–3 at 600 px wide each, so the founder sees the change in one image.
Checklist while reading: box top view shows rim, floor and groove; no hidden lines bleed through; shadow doesn't clip; the callout numbers equal the bbox; text is legible at phone size (card at 50 % zoom).

## Leave alone
- The Blender sheet path: when Blender works it still wins (`report.find_preview` order unchanged).
- `heat` Quick View, showcase stills, the mount cards (`mount.py` draws its own cards).
- No anti-aliased z-buffer rewrite: painter's + feature lines is the design. Only build a z-buffer if SV1/SV2 cannot pass otherwise, and say so in the summary.

## Risks
- **Biggest: speed.** Edge extraction + segment splitting + one Python draw call per primitive can blow the 10 s sphere budget. Mitigations in order: vectorise depth/colour, cap segments at 60k, skip creases < 30°, draw lines at 1x when faces > 60k. Measure after item 1.
- Feature lines on organic meshes (text3d figures, flexi geckos) turn into noise: if > 40 % of edges qualify as creases, raise the threshold to 50° for that mesh and draw silhouettes only.
- Painter's sort occasionally draws a line over a nearer face in tight print-in-place gaps (CYCLO-11). Acceptable for a preview; item 7 is the optional fix.
- 12b relies on `bg` exactness outside the silhouette; any vignette or shadow leaking into `render_view` defaults breaks it.
