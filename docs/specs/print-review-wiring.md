# Print Review: wiring for the integration pass

The `print-review` branch did NOT touch these shared files. Apply exactly these lines after merging (`find` first, then `print-review`, `--no-ff`). Then run `bash tests/suite.d/60-print-review.sh` and the full suite.

## 1. `lib/forge_cli.py`
- `INPUT_CMDS`: append `"review"` (the first photo path is made absolute; `--json`, `--out` are already in `PATH_FLAGS`; `--design mold3d/x` is an existing path with a separator, so it is made absolute too). Nothing else changes in `absargs`. Do NOT add `--card` to `PATH_FLAGS`: `view --card` is a boolean; `review history --card` is a boolean too and its path goes in `--out`.
- `NEW`, next to `"gcode"`:
  ```python
  "review": lambda r: _cad("review.py", r),
  ```
- `COMMANDS`, group `"Hand off"`, directly after the `report` row:
  ```python
  ("review", "<photo> [photo2 photo3] --json review.json [--design dir] | history [--card]: Moldy rates a photo of your print (1080x1350 card), logged for the next Print Report"),
  ```

## 2. `SKILL.md`
- description + triggers: add `"rate my print"`, `"review my print"`, `"roast my print"`.
- Route table: a new row **directly under PHOTO-TO-FIT** (Moldy stays row 1, PHOTO-TO-FIT row 2; the suite checks both):
  ```
  | a PHOTO of a finished print ("rate / review / roast my print", "how did it come out") | PRINT REVIEW: look at the photo, write review.json per the rubric, render the card, send it, say the one fix | `forge review <photo> --json review.json [--design mold3d/<name>]`, `reference/print-review.md` |
  ```
- Print Report table (the shape block): add one row above `Watch for`:
  ```
  | Past prints | <one lesson from this printer's past print reviews> (only when `past_prints` is set) |
  ```
- Net SKILL.md growth: +2 lines (route row, report row) plus the trigger words.

## 3. `README.md`
- "What it does" area table, a row after **Quick View**:
  ```
  | **Print Review** | `forge review <photo> --json review.json`, `forge review history` | Moldy rates a photo of a finished print: a 1080x1350 card with your photo, first layer / walls / stringing / overhangs / fit scores ("?" when the photo can't show it), BANGER / MID / FLOP, one Moldy line and the one fix. Every review is logged per user (`knowledge/prints.jsonl`, git-ignored) and the next Print Report on that printer shows one "Past prints" line |
  ```
- Command reference table, after the `gcode` row:
  ```
  | `review` | `forge review <photo> [photo2 photo3] --json review.json [--design <dir>] [--out <dir>] [--no-log]` (exit 2 = review.json broke a rule, nothing written); `forge review history [--last N] [--card [--out wall.png]]` |
  ```

## 4. `reference/toolbox.md`
- Command table, after the `report` row:
  ```
  | `review <photo...> --json review.json [--design dir]`, `review history [--card]` | Print Review card (1080x1350) from the model's review.json (strict schema, "?" for what the photo can't show), per-user log, "Past prints" row in the Print Report | blue disc on the Snapmaker 2.0 (Sep 26 photos): FLOP 3/10, first layer 3, three "?"; card in 0.5 s from a 12 MP JPEG |
  ```
- File map: add `review.py` after `report.py`; `knowledge/`: add `prints.jsonl (per user, git-ignored)`.

## 5. `tests/run_suite.sh`
Nothing: the `suite.d` loop added in 2.6.0 picks up `60-print-review.sh`.

## 6. Version
Part of the 2.7.0 bump the integration pass already does (`SKILL.md` frontmatter + `.claude-plugin/plugin.json`).
