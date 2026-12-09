# Mold3D reference

Long-form reference moved out of the [README](../README.md): the full feature table, manual install, command reference and repo layout.

**Contents:** [What it does](#what-it-does) · [Manual install](#manual-install) · [Command reference](#command-reference) · [Repo layout](#repo-layout)

---

## What it does

| Area | Commands | What you get |
|---|---|---|
| **Build + verify loop** | `forge run`, `verify`, `render`, `topo`, `step2stl`, `parts-find` | build123d / OpenSCAD / bpy parts, numeric checks, annotated sheets, addressable faces ("the hole at `s1.f7`"), real standard-part dimensions from STEP |
| **MechKit** | `forge mech list / build / test / ratio` | Verified print-in-place mechanisms (with a measured ratio + backlash tool): Fit Card calibration print, gyroscope, planetary gears, cycloidal reducer, balisong trainer, helix pass-through, pin hinge, plus a `Mech` API for new ones |
| **Flexify** | `forge flexify` | Any creature mesh -> print-in-place articulated "flexi" (lap joints on cone pins, joint self-test) |
| **Text -> 3D (local)** | `forge text3d "<idea>"` | LCM-Dreamshaper concept -> Hunyuan3D-2mini shape -> watertight, scaled, flat-based figure + preflight. Optional `--flexi`, `--helmet` (wearable, sized to a head) |
| **Remix** | `forge remix <stl> text / keychain / magnets / thicken / fit-head / flat / mirror / scale / finish` | Upgrade any download: text that follows curves, keychain loop, magnet pockets with real walls, medial-surface wall thickening, scale-to-head, and `finish` (a 0.4 mm chamfer on the bed face so the first layer sits inside the outline) |
| **Slice** | `forge gcode <dir\|stl> [--drive] [--gif]` | Slices on your real slicer (stock profile), checks the gcode (bed, height, supports, first layer), writes the gcode with print time and grams in the name, a toolpath picture, and copies it to a flash drive on request |
| **Quick View** | `forge view <stl> [b.stl@2 ...] [--card]` | A shaded picture with a floor shadow and edge lines; `--card` is a 1080x1350 phone card with verdict and print chips |
| **Print Review** | `forge review <photo> --json review.json`, `forge review history` | Moldy rates a photo of a finished print: a 1080x1350 card with your photo, first layer / walls / stringing / overhangs / fit scores ("?" when the photo can't show it), BANGER / MID / FLOP, one Moldy line and the one fix. Every review is logged per user (`knowledge/prints.jsonl`, git-ignored) and the next Print Report on that printer shows one "Past prints" line |
| **Make** | `forge make box / keychain / sign / holder / stand / lithophane` | Practical generators from your numbers; box lids are motion-checked |
| **Photo-to-fit** | `forge mount init / card / measure-card / numbers / comb / result / build` | A photo of the spot + what it should hold -> a Mount Card and a Measuring Card, 1-3 numbers with a typo check against the photo, an optional fit comb, then a mount that grips a range (bolt clamp, hook-over clip, strap saddle, screw plate) with a load check; branded payloads are looked up in `knowledge/objects.json`, never measured |
| **Plate** | `forge plate` | Pack many parts on the bed, per-item cost |
| **Split** | `forge split` | Bed-sized pieces with the smallest seams, alignment pins, engraved seam IDs |
| **Gridfinity + Photofit** | `forge gridfinity`, `forge photofit` | Gridfinity bins/baseplates to spec; a photo of an object on a printed ArUco mat -> exact outline -> custom pocket bin |
| **Fix any mesh** | `forge fix` | Meshy / Tripo / downloaded mesh -> right size, junk gone, watertight, best pose, preflight verdict + supports 3MF ("Meshy makes it pretty, Mold3D makes it print") |
| **Preflight** | `forge preflight`, `forge heat` | Failure prediction + red/yellow support heatmap |
| **Looks score** | `forge looks` | CLIP recognizability score on clean renders ("would a stranger name this?") |
| **Show it** | `forge ar`, `forge showcase` | USDZ/GLB real-size AR files; verified-motion video + GIF + listing kit |
| **Fit table** | `forge fit show / set` | One clearance table every generator reads; measure once on your printer, everything adapts |
| **Printer-agnostic** | `knowledge/printer.json` | Bed, nozzle, layer height. Slicing is your slicer of choice |

---

### Manual install

Requirements: Python 3.10-3.12, [Blender](https://www.blender.org) 4.x/5.x (renders and showcase videos; optional but strongly recommended), OpenSCAD (optional, scad lane), ffmpeg (optional, showcase). macOS (Apple silicon) is what it was built on; Linux should work; Windows is untested.

```bash
# 1. install as a Claude Code skill (or just clone anywhere and use bin/forge)
git clone https://github.com/marklkasdorf-del/mold3d ~/.claude/skills/mold3d
cd ~/.claude/skills/mold3d

# 2. CAD environment (everything except text3d / looks)
python3.12 -m venv .venv-cad
.venv-cad/bin/pip install -r requirements-cad.txt
.venv-cad/bin/pip install git+https://github.com/fogleman/sdf.git     # SDF organic lane

# 3. pick your printer (default: generic 220 x 220 x 250, 0.4 nozzle)
cp knowledge/printers/prusa-mk4.json knowledge/printer.json           # then edit bed / nozzle / layer

# 4. check
bin/forge doctor
bash tests/run_suite.sh                                               # known-answer tests, no Blender needed
```

**Optional: local text-to-3D (`forge text3d`) and `forge looks`.** Needs a GPU (Apple MPS or CUDA; CPU works but is slow) and several GB of downloads.

```bash
python3.12 -m venv .venv-ai
.venv-ai/bin/pip install -r requirements-ai.txt                       # install the right torch build for your hardware first if needed
git clone https://github.com/Tencent-Hunyuan/Hunyuan3D-2 lib/text3d/Hunyuan3D-2
bin/forge text3d "friendly axolotl" --height 60                       # first run downloads the model weights
```

**No model weights are included in this repo.** LCM-Dreamshaper-v7, Hunyuan3D-2mini, CLIP and rembg download from their upstream sources on first use and are subject to their own licenses (Hunyuan3D has a Tencent community license with territory and usage terms: see its license before using or selling anything it generates). Details in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

**Environment variables:** `FORGE_CAD_PY`, `FORGE_AI_PY` (interpreters; default `<skill>/.venv-cad`, `<skill>/.venv-ai`), `FORGE_PRINTER` (profile path), `FORGE_SLICER_CMD` (optional slicer hook), `FORGE_FIT` (fit table path), `BLENDER`, `OPENSCAD`.

**Slicing.** `forge gcode` drives a real slicer you set up in the `slicer` block of your printer profile (see `reference/gcode.md`). Without it, forge ends at a verified STL plus a supports decision; slice with whatever you use. If you want print time and grams inside `preflight --slice`, `plate --slice` and `text3d`, set `slicer_cmd` in `knowledge/printer.json` (or `FORGE_SLICER_CMD`) to a shell template with `{stl}` and `{supports}` whose output contains `printing time: ...` and `total filament used [g]: ...` lines.

**Agent sandboxes.** Blender, OpenSCAD and GPU torch can crash inside sandboxes that hide the GPU (Blender exits 139). Run those steps outside the sandbox; pure-python steps are fine inside.

---

## Command reference

`bin/forge <cmd>` (also `bin/verify`, `bin/render`, `bin/blender_py`). `forge --help` lists everything.

| command | usage |
|---|---|
| `doctor` | check Blender, OpenSCAD, venvs, optional models, printer profile |
| `run` | `forge run part.py [--lane b123d\|scad\|bpy] [--spec spec.json] [--name N] [--section z=5] [--ref img] [--eevee] [--no-render]` -> `mold3d/<name>/` with STL, sheet, verify.json, REPORT.md, `iter_NN/` |
| `verify` | `forge verify model.stl [--spec spec.json]` every requirement as PASS/FAIL in plain words ("N of N green"; named checks: `hole`, `empty_at`, `solid_at`, `fits`, see `reference/spec-checks.md`), `--raw` for the numbers; `bin/verify --orient` (rank the 6 lay-down orientations), `--assembly a.stl b.stl --clearance 0.3 --move-b=x,y,z` |
| `fix` | `forge fix model.stl\|.obj\|.glb [--height MM\|--size MM\|--scale F] [--keep-pieces] [--no-orient] [--out DIR] [--json]` any AI/downloaded mesh to a print-ready `<name>_fixed.stl` + 3MF + Quick View + report |
| `preflight` | `forge preflight model.stl [--slice] [--orient] [--heat] [--json out.json]` verdict + supports decision |
| `export` | `forge export model.stl [--supports on\|off\|auto] [--out file.3mf]` 3MF that carries the supports decision (Orca/Bambu/AnkerMake `enable_support`, PrusaSlicer `support_material`); default name ends `_SUPPORTS-OFF` / `_SUPPORTS-ON`; auto = the preflight verdict |
| `heat` | `forge heat model.stl` support heatmap PNGs (Blender) |
| `mech` | `forge mech list`, `build <name> [k=v ...]`, `test [names]` (builds + self-tests, writes the scoreboard), `ratio <name> [--motion M --driven PART --driver PART --declared N]` (measured ratio + backlash, exit 3 on mismatch) |
| `fit` | `forge fit show`, `forge fit set <key> <mm> --from "<print>"` |
| `flexify` | `forge flexify model.stl [--spacing 13] [--theta 25] [--out DIR]` |
| `sculpt` | SDF organic lane (see `lib/sculpt.py`) |
| `text3d` | `forge text3d "<idea>" [--height 55] [--base NAME\|--no-base] [--flexi] [--helmet [--head 160,190]] [--n 4] [--seed 1]` |
| `looks` | `forge looks <render_dir\|png...> --target "<thing>" [--refs ...]` |
| `gcode` | `forge gcode <dir\|stl> [--supports on\|off] [--drive [NAME]] [--gif] [--fresh] [--json] [--no-png]` (exit 5 = failed its check, 6 = slicer unreachable) |
| `review` | `forge review <photo> [photo2 photo3] --json review.json [--design <dir>] [--out <dir>] [--no-log]` (exit 2 = review.json broke a rule, nothing written); `forge review history [--last N] [--card [--out wall.png]]` |
| `remix` | `forge remix in.stl text "HELLO" [--side ..] [--engrave]`, `keychain`, `magnets [--magnet 10x2 --count 2]`, `thicken [--min 2]`, `fit-head [--circ mm]`, `flat`, `mirror`, `scale`, `finish [--chamfer 0.4]` |
| `make` | `forge make box W D H [--lid slide\|press] [--divs 2x1] [--label ..] [--wall MM]`, `keychain "TXT"`, `sign "TXT" [--stand]`, `holder`, `stand [--device ..]`, `lithophane photo.jpg`, `devices` |
| `mount` | `forge mount init <name> <photo...> [--ask ..]`, `card`, `measure-card`, `numbers <name> "A 32" [--confirm]`, `comb`, `result <name> "-1 clicked"`, `build`, `product "<query>"` (exit 2 = needs the user or the agent) |
| `plate` | `forge plate a.stl [b.stl ..] [--copies N] [--fill] [--gap 4] [--slice]` |
| `split` | `forge split model.stl [--bed X,Y,Z] [--scale 1.06] [--pins printed\|filament\|none]` |
| `gridfinity` | `forge gridfinity bin 2 1 3 [--magnets] [--divs 2] [--label]`, `base 4 3` |
| `photofit` | `forge photofit mat` then `forge photofit photo.jpg [--depth 15] [--bin auto]` |
| `ar` | `forge ar model.stl [--parts DIR] [--color grey]` -> `.usdz` + `.glb` |
| `showcase` | `forge showcase <dir\|stl>` -> mp4, GIF, poster, `listing.md`; studio look: `--style studio --still hero\|cutaway\|exploded`, `--section y=0`, `--explode`, `--accent`, `--ghost`, `--annotate` |
| `topo` | `forge topo part.step [--face s1.f7 \| --near=x,y,z \| --edges]` addressable faces + features |
| `parts-find` / `step2stl` | `forge parts-find "M3 socket head 12" [--download]`, `forge step2stl in.step [out.stl]` |
| `movecheck` / `grade` | per-joint gaps + fuse risk; voxel IoU vs a ground-truth mesh |

---

## Repo layout

```
SKILL.md              the skill: phases, routing, rules, toolbox, gotchas
bin/                  forge, verify, render, blender_py
lib/                  the tools (forge_cli, verify_lib, preflight, mechkit/, flexify, remix, make, plate, split,
                      gridfinity, photofit, sculpt, looks, ar, showcase, text3d/, meshkit, step_parts, topo ...)
knowledge/            printer profiles, fit table + log, lessons, benchmark write-up, MechKit notes
reference/            how-to notes: build123d/OpenSCAD/bpy gotchas, tolerances, verification playbook, sources
templates/            spec.md/spec.json, part_b123d.py, part_scad.scad, part_bpy.py, mech_template.py, assembly
tests/                run_all.sh (smoke), run_suite.sh (known-answer suite); fixtures are generated on the fly
bench/                the blind benchmark attempt scripts
docs/images/          demo renders
examples/cyclo11/     the CYCLO-11 showpiece: STLs, spec, selftest / ratio / preflight JSON
requirements-cad.txt  requirements-ai.txt
```
