# Spec: PHOTO-TO-FIT (Mold3D 2.5.0)

Status: ready to build. Builder: implement exactly this, nothing more. Python: `/Users/bots/max-model-public/.venv-cad/bin/python` (has build123d 0.13, trimesh, manifold3d, numpy, scipy, PIL, cv2 with aruco, shapely, skimage). **Not installed: pillow_heif, matplotlib, torch.** Add no dependencies.

## 1. Goal
User (remote session, on a phone) sends a photo of where a thing goes + what it should hold. Moldy does a quick analysis, sends a **Mount Card** and a **Measuring Card** (images), gets max 3 numbers in one line, catches typos, asks "test or full?", builds a part that grips a **range**, and ends with the normal gates (verify, preflight, report, 3MF, picture sent). Branded payloads (Stanley, Owala, any catalogued item) are **looked up, never measured**; only the unknown object (the chair, desk, bar) is measured.

## 2. Non-goals
Photoreal compositing of the part onto the photo. Computer-vision measurement from the photo alone (the photo is only a rough ruler for the typo check). Threads. Auto-sending files (the agent sends them with `SendUserFile`; the CLI only writes them). Anything moving beyond the flex finger.

## 3. Files (new / changed)
| file | what |
|---|---|
| `lib/mount.py` (new) | CLI `forge mount <sub>`: init, product, card, measure-card, numbers, comb, result, build. Parsing, typo check, cards (PIL). |
| `lib/mountgen.py` (new) | build123d geometry: 4 styles, 2 payloads, comb, load math, print-pose rule. Pure functions, no CLI. |
| `knowledge/objects.json` (new, committed) | product catalogue (seed: section 9). |
| `lib/forge_cli.py` | `"mount": lambda r: _cad("mount.py", r)`, add `"mount"` to `INPUT_CMDS`, a row in `COMMANDS` under "Make something": `("mount", "init|card|measure-card|numbers|comb|result|build: photo of the spot -> a part that fits it")`. |
| `lib/report.py` | read `mount.json` (section 8). |
| `SKILL.md`, `reference/photo-to-fit.md` (new), `reference/toolbox.md`, `README.md`, `.claude-plugin/plugin.json`, `tests/run_suite.sh` | section 11-12. |

Design folder: `mold3d/<name>/` (via `forge_env.OUT`), holding `photo_N.jpg`, `grid_N.jpg`, `analysis.json`, `mount_card.png`, `measure_card.png`, `comb/`, `pieces/`, `<name>.stl`, `assembled.stl`, `spec.json`, `mount.json`, `verify.json`, then whatever preflight/report write.

## 4. Conversation state machine
Moldy voice per `reference/moldy.md` (intro once, short, bit dropped for errors/safety). Every image goes out with `SendUserFile` (fallback when that tool is missing: print the absolute path). **Read every PNG yourself before you send it** (are the labels on the right things?). If it's wrong, fix `analysis.json` and re-render. At most 2 re-renders.

| state | agent does | sends | user replies | next |
|---|---|---|---|---|
| S0 START | photo + ask arrive (even after a bare `/mold3d`) | nothing yet | | S1 |
| S1 PRODUCT | `forge mount product "<payload words>"`. 1 match: use it. Several: ask 1 question (AskUserQuestion, or a numbered list) with the matches + "other: tell me the model". 0: web search for the maker's spec page, add the entry to `knowledge/objects.json` with `source` URL + read date, then use it. Not findable: ask for the model name once, then the payload becomes ASSUMED with `fix`. | the question only if needed | pick | S2 |
| S2 ANALYZE | `forge mount init <name> <photos> --ask "<words>"`, Read `grid_1.jpg`, fill `analysis.json` (section 5) | | | S2a if `missing_views` is non-empty, else S3 |
| S2a ASK PHOTO | one sentence per missing view: which side, from where ("from underneath, phone level with the armrest") | text | photo | `forge mount init <name> --add <photo>`, back to S2. Max 2 rounds. After that pick `strap` and say why. |
| S3 CARDS | `forge mount card <name>` + `forge mount measure-card <name>`, Read both | both PNGs + one line: "I'd go <style>. Reply `A 32 B 18`. Say a style letter to switch." | numbers (and optionally a style letter) | S4 |
| S4 NUMBERS | `forge mount numbers <name> "<reply>"`. Exit 0: fine. Exit 2: print the line it gives, as a question | flag line if any | confirm ("yes 3.2") or corrected numbers | exit 0 -> S5 |
| S5 TEST? | ask exactly: "Should I do a test first (fit comb, short print) or straight to the full thing?" | text | `test` / `full` | test -> S6, full -> S8 |
| S6 COMB | `forge mount comb <name>`, `forge preflight` + `forge report mold3d/<name>/comb` | `comb/preview.png` (if any) + report table + 3MF path | after printing: "0 clicked" / "-1 clicked" / "all loose ~2" | S7 |
| S7 RESULT | `forge mount result <name> "<reply>"`. A tooth clicked: number -> `measured` -> S8. All loose/tight: new comb centred on the estimate -> S6 | | | |
| S8 BUILD | `forge mount build <name>` (exit 1 = fix, max 6 iterations, SKILL rule 3), `forge preflight mold3d/<name>/<name>.stl`, `forge report mold3d/<name>`; render `bin/render <stl> <dir>` if Blender exists | `preview.png` or `sheet.png`, Print Report verbatim, 1 line on what's assumed, hardware list | | S9 |
| S9 FEEDBACK | SKILL Phase 6 | | | |

"Just make it" at S3/S4: skip to S8. Unmeasured numbers become `ASSUMED` with the analysis's prior value (the report gets stamped NOT FIT-CHECKED).

### Transcript 1 (chair + Stanley)
> **U:** [photo of gaming chair armrest] water bottle holder on that part of the chair for a 16 oz Stanley
> **Moldy:** Moldy here, I live in your printer. "16 oz Stanley" is three different bottles. Which one? (1) IceFlow Flip Straw bottle (2) Everyday tumbler (3) Classic trigger mug
> **U:** 1
> **Moldy:** IceFlow, 84.8 mm wide, about 0.8 kg full (Stanley's numbers, not yours). I can't see the underside of the armrest. Send one photo from below, phone level with it.
> **U:** [photo]
> **Moldy:** [mount_card.png] [measure_card.png] Round tube, so I'd go A (bolt clamp). The height lever is circled and I'm staying 10 mm away from it. Reply like `A 32`.
> **U:** A 23
> **Moldy:** A 23? Next to the card in your photo the tube looks like about 32. Typo, or is it really 23?
> **U:** 32 lol
> **Moldy:** Got it. Should I do a test first (fit comb, short print) or straight to the full thing?
> **U:** test
> **Moldy:** [comb preview] Comb GO, supports off. Push each tooth onto the tube and tell me which one clicks.
> **U:** -1 clicked
> **Moldy:** 31 mm it is, measured. Feeding the machine. [preview.png] [Print Report] Grips 28.5–33.5 mm. You need 2 M4×35 bolts and nuts.

### Transcript 2 (desk edge, headphone hook)
> **U:** [photo of desk edge] headphone hook here for my Sony WH-1000XM5
> **Moldy:** XM5s, 250 g (Sony's spec page). The edge is flat and open underneath, so a hook-over clip, no screws. [mount_card.png] [measure_card.png] Reply `A <desk thickness> B <how far back it's clear on top>`. No calipers? A ruler is fine to ±1 mm.
> **U:** A 25 B 40
> **Moldy:** Should I do a test first (fit comb, short print) or straight to the full thing?
> **U:** full
> **Moldy:** [preview.png] [Print Report] Grips desks 23–26 mm thick. It prints on its side so the hook pulls along the layers, not between them.

## 5. `analysis.json` (written by the agent, validated by `mount.py`)
Coordinates are **normalized [0,1] on the EXIF-corrected photo** (x right, y down). Read them off `grid_N.jpg`.
```json
{"name": "chair-stanley", "ask": "water bottle holder ... 16 oz Stanley",
 "photos": [{"file": "photo_1.jpg", "view": "side"}, {"file": "photo_2.jpg", "view": "under"}],
 "payload": {"kind": "cup", "object_id": "stanley-iceflow-flipstraw-2-16oz", "mass_full_g": 795, "source": "datasheet", "ref": "<url>"},
 "interface": {"object": "gaming chair armrest", "section": "round", "photo": 0,
               "spot": [[0.42,0.30],[0.61,0.30],[0.61,0.41],[0.42,0.41]], "tilt_deg": 0, "prior_mm": {"A": 32}},
 "load": {"photo": 0, "from": [0.66,0.36], "to": [0.66,0.55], "factor": 3},
 "obstacles": [{"what": "height lever", "photo": 0, "at": [0.55,0.62], "r": 0.05, "keep_out_mm": 10}],
 "styles": [{"id": "clamp-round", "why": "round tube, strongest, 2 M4 bolts"},
            {"id": "strap", "why": "no hardware, but it can creep under a full bottle"}],
 "style": "clamp-round",
 "measure": [{"label": "A", "what": "tube diameter", "photo": 1, "p0": [0.40,0.52], "p1": [0.40,0.70],
              "tool": "calipers", "precision_mm": 0.5, "no_calipers": "strip"}],
 "scale_ref": {"what": "credit card, long edge", "mm": 85.6, "photo": 1, "p0": [0.10,0.80], "p1": [0.38,0.80]},
 "missing_views": [],
 "numbers": {}, "flags": [], "mode": null, "comb": null}
```
Rules the agent follows while filling it in (this is "the analysis", and it's what makes the result good):
- `section`: `round` (tube or bar: clamp-round or strap), `edge` (flat slab with free space under it: hookover, or clamp-round can't fit), `flat` (a face you may screw into: screw), `irregular` (strap; profile from the cardboard path).
- `load`: the payload's weight acts straight down from its centre. `mass_full_g` = empty mass + capacity in ml (water 1 g/ml), or the device mass. If the load would twist the mount around a round tube, say so in the card ("it may rotate: rubber strip in the pad pocket").
- `obstacles`: anything that moves or gets in the way within 60 mm of the spot (levers, buttons, cables, armrest height/pivot travel, leg swing, drawers). Each gets `keep_out_mm` (default 10). The payload offset grows until every keep-out is cleared (section 7).
- `measure`: only the interface, max 3 labels, A first. Each one names a `tool` (calipers / ruler / tape) and a `precision_mm` (0.5 for clamp diameters, 1.0 for edges/reach). `no_calipers`: `strip` (paper strip wrapped around it, reply `A c<length>`) or `profile` (press foil or cardboard against the section, cut it out, photograph it on the photofit mat, then `forge photofit <photo> --no-bin`; `numbers --profile outline.json` takes A/B from `size_mm` with source `photofit`).
- `missing_views`: add one whenever a side the clamp touches isn't visible (underside of an armrest, back of a desk edge) or the section shape is a guess. Never build on a guessed section.
- `scale_ref`: any known-size thing in frame (the product itself from objects.json, a card 85.6 mm, a US quarter 24.26 mm, a 1 € coin 23.25 mm). It should be roughly in the same plane as the measurement. `null` if there is none (then the typo check only does unit checks).

`mount.py` validation: missing required keys (`payload`, `interface.section`, `style`, `measure` with ≥1 entry, coords inside [0,1]) -> exit 2, listing each missing field.

## 6. CLI: `forge mount <sub>` (lib/mount.py)
Exit codes for every sub: 0 ok, 1 build/verify FAIL, 2 needs the user or the agent (bad input, a flag, a missing field). The last stdout line is always one JSON object (`{"ok":..., ...}`). Fonts: `annotate.font(sz, bold)`. Colours: `annotate.PAPER`/`INK`. Spot green (30,158,80), load red (214,40,40), obstacles orange (235,130,0), measure arrows blue (40,90,220). **Phone-readable images: 1080 px wide, PNG, labels ≥ 56 px bold, body text ≥ 40 px, never < 32 px, lines ≥ 8 px.** Always `ImageOps.exif_transpose` first.

| sub | args | does | writes |
|---|---|---|---|
| `init` | `<name> <photo...> [--ask "..."] [--add]` | copies photos -> `photo_N.jpg` (EXIF-rotated, long side ≤ 2000 px). `.heic`: `sips -s format jpeg` (macOS); not available -> exit 2 "send it as a JPEG". Unreadable -> exit 2. `--add` appends photos to an existing design. | `photo_N.jpg`, `grid_N.jpg` (photo + a 10×10 grid, lines at every 0.1 labelled 0.0–1.0, 28 px), the `analysis.json` skeleton (name, ask, photos) unless it already exists |
| `product` | `"<query>"` | case-insensitive match on `name` + `aliases` in objects.json, all tokens must hit | JSON `{"matches":[{id,name,...}]}`; exit 0 (also for 0 matches) |
| `card` | `<name>` | **Mount Card** 1080×1350: top 1080×900 = the interface photo scaled to fit (letterboxed on PAPER), spot polygon outline 8 px, load arrow 10 px with a 40 px head + text "≈ 0.8 kg", obstacles as circles with number disks (48 px) + keep-out text; bottom 450 px panel: one row per entry in `styles` "A  Bolt clamp: <why>" (40 px), the chosen one marked "(my pick)", then a line "Fits: <range preview>" if numbers exist | `mount_card.png` |
| `measure-card` | `<name>` | **Measuring Card** 1080×1350: crop of the measure photo around all p0/p1 + 15 % margin, upscaled to 1080 wide (max 900 tall); double-headed blue arrows p0→p1, label disk 64 px at the midpoint ("A"); bottom panel per label: "A  tube diameter · calipers · ±0.5 mm" and the no-calipers line ("no calipers: wrap a paper strip, reply A c<length>"), last line in bold: "Reply: A 32 B 18" (built from the labels and `prior_mm`) | `measure_card.png` |
| `numbers` | `<name> "<reply>" [--profile outline.json] [--confirm]` | parse (6.1) + typo check (6.2) -> `analysis.numbers` with `source: "user"` (`photofit` for --profile). Any flag -> exit 2, print the question. `--confirm` keeps the numbers as typed and clears the flags. | analysis.json |
| `comb` | `<name> [--center A=31]` | fit comb (7.5) | `comb/comb.stl`, `comb/spec.json`, `comb/mount.json` |
| `result` | `<name> "<reply>"` | 6.3 | analysis.json; for all loose/tight it re-runs `comb` itself, exit 0 |
| `build` | `<name>` | `mountgen.build(analysis)` -> pieces in print pose, laid out on one plate with a 10 mm gap -> `<name>.stl`; `verify_lib.verify(stl, spec, spec_dir)` -> `verify.json` (same shape `forge run` writes, incl. `summary`) | `pieces/*.stl`, `assembled.stl`, `<name>.stl`, `spec.json`, `mount.json`, `verify.json`; exit 1 if verify FAIL, 2 if a needed number is missing |

### 6.1 Reply grammar (`parse_numbers(text, labels) -> {label: {"mm", "note"}}`)
Tokens: label `[A-C]` (case-insensitive), optional `=`/`:`, a value. Value forms: `32`, `32.5`, `32mm`, `3.2cm` (×10), `1.25in` / `1.25"` (×25.4), `c100.5` = circumference -> mm = c/π, note "paper strip, circumference 100.5". Commas/spaces are free. A bare number with a single expected label maps to it. Unknown label, no number, or a missing expected label -> exit 2: "Reply like: A 32 B 18".

### 6.2 Typo/scale check (`typo_check(analysis, numbers) -> flags`)
For each label with `scale_ref` on the same photo: `est = ref_mm × |p1−p0|_px / |ref.p1−ref.p0|_px` (pixel distances on the EXIF-corrected photo size). Flag if `|u − est| / est > 0.20`. The hint is the first of these that fits: `u×10` within 20 % of est -> "looks like cm"; `u×25.4` -> "looks like inches"; `u/10` -> "an extra digit?"; the digits reversed (23↔32) -> "digits swapped?"; otherwise "that's far from what the photo shows". With no `scale_ref`, compare against `prior_mm` the same way (flag at > 35 %). Flag line: `"A 23? Next to the <ref.what> the tube looks like about 32 (<hint>). Typo, or is it really 23?"`.

### 6.3 Comb result grammar
`(-1|0|+1|minus one|zero|plus one) (clicked|fits|good|snug)` -> `A = center + offset`, `source: "measured"`, note "fit comb <date>". `all loose [~]X` -> new center = center − 1 − X; `all tight [~]X` -> center + 1 + X (X defaults to 1). Source stays `user` until a tooth clicks. Anything else -> exit 2 with the grammar.

## 7. Geometry (lib/mountgen.py, build123d, mm)
Clearances only from `fit.get(...)`. Angular tolerance 0.05 on export. Cutters overlap 0.05. Walls ≥ `fit.get("min_wall")`. Every piece is returned **in print pose** (bed at Z=0).

### 7.1 Styles (interface)
**clamp-round** (section round). A = tube Ø, `range_mm` r = 2.5. `D_lo = A − r`, `D_hi = A + r`, inner radius `Ri = D_hi/2`, split offset `c = sqrt(Ri² − (D_lo/2)²)`. Each half = the part of the ring of radius Ri beyond its split plane at distance c from the centre (it contacts like a V-block). Gap between the two split faces on a tube of Ø d: **`G(d) = sqrt(d² − D_lo²)`** (0 at D_lo). Bore roof above 45° replaced by a 45° teardrop peak at `Ri·√2` (prints without supports; the grip is at the edges anyway). Outer radius `Ro = Ri·√2 + 3.0`. Clamp length along the tube `W = 24`. Flanges: 5.0 thick, holes `4.0 + 2·hole_comp` vertical, 6 mm outboard of Ro; lower half gets hex nut traps (M4 nut s = 7.0 + 2·snug_fit, depth 3.4). Bolt length = smallest of {20,25,30,35,40} ≥ `G(D_hi) + 2·5.0 + 3.2 + 1.0`. Optional `pad_mm` (default 0; recommend 1.0 when the static torque `m·g·offset` > 0.3 N·m): 1.0 mm deep pocket in the bore for a rubber strip. Report: "Grips D_lo–D_hi mm tube". Both halves print split face down; bolts are vertical, so the flanges bend along the layers.
**hookover** (section edge). A = edge thickness, B = clear reach on top (default 30). Profile in XY, extruded W = 20 (prints lying flat). Top bar over the edge with length `B − 2`, outer leg down 15, inner lip up under the edge; open gap `A + 1.0`. Flex finger: 1.6 thick, 18 long, hangs from the top bar's inner face, tip sticks 3.0 into the gap, so the free gap is `A − 2.0` and it deflects 3.0. Report: "Grips A−2 to A+1 mm".
**strap** (round or irregular). Saddle concave to `A/2 + loose_fit` (or the photofit outline offset by `loose_fit`), teardrop roof, 2 slots 22 × 3.5 mm for a 20 mm hook-and-loop strap or zip ties, 4 mm walls round each slot. Report: "Fits A−5 to A+40 mm with a 20 mm strap (strap length)".
**screw** (section flat). Back plate `Wp × Hp`, 2 countersunk holes as in `make.holder` (Ø4.0 + cone 4.0 → 2.0), 40 mm apart vertically; plate thickness from 7.3. No range row; Hardware row "2 #8 or M4 wood screws".

### 7.2 Payloads
**cup** (from objects.json): ring ID at the bottom = `(base_d or body_d) + 2·loose_fit + 1.0`; at the top = `body_d + 2·loose_fit + 1.0` (a cone when base_d ≠ body_d). Wall 2.4, depth `min(0.4·height, 70)`, floor 3.0 with a Ø8 drain hole in the middle. Handle notch when `handle_w`: slot `handle_w + 4` wide, full depth, at 90° to the arm (the side away from obstacles). The cup prints upright, floor on the bed. Arm: a block from the interface to the ring, height `h = 12`, width `b = W`, length = offset. Offset = smallest distance with ring OD clear of the interface by 3 mm **and** of every obstacle keep-out (the agent turns each obstacle into `keep_out_mm` along the arm direction; mountgen takes `max`).
**hook** (headphones, bags, cables): an arm of 40 mm with a 12 mm upturned lip, saddle width = `band_w + 4` (default 44), radius 15, same thickness as the hookover profile.

### 7.3 Load + print pose (`load_check(mass_g, factor, L, b, h, along_layers) -> dict`)
`F = mass_g/1000 · 9.81 · factor` N (factor 3 for bumps). `σ = 6·F·L / (b·h²)` MPa. Allowable PLA: **10 MPa along the layers, 4 MPa across them** (house values [R], conservative; cite in the report as "[R]"). Each style declares `stress_axis` = the direction of the main bending stress in its print pose. **Rule:** a pose is "along layers" when `|stress_axis · Z| ≤ 0.26` (15°). Generators choose those poses (above); if none exists (screw), use 4 MPa and thicken the plate until it passes: `t = ceil_to_0.5(sqrt(6·M/(b·4)))`, min 4. FAIL in `mount.json.load.ok` -> build exit 1.

### 7.4 spec.json written by `build` (and `comb`)
`components` = the number of pieces, `min_wall_mm` 2.0, `fit`: every interface number (`source` from `analysis.numbers`, or ASSUMED with `fix`), payload dims with `source: "datasheet"` + `ref` url (or `library` when objects.json carries the source), `loose_fit`/`hole_comp` not listed (they're clearances, not fit numbers). `checks`: for cup, `empty_at` just inside the ring ID at mid-depth, `solid_at` mid-wall, `empty_at` at the drain (0,0,1.5), `solid_at` the floor at r = 0.5·ID; for clamp-round, `fits` of a Ø`D_lo` cylinder dummy (`dummy_dlo.stl`, written next to it) in `assembled.stl` pose with `touch_ok: true`; for hookover, `empty_at` mid-gap at `A − 2.2` below the bar. Coordinates are the plate STL's (build records each piece's plate offset).

### 7.5 Fit comb
Only the attaching profile, 3 teeth at center −1 / 0 / +1. Round: C-rings, bore = value, 2.0 wall, 8 tall, a 90° opening at the bottom so it pushes on, on a 3 mm spine. Edge: U-slots, width = value, 10 deep. Labels "-1", "0", "+1" embossed 0.6 mm on the top face, 6 mm font (make.T). Spec: `components: 1`, `volume_mm3: [0, 6000]`, `height_mm: [7.5, 9.0]`. Strap/screw: no comb (say "nothing to test, a strap adjusts"). Never quote a print time unless a slicer hook gave one.

## 8. Report (lib/report.py)
In `gather`: `mt = _jload(os.path.join(out_dir, "mount.json"))`; when present, `rep["mount"] = mt`. In `markdown`, insert after the Fit row: `Grips` (`mt["range_text"]`), `Load` ("holds 0.80 kg full · 6.6 of 10 MPa, along the layers [R]", or "...across the layers, plate thickened to 6.0"), `Hardware` (`mt["hardware"]`, only when non-empty). `mount.json` = `{"style", "range_text", "range_mm": [lo, hi], "hardware", "load": {"mass_g", "F_N", "sigma_mpa", "allow_mpa", "along_layers", "ok"}, "pieces": [...], "print_pose": "<plain sentence>"}`. The Print Report shape in SKILL.md gains those 3 optional rows.

## 9. Product catalogue (`knowledge/objects.json`)
Entry: `{"id", "name", "aliases": [], "kind": "cup|device", "capacity_ml", "empty_g", "body_d", "base_d", "height", "handle_w", "source", "read"}` (mm, g, null when unknown). Seed (Stanley pages returned HTTP 429 on 2026-11-19, so the numbers come from retailer listings of Stanley's spec. **The builder re-reads stanley1913.com once and corrects them before committing; until then set `"source"` to the retailer URL**):

| id | name | dims (Stanley L×W×H in) | mm used | empty | source |
|---|---|---|---|---|---|
| stanley-iceflow-flipstraw-2-16oz | IceFlow Flip Straw 2.0 Bottle 16 oz | 3.54 × 3.34 × 8.26 | body_d 84.8 (W; L includes the lid handle), height 209.8 | 0.71 lb = 322 g | dickssportinggoods.com/p/stanley-16-oziceflow-flip-straw-2-0-bottle-24stau16zcflwbttlhyd |
| stanley-everyday-tumbler-16oz | Everyday Tumbler 16 oz | 3.86 × 3.70 × 6.42 | body_d 98.0, base_d null, height 163.1 | 0.44 lb = 200 g | stanley1913.com/products/the-textured-everyday-tumbler-16-oz (search snippet) |
| stanley-trigger-mug-16oz | Classic Trigger-Action Travel Mug 16 oz | 2.9 × 2.9 × 8.9 | body_d 73.7, height 226.1 | empty_g null (listing weight unreliable) | prfo.com/products/stanley-classic-trigger-action-16-oz-travel-mug |
| stanley-quencher-h2-20oz | Quencher H2.0 FlowState 20 oz | 3.45 × 3.54 × 8.96 | base_d 80.0, body_d null, handle yes (handle_w null) | null | stanley1913.com/products/quencher-h2-0-flowstate-tumbler-togethxr-20-oz |

There is **no 16 oz Quencher** (that line is 14/20/30/40/64 oz). "16 oz Stanley" therefore always triggers the S1 question. The default guess, used only by the "just make it" path, is the IceFlow Flip Straw 2.0 16 oz (`mass_full_g` = 322 + 473 = 795).

## 10. Known-answer tests (append to tests/run_suite.sh as `# 13 photo-to-fit`, same `ok`/`no` + heredoc style, inputs generated in `$T/p2f`)
1. **parse:** `"A 32 B 18 C 40"` → 32/18/40; `"a=32, b 18.5"` → 32/18.5; `"A 3.2cm"` → 32.0; `"A 1.25in"` → 31.75; `"A c100.5"` → 31.99 ±0.01 with the note; `"hello"` → exit 2.
2. **typo:** ref 85.6 mm over 400 px, measurement 150 px → est 32.10 ±0.01. u=32 → no flag; u=38 (18 %) → no flag; u=3.2 → "cm"; u=1.26 → "inches"; u=23 → "digits swapped"; u=320 → "extra digit". `numbers` exit 2 on a flag, 0 with `--confirm`.
3. **clamp-round math:** A=32, r=2.5 → D_lo 29.5, D_hi 34.5, c = 8.944 ±0.001, G(32) = 12.40 ±0.01, G(34.5) = 17.89 ±0.01, G(29.5) = 0, bolt M4×35, range_text "Grips 29.5–34.5 mm tube".
4. **load:** mass 795 g, factor 3 → F 23.40 ±0.01 N; L 60, b 20, h 8 → σ 6.58 ±0.02 MPa, ok along the layers; with `along_layers=False` → not ok (6.58 > 4); screw thickening: M = 1404 N·mm, b 20 → t = 10.5.
5. **build (fixture analysis.json in the test, no photo needed beyond a generated 1200×900 JPEG):** clamp-round + cup with IceFlow → `verify.json` status not FAIL, components 3, the cup checks pass (ring ID 86.6: `empty_at` r = 43.2, `solid_at` r = 44.5 at mid-depth), exit 0, and `mount.json.load.ok` true. hookover + hook (A=25) → 1 component, `empty_at` the gap passes; the pose check (|stress_axis·Z| ≤ 0.26) holds.
6. **comb:** A=32 round → 1 component, height 8 ±0.5, volume < 6000 mm³, `empty_at` r = 15.4 / `solid_at` r = 16.5 at the −1 tooth's centre.
7. **result:** center 32: "-1 clicked" → 31 measured; "0 fits" → 32 measured; "all loose ~2" → new center 29, source user, `comb/` rebuilt; "all tight" → 34.
8. **report:** `forge report` on the build-5 folder → rows `| Grips | Grips 29.5–34.5 mm tube`, `| Load | holds 0.80 kg full`, `| Hardware | 2× M4×35`, and `| Fit | ✅ fit-checked` once A is `measured`.
9. **cards:** both PNGs exist, are 1080 wide, and `card` exits 2 on an analysis.json without `style`.
10. **wiring:** the SKILL.md route row contains `forge mount`; `version: 2.5.0` in SKILL.md and plugin.json; `reference/photo-to-fit.md` exists; the Moldy row is still the first route row (test 12 unchanged).

**End-to-end dry run (the builder must do this and look at every image):** generate `$T/p2f/chair.jpg` with PIL (a 2000×1500 grey photo, a horizontal dark tube band 300 px tall, an 85.6-mm "card" rectangle 800 px wide below it, a small orange "lever" blob), write its analysis.json by hand like the agent would, then run init → card → measure-card → numbers "A 23" (expect exit 2 with "digits swapped") → numbers "A 32" → comb → preflight + report comb → result "-1 clicked" → build → preflight → report → `forge export` (or the report's 3MF) → `forge contents <3mf> --expect '{"pieces":1}'`. Read `mount_card.png` and `measure_card.png` **downscaled to 390 px wide** (phone): every label and the reply line must be readable, and the arrows must sit on the tube. Paste the final Print Report into the PR description.

## 11. Wiring
**SKILL.md:** route table, a new row **second** (right after the Moldy row, so MAKE's "holder" doesn't catch it first):
`| a PHOTO of the spot + what it should hold or do ("holder on my chair for my Stanley", photo sent) | PHOTO-TO-FIT: look up the product, analyze, Mount + Measuring Cards, test-or-full, build | forge mount ..., reference/photo-to-fit.md |`
Add `photo mount`, `mount it here`, `holder for my chair` to `triggers`. Add `SendUserFile` to `allowed-tools`. Print Report block: add the 3 optional rows (Grips / Load / Hardware) with "(only for mounts)". Bump to `version: 2.5.0` (SKILL.md + `.claude-plugin/plugin.json`). Nothing else in SKILL.md changes.
**reference/photo-to-fit.md** (≤ 80 lines): the state table (§4), the analysis rules (§5 bullets), the reply formats (6.1/6.3), the styles with their ranges in one table, "send every image with SendUserFile; read it first", "known products are looked up, never measured", "test only if the user says test".
**toolbox.md:** one row `mount init/card/measure-card/numbers/comb/result/build` | photo -> cards -> a ranged-fit mount | the suite #13. **README.md:** a row in "What it does" (**Photo-to-fit**) and in "Command reference".

## 12. Acceptance (done = every box true)
- [ ] `tests/run_suite.sh` passes, including every #13 check, with 0 regressions.
- [ ] The dry run is done; both cards are readable at 390 px; the final report is GO or GO+SUPPORTS with `Checks` all green.
- [ ] A Stanley number never comes from the user; every fit number in the spec.json has a source.
- [ ] `forge --help` lists `mount`; `forge mount` with a bad name/arg prints one plain line, no traceback.
- [ ] No new pip dependency; nothing hard-codes a clearance; every piece is in print pose at Z=0.
- [ ] Versions 2.5.0 in both files; SKILL.md grew by ≤ 6 lines.

## 13. Risks + mitigations
| risk | mitigation |
|---|---|
| LLM pixel coordinates are imprecise | `grid_N.jpg` to read them; mandatory read-back of each card; the typo check uses a 20 % band, so it's a sanity check, not a measurement |
| Photo perspective skews the typo estimate | only flag when the ref is on the same photo; the user can override with `--confirm`; never block a build on it |
| A clamp on a round tube rotates under a full bottle | V-block contact + the pad pocket recommendation from the torque; analysis must say "may rotate" on the card |
| Retailer dims ≠ the real bottle | `+1.0` mm on the cup ring; the builder re-verifies the seed on stanley1913.com; a wrong fit -> Phase 6 feedback |
| HEIC photos | `sips` on macOS, otherwise ask for a JPEG |
| Layers splitting at the hook | the pose rule + 4 MPa fallback + thickening; the report says which |

## 14. Build order (each step verifiable before the next)
1. `objects.json` seed + `mount product` → test 10.x search.
2. `parse_numbers`, `typo_check`, `result` grammar (pure functions) → tests 1, 2, 7 (pure part).
3. `mountgen` math (`clamp_params`, `load_check`, pose rule) → tests 3, 4.
4. Geometry: cup payload → clamp-round → hookover + hook → strap → screw; after each, `verify` the STL and `forge preflight` it (GO, no supports).
5. `build` + spec.json + mount.json → test 5. Then `comb` → test 6.
6. `init` + grid, `card`, `measure-card` → test 9; look at the PNGs.
7. report.py rows → test 8. forge_cli wiring.
8. SKILL.md / reference / toolbox / README / version → test 10. Then the dry run, then the whole suite.

## Later (not in this build)
Leveling a tilted tube (`tilt_deg` turned into a rotated payload). cup + hookover on one part (pose conflict: two pieces + a dovetail). clamp-rect with a bolt-driven pad. A per-design photo history in `knowledge/fit-log.md`. Auto-detecting a credit card/coin in the photo with cv2 for the typo check.
