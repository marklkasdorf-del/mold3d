#!/usr/bin/env python3
"""review: Print Review. Moldy rates a photo of a real print as a 1080x1350 card, and every review is logged.

    forge review <photo> [more photos] --json review.json [--design mold3d/<name>] [--out dir] [--no-log]
    forge review history [--last N] [--card [--out wall.png]]

The MODEL looks at the photo and writes review.json (rubric + schema: reference/print-review.md). This file never judges:
it validates the JSON strictly (exit 2 = bad input, nothing written), draws the card from the JSON numbers only, reads the
printer/settings facts from the design folder, and appends one line to the per-user log knowledge/prints.jsonl
(git-ignored; FORGE_PRINTS_LOG overrides). report.py asks past_line() for the Print Report's "Past prints" row.
"""
import argparse, collections, datetime, json, os, re, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

SCORE_KEYS = ("first_layer", "walls", "stringing", "overhangs")
LABELS = {"first_layer": "First layer", "walls": "Walls & layer lines", "stringing": "Stringing",
          "overhangs": "Overhangs & bridges", "fit": "Fit"}
VERDICTS = {"BANGER": (8, 10), "MID": (5, 7), "FLOP": (0, 4)}
KINDS = ("print", "render", "other")
FIX_TAGS = ("bed-level", "z-offset", "clean-bed", "first-layer-speed", "dry-filament", "retraction", "temperature",
            "cooling", "supports", "orientation", "brim", "fit-gap", "wall-thickness", "none", "other")
TOP_KEYS = {"schema", "what", "photo_kind", "scores", "overall", "verdict", "moldy", "safety", "fix", "fix_tag",
            "seen", "crop", "setup"}
NOT_PG = ("fuck", "shit", "bitch", "damn", "crap", "ass ", "asshole", "bastard", "dick", "piss", "hell ", "stupid", "idiot", "dumb", "loser")
PHOTO_EXT = (".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp")
CARD_W, CARD_H = 1080, 1350
PHOTO_MAX_H = 700


class ReviewError(ValueError):
    pass


# ---------------------------------------------------------------- schema
def _str(d, k, lo, hi, need=True):
    v = d.get(k)
    if v is None:
        if need:
            raise ReviewError(f"review.json: '{k}' is missing (a string, {lo} to {hi} characters)")
        return None
    if not isinstance(v, str) or not (lo <= len(v.strip()) <= hi) or "\n" in v:
        raise ReviewError(f"review.json: '{k}' must be one line of {lo} to {hi} characters (got {v!r:.60})")
    return v.strip()


def _score(k, v):
    if v == "?":
        return "?"
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 10:
        raise ReviewError(f"review.json: scores.{k} must be a whole number 0 to 10, or \"?\" when the photo can't show it (got {v!r})")
    return v


def validate(d):
    """-> a clean review dict, or raise ReviewError naming the key and the rule. Never guesses a missing value."""
    if not isinstance(d, dict):
        raise ReviewError("review.json: the top level must be an object")
    extra = sorted(set(d) - TOP_KEYS)
    if extra:
        raise ReviewError(f"review.json: unknown key(s) {', '.join(extra)} (allowed: {', '.join(sorted(TOP_KEYS))})")
    if d.get("schema") != 1:
        raise ReviewError(f"review.json: 'schema' must be 1 (got {d.get('schema')!r})")
    r = {"schema": 1, "what": _str(d, "what", 1, 40)}
    if d.get("photo_kind") not in KINDS:
        raise ReviewError(f"review.json: 'photo_kind' must be one of {', '.join(KINDS)} (\"print\" only for a camera photo of real plastic)")
    r["photo_kind"] = d["photo_kind"]
    sc = d.get("scores")
    if not isinstance(sc, dict):
        raise ReviewError("review.json: 'scores' is missing (an object with first_layer, walls, stringing, overhangs, optional fit)")
    bad = sorted(set(sc) - set(SCORE_KEYS) - {"fit"})
    if bad:
        raise ReviewError(f"review.json: unknown score(s) {', '.join(bad)} (allowed: {', '.join(SCORE_KEYS)}, fit)")
    miss = [k for k in SCORE_KEYS if k not in sc]
    if miss:
        raise ReviewError(f"review.json: scores.{miss[0]} is missing (a number 0 to 10, or \"?\")")
    r["scores"] = {k: _score(k, sc[k]) for k in SCORE_KEYS}
    r["scores"]["fit"] = None if sc.get("fit") is None else _score("fit", sc["fit"])
    if not any(isinstance(v, int) for v in r["scores"].values()):
        raise ReviewError("review.json: every score is \"?\": the photo shows nothing to rate. Ask for a closer, brighter photo instead of reviewing")
    ov = d.get("overall")
    if isinstance(ov, bool) or not isinstance(ov, int) or not 0 <= ov <= 10:
        raise ReviewError(f"review.json: 'overall' must be a whole number 0 to 10 (got {ov!r})")
    r["overall"] = ov
    v = d.get("verdict")
    if v not in VERDICTS:
        raise ReviewError(f"review.json: 'verdict' must be BANGER, MID or FLOP (got {v!r})")
    lo, hi = VERDICTS[v]
    if not lo <= ov <= hi:
        want = next(k for k, (a, b) in VERDICTS.items() if a <= ov <= b)
        raise ReviewError(f"review.json: 'verdict' {v} does not match overall {ov}/10 ({v} = {lo} to {hi}; {ov} is {want})")
    r["verdict"] = v
    r["safety"] = _str(d, "safety", 1, 120, need=False)
    if r["safety"] and d.get("moldy") is not None:
        raise ReviewError("review.json: 'moldy' must be left out when 'safety' is set (drop the bit on safety issues)")
    r["moldy"] = None if r["safety"] else _str(d, "moldy", 1, 120)
    r["fix"] = _str(d, "fix", 1, 110)
    for k in ("moldy", "fix", "safety", "what"):
        low = " " + (r.get(k) or "").lower() + " "
        hit = next((w for w in NOT_PG if re.search(r"\b" + re.escape(w.strip()) + r"\b", low)), None)
        if hit:
            raise ReviewError(f"review.json: '{k}' is not PG ({hit.strip()!r}). Roast the print, never the person")
    if d.get("fix_tag") not in FIX_TAGS:
        raise ReviewError(f"review.json: 'fix_tag' must be one of {', '.join(FIX_TAGS)} (got {d.get('fix_tag')!r})")
    r["fix_tag"] = d["fix_tag"]
    seen = d.get("seen", [])
    if not isinstance(seen, list) or len(seen) > 4 or not all(isinstance(s, str) and 0 < len(s) <= 120 for s in seen):
        raise ReviewError("review.json: 'seen' must be a list of up to 4 short strings (what in the photo led to the scores)")
    r["seen"] = seen
    crop = d.get("crop") or {}
    crops = crop if isinstance(crop, list) else [crop]
    if not 1 <= len(crops) <= 3 or not all(isinstance(c, dict) and not set(c) - {"x", "y", "zoom"} for c in crops):
        raise ReviewError("review.json: 'crop' must be {\"x\": 0..1, \"y\": 0..1, \"zoom\": 1..6}, or a list of up to 3 of them (one per photo)")
    for c in crops:
        for k, a, b in (("x", 0, 1), ("y", 0, 1), ("zoom", 1, 6)):
            if k in c and (isinstance(c[k], bool) or not isinstance(c[k], (int, float)) or not a <= c[k] <= b):
                raise ReviewError(f"review.json: crop.{k} must be a number {a} to {b} (got {c[k]!r})")
    r["crops"] = [{"x": float(c.get("x", 0.5)), "y": float(c.get("y", 0.5)), "zoom": float(c.get("zoom", 1))} for c in crops]
    r["crop"] = r["crops"][0]
    st = d.get("setup") or {}
    if not isinstance(st, dict) or set(st) - {"printer", "material", "layer_mm"}:
        raise ReviewError("review.json: 'setup' may only hold printer, material, layer_mm")
    for k in ("printer", "material"):
        if k in st and (not isinstance(st[k], str) or not 0 < len(st[k]) <= 40):
            raise ReviewError(f"review.json: setup.{k} must be a short string")
    if "layer_mm" in st and (isinstance(st["layer_mm"], bool) or not isinstance(st["layer_mm"], (int, float)) or not 0.04 <= st["layer_mm"] <= 0.6):
        raise ReviewError(f"review.json: setup.layer_mm must be 0.04 to 0.6 (got {st['layer_mm']!r})")
    r["setup"] = dict(st)
    return r


def load_json(path):
    try:
        with open(path) as f:
            d = json.load(f)
    except OSError as e:
        raise ReviewError(f"review.json: can't read {path} ({e.strerror})")
    except ValueError as e:
        raise ReviewError(f"review.json: {os.path.basename(path)} is not valid JSON ({e})")
    return validate(d)


# ---------------------------------------------------------------- facts (never judged, only read)
def _jload(p):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:
        return None


def _layer_from(text):
    m = re.search(r"(\d?\.\d+)\s*mm", str(text or ""))
    return float(m.group(1)) if m else None


def _material_from(text):
    m = re.search(r"\b(PLA\+?|PETG|ABS|ASA|TPU|PC|PA|Nylon)\b", str(text or ""), re.I)
    return m.group(1).upper().replace("NYLON", "Nylon") if m else None


def setup_facts(review, design=None):
    """printer / material / layer / time / grams: the review's own `setup` wins, then the design's report.json + gcode.json,
    then the active printer profile (name, material, layer). Missing = left out, never invented."""
    f = {}
    try:
        import printer
        p = printer.load()
        f.update({"printer": p.get("name"), "material": p.get("material"), "layer_mm": p.get("layer")})
    except Exception:
        pass
    if design:
        rep = None
        for c in sorted(os.listdir(design)) if os.path.isdir(design) else []:
            if c.endswith("report.json"):
                rep = _jload(os.path.join(design, c)) or rep
        if rep:
            if rep.get("printer"):
                f["printer"] = rep["printer"]
            sl = rep.get("slice") or {}
            if sl.get("print_time"):
                f["print_time"] = sl["print_time"]
            if sl.get("grams") is not None:
                f["grams"] = sl["grams"]
        g = _jload(os.path.join(design, "gcode.json")) if os.path.isdir(design) else None
        if g and g.get("ok"):
            prof = g.get("profile") or {}
            f["layer_mm"] = _layer_from(prof.get("process")) or f.get("layer_mm")
            f["material"] = _material_from(prof.get("filament")) or f.get("material")
            if g.get("print_seconds"):
                s = int(g["print_seconds"]) // 60
                f["print_time"] = f"{s // 60}h{s % 60:02d}m" if s >= 60 else f"{s}m"
            if g.get("grams") is not None:
                f["grams"] = round(float(g["grams"]), 1)
    st = review.get("setup") or {}
    if st.get("printer") and st["printer"] != f.get("printer"):
        f = {}                                       # a print from another printer: this profile's material/layer/time don't apply
    f.update({k: v for k, v in st.items() if v is not None})
    return {k: v for k, v in f.items() if v not in (None, "")}


def footer_text(f):
    bits = [f.get("printer"), f.get("material"),
            (f"{float(f['layer_mm']):.2f} mm" if f.get("layer_mm") else None),
            (f"~{f['print_time']}" if f.get("print_time") else None),
            (f"{float(f['grams']):g} g" if f.get("grams") is not None else None)]
    return "  ·  ".join(b for b in bits if b)


# ---------------------------------------------------------------- photos
def open_photo(path, tmpdir):
    """PIL image, EXIF-rotated, RGB. HEIC goes through macOS `sips` first."""
    from PIL import Image, ImageOps
    if not os.path.isfile(path):
        raise ReviewError(f"forge review: no such photo {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in PHOTO_EXT:
        raise ReviewError(f"forge review: {os.path.basename(path)} is not a photo ({', '.join(PHOTO_EXT)})")
    if ext in (".heic", ".heif"):
        sips = shutil.which("sips")
        if not sips:
            raise ReviewError("forge review: HEIC needs macOS `sips` to convert; export the photo as JPEG instead")
        dst = os.path.join(tmpdir, os.path.splitext(os.path.basename(path))[0] + ".jpg")
        r = subprocess.run([sips, "-s", "format", "jpeg", path, "--out", dst], capture_output=True, text=True, timeout=60)
        if r.returncode or not os.path.exists(dst):
            raise ReviewError(f"forge review: sips could not convert {os.path.basename(path)} ({(r.stderr or r.stdout).strip()[:120]})")
        path = dst
    try:
        im = Image.open(path)
        if im.format == "JPEG":
            im.draft("RGB", (2200, 2200))           # 12 MP phone JPEG -> decoded at <= 1/2 scale, fast
        im = ImageOps.exif_transpose(im)
        return im.convert("RGB")
    except Exception as e:
        raise ReviewError(f"forge review: can't open {os.path.basename(path)} as an image ({type(e).__name__})")


def cover(im, w, h, cx=0.5, cy=0.5, zoom=1.0):
    """crop im to aspect w:h around (cx, cy) (0..1 of the photo), zoomed in `zoom` x, resized to w x h. The crop window
    is clamped inside the photo, so the print may sit off-centre near an edge, but the card never shows empty space."""
    from PIL import Image
    W, H = im.size
    a = w / h
    cw, ch = (W, W / a) if W / H < a else (H * a, H)
    cw, ch = cw / zoom, ch / zoom
    x0 = min(max(cx * W - cw / 2, 0), W - cw); y0 = min(max(cy * H - ch / 2, 0), H - ch)
    return im.resize((w, h), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))


# ---------------------------------------------------------------- drawing
def _qv():
    import quickview
    return quickview


def _wrap(font, text, width, qv):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if qv._tw(font, t) <= width or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines


_FONTS = {"heavy": ("/System/Library/Fonts/Avenir Next.ttc", 8), "bold": ("/System/Library/Fonts/Avenir Next.ttc", 2),
          "regular": ("/System/Library/Fonts/Avenir Next.ttc", 5), "italic": ("/System/Library/Fonts/Avenir Next.ttc", 6)}


def _f(px, style="regular"):
    """Avenir Next when the system has it (macOS), else the Studio View font."""
    from PIL import ImageFont
    p, i = _FONTS[style]
    try:
        return ImageFont.truetype(p, px, index=i)
    except Exception:
        return _qv()._font(px, style in ("heavy", "bold"))


def _chip(dr, x, y, text, fill, font, qv, h=64, pad=30):
    w = qv._tw(font, text) + 2 * pad
    dr.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=fill)
    l, t, r, b = dr.textbbox((0, 0), text, font=font)
    dr.text((x + pad - l, y + (h - (b - t)) / 2 - t), text, fill=(255, 255, 255), font=font)
    return w


def verdict_rgb(v, qv):
    return {"BANGER": qv.GREEN, "MID": qv.AMBER, "FLOP": qv.RED}[v]


def draw_card(review, photos, out_png, facts, date=None):
    """1080x1350 review card. Every number on it comes from `review` (the model's JSON) or `facts` (files on disk)."""
    from PIL import Image, ImageDraw
    qv = _qv()
    BG, INK = qv.BG, qv.INK
    MUTE = tuple(int(c * 0.55 + b * 0.45) for c, b in zip(INK, BG))
    LINE = (222, 213, 197)
    canvas = Image.new("RGB", (CARD_W, CARD_H), BG); dr = ImageDraw.Draw(canvas)
    rows = list(SCORE_KEYS) + (["fit"] if review["scores"].get("fit") is not None else [])
    rh = 42 if len(rows) == 5 else 46
    if review.get("safety"):
        talk = 42 + 40 * len(_wrap(_f(31, "bold"), review["safety"], CARD_W - 96, qv)[:2])
    else:
        talk = 42 * len(_wrap(_f(33, "italic"), "\u201c" + review["moldy"] + "\u201d", CARD_W - 96, qv)[:3]) + 40
    body = 110 + len(rows) * rh + 26 + talk + 30 + 38 * len(_wrap(_f(30, "bold"), review["fix"], CARD_W - 96, qv)[:2])
    PHOTO_H = min(PHOTO_MAX_H, CARD_H - 78 - 14 - body)    # long text: the photo gives up height, the text never hits the footer
    c = review["crop"]
    if len(photos) == 1:
        canvas.paste(cover(photos[0], CARD_W, PHOTO_H, c["x"], c["y"], c["zoom"]), (0, 0))
    else:
        side = photos[1:3]; sw = CARD_W - 720 - 6; sh = (PHOTO_H - 6 * (len(side) - 1)) // len(side)
        canvas.paste(cover(photos[0], 720, PHOTO_H, c["x"], c["y"], c["zoom"]), (0, 0))
        cs = review.get("crops") or [c]
        for i, p in enumerate(side):
            ci = cs[i + 1] if i + 1 < len(cs) else {"x": 0.5, "y": 0.5, "zoom": 1}
            canvas.paste(cover(p, sw, sh, ci["x"], ci["y"], ci["zoom"]), (726, i * (sh + 6)))
    # verdict chip + overall on a soft dark fade, so it reads on any photo
    fade = Image.new("L", (1, 170)); fade.putdata([int(165 * (i / 169) ** 1.7) for i in range(170)])
    canvas.paste(Image.new("RGB", (CARD_W, 170), (0, 0, 0)), (0, PHOTO_H - 170), fade.resize((CARD_W, 170)))
    w = _chip(dr, 40, PHOTO_H - 112, review["verdict"], verdict_rgb(review["verdict"], qv), _f(62, "heavy"), qv, h=88, pad=36)
    fo, fo2 = _f(86, "heavy"), _f(38, "bold")
    s = str(review["overall"]); l, t, r, b = dr.textbbox((0, 0), s, font=fo)
    ox, base = 40 + w + 24, PHOTO_H - 24
    dr.text((ox - l, base - b), s, fill=(255, 255, 255), font=fo)
    l2, t2, r2, b2 = dr.textbbox((0, 0), "/10", font=fo2)
    dr.text((ox + (r - l) + 6 - l2, base - b2 - 4), "/10", fill=(255, 255, 255), font=fo2)
    # header
    y = PHOTO_H + 22
    dr.text((48, y), "MOLDY'S PRINT REVIEW", fill=MUTE, font=_f(22, "bold"))
    ft_ = next(f for f in (_f(px, "heavy") for px in (48, 44, 40, 36, 32, 28)) if qv._tw(f, review["what"]) <= CARD_W - 96 or f.size <= 28)
    dr.text((48, y + 24 + (48 - ft_.size) // 2), review["what"], fill=INK, font=ft_)
    # score rows: a 10-segment bar per row; "?" = an outlined bar that says so
    fl, fn = _f(28, "regular"), _f(30, "heavy")
    y = PHOTO_H + 110
    bx, bw, seg, gap = 380, 520, 10, 5
    sw_ = (bw - (seg - 1) * gap) / seg
    for k in rows:
        v = review["scores"][k]
        dr.text((48, y + 2), LABELS[k], fill=INK, font=fl)
        if v == "?":
            dr.rounded_rectangle([bx, y + 9, bx + bw, y + 33], radius=6, outline=LINE, width=2)
            ft = _f(19, "italic"); tw = qv._tw(ft, "can't tell from the photo")
            dr.text((bx + (bw - tw) / 2, y + 9), "can't tell from the photo", fill=MUTE, font=ft)
        else:
            col = verdict_rgb("BANGER" if v >= 8 else "MID" if v >= 5 else "FLOP", qv)
            for i in range(seg):
                x0 = bx + i * (sw_ + gap)
                dr.rounded_rectangle([x0, y + 9, x0 + sw_, y + 33], radius=4, fill=col if i < v else LINE)
        dr.text((bx + bw + 26, y - 1), "?" if v == "?" else str(v), fill=MUTE if v == "?" else INK, font=fn)
        y += rh
    # Moldy line (or the plain safety line: the bit is dropped)
    y += 10
    dr.line([(48, y), (CARD_W - 48, y)], fill=LINE, width=2); y += 16
    if review.get("safety"):
        dr.text((48, y), "HEADS UP", fill=qv.RED, font=_f(22, "bold")); y += 30
        fsf = _f(31, "bold")
        for ln in _wrap(fsf, review["safety"], CARD_W - 96, qv)[:2]:
            dr.text((48, y), ln, fill=INK, font=fsf); y += 40
        y += 12
    else:
        fm = _f(33, "italic")
        for ln in _wrap(fm, "“" + review["moldy"] + "”", CARD_W - 96, qv)[:3]:
            dr.text((48, y), ln, fill=INK, font=fm); y += 42
        dr.text((48, y + 2), "Moldy, the gremlin in your printer", fill=MUTE, font=_f(21, "regular")); y += 40
    # the one fix
    ff = _f(30, "bold")
    dr.text((48, y), "NEXT TIME", fill=verdict_rgb(review["verdict"], qv), font=_f(22, "heavy")); y += 30
    for ln in _wrap(ff, review["fix"], CARD_W - 96, qv)[:2]:
        dr.text((48, y), ln, fill=INK, font=ff); y += 38
    # footer: facts + honesty stamp (always at the bottom; the layout above is sized to end before it)
    fs, fs2 = _f(21, "bold"), _f(20, "regular")
    stamp = ("rated from a photo of the real print" if review["photo_kind"] == "print"
             else "NOT a print photo: nothing here is verified on plastic")
    date = date or datetime.date.today().isoformat()
    ft = footer_text(facts)
    top = CARD_H - 78
    canvas.paste(Image.new("RGB", (CARD_W, CARD_H - top), (238, 231, 218)), (0, top))
    dr.text((48, top + 12), ft or "printer not known", fill=INK, font=fs)
    dr.text((48, top + 44), f"{date}  ·  {stamp}", fill=MUTE if review["photo_kind"] == "print" else qv.RED, font=fs2)
    fb = _f(21, "heavy"); dr.text((CARD_W - 48 - qv._tw(fb, "MOLD3D"), top + 44), "MOLD3D", fill=INK, font=fb)
    os.makedirs(os.path.dirname(os.path.abspath(out_png)) or ".", exist_ok=True)
    canvas.save(out_png, optimize=True)
    global LAST_LAYOUT
    LAST_LAYOUT = {"photo_h": PHOTO_H, "body_end": y, "footer_top": top}   # tests: the body never runs into the footer
    return out_png


LAST_LAYOUT = {}


# ---------------------------------------------------------------- log
def log_path():
    if os.environ.get("FORGE_PRINTS_LOG"):
        return os.environ["FORGE_PRINTS_LOG"]
    import forge_env
    return os.path.join(forge_env.ROOT, "knowledge", "prints.jsonl")


def append_log(entry, path=None):
    path = path or log_path()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return path


def read_log(path=None):
    """entries oldest first; garbage / half-written lines are skipped, a missing file is []."""
    path = path or log_path()
    out = []
    try:
        with open(path, errors="replace") as f:
            for ln in f:
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(e, dict) and isinstance(e.get("scores"), dict) and e.get("verdict") in VERDICTS:
                    out.append(e)
    except OSError:
        return []
    return out


def _weakest(scores):
    nums = [(v, k) for k, v in (scores or {}).items() if isinstance(v, int) and not isinstance(v, bool) and k in LABELS]
    if not nums:
        return None
    v, k = min(nums)
    return f"{LABELS[k].lower()} {v}/10"


def past_line(printer_name, material=None, layer_mm=None, path=None):
    """ONE short lesson from past real-print reviews on this printer, or None. Never raises."""
    try:
        if not printer_name:
            return None
        es = [e for e in read_log(path) if e.get("photo_kind") == "print" and e.get("printer") == printer_name and e.get("fix")]
        if not es:
            return None
        def same(e):
            try:
                return ((material is None or str(e.get("material", "")).upper() == str(material).upper())
                        and (layer_mm is None or abs(float(e.get("layer_mm")) - float(layer_mm)) < 0.005))
            except (TypeError, ValueError):
                return False
        hit = next((e for e in reversed(es) if same(e) and e.get("fix_tag") != "none"), None)
        if hit:
            what = ", ".join(x for x in (hit.get("material"), f"{float(hit['layer_mm']):.2f} mm" if hit.get("layer_mm") else None) if x)
            weak = _weakest(hit.get("scores"))
            return (f"last time on {printer_name}" + (f" ({what})" if what else "") + ": "
                    + (f"{weak}, " if weak else "") + f"fix: {hit['fix']}")
        tags = collections.Counter(e.get("fix_tag") for e in es if e.get("fix_tag") not in (None, "none", "other"))
        if tags:
            tag, k = tags.most_common(1)[0]
            if k >= 2:
                fix = next(e["fix"] for e in reversed(es) if e.get("fix_tag") == tag)
                return f"most common fix on {printer_name}: {fix} ({k} of {len(es)} prints)"
        e = es[-1]
        weak = _weakest(e.get("scores"))
        return f"last time on {printer_name}: " + (f"{weak}, " if weak else "") + f"fix: {e['fix']}"
    except Exception:
        return None


# ---------------------------------------------------------------- history
def history_lines(n=10, path=None):
    es = read_log(path)[-n:][::-1]
    if not es:
        return ["no reviews yet. Send Moldy a photo of a print: \"rate my print\"."]
    out = []
    for e in es:
        d = str(e.get("date", ""))[:10]
        out.append(f"{d}  {e.get('verdict', '?'):6} {e.get('overall', '?'):>2}/10  {str(e.get('what', ''))[:28]:28}  "
                   f"{e.get('printer') or '?'}  ·  fix: {e.get('fix', '')}" + ("" if e.get("photo_kind") == "print" else "  (not a print photo)"))
    return out


def wall_card(out_png, n=6, path=None):
    """small 1080 px wide wall (one or two rows) of the last <=6 verdicts: photo tile, verdict chip, N/10, what."""
    from PIL import Image, ImageDraw
    qv = _qv()
    es = read_log(path)[-n:][::-1]
    if not es:
        raise ReviewError("forge review history: no reviews logged yet, nothing to draw")
    W, cols = 1080, 3
    tw, th = 340, 250
    H = 80 + -(-len(es) // cols) * (th + 85)
    canvas = Image.new("RGB", (W, H), qv.BG); dr = ImageDraw.Draw(canvas)
    dr.text((24, 18), "MOLDY'S WALL", fill=qv.INK, font=_f(34, "heavy"))
    dr.text((24 + qv._tw(_f(34, "heavy"), "MOLDY'S WALL") + 18, 28), ("last print" if len(es) == 1 else f"last {len(es)} prints"), fill=qv.INK, font=_f(22))
    tmp = tempfile.mkdtemp(prefix="review_wall_")
    try:
        for i, e in enumerate(es):
            x, y = 15 + (i % cols) * (tw + 15), 80 + (i // cols) * (th + 85)
            tile = None
            for p in e.get("photos") or []:
                try:
                    c = e.get("crop") or {}
                    tile = cover(open_photo(p, tmp), tw, th, c.get("x", .5), c.get("y", .5), c.get("zoom", 1)); break
                except Exception:
                    continue
            if tile is None:
                dr.rectangle([x, y, x + tw, y + th], fill=(232, 224, 210))
                dr.text((x + 20, y + th / 2 - 12), "photo moved", fill=qv.INK, font=_f(22))
            else:
                canvas.paste(tile, (x, y))
            f = _f(26, "heavy")
            _chip(dr, x + 10, y + th - 52, e["verdict"], verdict_rgb(e["verdict"], qv), f, qv, h=42, pad=16)
            dr.text((x, y + th + 8), f"{e.get('overall', '?')}/10  {str(e.get('what', ''))[:20]}", fill=qv.INK, font=_f(24, "bold"))
            dr.text((x, y + th + 40), str(e.get("date", ""))[:10] + ("" if e.get("photo_kind") == "print" else "  not a print photo"),
                    fill=qv.INK, font=_f(18))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.dirname(os.path.abspath(out_png)) or ".", exist_ok=True)
    canvas.save(out_png, optimize=True)
    return out_png


# ---------------------------------------------------------------- CLI
def run_review(photos, json_path, design=None, out_dir=None, log=True):
    t0 = time.time()
    review = load_json(json_path)
    if not photos:
        raise ReviewError("forge review: give at least one photo")
    if len(photos) > 3:
        raise ReviewError("forge review: at most 3 photos on one card (the first is the big one)")
    if design and not os.path.isdir(design):
        raise ReviewError(f"forge review: --design {design} is not a folder")
    tmp = tempfile.mkdtemp(prefix="review_")
    try:
        ims = [open_photo(p, tmp) for p in photos]
        facts = setup_facts(review, design)
        out_dir = out_dir or design or os.path.dirname(os.path.abspath(json_path))
        png = draw_card(review, ims, os.path.join(out_dir, "review_card.png"), facts)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    res = {"card": png, "verdict": review["verdict"], "overall": review["overall"], "seconds": round(time.time() - t0, 2)}
    if log:
        entry = {"date": datetime.datetime.now().isoformat(timespec="seconds"), "what": review["what"],
                 "design": os.path.abspath(design) if design else None,
                 "printer": facts.get("printer"), "material": facts.get("material"), "layer_mm": facts.get("layer_mm"),
                 "print_time": facts.get("print_time"), "grams": facts.get("grams"), "photo_kind": review["photo_kind"],
                 "scores": review["scores"], "overall": review["overall"], "verdict": review["verdict"],
                 "fix": review["fix"], "fix_tag": review["fix_tag"], "seen": review["seen"], "crop": review["crop"],
                 "photos": [os.path.abspath(p) for p in photos], "card": os.path.abspath(png)}
        try:
            res["log"] = append_log(entry)
        except OSError as e:
            res["log_note"] = f"the review log could not be written ({e.strerror}); the card is fine"
    return res


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["history"]:
        ap = argparse.ArgumentParser(prog="forge review history")
        ap.add_argument("--last", type=int, default=10)
        ap.add_argument("--card", action="store_true", help="also draw the wall of the last 6 verdicts")
        ap.add_argument("--out", help="where the wall goes (default: <MOLD3D_OUT>/review_wall.png)")
        a = ap.parse_args(argv[1:])
        print("\n".join(history_lines(a.last)))
        if a.card:
            import forge_env
            try:
                print(f"wall -> {wall_card(a.out or os.path.join(forge_env.OUT, 'review_wall.png'))}")
            except ReviewError as e:
                print(e); sys.exit(2)
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, prog="forge review")
    ap.add_argument("photos", nargs="+", help="1 to 3 photos of the print (jpg/png/heic); the first is the big one")
    ap.add_argument("--json", required=True, dest="review_json", help="review.json the model wrote (reference/print-review.md)")
    ap.add_argument("--design", help="the mold3d/<name> folder this print came from (printer, time, grams, layer for the footer)")
    ap.add_argument("--out", help="folder for review_card.png (default: --design, else next to review.json)")
    ap.add_argument("--no-log", action="store_true", help="don't add this review to knowledge/prints.jsonl")
    ap.add_argument("--print-json", action="store_true", help="print the result as JSON")
    a = ap.parse_args(argv)
    try:
        res = run_review(a.photos, a.review_json, a.design, a.out, log=not a.no_log)
    except ReviewError as e:
        print(str(e), file=sys.stderr); sys.exit(2)
    if a.print_json:
        print(json.dumps(res))
    else:
        print(f"review card -> {res['card']}  ({res['verdict']} {res['overall']}/10, {res['seconds']} s)")
        if res.get("log_note"):
            print("note: " + res["log_note"])


if __name__ == "__main__":
    main()
