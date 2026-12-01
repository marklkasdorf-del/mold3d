# Contributing to Mold3D

Thanks for helping. Mold3D is MIT licensed, so anything you send in is under the same license.

## Reporting a bug

Open an issue (there is a form). It helps a lot if you include:

- Your printer (make and model) and slicer.
- Which agent you use: Claude Code or Codex.
- The prompt you gave it.
- The output of the `forge` command that failed, or the `REPORT.md` / `preflight.json` from the run.
- What you expected, and what you got instead (a photo of the print is great).

Questions and ideas that are not bugs can go in Discussions.

## Running the tests

```bash
bash tests/run_suite.sh      # known-answer tests, no Blender needed
bash tests/run_all.sh        # smoke tests, if you have Blender and OpenSCAD
```

Set `FORGE_CAD_PY` to your CAD venv's python if the suite can't find it. Every check has a known right answer. If you add a feature, add a check to `tests/run_suite.sh`.

## Pull requests

- Keep them small and about one thing.
- Run `bash tests/run_suite.sh` before you open the PR and say what you ran.
- Numbers over adjectives: if you claim something works, show the output.
- If something cost you an hour, add a line to `knowledge/lessons.md`.
- Don't commit generated output, model weights, or personal files.

## Conduct

Be kind. See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
