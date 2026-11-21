# forge gcode: slice on the real slicer, check the gcode, name it, draw it

`forge gcode <design_dir | model.stl> [--supports on|off] [--drive [NAME]] [--gif] [--fresh] [--json] [--no-png]`
Run as `"$CAD" lib/gcode.py ...` until it is registered in forge_cli.

## Flow
1. Preflight decides supports (cached `preflight.json`, as `forge report`). NO-GO stops (exit 3). `--supports` may not override a trap.
2. The printer profile's `slicer` block names a real Orca-family slicer (here Anycubic Slicer Next on the Air, `host: air`).
   Profiles are read from the app bundle (over ssh when `host` is set), `inherits` chains flattened, cached in `~/.cache/mold3d/slicer/`.
3. The STL(s) go to the slicer with the STOCK profile. The only change is `enable_support` (`support_type normal(auto)` when on). Never `--orient`.
4. The gcode is read back (`parse()`) and checked. All must pass or it is saved as `<name>_CHECK-FAILED.gcode` (exit 5).
5. Output `<name>_<short>_<PLA>_<1h42m>.gcode` (one per design), `gcode.json`, `toolpath.png` (1080x1350: first layer on the bed + the
   coloured stack, supports magenta, footer numbers come from the gcode), optional `layers.gif`.
6. `forge report` then shows `Print | ~1h42m · 44.3 g (sliced: ...)` and the gcode in Files (only when `gcode.json` matches the current STL).
7. `--drive`: copies to the one removable volume in `/Volumes` (this Mac, else the slicer host). Several = exit 2 listing them.
   Without `--drive`, exactly one detected prints `flash drive: NAME` so the agent can ask "Copy it to NAME?".

## Config (knowledge/printers/*.json)
`"slicer": {app, bin, profiles, machine, process, filament, short, host}`; env `FORGE_SLICER_HOST|BIN|PROFILES`, `FORGE_SSH`, `FORGE_SCP`.
A `.py` bin is run with the current python (that is how the test stub plugs in). Test hooks: `FORGE_VOLUMES_DIR`, `FORGE_FAKE_REMOVABLE`.

## Checks
| check | rule |
|---|---|
| supports | preflight OFF: no support extrusion in the gcode. ON: present, else a note ("found nothing to support") |
| height | max Z within one layer (+0.01) of the STL height (tallest piece) |
| footprint | first-layer box (brim/purge excluded) = STL bottom section box within 1 mm, at any rotation about Z (single STL only) |
| bed | every extrusion (not start/end gcode) inside the bed, +0.5 mm |
| pieces | `model_instances` equals the STL count, when the header has it |

## Exit codes
0 ok · 2 usage / no slicer set up / bad override / drive problem / multi-colour · 3 NO-GO · 5 gcode check failed · 6 slicer unreachable or failed.
Air asleep: `can't reach air (asleep or offline). The 3MF is ready; wake the Air and say "slice it" again.`

## Verified on Anycubic Slicer Next 2.0.0.3 (2026-11-21, `<bin> --help` on the Air)
`--load-settings "m.json;p.json"`, `--load-filaments f.json`, `--slice 0`, `--arrange 1`, `--outputdir DIR`, `--orient` all exist; output is `DIR/plate_1.gcode`.
Run with `HOME=<tmp>/home`; it worked headless over ssh. Header lines (colon style: `; total layer number: 120`, `; max_z_height: 24.00`,
`; model_instances: 1`; `=` style: `; total filament used [g] = 44.31`, `; estimated printing time (normal mode) = 1h 41m 44s`) are parsed;
PrusaSlicer-family gcode (AnkerMake) parses too. `--arrange 1` can turn a part about Z by a few degrees (a bucket came out 3.5 deg off).
Known answer: `examples/cyclo11/cyclo11.stl` = 44.31 g, 1h 41m 44s, 120 layers, max Z 24.00, no supports (matches the hand slice of 2026-11-15).
