# tests/suite.d/60-print-review.sh: sourced by tests/run_suite.sh (SUITE_MAIN=1), or run alone
if [ -z "${SUITE_MAIN:-}" ]; then
  . "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"; L="$F/lib"; T="$F/out/tests_v2"; mkdir -p "$T"; pass=0; fail=0
  ok() { echo "PASS  $1"; pass=$((pass+1)); }; no() { echo "FAIL  $1  ($2)"; fail=$((fail+1)); }
  cd "$L"; _alone=1
fi

# ---- Print Review (lib/review.py): the model's review.json -> a 1080x1350 card + one log line; report.py's "Past prints" row
PR_D="$T/print-review"; rm -rf "$PR_D"; mkdir -p "$PR_D"
PR_FX="$F/tests/fixtures/review"
PR_LOG="$PR_D/prints.jsonl"

PR_T0=$("$CAD" -c 'import time; print(time.time())')
FORGE_PRINTS_LOG="$PR_LOG" "$CAD" review.py "$PR_FX/photo.jpg" --json "$PR_FX/good.json" --out "$PR_D/good" > "$PR_D/good.log" 2>&1; PR_RC=$?
"$CAD" - "$PR_D" "$PR_LOG" "$PR_T0" "$PR_RC" <<'PY' && ok "PR1 good review.json: 1080x1350 card in < 3 s, exactly one log line carrying the JSON's numbers" || no "PR1 good card" "see $PR_D/good.log"
import sys, json, time; from PIL import Image
d, log, t0, rc = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4])
assert rc == 0, rc
assert time.time() - t0 < 3.0, time.time() - t0
assert Image.open(d + "/good/review_card.png").size == (1080, 1350)
L = open(log).read().splitlines(); assert len(L) == 1, L
e = json.loads(L[0])
assert e["verdict"] == "MID" and e["overall"] == 7 and e["scores"]["first_layer"] == 8 and e["scores"]["stringing"] == "?", e
assert e["fix_tag"] == "orientation" and e["photo_kind"] == "print" and e["photos"][0].endswith("photo.jpg") and e["card"].endswith("review_card.png")
PY

PR_BAD=0; PR_WHY=""
for PR_B in verdict:verdict score11:first_layer unknownkey:stringng allq:every nofix:fix moldysafety:moldy kind:photo_kind notpg:PG float:overall broken:JSON; do
  PR_N=${PR_B%%:*}; PR_K=${PR_B#*:}
  FORGE_PRINTS_LOG="$PR_LOG" "$CAD" review.py "$PR_FX/photo.jpg" --json "$PR_FX/bad_$PR_N.json" --out "$PR_D/bad_$PR_N" > "$PR_D/bad_$PR_N.log" 2>&1; PR_RC=$?
  if [ $PR_RC -ne 2 ] || ! grep -q "$PR_K" "$PR_D/bad_$PR_N.log" || [ -e "$PR_D/bad_$PR_N/review_card.png" ]; then PR_BAD=$((PR_BAD+1)); PR_WHY="$PR_WHY $PR_N(rc=$PR_RC)"; fi
done
[ $PR_BAD = 0 ] && [ "$(wc -l < "$PR_LOG" | tr -d ' ')" = 1 ] && ok "PR2 schema: 10 bad review.json files each exit 2, name the key, write no card and no log line" || no "PR2 schema" "$PR_WHY; log lines $(wc -l < "$PR_LOG")"

FORGE_PRINTS_LOG="$PR_LOG" "$CAD" review.py "$PR_FX/photo.jpg" --json "$PR_FX/render.json" --out "$PR_D/render" > "$PR_D/render.log" 2>&1
"$CAD" - "$PR_D" "$PR_LOG" "$PR_FX" <<'PY' && ok "PR3 '?' scores, a render (not-a-print stamp), safety (no Moldy line) and the 5-row/2-photo long card all render; text never reaches the footer; past_line ignores the render" || no "PR3 edge cards" "layout or past_line"
import sys, os, json; sys.path.insert(0, '.'); import review; from PIL import Image
d, log, fx = sys.argv[1:4]
assert Image.open(d + "/render/review_card.png").size == (1080, 1350)
for j, n in (("safety", 1), ("long", 2), ("good", 1), ("render", 1)):
    r = review.load_json(f"{fx}/{j}.json")
    ims = [review.open_photo(fx + "/photo.jpg", d)] * n
    review.draw_card(r, ims, f"{d}/{j}_draw.png", {"printer": "Test Printer"})
    L = review.LAST_LAYOUT
    assert L["body_end"] <= L["footer_top"] - 8 and L["photo_h"] >= 560, (j, L)
assert review.load_json(fx + "/safety.json")["moldy"] is None
es = review.read_log(log); assert [e["photo_kind"] for e in es] == ["print", "render"], es
p = es[0]["printer"]
only_render = d + "/only_render.jsonl"; open(only_render, "w").write(json.dumps(es[1]) + "\n")
assert review.past_line(p, path=only_render) is None
assert review.past_line(p, path=log) is not None
PY

FORGE_PRINTS_LOG="$PR_LOG" "$CAD" review.py history --last 5 --card --out "$PR_D/wall.png" > "$PR_D/history.log" 2>&1
"$CAD" - "$PR_D" <<'PY' && ok "PR4 history: newest first, render flagged 'not a print photo', --card draws the wall" || no "PR4 history" "see $PR_D/history.log"
import sys; from PIL import Image
d = sys.argv[1]; L = open(d + "/history.log").read().splitlines()
assert "render, not plastic" in L[0] and "not a print photo" in L[0] and "test cube" in L[1], L
assert L[-1].startswith("wall -> ") and Image.open(d + "/wall.png").size[0] == 1080
PY

"$CAD" - "$PR_D" <<'PY' && ok "PR5 report hook: exactly one 'Past prints' row with a matching log; no log = no row; a corrupt log never crashes" || no "PR5 report hook" "row count or crash"
import sys, os, json, copy; sys.path.insert(0, '.'); import report, review
d = sys.argv[1]
pr = {"name": "Hook Printer", "material": "PLA", "layer": 0.2}
base = {"name": "x", "printer": "Hook Printer", "preflight": {"verdict": "GO", "supports": "off", "issues": []},
        "watch_for": [], "files": {"stl": "/tmp/x.stl"}}
def rows(log):
    os.environ["FORGE_PRINTS_LOG"] = log
    r = copy.deepcopy(base); report.past_prints(r, pr); md = report.markdown(r)
    return [l for l in md.splitlines() if l.startswith("| Past prints |")], md
E = lambda **k: json.dumps(dict({"date": "2026-11-20T10:00:00", "what": "cube", "printer": "Hook Printer", "material": "PLA", "layer_mm": 0.2,
                                  "photo_kind": "print", "scores": {"first_layer": 8, "walls": 7, "stringing": 3, "overhangs": "?"},
                                  "overall": 6, "verdict": "MID", "fix": "Dry the filament 4 h at 50 C.", "fix_tag": "dry-filament"}, **k))
good = d + "/hook.jsonl"
open(good, "w").write(E(printer="Other Printer", fix="other printer fix") + "\n" + E() + "\n")
r, md = rows(good)
assert len(r) == 1 and "stringing 3/10" in r[0] and "Dry the filament" in r[0] and "other printer" not in r[0], md
base_md = report.markdown(copy.deepcopy(base)); assert len(md.splitlines()) == len(base_md.splitlines()) + 1
r, _ = rows(d + "/missing.jsonl"); assert r == []
bad = d + "/corrupt.jsonl"
open(bad, "w").write('garbage\n{"half": \n[1,2]\n{"scores": 5, "verdict": "MID"}\n\x00\xff\n' + E()[:40] + "\n")
r, _ = rows(bad); assert r == []
open(bad, "a").write(E(material="PETG", layer_mm=0.28, fix_tag="retraction", fix="More retraction.") + "\n"
                     + E(material="PETG", layer_mm=0.28, fix_tag="retraction", fix="More retraction, 1 mm.") + "\n")
r, _ = rows(bad); assert len(r) == 1 and "most common fix" in r[0] and "2 of 2" in r[0], r
os.environ["FORGE_PRINTS_LOG"] = d + "/no/such/dir/x.jsonl"
assert review.past_line(None) is None and review.past_line("Hook Printer", path=d) is None    # a folder, not a file
PY

"$CAD" - "$PR_D" "$PR_FX" <<'PY' && ok "PR6 --design footer: printer, material, layer, time, grams come from the design's report.json + gcode.json; setup.printer of another printer drops them" || no "PR6 design footer" "facts differ"
import sys; sys.path.insert(0, '.'); import review
d, fx = sys.argv[1:3]
r = review.load_json(fx + "/good.json")
f = review.setup_facts(r, fx + "/design")
assert f["printer"] == "Anycubic Kobra X" and f["material"] == "PETG" and f["layer_mm"] == 0.16 and f["print_time"] == "1h41m" and f["grams"] == 44.3, f
assert review.footer_text(f) == "Anycubic Kobra X  ·  PETG  ·  0.16 mm  ·  ~1h41m  ·  44.3 g", review.footer_text(f)
r["setup"] = {"printer": "Snapmaker 2.0", "material": "PLA+"}
f = review.setup_facts(r, fx + "/design"); assert f == {"printer": "Snapmaker 2.0", "material": "PLA+"}, f
PY

# HEIC goes through macOS sips; sips can't write in some sandboxes, so this one reports SKIP instead of failing there
if command -v sips >/dev/null 2>&1 && sips -s format heic "$PR_FX/photo.jpg" --out "$PR_D/photo.heic" >/dev/null 2>&1; then
  FORGE_PRINTS_LOG="$PR_LOG" "$CAD" review.py "$PR_D/photo.heic" --json "$PR_FX/good.json" --out "$PR_D/heic" --no-log > "$PR_D/heic.log" 2>&1 \
    && [ -f "$PR_D/heic/review_card.png" ] && ok "PR7 a HEIC photo converts through sips and renders" || no "PR7 heic" "see $PR_D/heic.log"
else
  echo "SKIP  PR7 heic (sips can't run here)"
fi

if [ -n "${_alone:-}" ]; then echo; echo "$(basename "$0"): $pass passed, $fail failed"; [ $fail -eq 0 ]; exit $?; fi
cd "$L"
