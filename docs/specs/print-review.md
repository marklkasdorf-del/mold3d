# Print Review: Moldy rates your print

Scope: branch `print-review` (off main 2d832e4). Owned files: `lib/review.py`, `lib/report.py` (one hook), `reference/print-review.md`, `reference/moldy.md` (review voice section), `tests/suite.d/60-print-review.sh`, `tests/fixtures/review/`, `docs/specs/print-review*.md`, `.gitignore`. Shared files (`lib/forge_cli.py`, `SKILL.md`, `README.md`, `reference/toolbox.md`, `tests/run_suite.sh`, `.claude-plugin/plugin.json`) are NOT edited: `docs/specs/print-review-wiring.md` has the exact lines.
Python: `$FORGE_CAD_PY` (`.venv-cad`). No new dependencies (PIL + numpy). No AI calls in `review.py`.

## Why (his terms)
He makes food-review videos with a verdict card. This is the same show for prints: a photo of what came off the bed goes in, a 1080x1350 card comes out with his photo, scores, a BANGER / MID / FLOP verdict, one Moldy line and the ONE fix for next time. Postable if he wants (he decides; nothing is posted). Every review is also logged, so the next Print Report on that printer can say what went wrong last time. That is the print history that was rejected as "a form" on 2026-11-21, gathered by something fun instead.

## Split of work (the gate that keeps it honest)
- **The model** (Claude, in /mold3d) LOOKS at the photo and writes `review.json` using the rubric in `reference/print-review.md`. Every judgment is the model's; anything the photo can't show is `"?"`, never a guess.
- **`review.py`** never judges. It validates the JSON strictly (loud error, exit 2, nothing written), draws the card from the JSON numbers only, reads printer/settings facts from the design folder, and appends the log line.

## User flow
1. In /mold3d: "rate my print" / "review my print" / "roast my print" + photo(s).
2. The model reads `reference/print-review.md`, looks, writes `review.json` next to the photo (or in the design folder).
3. `forge review <photo> [more photos] --json review.json [--design mold3d/<name>] [--out dir]` → `review_card.png` (+ one log line). The model sends the card, then says the fix in one plain sentence.
4. `forge review history [--last N] [--card [--out wall.png]]` → plain list; `--card` = a small 3x2 "wall" of the last 6 verdicts.
5. Later, `forge report` on any design for the same printer shows one row: `Past prints | last time on Snapmaker 2.0 (PLA 0.20 mm): first layer 3/10, fix: re-level the bed`.

## review.json (schema 1, strict)
| key | type | rule |
|---|---|---|
| `schema` | int | must be 1 |
| `what` | str | 1..40 chars, what the part is ("test disc", "Fit Card") |
| `photo_kind` | `"print"` \| `"render"` \| `"other"` | `print` = a camera photo of real plastic. Only `print` lets the card say "rated from a photo of the real print"; anything else stamps "not a print photo, nothing here is verified on plastic" and is not used by the Report hook |
| `scores` | object | exactly the keys `first_layer`, `walls`, `stringing`, `overhangs`, optional `fit`; each an int 0..10 or `"?"`; `fit` may be `null` = not a fit part (row hidden). At least one score must be a number (else: ask for a better photo, don't review) |
| `overall` | int 0..10 | required |
| `verdict` | `"BANGER"` \| `"MID"` \| `"FLOP"` | must match `overall`: 8..10 BANGER, 5..7 MID, 0..4 FLOP |
| `moldy` | str | 1..120 chars, one line, PG (a short banned-word list is checked). Forbidden when `safety` is set (drop the bit) |
| `safety` | str, optional | 1..120 chars, plain safety line; replaces the Moldy line on the card |
| `fix` | str | 1..110 chars, the ONE thing to change next time |
| `fix_tag` | enum | `bed-level`, `z-offset`, `clean-bed`, `first-layer-speed`, `dry-filament`, `retraction`, `temperature`, `cooling`, `supports`, `orientation`, `brim`, `fit-gap`, `wall-thickness`, `none`, `other` (lets the Report hook find the most common fix) |
| `seen` | list[str], optional | up to 4 short evidence notes (what in the photo led to the scores); logged, not drawn |
| `crop` | object, optional | `{"x": 0..1, "y": 0..1, "zoom": 1..6}` per hero photo: where the print is in the photo (the model knows; review.py can't). Default: centre, zoom 1 |
| `setup` | object, optional | `printer`, `material`, `layer_mm` (0.04..0.6). Overrides what `--design` and the profile say (the photo may be from another printer) |
Unknown top-level keys are an error (typos must not silently vanish). Every error names the key and the rule.

## Card (1080x1350, Studio palette: `quickview.BG`/`INK`/`GREEN`/`AMBER`/`RED`, `quickview._font`)
- Photo band y 0..760: the hero photo, EXIF-rotated, cover-cropped around `crop` (x, y, zoom). 2-3 photos: hero takes the left 720 px, the others stack in the right column. HEIC is converted with `sips` (macOS) first; no sips = a plain error.
- Over the photo, bottom-left: the verdict chip (BANGER green, MID amber, FLOP red, white text) and a big `N/10`.
- Header strip: `MOLDY'S PRINT REVIEW` (small caps line) + `what` in bold.
- Score rows: label, a 10-segment bar, the number; `"?"` = an outlined empty bar and "can't tell from the photo". Fit row only when `fit` is not null.
- Moldy line in quotes with "Moldy" under it (or the safety line, plain, red label "Heads up").
- `NEXT TIME:` + fix, bold.
- Footer: `printer · material · layer · time · grams` (only facts that exist: `setup`, else `--design`'s report.json / gcode.json, else the active profile's name/material/layer), then the date and the honesty stamp ("rated from a photo of the real print" or the not-a-print stamp).
- Renders in < 3 s from a 12 MP JPEG (`Image.draft` for JPEG).

## Log (`knowledge/prints.jsonl`, per user, git-ignored; `FORGE_PRINTS_LOG` overrides for tests/demos)
One JSON line per review: `date`, `what`, `design` (folder or null), `printer`, `material`, `layer_mm`, `print_time`, `grams`, `photo_kind`, `scores`, `overall`, `verdict`, `fix`, `fix_tag`, `seen`, `photos` (absolute paths), `card`. Append-only; a log write failure prints a note and never fails the card. `--no-log` skips it.

## Report hook (`lib/report.py`)
`review.past_line(printer, material, layer_mm)` → one string or None. Only `photo_kind == "print"` entries whose `printer` equals the report's printer. Pick: the newest entry with the same material and layer height whose `fix_tag != "none"` → `last time on <printer> (<material> <layer> mm): <weakest scored row> N/10, fix: <fix>`; else, if 2+ entries share a `fix_tag`, `most common fix on <printer>: <fix> (k of n prints)`; else the newest entry with a fix. `gather()` and `gather_pieces()` store it as `rep["past_prints"]`, `markdown()` adds ONE row `Past prints` above `Watch for`. Any exception, a missing log or garbage lines = skipped lines / no row, never a crash.

## Voice
`reference/moldy.md` gets a "Print reviews" section: 5-8 lines, roast the print never the person, drop the bit for safety and for a frustrated user, BANGER = hype but specific, FLOP = soft first. The rubric (`reference/print-review.md`) tells the model what each score means on a photo and when to say "?".

## Tests (`tests/suite.d/60-print-review.sh`, vars `PR_`, writes only under `$T/print-review/`)
- PR1 good fixture renders a 1080x1350 card in < 3 s and the log gets exactly one line with the JSON's numbers.
- PR2 schema: each bad fixture (verdict/overall mismatch, score 11, unknown key, moldy+safety, all `"?"`, broken JSON, missing fix) exits 2, names the key, writes no card and no log line.
- PR3 `"?"` scores and a `render` photo_kind: card renders, `past_line` ignores the render entry.
- PR4 `history` lists the entries newest first; `--card` writes a picture.
- PR5 report hook: `markdown()` of a report with a matching log has exactly one `Past prints` row; no log = no row; a corrupt log (garbage + half lines) = no crash.
- PR6 `--design`: settings footer facts come from the design's report.json/gcode.json (time, grams, layer from the process name).

## Demo
Real print photos on disk (checked 2026-11-22): `~/.max/mail-photos/` has 9 shots from 2026-09-26 of the **Snapmaker 2.0**; 3 of them show one real print (a blue disc on the bed); one shows his face and is never used. `out/` has renders only, no photos of the Fit Card or CYCLO-11. So the demo is one real print from 3 angles (single-photo card, 3-photo card, history wall) with `setup.printer = "Snapmaker 2.0"`, logged into `out/demo-review/prints.jsonl` (not his real log), and one `forge report` run with a Snapmaker demo profile showing the `Past prints` row.
