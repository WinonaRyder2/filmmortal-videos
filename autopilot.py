"""
Autopilot: a topic in, a checked episode out. Free: Google's Gemini free tier
(with Google Search) does the reading and writing; everything it claims is then
checked by plain code before the engine will use it.

    python3 autopilot.py "GoldenEye (1995) - BMW Z3, Omega, Aston Martin, Bollinger"
    python3 autopilot.py "<topic>" --episode 7

Needs GEMINI_API_KEY (free key from aistudio.google.com, stored as a GitHub secret).

Steps
  1. Research (Gemini + Google Search, trade press first): per-brand figures tagged
     CASH / PROMO / VALUE / SALES with the source page and the exact sentence; who
     said no; the scenes where each brand is on screen; the brand's handle.
  2. Source check (no AI): every figure and fact is looked up on its source page
     (or the Internet Archive's copy of it). The number and the sentence must be on
     the page. Anything that isn't goes to could_not_verify, never into the video.
     A brand with no checkable fee gets "CASH: none" (no documented fee).
  3. Pictures: product photos from Wikipedia / Wikimedia Commons, free licences only,
     credited automatically.
  4. Clips: every scene is looked for with the clip finder (archive.org, Wikimedia);
     only scenes actually found and heard are offered to the script.
  5. Script (Gemini, no search): a plan using only the checked figures, facts,
     photos and found clips; turned into the story by code. Then the engine's own
     gates run (facts, visuals, clips, length); problems go back to Gemini to fix,
     up to twice. If it still doesn't pass, nothing is published and the reasons
     are listed.
"""
import argparse
import datetime
import difflib
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import clipfind
import research as rs

HERE = os.path.dirname(os.path.abspath(__file__))
UA = "Mozilla/5.0 (X11; Linux x86_64) FilmmortalVideos/1.0 (+https://filmmortal.com)"
MODELS = [m for m in [os.environ.get("FM_GEMINI_MODEL"), "gemini-2.5-flash", "gemini-flash-latest",
                      "gemini-3.5-flash-lite"] if m]
FREE_LICENCES = ("public domain", "pd", "cc0", "cc by", "cc-by", "cc by-sa", "cc-by-sa")
LOG = []


def say(msg):
    LOG.append(msg)
    print(msg, flush=True)


# ------------------------------------------------------------------ Gemini (free tier)
def gemini(prompt, search=False, temperature=0.3, tries=4):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise SystemExit("AUTOPILOT STOPPED: no GEMINI_API_KEY. Add the free key from aistudio.google.com as a "
                         "GitHub secret named GEMINI_API_KEY (repo Settings > Secrets > Actions).")
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature}}
    if search:
        body["tools"] = [{"google_search": {}}]
    last = ""
    for model in MODELS:
        for attempt in range(tries):
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
            try:
                with urllib.request.urlopen(req, timeout=240) as r:
                    d = json.loads(r.read())
            except urllib.error.HTTPError as e:
                last = f"{model}: HTTP {e.code} {e.read()[:300]!r}"
                if e.code in (429, 500, 503):
                    time.sleep(20 * (attempt + 1))
                    continue
                break   # 400/403/404: try the next model
            except Exception as e:  # noqa: BLE001
                last = f"{model}: {e}"
                time.sleep(10)
                continue
            cand = (d.get("candidates") or [{}])[0]
            text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))
            if not text:
                last = f"{model}: empty answer ({cand.get('finishReason')})"
                continue
            chunks = ((cand.get("groundingMetadata") or {}).get("groundingChunks")) or []
            links = [(c.get("web") or {}).get("uri") for c in chunks if (c.get("web") or {}).get("uri")]
            titles = [(c.get("web") or {}).get("title", "") for c in chunks if (c.get("web") or {}).get("uri")]
            return text, list(zip(links, titles)), model
    raise SystemExit(f"AUTOPILOT STOPPED: Gemini didn't answer ({last})")


def parse_json(text):
    t = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b < 0:
        raise ValueError("no JSON object in the answer")
    t = t[a:b + 1]
    try:
        return json.loads(t)
    except ValueError:
        t2 = re.sub(r",\s*([}\]])", r"\1", t)   # trailing commas
        return json.loads(t2)


def ask_json(prompt, search=False):
    text, links, model = gemini(prompt, search=search)
    try:
        return parse_json(text), links, model
    except ValueError:
        fixed, _, _ = gemini("Return ONLY this as valid JSON, nothing else, same content:\n\n" + text[:30000])
        return parse_json(fixed), links, model


# ------------------------------------------------------------------ pages
def _get(url, timeout=25, limit=4_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        final = r.geturl()
        raw = r.read(limit)
        ctype = r.headers.get("Content-Type", "")
    return final, raw, ctype


def resolve(url):
    """Grounding links are Google redirects; return the real article address."""
    try:
        final, _, _ = _get(url, timeout=20, limit=2000)
        return final
    except Exception:  # noqa: BLE001
        return url


def html_to_text(raw):
    s = raw.decode("utf-8", "replace")
    s = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header)\b.*?</\1>", " ", s)
    s = re.sub(r"(?s)<!--.*?-->", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h\d>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"[ \t\r\f\v]+", " ", s)


_PAGES = {}


def page_text(url):
    """The text of a page, or of the Internet Archive's copy if the live page won't open."""
    if url in _PAGES:
        return _PAGES[url]
    text, used = "", url
    try:
        final, raw, ctype = _get(url)
        if "pdf" in ctype.lower() or final.lower().endswith(".pdf"):
            tmp = os.path.join(HERE, ".work", "page.pdf")
            os.makedirs(os.path.dirname(tmp), exist_ok=True)
            open(tmp, "wb").write(raw)
            text = subprocess.run(["pdftotext", "-layout", tmp, "-"], capture_output=True, text=True).stdout
        else:
            text = html_to_text(raw)
        used = final
    except Exception:  # noqa: BLE001
        text = ""
    if len(text) < 800:   # blocked, paywalled or gone: try the Internet Archive's copy
        try:
            _, raw, _ = _get("https://archive.org/wayback/available?url=" + urllib.parse.quote(url, safe=""))
            snap = ((json.loads(raw).get("archived_snapshots") or {}).get("closest") or {}).get("url")
            if snap:
                _, raw, _ = _get(snap)
                t2 = html_to_text(raw)
                if len(t2) > len(text):
                    text, used = t2, snap
        except Exception:  # noqa: BLE001
            pass
    _PAGES[url] = (text, used)
    return text, used


def _words(s):
    return re.findall(r"[a-z0-9]+", rs._plain(s or "").lower())


def sentence_on_page(quote, text):
    """True when the quoted sentence is on the page (allowing small wording/format drift)."""
    q = _words(quote)
    if len(q) < 4:
        return False
    page = _words(text)
    if not page:
        return False
    qs = " ".join(q)
    n = len(q)
    anchors = [i for i, w in enumerate(page) if w == q[0] or w == q[-1] or w in q[:3]]
    best = 0.0
    for i in anchors[:4000]:
        for start in (i - n + 1, i):
            if start < 0:
                continue
            win = " ".join(page[start:start + n + 2])
            r = difflib.SequenceMatcher(None, win, qs).ratio()
            if r > best:
                best = r
                if best > 0.9:
                    return True
    return best >= 0.82


def number_on_page(value, text):
    return any(rs._close(value, v) for _, v in rs.extract_numbers(text))


# ------------------------------------------------------------------ research
RESEARCH_PROMPT = """You research facts for a 35-second documentary short in the series "The Brand That Said No"
(about product placement in movies, TV, music videos and games).
TOPIC: {topic}

Search the web. Use trade and primary sources first: Variety, Ad Age, Campaign, The Hollywood Reporter,
Adweek, BBC, The New York Times, Los Angeles Times, Wall Street Journal, Guinness World Records, the brands'
own press releases and annual reports, IRI / Nielsen sales data. Wikipedia only to find those sources.

Find, for every brand placed in it:
- CASH: was a fee actually paid for the placement? How much? (If sources disagree, or it is only "reported" or
  denied, status "disputed". If nothing documents a fee, status "none" and value null.)
- PROMO: the brand's own marketing spend tied to the film.
- VALUE: analysts' estimates of the exposure's worth.
- SALES: reported sales / orders / demand change after the release (as a % or number).
Also: which brand turned the placement down or lost it (the "brand that said no"), and other short facts
that tell the story.

Return ONLY JSON, no prose:
{{
 "title_of_work": "...", "year": 1995, "kind": "film|tv|music video|game",
 "subject": "2-4 words naming the hero product, e.g. 'martini olive', 'aviator sunglasses'",
 "verdict": "one sentence: who paid, who didn't, who said no",
 "brands": [{{"name": "BMW", "product": "BMW Z3", "wikipedia": "BMW Z3", "handle": "@bmw",
             "on_screen": "how it appears"}}],
 "figures": [{{"brand": "BMW", "tag": "CASH|PROMO|VALUE|SALES", "status": "confirmed|disputed|none",
              "value": 3000000, "display": "$3M", "what": "short label", "kind": "growth (only for SALES)",
              "source_url": "exact article URL", "quote": "the sentence from that page, word for word, containing the number",
              "note": "why disputed, if it is"}}],
 "facts": [{{"text": "short fact in plain words", "source_url": "...", "quote": "sentence from that page, word for word"}}],
 "said_no": [{{"brand": "...", "what": "what they turned down / lost", "source_url": "...", "quote": "..."}}],
 "do_not_say": ["claims that are widely repeated but false or unsupported"],
 "could_not_verify": [{{"claim": "...", "tried": "where you looked"}}]
}}
Rules: never invent or round a number; every figure, fact and said_no item must carry the exact URL of the page
it came from and a word-for-word sentence from that page. Leave a figure out rather than guess."""

SCENES_PROMPT = """For the short video about: {topic}
List the moments where each brand is on screen or named: {brands}. Give at least {n} moments,
the most famous first.
For each, give words that would find a short official clip of it on the Internet Archive (archive.org):
the trailer, a TV spot, the brand's own tie-in commercial, or a featurette, e.g. "goldeneye trailer 1995",
"bmw z3 commercial 1995". If the moment has a spoken line, give it exactly as spoken (short).
Return ONLY JSON:
{{"scenes": [{{"id": "short-id", "brand": "...", "what": "what we see", "line": "exact spoken line or ''",
              "search": ["2-4 search phrases"], "official": true}}]}}"""


def verify_research(raw, topic, links):
    """Check every claim against its page. Returns the research file + a report."""
    figures, cnv, facts, report = [], list(raw.get("could_not_verify") or []), [], []
    seen_ids = set()
    ground = [resolve(u) for u, _ in links[:20]]

    def candidates(url):
        out = [url] if url else []
        dom = urllib.parse.urlparse(url or "").netloc
        out += [g for g in ground if g not in out and (not dom or urllib.parse.urlparse(g).netloc == dom)]
        return out[:4]

    def check(item, value=None):
        for url in candidates(item.get("source_url", "")):
            text, used = page_text(url)
            if not text:
                continue
            ok_q = sentence_on_page(item.get("quote", ""), text)
            ok_n = value is None or number_on_page(value, text)
            if ok_q and ok_n:
                return used
        return None

    for f in raw.get("figures") or []:
        brand, tag = str(f.get("brand", "")).strip(), str(f.get("tag", "")).upper()
        if tag not in rs.TAGS or not brand:
            continue
        status = f.get("status") or "confirmed"
        base = re.sub(r"[^a-z0-9]+", "-", f"{brand}-{tag}".lower()).strip("-")
        fid, k = base, 2
        while fid in seen_ids:
            fid, k = f"{base}-{k}", k + 1
        seen_ids.add(fid)
        if status == "none" or f.get("value") in (None, "", 0) and tag == "CASH" and status != "confirmed":
            figures.append({"id": fid, "brand": brand, "tag": tag, "status": "none",
                            "what": f.get("what") or "Fee paid for the placement",
                            "source": f.get("source_url") or "no documented fee found"})
            continue
        try:
            value = float(f.get("value"))
        except (TypeError, ValueError):
            cnv.append({"claim": f"{brand} {tag}: {f.get('display')}", "tried": "no usable number"})
            continue
        src = check(f, value)
        if not src:
            cnv.append({"claim": f"{brand}: {f.get('display') or value} ({tag.lower()})",
                        "number": str(f.get("display") or value),
                        "tried": f.get("source_url") or "no source given"})
            report.append(f"not checkable, left out: {brand} {tag} {f.get('display')} ({f.get('source_url')})")
            continue
        rec = {"id": fid, "brand": brand, "tag": tag, "status": status if status in ("confirmed", "disputed") else "confirmed",
               "value": value, "display": f.get("display") or "", "what": f.get("what") or "", "source": src}
        if tag == "SALES":
            rec["kind"] = "growth"
        if f.get("note"):
            rec["note"] = f["note"]
        figures.append(rec)
        report.append(f"checked on the page: {brand} {tag} {rec['display']} ({rec['status']}) <- {src}")
    # every brand needs a fee line: none when no checked fee exists
    for b in raw.get("brands") or []:
        name = b.get("name")
        if name and not any(f["brand"] == name and f["tag"] == "CASH" and f["status"] != "none" for f in figures) \
                and not any(f["brand"] == name and f["tag"] == "CASH" for f in figures):
            figures.append({"id": re.sub(r"[^a-z0-9]+", "-", f"{name}-cash".lower()), "brand": name, "tag": "CASH",
                            "status": "none", "what": "Fee paid for the placement",
                            "source": "no documented fee found in the research pass"})
    for kind in ("facts", "said_no"):
        for x in raw.get(kind) or []:
            text = x.get("text") or (f"{x.get('brand')}: {x.get('what')}" if kind == "said_no" else "")
            src = check(x)
            if src:
                facts.append({"text": text, "source": src, "kind": kind})
                report.append(f"checked on the page: {text[:70]} <- {src}")
            else:
                cnv.append({"claim": text, "tried": x.get("source_url") or "no source"})
                report.append(f"not checkable, left out: {text[:70]}")
    return {"topic": topic, "verdict": raw.get("verdict", ""), "subject": raw.get("subject", ""),
            "title_of_work": raw.get("title_of_work", ""), "year": raw.get("year"),
            "brands": raw.get("brands") or [], "figures": figures, "facts": facts,
            "do_not_say": [d for d in raw.get("do_not_say") or [] if isinstance(d, str) and len(d) > 6],
            "could_not_verify": cnv}, report


# ------------------------------------------------------------------ photos (free licences only)
def commons_photo(title_or_query, ep, key):
    """Lead photo of a Wikipedia article (or a Commons search), only if freely licensed."""
    api = "https://en.wikipedia.org/w/api.php?"
    try:
        _, raw, _ = _get(api + urllib.parse.urlencode({"action": "query", "format": "json", "redirects": 1,
                                                       "prop": "pageimages", "piprop": "name",
                                                       "titles": title_or_query}))
        pages = (json.loads(raw).get("query") or {}).get("pages") or {}
        names = [p.get("pageimage") for p in pages.values() if p.get("pageimage")]
    except Exception:  # noqa: BLE001
        names = []
    if not names:
        try:
            _, raw, _ = _get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
                "action": "query", "format": "json", "list": "search", "srnamespace": 6, "srlimit": 5,
                "srsearch": f"filetype:bitmap {title_or_query}"}))
            names = [h["title"].split(":", 1)[1] for h in json.loads(raw)["query"]["search"]]
        except Exception:  # noqa: BLE001
            names = []
    for name in names[:5]:
        try:
            _, raw, _ = _get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
                "action": "query", "format": "json", "titles": f"File:{name}", "prop": "imageinfo",
                "iiprop": "url|extmetadata", "iiurlwidth": 1600}))
            pages = json.loads(raw)["query"]["pages"]
            info = (list(pages.values())[0].get("imageinfo") or [None])[0]
        except Exception:  # noqa: BLE001
            continue
        if not info:      # not on Commons (e.g. a non-free poster): skip
            continue
        meta = info.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName") or {}).get("value", "")
        if not any(lic.lower().startswith(x) for x in FREE_LICENCES):
            continue
        artist = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "")).strip()[:40] or "WIKIMEDIA COMMONS"
        url = info.get("thumburl") or info["url"]
        ext = ".png" if url.lower().endswith(".png") else ".jpg"
        rel = f"assets/{ep}/photo-{key}{ext}"
        try:
            _, raw, _ = _get(url, timeout=60, limit=20_000_000)
        except Exception:  # noqa: BLE001
            continue
        os.makedirs(os.path.join(HERE, os.path.dirname(rel)), exist_ok=True)
        open(os.path.join(HERE, rel), "wb").write(raw)
        return {"src": rel, "url": url, "credit": f"PHOTO: {artist.upper()} ({lic.upper()}, WIKIMEDIA COMMONS)",
                "page": info.get("descriptionurl", "")}
    return None


# ------------------------------------------------------------------ script
PLAN_PROMPT = """Write the script plan for a 30-40 second vertical short in the series "THE BRAND THAT SAID NO"
(faceless, punchy, viral; the hook is a surprising money twist; ends looping back to the start).
TOPIC: {topic}

You may ONLY use these checked facts and figures. Do not state anything else as fact.
VERDICT: {verdict}
FIGURES (refer to them by id; never type a number yourself unless it appears in a fact below):
{figures}
FACTS:
{facts}
DO NOT SAY: {dns}

PHOTOS you can show (by key): {photos}
CLIPS found and checked (by key; each plays with its own sound, no narration over it): {clips}

Beat types:
- {{"type":"photo","photo":"<key>","headline":["2-4 WORDS","2-4 WORDS"],"say":"<=14 words"}}  (use for the hook)
- {{"type":"clip","clip":"<key>"}}  (the real scene; at most one per key; put a spoken beat before AND after it)
- {{"type":"money","figure":"<figure id, confirmed only>","photo":"<key>","say":"..."}}
- {{"type":"bars","mode":"paid","say":"..."}}   (who paid what: fees, and 'no documented fee' notes)
- {{"type":"bars","mode":"growth","say":"..."}} (only if there are SALES figures)
- {{"type":"statement","photo":"<key>","big":["3-4 WORDS","3-4 WORDS"],"say":"..."}}
The finished video must run {tmin}-{tmax} seconds: use {clips_max} clips at most (each plays about 6 seconds;
use every clip listed if it fits) and about {w_lo}-{w_hi} spoken words in total, in {b_lo}-{b_hi} beats (not
counting the end card). Short sentences, numbers
written as words in "say" (e.g. "three million dollars"). Never say a brand "paid" anything unless a
confirmed CASH figure says so. Disputed numbers can only be called disputed.

Return ONLY JSON:
{{"title": "<=60 chars, hooky, with the work and brand", "share_line": "one line", "description":
"2-3 plain sentences (no hashtags)", "pinned_comment": "a question to drive comments",
"brand_handle": "@<main brand's official handle>", "next": "NEXT: <idea> · FOLLOW", "beats": [ ... ]}}
{fix}"""


def build_story(plan, research, photos, clips, ep, sid):
    beats = []
    # only confirmed figures can be shown; a fee only if the CASH figure itself is confirmed
    confirmed = {f["id"]: f for f in research["figures"] if f.get("status") == "confirmed"}
    money_tags = [t for t in ("CASH", "PROMO", "VALUE") if any(f["tag"] == t for f in confirmed.values())]
    # a chart needs at least two rows to say anything (else the money card does the job)
    money_rows = sum(1 for f in confirmed.values() if f["tag"] in money_tags) + \
        sum(1 for f in research["figures"] if f["tag"] == "CASH" and f.get("status") != "confirmed")
    growth_rows = sum(1 for f in confirmed.values() if f["tag"] == "SALES")
    for b in plan.get("beats") or []:
        t = b.get("type")
        if t == "photo" and b.get("photo") in photos:
            beats.append({"visual": "photo", "photo": b["photo"], "headline": b.get("headline") or [], "say": b.get("say", "")})
        elif t == "clip" and b.get("clip") in clips:
            beat = {"visual": "clip", "clip": b["clip"]}
            if clips[b["clip"]].get("_find"):
                beat["find"] = clips[b["clip"]]["_find"]
            beats.append(beat)
        elif t == "money" and b.get("figure") in confirmed:
            beat = {"visual": "money", "figure": b["figure"], "say": b.get("say", "")}
            ph = b.get("photo") if b.get("photo") in photos else next(iter(photos), None)
            if ph:
                beat["backdrop"] = {"photo": ph}
            beats.append(beat)
        elif t == "bars":
            if b.get("mode") == "growth":
                if growth_rows >= 2:
                    beats.append({"visual": "bars", "mode": "growth", "say": b.get("say", "")})
                elif growth_rows == 1:
                    gid = next(f["id"] for f in confirmed.values() if f["tag"] == "SALES")
                    beats.append({"visual": "chart", "figure": gid, "after_label": "AFTER", "say": b.get("say", "")})
            elif money_tags and money_rows >= 2:
                beats.append({"visual": "bars", "mode": "paid", "tags": money_tags, "say": b.get("say", "")})
        elif t == "statement":
            ph = b.get("photo") if b.get("photo") in photos else next(iter(photos), None)
            beat = {"visual": "photo", "photo": ph, "headline": b.get("big") or [], "say": b.get("say", "")} if ph else None
            if beat:
                beats.append(beat)
    beats.append({"visual": "endcard", "line1": "DON'T BE THE BRAND", "line1b": "THAT SAID NO.",
                  "line2": "Brands + filmmakers meet here", "url": "filmmortal.com",
                  "next": plan.get("next") or "NEXT EPISODE · FOLLOW",
                  "say": "Filmmortal dot com. Don't be the brand that said no. Like",
                  "speak": "Film mortal dot com. Don't be the brand that said no. Like"})
    handle = plan.get("brand_handle") or next((b.get("handle") for b in research.get("brands") or [] if b.get("handle")), "")
    sources = sorted({f["source"] for f in research["figures"] if f.get("source", "").startswith("http")} |
                     {f["source"] for f in research["facts"] if f.get("source", "").startswith("http")})
    return {
        "id": sid, "episode": ep, "series": "THE BRAND THAT SAID NO", "look": "violet", "loop": True,
        "voice": "am_michael", "speed": 1.05, "clip_lane": True,
        "title": plan.get("title", sid), "share_line": plan.get("share_line", ""),
        "description": re.sub(r"#\w+", "", plan.get("description", "")).strip(),
        "pinned_comment": plan.get("pinned_comment", ""), "brand_handle": handle,
        "hashtags": [handle] if handle else [], "sources": sources,
        "photos": {k: {kk: v[kk] for kk in ("src", "url", "credit")} for k, v in photos.items()},
        "clips": {k: {kk: v[kk] for kk in v if not kk.startswith("_")} for k, v in clips.items()},
        "beats": beats, "made_by": "autopilot", "topic": research["topic"],
    }


CLAIM_PROMPT = """You are a strict fact checker. CHECKED FIGURES:
{figures}
CHECKED FACTS:
{facts}

SCRIPT (narration and on-screen text, by beat):
{script}

List every statement in the script about money, fees, deals, payments, sales, a brand's decision,
or who said no / lost the placement, that the checked figures and facts do NOT directly support.
Plain descriptions of what is on screen are fine. "No fee on record" is supported when the brand's
CASH figure has status none. Return ONLY JSON: {{"unsupported": [{{"beat": 1, "text": "...", "why": "..."}}]}}"""


def claim_check(story, figs_txt, facts_txt):
    lines = []
    for i, b in enumerate(story["beats"], 1):
        bits = [b.get("say", "")] + list(b.get("headline") or []) + [b.get("big", "") if isinstance(b.get("big"), str) else ""]
        txt = " / ".join(x for x in bits if x)
        if txt and b.get("visual") != "endcard":
            lines.append(f"{i}. {txt}")
    lines.append(f"title: {story.get('title', '')}")
    lines.append(f"description: {story.get('description', '')}")
    try:
        out, _, _ = ask_json(CLAIM_PROMPT.format(figures=figs_txt, facts=facts_txt, script="\n".join(lines)))
    except Exception as e:  # noqa: BLE001
        say(f"claim check couldn't run ({e}); the engine's number check still applies")
        return []
    bad = out.get("unsupported") or []
    return [f"beat {x.get('beat')}: \"{x.get('text', '')}\" isn't supported by the checked research ({x.get('why', '')}). "
            f"Remove it or say only what the facts say." for x in bad if x.get("text")]


def gate(story_path):
    """Run the engine's full check (facts, visuals, clips, voice timing, length, layout).
    Returns (errors, warnings, seconds)."""
    import engine
    story = json.load(open(story_path))
    out = os.path.join(HERE, ".work", "autopilot-check")
    try:
        engine.build(story_path, out, check_only=True)
    except SystemExit as e:
        if "RENDER BLOCKED" not in str(e):
            return [str(e)], [], None
    try:
        rep = json.load(open(os.path.join(out, f"{story['id']}_checks.json")))
    except (FileNotFoundError, ValueError):
        return ["the check didn't write a report"], [], None
    return rep.get("errors") or [], rep.get("warnings") or [], (rep.get("length") or {}).get("sec")


# ------------------------------------------------------------------ main
def next_episode():
    nums = [int(m.group(1)) for f in os.listdir(os.path.join(HERE, "stories"))
            if (m := re.match(r"(\d{3})-", f)) and int(m.group(1)) < 900]
    return (max(nums) + 1) if nums else 1


def slug(s, n=40):
    return re.sub(r"[^a-z0-9]+", "-", rs._plain(s).lower()).strip("-")[:n].strip("-")


def shape(length):
    """Words, beats and clips that fit the target length."""
    tmin, tmax = length
    clips_max = 2 if tmax <= 40 else 3 if tmax <= 60 else 4 if tmax <= 75 else 5
    talk = (tmin + tmax) / 2 - clips_max * 5.5 - 6         # minus clips and the end card
    w = max(40, int(talk * 2.7))                            # measured: ~2.7 words/s with the pauses
    beats = max(5, int(talk / 4.2))
    return {"tmin": tmin, "tmax": tmax, "clips_max": clips_max, "w_lo": int(w * 0.9), "w_hi": int(w * 1.1),
            "b_lo": beats, "b_hi": beats + 2}


def run(topic, episode=None, dry=False, length=(30, 40), min_clip_height=320):
    ep = int(episode or next_episode())
    shp = shape(length)
    epd = f"{ep:03d}"
    say(f"autopilot: episode {epd}: {topic}")

    # 1. research
    raw, links, model = ask_json(RESEARCH_PROMPT.format(topic=topic), search=True)
    say(f"research: {len(raw.get('figures') or [])} figures, {len(raw.get('facts') or [])} facts, "
        f"{len(links)} sources found (model {model})")
    # 2. source check
    research, report = verify_research(raw, topic, links)
    for line in report:
        say("  " + line)
    work = raw.get("title_of_work") or topic
    sid = f"{epd}-{slug(work, 24)}-{slug((research['brands'] or [{}])[0].get('name', 'brand'), 14)}".strip("-")
    research["id"] = sid
    research["made_by"] = "autopilot " + datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ")

    # 3. photos
    photos = {}
    for b in research["brands"][:5]:
        key = slug(b.get("product") or b.get("name"), 20)
        got = commons_photo(b.get("wikipedia") or b.get("product") or b.get("name"), epd, key)
        if got:
            photos[key] = got
            say(f"photo: {key} <- {got['page']}")
    if work and len(photos) < 4:
        got = commons_photo(f"{work} {raw.get('year') or ''}".strip(), epd, slug(work, 20))
        if got:
            photos[slug(work, 20)] = got
    if not photos:
        raise SystemExit("AUTOPILOT STOPPED: no freely licensed photo found for any brand, so no beat would have a "
                         "real visual. Try a topic with the product's exact name.")

    # 4. scenes -> clips actually found
    scenes_raw, _, _ = ask_json(SCENES_PROMPT.format(
        topic=topic, n=shp["clips_max"] + 3, brands=", ".join(b.get("name", "") for b in research["brands"][:12])))
    clips = {}
    import engine

    def heard(path, line):
        try:
            return engine.locate_line(path, line)[3] >= engine.VERIFY_MATCH
        except SystemExit:
            return False
    for sc in (scenes_raw.get("scenes") or [])[: shp["clips_max"] + 4]:
        key = slug(sc.get("id") or sc.get("what") or "scene", 20) or f"scene{len(clips) + 1}"
        cdef = {"src": f"clips/{epd}/{key}.mp4", "search": sc.get("search") or [],
                "official": bool(sc.get("official")), "brand": sc.get("brand", ""), "scene": sc.get("what", ""),
                "min_height": min_clip_height,
                "credit": f"{work.upper()}{' (' + str(raw.get('year')) + ')' if raw.get('year') else ''}"}
        tries = [x for x in [sc.get("line"), sc.get("brand")] if x]
        for line in tries:
            try:
                rec = clipfind.resolve(HERE, key, cdef, [line], {}, heard, log=say)
            except clipfind.NotFound as e:
                say(f"clip '{key}' with line '{line}': not found ({'; '.join(e.tried)[:200]})")
                continue
            except Exception as e:  # noqa: BLE001
                say(f"clip '{key}': {e}")
                continue
            cdef["_find"] = line
            cdef["_rec"] = rec
            cdef["credit"] = (rec.get("title") or cdef["credit"])[:60].upper() + " · ARCHIVE.ORG" \
                if "archive.org" in (rec.get("page") or "") else cdef["credit"]
            clips[key] = cdef
            break
        if len(clips) >= shp["clips_max"]:
            break
    say(f"clips found: {', '.join(clips) or 'none'}")
    pins = [dict(v.get("_rec") or {}, name=k) for k, v in clips.items()]
    if pins:   # the render reuses these exact copies (no second search)
        clipfind.write_log(HERE, epd, "autopilot", pins, [])

    # 5. script, checked by the engine's gates, fixed up to twice
    res_path = os.path.join(HERE, "stories", f"{sid}.research.json")
    story_path = os.path.join(HERE, "stories", f"{sid}.json")
    research_out = {k: v for k, v in research.items()}
    research_out["scenes"] = [{"id": k, "clip": k, "what": v.get("scene", "")} for k, v in clips.items()]
    json.dump(research_out, open(res_path, "w"), indent=2, ensure_ascii=False)
    figs_txt = "\n".join(f"- {f['id']}: {f['brand']} {f['tag']} {f.get('display') or ''} [{f['status']}] {f.get('what', '')}"
                         for f in research["figures"])
    facts_txt = "\n".join(f"- {x['text']}" for x in research["facts"]) or "- (none)"
    photos_txt = ", ".join(f"{k} ({v['src'].rsplit('/', 1)[-1]})" for k, v in photos.items())
    clips_txt = ", ".join(f"{k} ({v.get('scene', '')})" for k, v in clips.items()) or "(none found: use photos)"
    fix = ""
    for attempt in range(3):
        plan, _, _ = ask_json(PLAN_PROMPT.format(topic=topic, verdict=research["verdict"], figures=figs_txt,
                                                 facts=facts_txt, dns=json.dumps(research["do_not_say"]),
                                                 photos=photos_txt, clips=clips_txt, fix=fix, **shp))
        story = build_story(plan, research, photos, clips, ep, sid)
        story["target_sec"] = [length[0], length[1]]
        story["min_clip_height"] = min_clip_height
        json.dump(story, open(story_path, "w"), indent=2, ensure_ascii=False)
        errors, warnings, secs = gate(story_path)
        if not errors:
            errors = claim_check(story, figs_txt, facts_txt)
        if not errors:
            say(f"script passes every check (attempt {attempt + 1}): {secs}s, {len(warnings)} warnings")
            break
        say(f"script attempt {attempt + 1} blocked: " + " | ".join(errors)[:600])
        fix = ("\nYOUR LAST PLAN WAS REJECTED BY THE FACT/VISUAL CHECKS. Fix exactly these problems:\n- "
               + "\n- ".join(errors))
    else:
        raise SystemExit("AUTOPILOT STOPPED: the script still breaks the checks after 3 tries:\n- " + "\n- ".join(errors))
    for p in (story_path, res_path):
        with open(p, "a") as f:
            f.write("\n")
    log = os.path.join(HERE, "stories", f"{sid}.autopilot-log.txt")
    open(log, "w").write("\n".join(LOG) + "\n")
    print(f"STORY={os.path.relpath(story_path, HERE)}")
    return story_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("topic")
    ap.add_argument("--episode", type=int)
    ap.add_argument("--length", default="30-40", help="target seconds, e.g. 45-60")
    ap.add_argument("--min-clip-height", type=int, default=320, help="sharpness floor for clips (picture lines)")
    a = ap.parse_args()
    lo, hi = (int(x) for x in re.findall(r"\d+", a.length)[:2])
    path = run(a.topic, a.episode, length=(lo, hi), min_clip_height=a.min_clip_height)
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a") as f:
            f.write(f"story={os.path.relpath(path, HERE)}\n")
    sys.exit(0)
