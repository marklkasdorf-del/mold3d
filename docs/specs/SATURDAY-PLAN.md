# Saturday plan (2026-11-21): Mold3D 2.6.0

Mark is AFK and said "make some cool new features or make the design a lot better, anything really, have fun." Three features, three Sonnet builders working in parallel on three branches, then one integration step. Every spec is ask-first-free (no new questions except one "copy to the flash drive?" tap), works on his stuff, and costs nothing per user.

## The three features
| # | spec | branch | what Mark gets | why it beat the alternatives |
|---|---|---|---|---|
| 1 | `docs/specs/flash-drive.md` | `flash-drive` | `forge gcode`: slices on the real Anycubic Slicer Next with the **stock** Kobra X profile (only the supports box changes, from preflight), **reads the gcode back and checks it** (supports really off, height and footprint match, on the bed), names it `cyclo11_KobraX_PLA_1h42m.gcode`, real time/grams in the Print Report, a toolpath picture for the phone, and a one-tap copy to his flash drive | It closes the last hand step between Mold3D and his printer (he prints from a flash drive and slices by hand today), and the check guards exactly the failure that killed CYCLO-11's first print. Nobody else checks the gcode against the design. |
| 2 | `docs/specs/studio-view.md` | `studio-view` | Every picture on his phone looks like a product shot: feature lines with hidden lines removed, soft ground shadow, three-point light, dimensions drawn on the side views, filament colours, plus a 1080x1350 phone **card** with the verdict chip and print time | He only ever sees images, and on baby-mac every image is Quick View, which today shows a slide box's top as one flat rectangle. Highest design-quality gain per hour; no Blender, any sandbox. |
| 3 | `docs/specs/clean-edges.md` | `clean-edges` | Designer edges by default: a layer-exact 0.4 mm bed chamfer on every `forge make` part (outside and holes, kills elephant foot), soft top edges, a redesigned one-profile phone stand, and `forge remix <stl> finish` to fix the first layer on **his downloads**, with a before/after first-layer picture | Mold3D's own rules (chamfer the bed edge, round the top) were ignored by the fast lane he actually uses. This makes parts look better in the hand AND removes a real fit failure (tight press lids, stiff slide lids, small holes at the bed). |

## Runners-up I rejected (one line each)
- **Colour your download (Kobra X multi-slot paint):** fun, but the slicer CLI can't map colours yet, and it sits too close to the rejected photo→multicolour keychain.
- **2-colour gcode for keychains/signs:** blocked on the same colour mapping; it is the natural follow-up to flash-drive.
- **Print-outcome log ("what was off?" after each print):** good data, not fun, and with zero logged prints it would just be a form.
- **Threads / snap-fits in MechKit:** unreliable until printed, and the coupons that would prove them were rejected.
- **Remix "fit to my thing" (scale a download's hole to a measured object):** niche one-off math; later.
- **Auto-orient downloads:** `forge preflight --orient` already does it.
- **Blender-free risk heat map:** better built on top of Studio View next round.
- **Only filling `slicer_cmd` for time/grams:** half of flash-drive with none of the gcode check or the file he needs.
- **STEP export from the `forge run` lane:** invisible to him.
(Not re-proposed in any form: surprise-me/idea cards, photo2print, slider preview page, figurine generator, game kits, strength/grain/FEA checks, witness coupons, puzzles, website, Discord, draft-first. geartrain stays unmerged and nothing depends on it.)

## File ownership (no file is touched by two branches)
| file | flash-drive | studio-view | clean-edges | integration |
|---|---|---|---|---|
| `lib/gcode.py` (new) | ✏️ | | | small (refresh card after a slice) |
| `lib/report.py` | ✏️ | | | small (write `card.png`) |
| `lib/printer.py` | ✏️ | | | |
| `knowledge/printers/anycubic-kobra-x.json`, `knowledge/printers/README.md` | ✏️ | | | |
| `reference/gcode.md` (new), `tests/fixtures/stub_slicer.py` (new) | ✏️ | | | |
| `tests/suite.d/40-flash-drive.sh` (new) | ✏️ | | | |
| `lib/quickview.py` | | ✏️ | | |
| `tests/suite.d/10-studio-view.sh` (new) | | ✏️ | | |
| `lib/finish.py` (new) | | | ✏️ | |
| `lib/make.py`, `lib/remix.py`, `lib/fit.py` | | | ✏️ | |
| `templates/part_b123d.py`, `reference/print-tolerances.md`, `reference/gotchas-b123d.md` | | | ✏️ | |
| `tests/suite.d/30-clean-edges.sh` (new) | | | ✏️ | |
| `lib/forge_cli.py`, `tests/run_suite.sh`, `SKILL.md`, `README.md`, `reference/toolbox.md`, `.claude-plugin/plugin.json` | | | | ✏️ only here |
Read-only imports across branches: flash-drive and clean-edges import `quickview.BG` / `quickview.INK` (studio-view keeps those names and values). Mark's git-ignored `knowledge/printer.json` gets the `slicer` block (`"host": "air"`) from the flash-drive builder; it is a per-user file, never committed.

## How the builders work
- One Sonnet agent per branch, each in its **own git worktree** (`isolation: "worktree"`) off `main` at `cbc991e`, so three suites never collide in one `out/`. Branch names exactly `flash-drive`, `studio-view`, `clean-edges`. Commit on the branch; never on `main`; never push.
- Worktrees have no `.venv-cad` and no git-ignored `knowledge/printer.json` / `fit.json`: every builder exports `FORGE_CAD_PY=/Users/bots/max-model-public/.venv-cad/bin/python`. Tests must pass on the generic profile (tests that need a profile pin it with `FORGE_PRINTER`). Demos use Mark's real files: `FORGE_PRINTER=/Users/bots/max-model-public/knowledge/printer.json FORGE_FIT=/Users/bots/max-model-public/knowledge/fit.json`.
- At the end each builder copies its demo folder into the main checkout's git-ignored `out/` (`/Users/bots/max-model-public/out/demo-<slug>/`) and reports: tests added + PASS lines, the demo numbers, the demo image paths, anything it could not do.
- Blender, OpenSCAD and the Orca app hang or crash in the sandbox; nothing in these specs needs them. ssh to the Air (flash-drive demo only) runs outside the sandbox.

## Test fragments (shared format, so nobody edits `run_suite.sh`)
Each branch adds `tests/suite.d/NN-<slug>.sh`, sourced by `run_suite.sh` after integration and runnable alone during the build (`bash tests/suite.d/NN-<slug>.sh`). Top and bottom of every fragment:
```bash
# tests/suite.d/NN-<slug>.sh: sourced by tests/run_suite.sh (SUITE_MAIN=1), or run alone
if [ -z "${SUITE_MAIN:-}" ]; then
  . "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"; L="$F/lib"; T="$F/out/tests_v2"; mkdir -p "$T"; pass=0; fail=0
  ok() { echo "PASS  $1"; pass=$((pass+1)); }; no() { echo "FAIL  $1  ($2)"; fail=$((fail+1)); }
  cd "$L"; _alone=1
fi
# ... checks in the run_suite.sh style:  "$CAD" - <<'PY' && ok "..." || no "..." "..."
if [ -n "${_alone:-}" ]; then echo; echo "$(basename "$0"): $pass passed, $fail failed"; [ $fail -eq 0 ]; exit $?; fi
```
Rules: no `set -e`, no `exit` outside the `_alone` guard, end with `cd "$L"`, prefix fragment variables (`FD_`, `SV_`, `CE_`) so they can't clobber the suite's, write only under `$T/<slug>/`.

## Integration (one agent, after all three branches are green; on `main` in the main checkout)
1. **Merge order:** `studio-view` → `clean-edges` → `flash-drive` (`git merge --no-ff`, one at a time, run that branch's fragment after each merge). There should be zero conflicts (disjoint files); a conflict means a builder broke ownership: stop and report it.
2. **`lib/forge_cli.py`:** `NEW["gcode"] = lambda r: _cad("gcode.py", r)`; add `"gcode"` to `INPUT_CMDS`; in `COMMANDS` "Hand off" add `("gcode", "<dir|stl> [--drive] [--gif]: slice on your real slicer (stock profile), check the gcode, toolpath picture")`; change the `view` line to `"<stl> [b.stl@2 ...] [--card]: quick picture (no Blender needed); --card = phone card"`; in `_doctor_body` replace the slicer-hook line with one `[info] slicer: …` line from `printer.slicer()` (no ssh in doctor).
3. **`lib/report.py`:** after the preview step in `gather()` and `gather_pieces()`, write `card.png` with `quickview.card(<same meshes as the preview>, out_dir/card.png, name, bbox, info=rep)`; `files["card"]`; any exception = a note, never fatal. **`lib/gcode.py`:** after a successful slice, re-run `report.gather` on the design (3MF and preflight are cached, so it is fast) so `report.json` and `card.png` carry the print chip.
4. **`tests/run_suite.sh`:** before the final summary line add `export SUITE_MAIN=1; for s in "$F"/tests/suite.d/*.sh; do [ -f "$s" ] && { cd "$L"; . "$s"; }; done; cd "$L"`. In the mount wiring block change both `2.5.0` asserts to `2.6.0`.
5. **Version 2.6.0:** `SKILL.md` frontmatter `version:` and `.claude-plugin/plugin.json` `version` (the only two places besides the suite assert; `marketplace.json` has none).
6. **`SKILL.md`** (net ≤ +8 lines; it only gets shorter from here):
   - description + triggers: add `"slice it"`, `"gcode"`, `"flash drive"`, `"fix the elephant foot"`.
   - Route table: REMIX row adds `finish` to the op list; new row directly under REMIX: `| slice a design or a download for the printer ("slice it", "gcode", "flash drive") | FLASH-DRIVE | forge gcode <dir|stl> [--drive] |` (Moldy stays row 1 and PHOTO-TO-FIT row 2: the suite checks both).
   - Phase 5 step 5 becomes: `**Slice:** if forge printer shows a slicer, run forge gcode mold3d/<name> right after the report (no question). Exit 5 = the gcode failed its check: say the plain line, never hand it over. Exit 6 = slicer unreachable: say it in one line, the 3MF still works. If it printed "flash drive: NAME", ask once (AskUserQuestion): "Copy it to NAME?".`
   - Print Report section: `Files` example becomes `` `<path>.3mf` (print this) · `<name>_KobraX_PLA_1h42m.gcode` (flash drive) ``; "Send `preview.png`" becomes "Send `card.png` (fallback `preview.png`), then `toolpath.png` when a gcode exists".
7. **`README.md`:** command-table rows `gcode` and remix `finish`, `view --card` in the `view` row; one "What it does" bullet each (plain, no adjectives). **`reference/toolbox.md`:** the same three rows with evidence from the demos (CYCLO-11 grams/time vs the hand slice; poop bucket first-layer inset), file map adds `gcode.py`, `finish.py`.
8. **Full suite** once (`bash tests/run_suite.sh`, ~10 min, from the main checkout with Mark's real profile files present): every line that passed on v2.5.0 still passes + all new fragment lines. Then Read the three demo folders and pick the 4 best images for Mark.
9. **Ship:** commit on `main` (`Mold3D 2.6.0: flash-drive gcode, studio view, clean edges`). **Push and `git -C ~/.claude/skills/mold3d pull` only with Mark's OK** (then copy the `slicer` block into `~/.claude/skills/mold3d/knowledge/printer.json`, his per-user file there). Send him one PushNotification with the 4 images' story in two lines.

## Biggest risk per feature
- **flash-drive:** the Anycubic Slicer Next CLI on the Air (flag drift from Orca, GUI-session needs, the Air asleep). Mitigation: one manual slice of `cyclo11.stl` before writing the runner, hard timeouts, plain exit-6 line, and the known answer (44.31 g / 1h 41m 44s) as the demo pass bar. The whole suite runs on a stub slicer, so a sleeping Air never blocks a test.
- **studio-view:** speed of feature lines in pure PIL (the 82k-face sphere must stay < 10 s) and keeping suite block 12b green (no shadow or vignette may leak into bare `render_view`).
- **clean-edges:** OCC chamfer/fillet failures on text plates and the slide-box groove; the fallback chain records `method`, and the tests pin `brep` for box and stand so a silent fallback is caught. Stand v2 is the clean cut if time runs short.
