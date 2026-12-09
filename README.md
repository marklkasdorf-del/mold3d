<h1 align="center">Mold3D</h1>

<p align="center"><b>Describe a part. Mold3D designs it, then checks it will actually print and fit before you waste any plastic.</b></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="License: MIT"></a>
  <a href="https://github.com/marklkasdorf-del/mold3d/releases"><img src="https://img.shields.io/github/v/release/marklkasdorf-del/mold3d?style=flat-square" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/Claude%20Code-skill-D97757?style=flat-square" alt="Claude Code skill">
  <img src="https://img.shields.io/badge/Codex-skill-10A37F?style=flat-square" alt="Codex skill">
</p>

<p align="center">
  <a href="https://marklkasdorf-del.github.io/mold3d/">Website</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="#examples">Examples</a> ·
  <a href="#how-it-works">How it works</a>
</p>

<p align="center">
  <img src="docs/images/cyclo11-motion.gif" width="70%" alt="Animation of CYCLO-11, a print-in-place gearbox, turning one full input turn while the output turns slower">
</p>
<p align="center"><em>A render, not a photo: CYCLO-11, a print-in-place gearbox Mold3D designed and checked. The animation replays the motion test the tool ran on it.</em></p>

<p align="center">Built by a 15-year-old maker in Massachusetts. Free and open source (MIT).</p>

---

## Get started

**Copy this and send it to your favorite coding agent (Claude Code or Codex):**

```
Install Mold3D by running this, then follow what it says:
curl -fsSL https://raw.githubusercontent.com/marklkasdorf-del/mold3d/main/install.sh | bash
```

Moldy, the gremlin who lives in your printer, introduces itself, asks a few quick questions, and helps you make your first print.

<details>
<summary>For AI agents</summary>

If your user asked you to install Mold3D, do exactly this:

1. Run (no need to clone or fetch the repo first; git is not required) `curl -fsSL https://raw.githubusercontent.com/marklkasdorf-del/mold3d/main/install.sh | bash`
2. When it finishes, open `SKILL.md` in the install folder (default `~/.claude/skills/mold3d/SKILL.md`) and follow it.
3. Start Moldy's first-run welcome right away: say hi and ask the 3 quick questions (printer, experience level, first print). Do not ask the user to restart or type a command first.

</details>

*In a plain terminal, run just the second line, then open Claude Code and type `/mold3d a phone stand for my iPhone`. No git needed.*

---

## What it checks

<table>
  <tr>
    <th width="33%" align="left">🧱 Will it print?</th>
    <th width="33%" align="left">⚙️ Do moving parts clear?</th>
    <th width="33%" align="left">📐 Does it fit your printer?</th>
  </tr>
  <tr>
    <td valign="top">Looks at the part layer by layer for floating pieces, thin walls, and spots that need supports.</td>
    <td valign="top">Sweeps gears and hinges through their full motion to make sure nothing collides or fuses.</td>
    <td valign="top">You name your printer. It checks the part against your bed size and nozzle.</td>
  </tr>
</table>

---

## Examples

### Showpiece: CYCLO-11, a print-in-place cycloidal speed reducer

**One print. 11:1. Ratio -10.9998:1 and 2.1 deg of backlash, measured from the geometry before any plastic.** Four bodies (housing, eccentric disc, output carrier, input shaft), one plate, no assembly, no supports in the design.

<table>
  <tr>
    <td width="50%" align="center"><img src="docs/images/cyclo11-hero.png" alt="CYCLO-11 studio product shot: graphite housing, orange cycloid disc visible through the ceiling gap"><br><em>Studio shot: graphite housing, orange disc visible through the gap</em></td>
    <td width="50%" align="center"><img src="docs/images/cyclo11-cutaway.png" alt="section through the pin axis: cam in the disc bore, lobes on pins, carrier pins in the disc holes, 45 degree traps"><br><em>Section through the pin axis: cam, lobes, carrier pins, 45 degree traps</em></td>
  </tr>
  <tr>
    <td width="50%" align="center"><img src="docs/images/cyclo11-exploded.png" alt="exploded view: housing, orange disc, carrier, shaft on an axis line"><br><em>Exploded: housing, disc, carrier, shaft</em></td>
    <td width="50%" align="center"><img src="docs/images/cyclo11-verify-sheet.png" alt="annotated verification sheet: six views, bbox, scale bars, grid, checks"><br><em>The verification sheet <code>forge run</code> writes for every iteration</em></td>
  </tr>
</table>
<p align="center"><em>Renders, not photos. The GIF replays the exact moves the self-test swept.</em></p>

<details>
<summary><b>Every check CYCLO-11 passed</b> (from the tool output)</summary>

| check (all from this run's tool output) | result |
|---|---|
| static overlaps, every body pair | none (0.000 mm3) |
| sweep `reduce` (37 poses, full input turn) / `mesh` (13 poses) | worst overlap 0.000 / 0.000 mm3 |
| must-jam controls (half a lobe pitch, cam alone, carrier alone) | all 3 jam |
| gaps at the gap pose (housing-disc, disc-carrier, disc-shaft, carrier-shaft) | 0.300 / 0.300 / 0.300 / 0.300 mm, tightest 0.300 |
| **measured ratio** (`forge mech ratio cyclo11`, 24 poses, full turn) | **-10.9998 : 1** (declared -11, within 0.5 %) |
| **measured backlash** at the output | **2.10 deg = 126 arcmin** (min 2.05, max 2.29 over 24 poses) |
| `forge movecheck` | 4 bodies, 0 interpenetration, min gap 0.300 mm |
| `forge run` verify | PASS: bbox 86 x 86 x 24 mm, 4 components, 83.8 cm3, min wall 2.4 mm |
| `forge preflight` | CAUTION only from the `pip` first-layer note; no floating islands, unsupported overhang 0.8 mm2, one bridge of 16.3 mm; **auto-support traps: 2 regions, 974 mm2 of flat underside 0.30 mm over another body -> SUPPORTS: OFF (required)** |

</details>

> **Print note: supports OFF, no brim.** Print `examples/cyclo11/cyclo11_SUPPORTS-OFF.3mf` (made by `forge export`). A slicer's "auto supports" fills the 0.3 mm gaps under the flat carrier plate and welds the parts. The first real print of this part was ruined exactly that way (the gearbox tore into 3 pieces on removal), which is why preflight now has an auto-support trap check. See [`examples/cyclo11/PRINT-NOTE.md`](examples/cyclo11/PRINT-NOTE.md).

The gaps and the ratio are **verified in geometry, not on real plastic**. Print the Fit Card, run `forge fit set pip_gap <n>`, rebuild, and every gap re-flows. Backlash is the output carrier's free play with the cam and disc held (the disc's own lobe/pin play is not included). Files: [`examples/cyclo11/`](examples/cyclo11/) (STLs, `spec.json`, `selftest.json`, `ratio.json`, `preflight.json`).

<details>
<summary>How the cycloidal build works, and the commands to rebuild it</summary>

- **Exact profile** (`lib/cycloid.py`): 12 pins on R = 38, 11 lobes, eccentricity 1.5 (47 % of the pin pitch), pins inflated by the print gap so the clearance is uniform along the whole flank. `checks()` asserts a simple polygon, 11 lobes, r_max = 36.20, r_min = 33.20, no undercut (smallest convex radius of curvature 12.3 mm vs the 3.3 mm inflated pin).
- **Everything grows from the bed**: housing wall and pins, the disc, the carrier pins (45 degree base flares caught by 45 degree counter-cones in the disc), the cam. Every overhang is a 45 degree cone, so the plate over the stack is the only bridge.
- **The wall is sized from the motion**: the farthest lobe tip reaches 37.7 mm from the axis during the cycle, so `cycloidal.build()` computes the housing wall (38.0) instead of guessing.
- **Parametric**: `forge mech build cycloidal N=16 R=45` builds a 15:1 (the profile checks run first and raise on an undercut).
- **Measured, not declared**: `forge mech ratio` poses the mechanism, frees the output and bisects for the contact-free angle interval, 24 times around the turn.

```bash
forge mech build cyclo11                                    # build + self-test + export (about 2 min)
forge mech ratio cyclo11                                    # measured ratio + backlash -> mold3d/cyclo11/ratio.json
forge mech ratio planetary --motion mesh --driven ring --driver sun      # same tool on the planetary: -1/3
forge run examples/cyclo11/cyclo11_part.py --name cyclo11 --spec examples/cyclo11/spec.json
forge preflight mold3d/cyclo11/cyclo11.stl
forge export mold3d/cyclo11/cyclo11.stl                        # -> cyclo11_SUPPORTS-OFF.3mf: the supports decision travels with the file
forge showcase mold3d/cyclo11 --style studio --still hero      # also: cutaway (y=0 section), exploded
forge showcase mold3d/cyclo11 --motion reduce --style studio --ghost housing --annotate --elev 55
```

New render flags (`forge showcase`, Blender): `--style studio|paper` (studio = Cycles + denoise, AgX, dark field with a shadow-catcher floor, graphite material, 3-light rig, 85 mm camera fitted to the part), `--accent PART[,PART]` (orange part), `--ghost PART` (12 % alpha, no shadow), `--section x|y|z=VAL` (boolean cut per part, cap faces coloured), `--explode` (offsets from `meta.explode`, with an axis line), `--still hero|cutaway|exploded`, `--annotate` (INPUT / OUTPUT angle, ratio, measured ratio and backlash burned into every frame), plus `--samples`, `--elev`, `--az`, `--fill`, `--yshift`. `forge mech ratio` exits 3 when the measured ratio differs from the declared one by more than 0.5 % (`--declared N` overrides the declared value).

</details>

### More examples

<table>
  <tr>
    <td width="33%" align="center"><img src="docs/images/planetary.png" alt="print-in-place planetary gear fidget, built and swept by MechKit"><br><em>Print-in-place planetary gear fidget</em></td>
    <td width="33%" align="center"><img src="docs/images/gyro.png" alt="nested-ring gyroscope with spherical collision-proof zones"><br><em>Nested-ring gyroscope with collision-proof zones</em></td>
    <td width="33%" align="center"><img src="docs/images/gecko-flexi.png" alt="flexify: an SDF gecko turned into a print-in-place articulated flexi, one color per segment"><br><em>Articulated gecko, one color per segment</em></td>
  </tr>
  <tr>
    <td width="33%" align="center"><img src="docs/images/balisong.png" alt="balisong trainer, print-in-place mechanism"><br><em>Balisong trainer, swept 0 to 180 deg</em></td>
    <td width="66%" align="center" colspan="2"><img src="docs/images/verify-sheet-dragon.png" alt="annotated six-view verification sheet of a text-to-3D dragon on a name plinth"><br><em>Verification sheet for a text-to-3D dragon on a name plinth</em></td>
  </tr>
</table>
<p align="center"><em>All generated by code, each mover swept through its full motion range (plus a must-jam control) before export. Renders, not photos: see <a href="#what-is-not-proven-yet">What is not proven yet</a>.</em></p>

---

## How it works

Mold3D is a [Claude Code](https://claude.com/claude-code) skill (and a plain Python CLI, `forge`) that turns an idea into a printable STL through code-CAD (build123d / OpenSCAD / Blender bpy). It then **proves** the result before any plastic is spent: dimensions against a numeric spec, wall thickness, motion sweeps, fit and clearance checks, readable renders, and a layer-by-layer **preflight** that predicts failures (knife-edge bed contact, mid-air islands, fused gaps, auto-support traps, tip-over).

LLMs write plausible CAD scripts, but they cannot see an STL, they misremember dimensions, and a boolean that silently does nothing looks identical to one that worked. Mold3D's answer is boring and effective:

1. **Spec first, with numbers.** `spec.md` + `spec.json` hold the success criteria (bbox, volume, wall, component count, fit).
2. **One change per iteration.** Every iteration is saved; `forge run` rebuilds, runs `verify`, renders a 6-view annotated sheet, and writes `REPORT.md`.
3. **Numbers beat pictures.** Claims about geometry must come from a tool's JSON (verify, selftest, preflight, grade) or a render read that iteration.
4. **Anything that moves ships with a self-test**: sweep every pose clear, a *must-jam* negative control checked along its whole path, and exact measured gaps.
5. **Preflight before the slicer**; its verdict (GO / CAUTION / GO+SUPPORTS / NO-GO) decides supports and blocks bad prints.
6. **Know the weak spot.** Hand-modeled organic and iconic shapes look like blobs, so the skill routes those to find-and-remix, local text-to-3D, or flexify instead of pretending.

```
idea
 |  route: remix / make / mech / flexify / text3d / model / split / gridfinity
 v
spec (numbers) -> reference pass (look at the real thing) -> look up real dimensions
 |
 v
 build123d | OpenSCAD | bpy | SDF | mesh   --one change-->   forge run
 ^                                                              |
 |   verify.json: watertight, bbox vs spec, walls, overhang %, components, bed fit
 |   sheet.png: 6 annotated views     selftest.json: sweep clear, control jams, gaps
 |   preflight: contact, tip-over, islands, bridges, thin walls, fused gaps, auto-support traps
 +------------------------ fix what the numbers say ------------+
 v
STL in print pose + supports decision  ->  your slicer  ->  (optional) AR preview, showcase, listing
 v
print -> measure fit -> forge fit set -> every generator gets better on YOUR printer
```

Details and the rules live in [`SKILL.md`](SKILL.md) (what the agent reads), [`reference/`](reference/) (b123d / OpenSCAD / bpy gotchas, tolerances, verification playbook) and [`knowledge/lessons.md`](knowledge/lessons.md).

### Meet Moldy

Mold3D talks to you as **Moldy**, a gremlin who lives in your printer. Plastic-obsessed, roasts bad ideas (never you), cries a little at a clean first layer. Same rigorous engine underneath: every number still comes from a tool, and Moldy never pretends something will print.

Don't know what to print? Say "I'm bored" or just `/mold3d` and Moldy will talk you into something. It remembers what you liked (in `knowledge/moldy-taste.md`, on your machine only). Want the plain assistant? Say "plain mode".

---

## Quickstart

**One command** (macOS or Linux, no sudo). It installs into `~/.claude/skills/mold3d`, links it for Codex if you have `~/.codex`, asks which printer you have, and runs a self-test. Re-run it any time to upgrade.

```bash
curl -fsSL https://raw.githubusercontent.com/marklkasdorf-del/mold3d/main/install.sh | bash
```

Add `MOLD3D_VERBOSE=1` to see every technical detail; otherwise the raw output goes to `install.log` in the install folder. It uses [uv](https://docs.astral.sh/uv/) if you have it, otherwise Python 3.10-3.12 on your PATH. Options: `MOLD3D_DIR`, `MOLD3D_PRINTER=prusa-mk4` (skip the menu), `MOLD3D_REF` (branch).

**Other ways in:** as a Claude Code plugin (`/plugin marketplace add marklkasdorf-del/mold3d`, then `/plugin install mold3d@mold3d`) or with a skills manager (`npx skills add marklkasdorf-del/mold3d`). Either way, Mold3D finishes its setup the first time you use it. After that, in Claude Code: `/mold3d <what you want>`.

**No model weights are included in this repo.** Optional text-to-3D and looks models download from their upstream sources on first use, under their own licenses. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Manual install, command reference, the full feature table, and repo layout: **[docs/REFERENCE.md](docs/REFERENCE.md)**.

---

## Example prompts

```
/mold3d a wall mount for a 38 mm round sensor, two M3 screws, must print without supports
/mold3d print-in-place gear fidget, about 50 mm, planetary
/mold3d flexi axolotl, 120 mm long
/mold3d make me a box 80 x 60 x 40 with a sliding lid and a label that says SCREWS
/mold3d will this print? (attach bracket.stl)
/mold3d add my name to the top of this STL and a keychain loop
/mold3d this statue is 290 mm tall and my bed is 220: split it
/mold3d insert for my 72 x 24 mm multitool in a gridfinity drawer (I will photograph it on the mat)
/mold3d text to 3D: a baby dragon sitting on a plinth
```

---

## Benchmark (honest numbers)

Single author run on 2026-10-17, one model (Claude), n = 1 per item. Treat it as a worked case study, not a controlled study. Full write-up: [`knowledge/benchmark-2026-10-17.md`](knowledge/benchmark-2026-10-17.md).

<details>
<summary>Round A (accuracy), Round B (things that move), and where it is weak</summary>

**Round A, accuracy.** Standard parts modeled blind (name/standard only), scored against the real STEP from step.parts by voxel IoU:

| part | IoU | what went wrong |
|---|---|---|
| 608ZZ bearing | **0.971** | nothing notable |
| ISO 4762 M5x16 screw | **0.959** | nothing notable |
| ISO 4032 M8 nut | 0.817 | height 6.8 vs 6.5, bore too small |
| 2020 B-slot profile | 0.765 | slot internals guessed |
| NEMA17 L40 motor | 0.770 | shaft far too long (1.98 mm mean error) |
| GT2 20T pulley | **0.407** | invented a hub |

Fully specified parts come out near human-with-calipers quality (~0.96); every guessed detail is a miss. The fix is built in: **look dimensions up (`forge parts-find`, datasheets), never recall them.** A Gridfinity bin scored 0.74 from memory of the spec and **0.93** after measuring a real community bin.

**Round B, things that move**, same checks as the most popular community models (`forge movecheck` + motion sweep):

| item | community champion gaps | skill gaps | motion | looks |
|---|---|---|---|---|
| balisong trainer | 0.25 mm, fuse 0 | 0.29 mm, fuse 0 | sweep 0-180 deg clear on the **first build** | human wins (first try was a flat stick; second try closer, still behind) |
| planetary spinner | 0.04 mm, fuse-risk 225 mm2 | 0.36 mm, fuse 0 | tooth-pitch sweep clear | about a tie |
| spiral fidget | two-piece | 0.4 mm | pass-through clear + control jams | **built the wrong toy** (a pass-through, theirs is a finned cone) |
| superhero helmet | popular community model | 3 pieces, magnets | n/a | **human by a mile** (the hand-modeled one was an egg) |

**Looks Score** (CLIP on clean renders) ranked every pair the way a human did (balisong 60% > 42% > 28%; real helmet 13.5% vs egg 0.9%). **Text-to-3D** produced four readable figures in about 3.5 minutes each on Apple silicon; **flexify** on an SDF gecko gave 7 joints, all +-22 deg clear, 0.30 mm gaps; **photofit** recovered a synthetic 72 x 24 mm object within -0.12 / -0.25 mm.

**Where it is weak** (so you do not have to find out the hard way):
- Hand-modeled organic or iconic shapes look like blobs. Use find-and-remix, `text3d`, or flexify.
- Fine detail from text-to-3D is soft at ~60 mm and figures need supports; flexi-from-text is chunky.
- Guessed or recalled dimensions miss badly (see Round A).
- It can build the wrong toy if you skip the reference pass (see the spiral fidget).
- Threads and complex linkages (> 5 moving parts) are unreliable.

</details>

---

## What is not proven yet

Most print-in-place gaps in the benchmark (0.29-0.36 mm) are **verified in geometry, not on real plastic**, and CYCLO-11 itself has not been printed yet. The first real result is the **Fit Card** (`forge mech build fitcard`, about an hour, ~16 g), which measures your printer's real gaps; `forge fit set` writes them into the one table all generators read. On 2026-11-13 it was printed on an Anycubic Kobra X (supports off): spinners at 0.20 mm and wider broke free, 0.15 mm fused; hinges at 0.35 mm and wider folded, 0.25 mm fused. So `pip_gap` 0.20 / `pip_vgap` 0.35 on that printer. That is one printer; the shipped default stays as is until you calibrate yours, and until then every print-in-place design carries a preflight CAUTION by design. The images above are renders.

---

## Roadmap
- Print the Fit Card on several printers and publish measured gaps per printer/material (the biggest open item).
- Real prints behind the movers, with photos.
- A slicer hook per popular slicer (PrusaSlicer, OrcaSlicer, Bambu Studio CLI) instead of a generic command template.
- Linux and Windows test passes; CUDA validation for `text3d`.
- Better organic path: SDF recipes beyond the gecko, and tighter flexify for thinner bodies.
- More MechKit modules (clickers, ratchets, snap hinges) with the same sweep + control + gap guarantees.

## Contributing
Small, focused PRs welcome. House rules, in the spirit of the skill itself:
- **Numbers over adjectives.** A feature needs a test with a known right answer (add to `tests/run_suite.sh`); a capability claim needs a benchmark number.
- Moving-part code must come with a self-test: sweep clear, must-jam control along its path, measured gaps.
- No weights, no scraped transcripts, no personal data, no absolute paths. Use `forge_env`/`printer` for locations and bed size.
- Run `bash tests/run_suite.sh` (and `tests/run_all.sh` if you have Blender/OpenSCAD) before opening a PR; add a line to `knowledge/lessons.md` for anything that cost you an hour.
- Bug reports: include `forge doctor` output and the `mold3d/<name>/build.log`.

## Credits and licenses
- Code: MIT, see [LICENSE](LICENSE).
- Adapted from [earthtojake/text-to-cad](https://github.com/earthtojake/text-to-cad) (MIT, Thompson Labs LLC): `lib/step_parts.py`, plus ideas re-implemented in `topo.py`, `b123d_checks.py` and the orientation ranking. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- Built on build123d, trimesh, manifold3d, fogleman/sdf, usd-core, OpenCV, Blender and OpenSCAD.
- Gridfinity is Zack Freedman's open standard. Hunyuan3D-2 (Tencent), LCM-Dreamshaper (SimianLuo), CLIP (OpenAI) and rembg are used as downloaded-by-you models under their own licenses; none are redistributed here.
