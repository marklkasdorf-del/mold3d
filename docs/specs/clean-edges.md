# Clean Edges: every part Mold3D makes (and every download it touches) gets designer edges by default

Scope: **one new helper module + the fast-lane generators + one remix op, one focused build** (branch `clean-edges`, one Sonnet session, a few hours). Part of the Saturday plan (`docs/specs/SATURDAY-PLAN.md`).
Python: `/Users/bots/max-model-public/.venv-cad/bin/python` (`$CAD`). No new dependencies (build123d, manifold3d, trimesh, numpy, PIL are in `.venv-cad`).

## Why (Mark's terms)
Mold3D's own rules already say how a good FDM part is drawn: **chamfer the bed edge, round the top, no sharp boxes** (`reference/print-tolerances.md` line 54: "Bottom-edge chamfer 0.6-1.0 mm instead of fillet. Also hides elephant foot"; the b123d template does it; `gotchas-b123d.md` §4 shows how). But the fast lane, the thing he actually uses (`forge make box / keychain / sign / stand / holder`), ignores its own rules: every make part is a raw extrusion with a sharp bed edge, and the phone stand is three unrounded slabs that look like a door wedge. That costs him twice: **elephant foot** (the squashed first layer flares 0.2–0.5 mm) makes press-on lids tight and slide lids stiff, shrinks holes at the bottom, and leaves a lip you can feel; and the parts look cheap in the picture and in the hand. Clean Edges makes the house rules the default: a layer-exact 0.4 mm bed chamfer on every make part (outside edges *and* holes), soft top edges where they are safe, a redesigned stand drawn as one rounded profile, and the same bed chamfer as a one-command fix for **his downloads** (`forge remix <stl> finish`), with a picture of the first layer before vs after.

## Evidence (checked 2026-11-21)
- `lib/make.py`: `box()` = `extrude(RectangleRounded(...))` with no chamfer; `holder()` and `stand()` = plain `Box`es, all edges sharp; keychain/sign plates sharp at the bed. `grep -n chamfer lib/make.py` → nothing.
- `forge make stand --device "iPhone Air"` Quick View (2026-11-21): a flat base, a thin unrounded lip, a 5 mm slab and a separate wedge gusset; reads as a prototype, not a product.
- `templates/part_b123d.py` hand-rolls `chamfer(b.edges().filter_by_position(Axis.Z, -EPS, EPS), BOTTOM_CH)` with `BOTTOM_CH = 1.0`; nothing shares that code.
- `forge remix` (download upgrades) has text/keychain/magnets/thicken/fit-head/flat/mirror/scale; none fixes the first layer, which is the #1 dimensional error on downloaded functional parts (bins, caps, lids).
- Suite invariants these changes must keep: 6c–6e (make errors, STEP volume = STL within 0.5 %, 2-colour keychain base top = text bottom = 3.00 mm and 1c/2c volume within 1 %), "make box (slide/press) fits" check `ok`, 7d (make box report = 2 pieces), plate --fill ≥ 20 keychains.

## User flow
- Nothing new to type for made parts: `forge make box 80 60 40`, `forge make keychain MARK`, `forge make stand --device "iPhone Air"` come out with clean edges. The make recipe line says so in plain words (`0.4 mm bed chamfer (stops elephant foot); top edges rounded`). `--no-finish` gives the raw v2.5.0 geometry.
- His downloads: "fix the elephant foot on this" / "clean up the bottom" / any REMIX of a functional download →
  `forge remix "Lightweight poop bucket X.stl" finish` → `Lightweight poop bucket X_finish.stl` + `…_finish.png` (first-layer outline before in grey, after in orange, zoomed on the corner with the biggest change, a 1 mm scale bar) + a JSON summary he sees as one line: `bed chamfer 0.4 mm: first layer 0.3 mm inside the outline all round, holes 0.7 mm wider at the bed, 1 thin spot kept as is, 12.7 mm³ removed`.
- Already chamfered downloads are detected and left alone: `already has a bed chamfer (first layer 0.5 mm inside the outline); nothing changed`.
- Expert tone with Mark: no questions here (it's a safe default, per `reference/questions.md` fillets/finish never get asked).

## The numbers (sourced)
New `fit.py` default (this branch owns `lib/fit.py`): `"bed_chamfer": (0.40, "chamfer on bed-side edges, outside and holes (hides elephant foot)", "[R] 2 layers at 0.20; Prusa KB 'Modeling with 3D printing in mind' recommends a small bottom chamfer against elephant foot; print-tolerances.md line 54 uses 0.6-1.0 for hand-modeled parts")`. It is a per-printer number (`forge fit set bed_chamfer 0.3 --from "..."`).
Soft top edges: `SOFTEN = 0.8` mm (constant in `finish.py`, cosmetic, not a fit number). Never fillet a bed-side edge (fillets at the bed overhang < 45°).

## Build items (in order)

### 1. `lib/finish.py` (new)
```python
def bed_chamfer(part, c=None) -> (Part, info)          # build123d: chamfer every edge lying in z in [-1e-3, 1e-3] (outer ring AND hole rims)
def soften(part, r=SOFTEN, where="top") -> (Part, info)  # fillet the top outer edges (edges at z == bbox max that bound the top face)
def mesh_bed_chamfer(M, c=None, layer=None, step=0.1) -> (Manifold, info)   # any mesh (downloads, lithophane-free)
def has_bed_chamfer(M, c=None) -> (bool, inset_mm)
```
- `c` defaults to `fit.get("bed_chamfer")`; `layer` to `fit.get("layer")`.
- **b-rep path** (`bed_chamfer`): select bed edges with `part.edges().filter_by_position(Axis.Z, -1e-3, 1e-3)`, `chamfer(edges, c)`. If OCC raises (tiny edges, text), retry once with only edges longer than `2c`; if that also raises, fall back to `mesh_bed_chamfer` on the exported mesh and return a mesh (the caller then writes the STL from the mesh and skips STEP for that part, noting it). Never shrink `c` silently (gotchas-b123d: no try/except radius shrinking). `info = {"bed_chamfer_mm": c, "method": "brep"|"mesh"|"skipped", "why": ...}`.
- **mesh path** (`mesh_bed_chamfer`), layer-exact and safe for overhangs: for k in `0..n-1` with `n = ceil(c/step)` (c 0.4, step 0.1 → 4 bands `[0,0.1] … [0.3,0.4]`, relative to the mesh's min Z): `S_k = M.slice(z_mid_k)` (a manifold3d `CrossSection`), inset `d_k = c·(1 − (k+0.5)/n)` (0.35, 0.25, 0.15, 0.05), `keep_k = S_k.offset(-d_k, JoinType.Round)`; `cut_k = extrude(S_k − keep_k)` over band k (pad the band by 1e-3 both ways, the outermost band down to z − 1). Result `M − ⋃ cut_k`. Only material inside the bottom `c` mm can change; everything above is untouched by construction, which keeps overhangs and arms exact.
- **Thin-spot guard**: per connected polygon of `S_0`, if the inset loses > 60 % of its area (fins, thin letters, a 0.8 mm wall on the bed), keep that polygon un-inset in every band and count it in `info["thin_spots_kept"]`. A chamfer must never turn a bed contact into a sliver.
- `has_bed_chamfer`: compare `M.slice(0.05)` to `M.slice(c + 0.2)` (outline distance via area/perimeter: `inset ≈ (A_hi − A_lo)/P_hi`); `inset ≥ 0.6·c` → already chamfered.

### 2. `lib/make.py`: finish every generator (default on, `--no-finish` off)
Apply **after** the geometry is built and **before** the fit checks and `save()`, so the checks and the STEP see the final part. Record `make.json["finish"] = {"bed_chamfer_mm": 0.4, "method": "brep", "softened": [...]}` and append the plain phrase to the recipe.
| generator | bed chamfer | soften (top) | notes |
|---|---|---|---|
| box (body) | outer bottom ring | top rim outer edge, 0.8 (slide: only the rim faces not part of the groove/opening; if the fillet raises, skip with a note) | the slide-out / lift-jam / overlap checks must still pass |
| box lid (slide, prints flat) | yes (its bed face) | no (it slides in a groove) | lid still clears: re-run the slide check on the finished lid |
| box lid (press, prints plate-down) | plate perimeter | no | snug lip gap unchanged |
| keychain / sign (1c and 2c) | base plate + ring hole | plate top outer edge only where no text sits (`soften` on the plate before the text is added; on failure skip) | 6e invariants: base top 3.00, text bottom 3.00, 1c/2c volume within 1 % |
| holder | yes | outer top edges 0.8 | |
| stand | see item 3 | | |
| lithophane | **no** (stands on a thin edge; a chamfer changes the image border) | no | |

### 3. Stand v2: one rounded side profile (`make.py` `stand()`)
Rebuild the stand as a single 2D side profile in the YZ plane, extruded along X by `W` (same `W = max(60, w·0.75)`):
- Profile = base (depth 85, thickness 5) + front lip (4 wide, 9 tall above the base) + leaning back support at `angle` from horizontal + a **filled triangular brace** between the back support and the base (replaces the separate gusset slab), with the phone slot of width `slot = t + 2·case + 1` between the lip and the back face exactly as today.
- Round every *non-bed* profile corner with a 2D fillet (r = 2.0, the slot's two bottom corners r = 0.8 so the phone still seats; `fillet(sketch.vertices().filter_by(...), r)` per gotchas-b123d §4) before extruding; then `soften` the two long top edges of the back support (r 0.8), then `bed_chamfer`.
- Cable notch: the same 12 mm channel through the lip, with rounded ends (a slot sketch, not a box).
- Same output folder name, same `make.json` keys (`slot_mm`, `angle_deg`, `device`), same recipe phrase plus the finish phrase. One solid, prints as modeled with no supports (the back support leans ≤ 45° past vertical for angle ≥ 45; keep the current behaviour for lower angles and let preflight say).

### 4. `lib/remix.py`: new op `finish`
`forge remix <stl> finish [--chamfer 0.4] [--force] [--png/--no-png]`
- `has_bed_chamfer` true and no `--force` → write nothing, print the "already has a bed chamfer" JSON (`"changed": false`), exit 0.
- Else `mesh_bed_chamfer`, write `<in>_finish.stl` (standard remix naming), and unless `--no-png`, `<in>_finish.png` (800x800, PIL): `S_0` before in warm grey fill, after in orange outline, auto-zoomed to the 30 mm window around the vertex with the largest change (or the whole footprint if smaller than 30 mm), 1 mm scale bar, caption `first layer: before (grey) / after (orange)`. Use `quickview.BG` / `quickview.INK` for colours (import only).
- JSON adds: `chamfer_mm`, `first_layer_inset_mm` (measured, not the setting), `holes_wider_mm` (max hole diameter growth at the bed, 0 if no holes), `thin_spots_kept`, `volume_removed_mm3`, `changed`.
- Add the op to `OPS`, the module docstring usage line, and `defaults`.

### 5. Template + docs (owned by this branch)
- `templates/part_b123d.py`: replace the hand-rolled bottom chamfer with `from finish import bed_chamfer` at the end of `build()` (`p, _ = bed_chamfer(p, max(BOTTOM_CH, fit.get("bed_chamfer")))`), keep the `BOTTOM_CH` parameter and its comment; the template's own `check()` must still pass (`forge run templates/part_b123d.py --name tpl --no-render` exit 0).
- `reference/print-tolerances.md`: one table row `Bed chamfer | 0.4 [R] (2 layers) | outer edges and hole rims; forge make does it, forge remix finish for downloads`.
- `reference/gotchas-b123d.md`: one line under §4: `finish.bed_chamfer(part) is the house helper; use it instead of hand-picking bed edges.`

## Files
- Create: `lib/finish.py`, `tests/suite.d/30-clean-edges.sh`.
- Modify: `lib/make.py`, `lib/remix.py`, `lib/fit.py` (one DEFAULTS entry), `templates/part_b123d.py`, `reference/print-tolerances.md`, `reference/gotchas-b123d.md`.
- Do not touch: `lib/quickview.py`, `lib/report.py`, `lib/printer.py`, `lib/forge_cli.py`, `lib/mountgen.py` / `lib/mount.py` (photo-to-fit keeps its geometry this round), `lib/gridfinity.py` (spec-exact dimensions vs the community bin; a chamfer would break the 0.93 IoU bench), MechKit, `tests/run_suite.sh`, `SKILL.md`, `README.md`, `.claude-plugin/*`.

## Acceptance tests (`tests/suite.d/30-clean-edges.sh`)
Fragment format from SATURDAY-PLAN.md (runnable alone). All inputs generated with `meshkit` / build123d, every answer computed by hand:
```bash
# CE1 mesh chamfer known answers on a 40x40x10 block (mk.box), c 0.4, step 0.1: slice width at z=0.05 = 39.30, z=0.35 = 39.90, z=0.5 = 40.00 (+-0.02);
#     volume removed = 0.1 * sum(160d - 4d^2 for d in .35,.25,.15,.05) = 12.72 mm3 (+-0.3); bbox unchanged; 1 component
# CE2 holes get it too: the block with a 6.00 mm through-hole at the centre (mk.cyl, 96 seg) -> hole diameter at z=0.05 = 6.70 (+-0.05), at z=0.5 = 6.00 (+-0.05)
# CE3 overhangs untouched: T shape (post 10x10x20 + arm 40x10x4 at z 16..20) -> volume above z=0.4 identical (+-0.01 mm3), bbox identical
# CE4 thin-spot guard: block 20x20x5 + a 0.6 x 20 x 5 fin on the bed 5 mm away -> fin slice area at z=0.05 within 10 % of before; thin_spots_kept == 1
# CE5 idempotent: remix finish on CE1's output -> "changed": false, no new file written, exit 0; --force re-applies
# CE6 remix finish CLI: JSON has first_layer_inset_mm 0.35 (+-0.03), volume_removed_mm3 ~12.7, <in>_finish.png exists 800x800
# CE7 make box slide 80 60 40 + press 80 60 40: check.ok True for both; box.stl outer width at z=0.05 is smaller than at z=1.0 by 0.7 (+-0.1)
#     (b-rep 45 deg chamfer, 0.35 inset per side at z=0.05); make.json finish.method == "brep"; box.step volume == box.stl volume within 0.5 %; --no-finish -> widths equal
# CE8 keychain 1c/2c: the existing 6e asserts re-run here on "CLEAN" (base top 3.00, text bottom 3.00, overlap < 0.01, 1c/2c volume within 1 %)
#     and base width at z=0.05 < width at z=1.0
# CE9 stand v2 (iPhone Air, 65 deg): 1 solid; slot width measured on a section through the slot = 10.64 (+-0.1) (5.64 + 2*2 + 1);
#     back face normal angle from the mesh = 65 (+-0.5) deg; preflight GO with supports off; bed chamfer present; make.json keys unchanged
# CE10 preflight still GO on every finished make output (box, lid, keychain, sign, holder --dims 60x30x20, stand)
# CE11 template: forge run templates/part_b123d.py --name tpl --no-render -> exit 0 (BLENDER=none)
```
Each as a `"$CAD" - <<'PY' … PY` block with asserts, same `ok`/`no` style as suite blocks 6c–6e. Also run suite blocks 6c–6e and 7d by hand before finishing (they must pass unchanged). Fragment < 120 s.

## Demo on his stuff (save under `out/demo-clean-edges/`; Read every PNG yourself)
1. His downloads (copy each STL into the demo folder first; never write into `~/3dprint/downloads/`):
   `~/3dprint/downloads/1697922-lightweight-anycubic-kobra-x-poop-bucket/Lightweight poop bucket X.stl` and `~/3dprint/downloads/1297604-udder-milk-bottle-cap/Milk+Cap.stl` → `remix … finish` each. Keep the `_finish.png`s and the JSON lines; run `preflight` before/after (verdict must not get worse).
2. `make stand --device "iPhone Air"` with `--no-finish` (v2.5.0 geometry) and default (v2): Quick View `stand_before.png` / `stand_after.png` (use `"$CAD" lib/quickview.py … --out`).
3. `make box 80 60 40 --lid press`: the first-layer section plot of the body before/after (reuse the remix PNG helper on the two STLs) → `box_bed.png`.
4. One line per file in the summary: what changed, in mm, from the JSON.

## Leave alone
- Gridfinity, mounts/photo-to-fit, MechKit, flexify, text3d: no finish this round (their geometry is either spec-pinned or the suite pins it). A follow-up can opt them in one by one.
- `preflight.py` thresholds (`first_layer_fuse_mm` stays; a chamfer only widens first-layer gaps, never narrows them).
- No fillets on bed edges, ever. No user questions about edges.

## Risks
- **Biggest: OCC chamfer/fillet failures** on text-bearing plates and the slide-box groove. The fallback chain (fewer edges → mesh path, with a recorded `method`) keeps every generator producing a part; the tests pin `method == "brep"` only for box and stand so a silent fallback there is caught.
- The mesh path on non-manifold downloads: `meshkit.load_manifold(repair_if_needed=True)` first (remix `load()` already does); if `slice()` returns empty at 0.05 mm (part floats above the bed), exit 2 `the model doesn't sit on the bed (lowest point …); run forge remix <stl> flat first`.
- The box lid fit checks run on finished geometry; if the chamfer on the slide lid's bed face ever changes the slide result, the check (not the eye) will say so.
- Stand v2 is a redesign: keep it inside `stand()` with the same signature and outputs so nothing downstream changes; it is item 3, so if time runs short, ship items 1, 2 (with the old stand only bed-chamfered), 4 and 5, and leave v2 for later.
