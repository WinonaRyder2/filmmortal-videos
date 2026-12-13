"""
Research intake + the gates that stop a render before anything is drawn.

Every episode from 007 on ships with a research file next to its story:

    stories/<id>.research.json

    {
      "id": "007-goldeneye-bmw",
      "verdict": "One-paragraph bottom line the episode must not contradict.",
      "subject": "martini olive",               # what the card motif is generated from
      "figures": [
        {"id": "bmw-fee", "brand": "BMW", "what": "Fee paid to appear in GoldenEye",
         "tag": "CASH", "status": "disputed", "display": "$3M", "value": 3000000,
         "source": "...", "note": "Widely repeated, never documented; no money changed hands"},
        {"id": "bmw-promo", "brand": "BMW", "what": "BMW's own Z3 launch campaign",
         "tag": "PROMO", "status": "confirmed", "display": "...", "value": ..., "source": "..."},
        {"id": "z3-orders", "brand": "BMW", "what": "Z3 orders after the film", "kind": "growth",
         "tag": "SALES", "status": "confirmed", "display": "...", "value": ..., "source": "..."},
        {"id": "omega-fee", "brand": "Omega", "what": "Fee", "tag": "CASH", "status": "none",
         "source": "No fee documented anywhere"}
      ],
      "facts": [ {"text": "GoldenEye opened in November 1995", "source": "..."} ],
      "scenes": [ {"id": "z3", "clip": "goldeneye", "find": "...", "what": "Bond's Z3 reveal"} ],
      "do_not_say": ["BMW paid $3 million", {"re": "omega paid"}],
      "could_not_verify": [                       # required (may be empty): what the research pass
        {"claim": "Z3 sold out its first year's run", "number": "15,000",   # looked for and couldn't
         "tried": "BMW annual report 1996, Ad Age archive"}                 # check. Never said or shown.
      ]
    }

Sourcing order for the research pass: trade press first (Variety, Ad Age, Campaign,
BBC, Guinness), brand annual reports, IRI / Nielsen for sales. A famous number that
traces to nothing checkable goes on could_not_verify or do_not_say, never in the script.

Tags (printed on screen on every money / chart graphic):
  CASH   a fee actually paid for the placement
  PROMO  the brand's own campaign spend around the film
  VALUE  an analyst's estimate of exposure value
  SALES  a reported sales / orders change (used by the growth chart)

Status: "confirmed" | "disputed" | "none" (no documented figure).
A CASH figure that isn't "confirmed" can never become a fee graphic.
"""
import json
import os
import re
import unicodedata

TAGS = ("CASH", "PROMO", "VALUE", "SALES", "STUDIO", "VIEWS")
HEDGE = re.compile(r"\b(reportedly|reported|is said to|was said to|said to have|estimated|rumou?red|allegedly|claimed)\b", re.I)
REPORTED_LABEL = "REPORTED, NOT CONFIRMED"
TAG_LABEL = {"CASH": "FEE PAID", "PROMO": "BRAND'S OWN AD SPEND", "VALUE": "ANALYST ESTIMATE",
             "SALES": "AS REPORTED", "STUDIO": "STUDIO'S OWN AD SPEND",
             "VIEWS": "VIEWS IN 24 HOURS"}

# visuals that carry real footage / a real image / real data
REAL_VISUALS = {"clip", "photo", "document", "product", "bars", "chart"}

# beat fields that are spoken or shown on screen (numbers in these must be researched)
GATED_FIELDS = ("say", "speak", "caption_text", "big", "headline", "sub", "label", "caption",
                "stamp", "lost", "won", "chip", "from", "to", "kicker", "line1", "line1b", "line2",
                "note", "status", "stat")
# story fields that get published (caption / description)
GATED_STORY_FIELDS = ("title", "description", "share_line")  # pinned comment / next chip only name episodes


class GateError(SystemExit):
    pass


def research_path(story_path, story):
    if story.get("research"):
        p = story["research"]
        return p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(story_path))), p)
    base = os.path.splitext(os.path.abspath(story_path))[0]
    return base + ".research.json"


def load_research(story_path, story):
    p = research_path(story_path, story)
    if os.path.exists(p):
        with open(p) as f:
            r = json.load(f)
        r["_path"] = p
        return r
    return None


def requires_research(story):
    return int(story.get("episode", 0)) >= 7 or bool(story.get("research"))


# ------------------------------------------------------------------ numbers
_WORDNUM = {
    "zero": 0, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
    "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_MULT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mm": 1e6, "mil": 1e6, "million": 1e6, "millions": 1e6,
         "b": 1e9, "bn": 1e9, "billion": 1e9, "billions": 1e9, "hundred": 1e2}
# "one" is left out on purpose: "no one", "one of them", "the one" are not figures.


def _plain(text):
    t = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in t if not unicodedata.combining(ch))


_SCALES = {"hundred": 100, "thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
_SCALE_WORDS = {"thousand": "thousand", "million": "million", "billion": "billion"}


def _spoken_value(words):
    """['four','hundred','thirty','two','million'] -> 432000000 ; ['nineteen','ninety','five'] -> 1995."""
    vals = [w for w in words if w != "and"]
    if not vals:
        return None
    # a year said as two pairs: "nineteen ninety-five", "twenty twenty"
    if not any(w in _SCALES for w in vals):
        groups, cur = [], None
        for w in vals:
            v = _WORDNUM.get(w, 1 if w == "one" else None)
            if v is None:
                return None
            if cur is not None and cur >= 20 and cur % 10 == 0 and v < 10:
                cur += v
            else:
                if cur is not None:
                    groups.append(cur)
                cur = v
        groups.append(cur)
        if len(groups) == 2 and 10 <= groups[0] <= 99 and 0 <= groups[1] <= 99:
            return groups[0] * 100 + groups[1]
        if len(groups) == 1:
            return groups[0]
        return None
    total, cur = 0, 0
    for w in vals:
        if w in ("hundred",):
            cur = max(cur, 1) * 100
        elif w in _SCALES:
            total += max(cur, 1) * _SCALES[w]
            cur = 0
        else:
            v = _WORDNUM.get(w, 1 if w == "one" else None)
            if v is None:
                return None
            cur += v
    return total + cur


def _words_to_numbers(text):
    """Turn spelled-out numbers ("twenty-six", "four hundred and thirty-two million",
    "nineteen ninety-five") into digits so the gate sees them. Everything else stays.
    A lone "one" is left alone ("no one", "one of them" are not figures); a trailing
    scale word stays a word when it multiplies a digit already there ("3 million")."""
    parts = re.split(r"(\s+|-)", text)
    out, i = [], 0

    def word(k):
        return parts[k].lower().strip(".,!?;:'\"") if 0 <= k < len(parts) else ""

    def is_num(w):
        return w in _WORDNUM or w in _SCALES or w == "one"
    while i < len(parts):
        w = word(i)
        if w in _WORDNUM or (w == "one" and is_num(word(i + 2)) and word(i + 2) != "one"):
            run, j, last = [w], i + 1, i
            while j + 1 < len(parts) and parts[j] in ("-", " ") or (j < len(parts) and parts[j].isspace()):
                nxt = word(j + 1)
                if is_num(nxt) or (nxt == "and" and is_num(word(j + 3))):
                    run.append(nxt)
                    last = j + 1
                    j += 2
                else:
                    break
            # keep a final scale word as text so "$4 hundred million"-style forms still read as a multiplier
            val = _spoken_value(run)
            if val is None:
                out.append(parts[i])
                i += 1
                continue
            trail = parts[last][len(parts[last].rstrip(".,!?;:'\"")):]
            out.append(str(val) + trail)
            i = last + 1
            continue
        out.append(parts[i])
        i += 1
    return "".join(out)


_NUM_RE = re.compile(
    r"(?<![A-Za-z])(?P<cur>[$€£])?\s?(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?:\s?(?P<mult>thousand|millions?|billions?|hundred|mil|bn|mm|[kmb])\b)?(?P<pct>\s?%|\s?percent)?",
    re.I)


def extract_numbers(text):
    """[(raw, value)] for every figure in a piece of text ("$3M", "3 million",
    "65%", "1995", "twenty-six")."""
    if text is None:
        return []
    if isinstance(text, (list, tuple)):
        text = " ".join(str(x) for x in text)
    t = _words_to_numbers(_plain(text))
    out = []
    for m in _NUM_RE.finditer(t):
        raw = m.group(0).strip()
        num = float(m.group("num").replace(",", ""))
        mult = (m.group("mult") or "").lower()
        if mult:
            num *= _MULT.get(mult, 1)
        if re.fullmatch(r"0\d+", m.group("num")):   # "007" is a name, not a figure
            continue
        out.append((raw, num))
    return out


def _close(a, b):
    if a == b:
        return True
    if a == 0 or b == 0:
        return False
    return abs(a - b) / max(abs(a), abs(b)) < 0.006


# ------------------------------------------------------------------ research helpers
def figures(research):
    return {f["id"]: f for f in (research or {}).get("figures", [])}


def figure_display(f):
    return f.get("display") or (f"{f['value']:,}" if f.get("value") is not None else "")


def allowed_values(research):
    vals = set()
    for f in (research or {}).get("figures", []):
        # a disputed/undocumented fee's number may not be repeated anywhere
        if f.get("tag") == "CASH" and f.get("status") != "confirmed":
            continue
        if f.get("value") is not None:
            vals.add(float(f["value"]))
        for _, v in extract_numbers(f.get("display", "")):
            vals.add(v)
        for _, v in extract_numbers(f.get("what", "")):
            vals.add(v)
    for fact in (research or {}).get("facts", []):
        for _, v in extract_numbers(fact.get("text", fact) if isinstance(fact, dict) else fact):
            vals.add(v)
    for _, v in extract_numbers((research or {}).get("verdict", "")):
        vals.add(v)
    if (research or {}).get("brands_lineup"):   # "7 roles", "8 brands": the episode's own count
        vals.add(float(len(research["brands_lineup"])))
    for b in list((research or {}).get("brands") or []) + list((research or {}).get("brands_lineup") or []):
        if isinstance(b, dict):   # model numbers in product names ("Seamaster 300M", "Boeing 747")
            for k in ("name", "product", "work"):
                for _, v in extract_numbers(str(b.get(k) or "")):
                    vals.add(v)
            if str(b.get("year") or "").isdigit():   # an appearance's own year (brand episodes)
                vals.add(float(b["year"]))
    if (research or {}).get("year"):   # the work's release year
        vals.add(float(research["year"]))
    return vals


def forbidden_values(research):
    """Numbers attached to disputed / undocumented fees: never say or show them."""
    out = {}
    for f in (research or {}).get("figures", []):
        if f.get("tag") == "CASH" and f.get("status") != "confirmed":
            if f.get("value") is not None:
                out[float(f["value"])] = f
            for _, v in extract_numbers(f.get("display", "")):
                out[v] = f
    return out


def _norm_phrase(s):
    s = _words_to_numbers(_plain(s)).lower()
    s = s.replace("$", " $ ")
    s = re.sub(r"(\d),(\d{3})", r"\1\2", s)
    s = re.sub(r"[^a-z0-9$%. ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# ------------------------------------------------------------------ gate
def story_texts(story):
    """Everything the episode says or shows, with where it came from."""
    out = []
    for k in GATED_STORY_FIELDS:
        if story.get(k):
            out.append((k, str(story[k])))
    hk = story.get("hook") or {}   # the cold open's numbers are on screen too
    for j, st_ in enumerate([hk] + list(hk.get("steps") or [])):
        for k in ("big", "sub"):
            if st_.get(k):
                out.append((f"hook {j} {k}", str(st_[k])))
    for i, b in enumerate(story.get("beats", [])):
        for k in GATED_FIELDS:
            v = b.get(k)
            if v is None or v == "":
                continue
            if isinstance(v, list):
                v = " ".join(str(x) for x in v)
            out.append((f"beat {i + 1} {k}", str(v)))
        for j, c_ in enumerate(b.get("cuts") or []):   # a montage's per-shot labels are on screen too
            meta_ = c_[2] if isinstance(c_, list) and len(c_) > 2 and isinstance(c_[2], dict) else {}
            for k in GATED_FIELDS + ("product", "brand_name"):
                if meta_.get(k):
                    out.append((f"beat {i + 1} shot {j + 1} {k}", str(meta_[k])))
    return out


def fact_gate(story, research):
    """Hard gate. Returns (errors, warnings)."""
    errors, warnings = [], []
    if research is None:
        if requires_research(story):
            errors.append("no research file: add stories/<id>.research.json (verdict, figures, scenes, do_not_say)")
        else:
            warnings.append("no research file (allowed for episodes before 007 only)")
        return errors, warnings

    for f in research.get("figures", []):
        if f.get("tag") not in TAGS:
            errors.append(f"research figure '{f.get('id')}' has tag {f.get('tag')!r}: use one of {', '.join(TAGS)}")
        if f.get("status", "confirmed") not in ("confirmed", "disputed", "none"):
            errors.append(f"research figure '{f.get('id')}' has status {f.get('status')!r}: confirmed, disputed or none")
        if f.get("status", "confirmed") == "confirmed" and not f.get("source"):
            errors.append(f"research figure '{f.get('id')}' is confirmed but has no source")

    allowed = allowed_values(research)
    banned = forbidden_values(research)
    year_ok = {v for v in allowed if 1800 <= v <= 2100}
    for where, text in story_texts(story):
        for raw, v in extract_numbers(text):
            if any(_close(v, b) for b in banned):
                f = next(f for b, f in banned.items() if _close(v, b))
                if f.get("status") == "disputed" and HEDGE.search(text):
                    continue   # "Ford reportedly paid thirty-five million": allowed, always with the hedge
                errors.append(f"{where}: '{raw}' is the {f.get('brand', '')} fee marked {f.get('status')} "
                              f"in the research. It can't be said or shown"
                              f"{' without a hedge (say reportedly / is said to)' if f.get('status') == 'disputed' else ''}.")
                continue
            if any(_close(v, a) for a in allowed):
                continue
            if v in year_ok:
                continue
            errors.append(f"{where}: '{raw}' is not in the research file (every number must come from it)")

    # could-not-verify: the research pass looked and couldn't check these, so they never appear
    if "could_not_verify" not in research:
        (errors if requires_research(story) else warnings).append(
            "research file has no \"could_not_verify\" list (add it, even if empty: what you looked for and couldn't check)")
    cnv = research.get("could_not_verify") or []
    unver = {}
    for item in cnv:
        claim = item if isinstance(item, str) else (item.get("claim") or "")
        nums = extract_numbers(claim) + ([] if isinstance(item, str) else extract_numbers(str(item.get("number") or "")))
        for _, v in nums:
            if not any(_close(v, a) for a in allowed):
                unver[v] = claim
    for where, text in story_texts(story):
        for raw, v in extract_numbers(text):
            hit = next((c for u, c in unver.items() if _close(v, u)), None)
            if hit:
                errors.append(f"{where}: '{raw}' is on the could-not-verify list ('{hit[:60]}'). It can't be said or shown.")

    # do-not-say
    combined = [(w, _norm_phrase(t)) for w, t in story_texts(story)]
    for item in cnv:
        claim = item if isinstance(item, str) else (item.get("claim") or "")
        phrase = _norm_phrase(claim)
        if len(phrase) >= 8:
            for where, t in combined:
                if phrase in t:
                    errors.append(f"{where}: says '{claim[:60]}' (could-not-verify list)")
    for item in research.get("do_not_say", []):
        if isinstance(item, dict) and item.get("re"):
            rx = re.compile(item["re"], re.I)
            for where, text in story_texts(story):
                if rx.search(_plain(text)):
                    errors.append(f"{where}: matches do-not-say /{item['re']}/")
        else:
            phrase = _norm_phrase(item if isinstance(item, str) else item.get("text", ""))
            if not phrase:
                continue
            for where, t in combined:
                if phrase in t:
                    errors.append(f"{where}: says '{item if isinstance(item, str) else item.get('text')}' (do-not-say list)")

    # graphics that show money must point at a researched figure, and fees must be confirmed
    figs = figures(research)
    for i, b in enumerate(story.get("beats", [])):
        vis = b.get("visual")
        if vis == "money":
            fid = b.get("figure")
            if (not fid or fid not in figs) and story.get("clips_only") and b.get("big"):
                continue   # a plain big number: its digits are still checked against the research like any text
            if not fid or fid not in figs:
                errors.append(f"beat {i + 1} money card needs \"figure\": <research figure id> (so the tag prints)")
                continue
            f = figs[fid]
            if f.get("tag") == "CASH" and f.get("status") != "confirmed":
                errors.append(f"beat {i + 1}: fee graphic for {f.get('brand')} is blocked "
                              f"({'disputed' if f.get('status') == 'disputed' else 'no documented fee'})")
        if vis == "chart" and b.get("figure") not in figs:
            errors.append(f"beat {i + 1} growth chart needs \"figure\": <research figure id>")
        if vis == "bars":
            rows = bars_rows(research, b)
            if not rows["rows"]:
                errors.append(f"beat {i + 1} chart has nothing to show: no confirmed figures for mode '{b.get('mode')}'")
    return errors, warnings


def bars_rows(research, b):
    """Rows for a bars chart, straight from the research figures."""
    mode = b.get("mode", "paid")
    rows, excluded = [], []
    for f in (research or {}).get("figures", []):
        if b.get("brands") and f.get("brand") not in b["brands"]:
            continue
        if mode == "paid":
            if f.get("kind", "") == "growth":
                continue
            if f.get("tag") == "CASH" and f.get("status") != "confirmed":
                if f.get("status") == "disputed" and f.get("value") is not None and b.get("reported", True) \
                        and "CASH" in b.get("tags", ["CASH"]):
                    rows.append(f)   # drawn with "REPORTED, NOT CONFIRMED" on its row
                else:
                    excluded.append(f)
                continue
            if f.get("tag") not in b.get("tags", ["CASH"]):   # fees only, unless the story asks for PROMO/VALUE too
                continue
        elif mode == "growth":
            if f.get("kind") != "growth":
                continue
        if f.get("status", "confirmed") != "confirmed" or f.get("value") is None:
            continue
        rows.append(f)
    rows.sort(key=lambda f: -abs(float(f["value"])))
    return {"rows": rows[: b.get("max_rows", 5)], "excluded": excluded}


# ------------------------------------------------------------------ visual gate
def visual_gate(story):
    errors = []
    for i, b in enumerate(story.get("beats", [])):
        vis = b.get("visual")
        if vis == "endcard":
            continue
        if vis in REAL_VISUALS:
            continue
        if b.get("clip") or b.get("backdrop") or (vis in ("statement", "fomo") and b.get("product") and
                                 (vis == "statement" or b.get("show_product"))):
            continue
        if b.get("clip_slot"):
            continue   # becomes a clip when the file is present; checked again after assets load
        if story.get("clips_only") and vis in ("money", "brand", "statement", "counter"):
            continue   # clips-only episodes: real footage plays alone; the narrator speaks over animated numbers
        errors.append(f"beat {i + 1} ('{vis}') has no real visual: use a clip, photo, document or chart, "
                      f"or give it a \"backdrop\" photo")
    return errors
