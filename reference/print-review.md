# Print Review: the rubric Moldy uses on a photo of a print

Route: "rate my print", "review my print", "roast my print", "how did my print come out" + one to three photos. You (the model) look at the photo and write `review.json`; `forge review` only validates it, draws the card and logs it. It never judges, so every score is yours and has to be honest.

## Flow
1. Look at every photo first. Zoom in mentally on the first layer edge, the walls, the top surface, anything hanging in the air.
2. If the user sounds annoyed ("it failed AGAIN"), drop the bit: plain words, one line of sympathy, then the review (`reference/moldy.md`, Print reviews).
3. Write `review.json` next to the photo (or in `mold3d/<name>/` when the print is a Mold3D design). Schema below.
4. `forge review <photo> [photo2 photo3] --json review.json [--design mold3d/<name>]` → `review_card.png`. Exit 2 = your JSON broke a rule: read the message, fix the JSON, run it again. Never edit the card by hand.
5. Send `review_card.png`, then say the ONE fix in one plain sentence. Posting is the user's call; never post, never suggest where.
6. `forge review history [--last N] [--card [--out wall.png]]` lists past reviews; the Print Report on the same printer shows one "Past prints" row by itself.

## Scores (0 to 10 each, or "?")
10 = flawless for this kind of print, 7 = clean with small marks, 5 = works but you can see the problem from across the room, 3 = clearly wrong, 0 = it failed. Score what is **in the photo**, not what you expect from the printer or the settings.

| score | look for | good | bad |
|---|---|---|---|
| `first_layer` | the bottom edge and any visible bottom/top of a 1-2 layer part | lines fused into one flat sheet, sharp corners, no gaps, no ridges | **too close:** rough, ploughed or see-through-thin surface, ridges, elephant foot (bottom edge bulges out); **too far:** round separate lines with gaps, corners lifting; **warping:** corners curled up off the bed |
| `walls` | layer lines on the sides | even lines, no bands | **layer shift:** the whole part steps sideways at one height; **under-extrusion:** gaps or holes in walls; **z-banding:** a regular ripple; **blobs/zits** at the seam |
| `stringing` | the air between separate features, spikes, posts | clean air | hairs or webs between features (wet filament, retraction, too hot) |
| `overhangs` | undersides, arches, bridges, chins | smooth undersides | droopy or curled edges, spaghetti under a bridge, support scars |
| `fit` | only for a part that fits something (lid, mount, peg, print-in-place) | the photo SHOWS it fitted / moving | too tight, too loose, fused; `null` when it is not a fit part |

**"?" rule:** if the photo can't show it (wrong angle, too dark, blurry, the feature does not exist on this part), the score is `"?"`. Never guess. A flat disc has no walls, overhangs or strings to rate: three "?" is the honest answer. If every score would be "?", don't review: ask for a closer, brighter photo of the side and the bottom edge.

**overall** is your 0 to 10 for the print as a whole (not an average). **verdict** follows it: 8 to 10 BANGER, 5 to 7 MID, 0 to 4 FLOP (the tool rejects a mismatch).

**The ONE fix** (`fix` + `fix_tag`): the single change most likely to make the next print better, phrased as an action ("Dry the filament for 4 h at 50 C, then reprint", not "stringing is bad"). Pick from the evidence, not from a checklist. Tags: `bed-level`, `z-offset`, `clean-bed`, `first-layer-speed`, `dry-filament`, `retraction`, `temperature`, `cooling`, `supports`, `orientation`, `brim`, `fit-gap`, `wall-thickness`, `none` (a BANGER with nothing to fix), `other`.

**Safety beats the bit:** a burn risk, sharp edges, resin on skin, a melted or smoking part, a damaged hot end in the photo = put a plain `safety` line and leave `moldy` out (the tool refuses both). Say it in chat too.

**Not a print photo** (a render, a screenshot, a picture of the printer with no part): set `photo_kind` to `render` or `other`. The card then says "NOT a print photo: nothing here is verified on plastic" and the Report hook ignores it. Only a camera photo of real plastic is `print`.

## review.json (schema 1, strict: unknown keys are an error)
```json
{
 "schema": 1,
 "what": "blue disc",
 "photo_kind": "print",
 "scores": {"first_layer": 3, "walls": "?", "stringing": "?", "overhangs": "?", "fit": null},
 "overall": 3,
 "verdict": "FLOP",
 "moldy": "It stuck, I'll give it that. But this top looks like a skate park after a rough weekend.",
 "fix": "Re-level the bed and re-set the nozzle height with the paper test before the next print.",
 "fix_tag": "bed-level",
 "seen": ["top is rough and scuffed, the lines never flatten", "skirt ran all the way round"],
 "crop": {"x": 0.56, "y": 0.5, "zoom": 2.6},
 "setup": {"printer": "Snapmaker 2.0", "material": "PLA+"}
}
```
- `what` 1-40 chars. `moldy` 1-120 chars, one line, PG. `safety` (optional) 1-120 chars. `fix` 1-110 chars. `seen` up to 4 short evidence notes (logged, not drawn).
- `crop` (optional): where the print sits in each photo, 0..1 from the left/top, `zoom` 1..6. One object for the first photo or a list (one per photo). Default centre, zoom 1.
- `setup` (optional): `printer`, `material`, `layer_mm`. Only facts you know (the user said it, the photo shows the printer's logo, or `--design` already has it). A different `printer` than the active profile means the profile's material/layer/time are dropped from the footer.
- With `--design`, the footer takes printer, time and grams from the design's report.json / gcode.json. Without anything, it uses the active printer profile's name, material and layer height.

## The log
`knowledge/prints.jsonl`, one line per review, per user, git-ignored (`FORGE_PRINTS_LOG` points it elsewhere). It feeds the Print Report's "Past prints" row: the newest real-print review on the same printer with the same material and layer height, else the most common fix there (2+ prints), else the newest review. `--no-log` skips it (a second card of the same print).
