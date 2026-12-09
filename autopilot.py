"""
Autopilot: a topic in, a checked episode out. Free: Wikipedia finds the sources (the
articles it cites, opened live or from the Internet Archive), Google's Gemini free tier
only reads and writes (no paid search), and everything it extracts is checked by plain
code against the source page before the engine will use it.

    python3 autopilot.py "GoldenEye (1995) - BMW Z3, Omega, Aston Martin, Bollinger"
    python3 autopilot.py "<topic>" --episode 7

Needs GEMINI_API_KEY (free key from aistudio.google.com, stored as a GitHub secret).

Steps
  1. Research (Wikipedia's cited sources, trade press first, read by Gemini): per-brand figures tagged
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
FREE_LICENCES = ("public domain", "pd", "cc0", "cc by", "cc-by", "cc by-sa", "cc-by-sa")
LOG = []


def say(msg):
    LOG.append(msg)
    print(msg, flush=True)


# Free tier only. Google Search grounding is NOT free on Gemini 3 models, so the autopilot
# never asks Gemini to search: it finds the sources itself (Wikipedia's cited articles,
# fetched directly or from the Internet Archive) and only asks Gemini to read and write.
PREFER = {
    # "bulk": reading pages (many calls) -> the high-quota Flash-Lite models first
    "bulk": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite",
             "gemini-3.8-flash", "gemini-3.5-flash", "gemini-2.5-flash"],
    # "write": the script (few calls) -> the best Flash model, falling back to Flash-Lite
    "write": ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite",
              "gemini-3.1-flash-lite", "gemini-2.5-flash"],
}
MIN_GAP = 4.5          # seconds between calls to one model (free tier: ~15 a minute on Flash-Lite)
_last_call = {}
_dead = {}             # model -> why it can't be used today (daily quota spent / not free)
_available = None
_no_think_cfg = set()


def _key():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise SystemExit("AUTOPILOT STOPPED: no GEMINI_API_KEY. Add the free key from aistudio.google.com as a "
                         "GitHub secret named GEMINI_API_KEY (repo Settings > Secrets > Actions).")
    return key


def available_models():
    """The models this key can actually call (asked once, so renamed models never break the run)."""
    global _available
    if _available is None:
        names = set()
        url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200"
        try:
            req = urllib.request.Request(url, headers={"x-goog-api-key": _key()})
            with urllib.request.urlopen(req, timeout=30) as r:
                for m in json.loads(r.read()).get("models", []):
                    if "generateContent" in (m.get("supportedGenerationMethods") or []):
                        names.add(m["name"].split("/", 1)[-1])
        except Exception as e:  # noqa: BLE001
            say(f"couldn't list models ({e}); trying the usual names")
        _available = names
    return _available


def models_for(kind):
    pinned = os.environ.get("FM_GEMINI_MODEL")
    avail = available_models()
    order = ([pinned] if pinned else []) + PREFER[kind]
    if avail:
        order = [m for m in order if m in avail]
        if not order:   # none of the known names: newest flash-lite / flash this key offers
            order = sorted((m for m in avail if "flash" in m and "image" not in m and "tts" not in m
                            and "live" not in m), reverse=True)
    return [m for m in dict.fromkeys(order) if m not in _dead]


def _retry_delay(err):
    """Seconds Google asks us to wait, and whether the quota is a daily one (or zero)."""
    try:
        details = (json.loads(err).get("error") or {}).get("details") or []
    except ValueError:
        return 30.0, False
    wait, daily = 30.0, False
    for d in details:
        t = d.get("@type", "")
        if t.endswith("RetryInfo") and d.get("retryDelay"):
            try:
                wait = float(str(d["retryDelay"]).rstrip("s"))
            except ValueError:
                pass
        if t.endswith("QuotaFailure"):
            for v in d.get("violations") or []:
                qid = (v.get("quotaId") or "") + (v.get("quotaMetric") or "")
                if "PerDay" in qid or str(v.get("quotaValue", "")) == "0":
                    daily = True
    return wait, daily


def gemini(prompt, kind="bulk", temperature=0.3):
    """One call, paced to the free tier. On 429 it waits as long as Google says (never
    retrying straight into the limit); a spent daily quota moves on to the next model."""
    tried = []
    for model in models_for(kind):
        cfg = {"temperature": temperature}
        if model not in _no_think_cfg:   # short thinking: reading pages and fixing scripts don't need long
            cfg["thinkingConfig"] = ({"thinkingLevel": "low" if kind == "bulk" else "medium"}
                                     if model.startswith("gemini-3") else {"thinkingBudget": 1024})
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": cfg}
        for attempt in range(4):
            t0 = time.time()
            gap = MIN_GAP - (time.time() - _last_call.get(model, 0))
            if gap > 0:
                time.sleep(gap)
            _last_call[model] = time.time()
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": _key()})
            try:
                with urllib.request.urlopen(req, timeout=420) as r:
                    d = json.loads(r.read())
            except urllib.error.HTTPError as e:
                err = e.read().decode("utf-8", "replace")
                if e.code == 429:
                    wait, daily = _retry_delay(err)
                    if daily or wait > 600:
                        _dead[model] = "free daily quota used up (or not free for this key)"
                        tried.append(f"{model}: {_dead[model]}")
                        break
                    say(f"{model}: free-tier limit reached, waiting {wait + 2:.0f}s as Google asks")
                    time.sleep(wait + 2)
                    continue
                if e.code == 400 and "thinking" in err.lower() and model not in _no_think_cfg:
                    _no_think_cfg.add(model)   # this model doesn't take the setting: ask again without it
                    body["generationConfig"].pop("thinkingConfig", None)
                    continue
                if e.code in (500, 503):
                    say(f"{model}: busy (HTTP {e.code}), trying again in {15 * (attempt + 1)}s")
                    time.sleep(15 * (attempt + 1))
                    continue
                tried.append(f"{model}: HTTP {e.code} {err[:160]}")
                break   # 400/403/404: this model isn't usable, try the next
            except Exception as e:  # noqa: BLE001
                say(f"{model}: no answer after {time.time() - t0:.0f}s ({e}); trying again")
                tried.append(f"{model}: {e}")
                time.sleep(10)
                continue
            cand = (d.get("candidates") or [{}])[0]
            text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))
            if text:
                if time.time() - t0 > 90:
                    say(f"{model}: answered in {time.time() - t0:.0f}s")
                return text, [], model
            tried.append(f"{model}: empty answer ({cand.get('finishReason')})")
            break
    raise SystemExit("AUTOPILOT STOPPED: Gemini's free tier couldn't answer: " + "; ".join(tried[-4:]) +
                     ". If it says the daily quota is used up, it resets at midnight Pacific time.")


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


def ask_json(prompt, kind="bulk"):
    text, links, model = gemini(prompt, kind=kind)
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
SOURCE_TEXTS = []   # (url, text) of every source the research read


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
TRADE = ("variety.com", "adage.com", "campaignlive", "hollywoodreporter.com", "adweek.com", "bbc.", "nytimes.com",
         "latimes.com", "wsj.com", "theguardian.com", "guardian.co.uk", "telegraph.co.uk", "independent.co.uk", "ft.com",
         "reuters.com", "apnews.com", "guinnessworldrecords.com", "brandchannel", "marketingweek", "thedrum.com",
         "deadline.com", "screendaily.com", "boxofficemojo.com", "the-numbers.com", "cnn.com", "forbes.com",
         "bloomberg.com", "usatoday.com", "time.com", "economist.com", "businessinsider.com", "prnewswire.com")
KEYWORDS = re.compile(r"placement|product|brand|deal|partner|promot|tie-in|tie in|marketing|sponsor|paid|fee|"
                      r"million|billion|\$|£|€|sales|advert|commercial|record|guinness|campaign", re.I)

WIKI_TITLES_PROMPT = """TOPIC: {topic}
Name the exact English Wikipedia article titles most likely to describe the product placement, brand deals
and tie-in marketing for this topic: the work itself first, then up to 4 more (e.g. a marketing or
"product placement" article, the hero brands' articles). Return ONLY JSON:
If the topic is ONE BRAND across many films / shows / music videos (e.g. "Jaguar in movies"), set kind
"brand", work = the brand's name, year = null, and list the brand's article and its most famous on-screen
models' articles.
{{"work": "title of the film/show/song/game (or the brand)", "year": 2002, "kind": "film|tv|music video|game|brand",
 "aliases": ["other names a headline would use for it, incl. the franchise / hero name (e.g. 'James Bond', '007', 'Bond 20')"],
 "wikipedia": ["Exact Title", "..."]}}"""

EXTRACT_PROMPT = """You extract facts for a short documentary in the series "The Brand That Said No" (product
placement in movies, TV, music videos, games). TOPIC: {topic}
SOURCE PAGE: {url}
Read ONLY the page text below. Copy facts from it; never add anything from memory.
Find, for each brand placed in the work:
- CASH: a fee paid for the placement INSIDE someone else's film/show/video (or reports that none was paid /
  it's disputed). What a brand spends on its own commercial or airtime is PROMO, never CASH. A fee the page only
  says was "reportedly" / "said to have been" / "estimated" paid, or that the producers deny, is "disputed"
- PROMO: the brand's own marketing spend tied to the work
- VALUE: estimates of the exposure's worth
- SALES: sales / orders / demand change after the release
Also: records (e.g. "most product placements"), which brand turned the placement down or lost it, and
other short facts that tell the money story.
Return ONLY JSON:
{{"brands": [{{"name": "...", "product": "...", "on_screen": "..."}}],
 "figures": [{{"brand": "...", "tag": "CASH|PROMO|VALUE|SALES", "status": "confirmed|disputed|none",
              "value": 3000000, "display": "$3M", "what": "short label", "quote": "the sentence from the page,
              word for word, containing the number", "note": "why disputed, if it is"}}],
 "facts": [{{"text": "short fact in plain words", "quote": "sentence from the page, word for word"}}],
 "said_no": [{{"brand": "...", "what": "what they turned down / lost", "quote": "..."}}]}}
Only figures about THIS work and the brands placed in it (ignore other films/shows on the page).
SALES means a brand's own sales after the release; box-office grosses, auction / resale prices of screen
cars and episode counts are facts (with their numbers), not figures.
"said_no" only when the page says a brand refused, turned down or pulled out; being replaced is a fact.
Use empty lists when the page has nothing. Never round or convert numbers (value is the number as written:
"$3 million" -> 3000000, "45%" -> 45).

PAGE TEXT:
{text}"""

SYNTH_PROMPT = """TOPIC: {topic}
Below are facts and figures extracted from sources. Return ONLY JSON:
{{"verdict": "one sentence: who paid, who didn't, who said no (only from the items below)",
 "subject": "2-4 words naming the hero product, e.g. 'martini olive'",
 "brands": [{{"name": "...", "product": "the product as Wikipedia names it, e.g. 'Aston Martin Vanquish'",
             "wikipedia": "exact Wikipedia title for the product or brand", "handle": "@official_handle"}}],
 "do_not_say": ["popular claims about this topic that are false or unsupported"]}}
List the brands most important to the story first (max 12).

ITEMS:
{items}"""


def wiki_api(params):
    _, raw, _ = _get("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(dict(params, format="json")))
    return json.loads(raw)


def wiki_paragraphs(title):
    """Paragraphs of a Wikipedia article with the outside sources each one cites."""
    try:
        d = wiki_api({"action": "parse", "page": title, "prop": "text", "redirects": 1})
    except Exception as e:  # noqa: BLE001
        say(f"wikipedia '{title}': {e}")
        return None, []
    if "error" in d:
        return None, []
    page_title = d["parse"]["title"]
    h = d["parse"]["text"]["*"].replace("&#95;", "_")   # ids come with underscores escaped
    notes, note_text = {}, {}
    for m in re.finditer(r'<li\b[^>]*\bid="(cite_note-[^"]+)"[^>]*>(.*?)</li>', h, re.S):
        urls = re.findall(r'href="(https?://[^"]+)"', m.group(2))
        notes[m.group(1)] = [html.unescape(u) for u in urls if "wikipedia.org" not in u and "wikidata" not in u]
        t_ = html_to_text(m.group(2).encode()).strip()[:300]
        for u in notes[m.group(1)]:
            note_text[u] = t_   # the citation's own title ("Bond: licensed to sell", ...)
    i_ = h.find("cite_note-")
    if not notes and i_ >= 0:
        say("  (reference markup sample: " + re.sub(r"\s+", " ", h[max(0, i_ - 120):i_ + 220]) + ")")
    all_links = [(html.unescape(u), html_to_text(t.encode()).strip())
                 for u, t in re.findall(r'href="(https?://[^"]+)"[^>]*>(.*?)</a>', h, re.S)
                 if not re.search(r"wikipedia\.org|wikimedia|wikidata|mediawiki|doi\.org|worldcat|jstor|"
                                  r"books\.google|archive\.org/details/[^/]+$|#", u)]
    note_links = [u for v in notes.values() for u in v]
    say(f"  {title}: {len(notes)} references, {sum(1 for v in notes.values() if v)} with links, "
        f"{len(all_links)} outside links")
    paras = []
    for m in re.finditer(r"<(p|li)\b[^>]*>(.*?)</\1>", h, re.S):
        inner = m.group(2)
        cites = [html.unescape(c) for c in re.findall(r'href="[^"#]*#(cite_note-[^"]+)"', inner)]
        text = html_to_text(re.sub(r'<sup\b[^>]*class="[^"]*reference[^"]*"[^>]*>.*?</sup>', "", inner, flags=re.S).encode()).strip()
        urls = [u for c in cites for u in notes.get(c, [])]
        if len(text) > 60 and KEYWORDS.search(text):
            paras.append({"text": text, "urls": urls, "notes": {u: note_text.get(u, "") for u in urls}})
        elif len(text) > 60 and urls:   # kept for its citations only (a source about the work may sit here)
            paras.append({"text": text, "urls": urls, "notes": {u: note_text.get(u, "") for u in urls}, "cites_only": True})
    if paras and not any(p_["urls"] for p_ in paras):   # couldn't map citations: use the page's outside links
        paras[0]["urls"] = [u for u, _ in all_links] if not note_links else note_links
        paras[0]["_anchors"] = dict(all_links)
    return page_title, paras


def gather_sources(topic):
    """Wikipedia finds the sources; the sources themselves are what get read and checked."""
    meta, _, _ = ask_json(WIKI_TITLES_PROMPT.format(topic=topic))
    titles = [t for t in meta.get("wikipedia") or [] if isinstance(t, str)][:5]
    try:   # plus Wikipedia's own search, in case a title was off
        hits = wiki_api({"action": "query", "list": "search", "srlimit": 3,
                         "srsearch": f'"{meta.get("work") or topic}" product placement'})["query"]["search"]
        titles += [x["title"] for x in hits]
    except Exception:  # noqa: BLE001
        pass
    try:
        yr_ = int(meta.get("year") or 0) or None
    except (TypeError, ValueError):
        yr_ = None
    WORK.update(work=" ".join(_words(meta.get("work") or topic)), aliases=meta.get("aliases") or [], year=yr_)
    wiki_pages, picked = [], {}
    for n, t in enumerate(list(dict.fromkeys(titles))[:7]):
        real, paras = wiki_paragraphs(t)
        if not real or not paras:
            continue
        wurl = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(real.replace(" ", "_"))
        wiki_pages.append((wurl, "\n".join(p["text"] for p in paras
                                           if not p.get("cites_only") and (n == 0 or about_work(p["text"])))))
        WIKI_READ.add(real)
        for u, why in cited_about_work(paras, main=(n == 0)):
            picked[u] = max(picked.get(u, 0), why)
        say(f"wikipedia: {real}: {len(paras)} relevant paragraphs")
    return meta, wiki_pages, rank_sources(picked)[:22]


WORK = {"work": "", "aliases": [], "year": None}
WIKI_READ = set()


def about_work(text):
    """True when the text names the work (the whole title as a phrase, or an alias such as '007')."""
    t = " ".join(_words(text))
    w = WORK["work"]
    return bool(w) and (w in t or any(len(a_) > 2 and a_ in t for a_ in (" ".join(_words(x)) for x in WORK["aliases"])))


JUNK_SOURCES = re.compile(r"rottentomatoes|metacritic|imdb\.|blu-ray\.com|allmusic|cduniverse|soundtrack\.net|"
                          r"amazon\.|ebay\.|countingdown|discogs|letterboxd|screenocean|boxofficemojo|the-numbers|"
                          r"youtube\.com|twitter\.com|x\.com/|facebook\.com|instagram\.com", re.I)
MONEY_LABEL = re.compile(r"placement|brand|deal|partner|promot|tie-?in|marketing|sponsor|paid|pay|fee|million|"
                         r"billion|\$|£|sales|advert|commercial|licen|merchandis|business|money|cash|ads?\b", re.I)


def cited_about_work(paras, main=False):
    """(url, score) for sources a Wikipedia page cites about the work's money. Higher = read first:
    a money paragraph about the work cites it (+3), the citation's own title names the work (+2) or the
    franchise (+1), it's from the release years (+1), its title talks money/marketing (+2), the film's own page (+1)."""
    out = []
    yr = WORK.get("year")
    near = {str(y) for y in range(yr - 1, yr + 2)} if yr else set()
    for p_ in paras:
        anchors = p_.get("_anchors")
        money_para = not p_.get("cites_only") and (main or about_work(p_["text"]))
        for u in p_["urls"]:
            if JUNK_SOURCES.search(u):
                continue
            label = (p_.get("notes") or {}).get(u, "") or (anchors or {}).get(u, "")
            both = u.replace("_", " ").replace("-", " ") + " " + label
            named = bool(WORK["work"]) and WORK["work"] in " ".join(_words(both))
            franchise = not named and about_work(both)
            if not (named or franchise or (money_para and not anchors)):
                continue
            score = (3 if money_para and not anchors else 0) + (2 if named else 1 if franchise else 0) + \
                (1 if near & set(re.findall(r"(?:19|20)\d\d", both)) else 0) + \
                (2 if MONEY_LABEL.search(label or u) else 0) + (1 if main else 0)
            out.append((u, score))
    return out


def rank_sources(picked):
    """Sources named for the work first, then trade press; archive copies after their originals."""
    urls = [u for u in picked if not re.search(r"\.(jpg|png|gif|pdf)$", u, re.I)]
    urls.sort(key=lambda u: (-picked[u], 0 if any(t in u for t in TRADE) else 1, "archive.org" in u))
    return urls


def excerpt(text, limit=24000):
    """The parts of a long page that talk about money and brands (keeps each call small)."""
    if len(text) <= limit:
        return text
    spans = []
    for m in KEYWORDS.finditer(text):
        a, b = max(0, m.start() - 700), min(len(text), m.end() + 700)
        if spans and a <= spans[-1][1]:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    out, n = [], 0
    for a, b in spans:
        out.append(text[a:b])
        n += b - a
        if n > limit:
            break
    return "\n...\n".join(out)[:limit] or text[:limit]


def research_topic(topic):
    """Read the sources (no searching by Gemini) and return the raw research to be checked."""
    meta, wiki_pages, urls = gather_sources(topic)
    seeds = []
    for name in dict.fromkeys([slug(meta.get("work") or topic, 40), slug(topic, 40),
                               slug((meta.get("work") or topic).split()[0], 40)]):
        f_ = os.path.join(HERE, "seeds", f"{name}.txt")
        if os.path.exists(f_):
            seeds += [ln.strip() for ln in open(f_) if ln.strip().startswith("http")]
    if seeds:
        say(f"seed sources: {len(seeds)} (seeds/*.txt), read and checked like the rest")
        urls = list(dict.fromkeys(seeds + urls))[:max(22, len(seeds) + 10)]
    raw = {"title_of_work": meta.get("work") or topic, "year": meta.get("year"), "kind": meta.get("kind"),
           "aliases": meta.get("aliases") or [],
           "brands": [], "figures": [], "facts": [], "said_no": [], "could_not_verify": []}
    pages = []
    for u in urls:
        text, used = page_text(u)
        if len(text) >= 800:
            pages.append((u, text))
        else:
            raw["could_not_verify"].append({"claim": f"source wouldn't open: {u}", "tried": u})
    SOURCE_TEXTS[:] = pages + wiki_pages
    say(f"sources: {len(pages)} of {len(urls)} cited pages opened (live or Internet Archive copy)")
    extract_into(raw, pages + wiki_pages, topic)
    items = [f"- {f.get('brand')} {f.get('tag')} {f.get('display')} [{f.get('status')}] {f.get('what', '')}"
             for f in raw["figures"]] + [f"- {x.get('text')}" for x in raw["facts"]] + \
        [f"- said no: {x.get('brand')}: {x.get('what')}" for x in raw["said_no"]] + \
        [f"- brand seen: {b.get('name')} ({b.get('product', '')})" for b in raw["brands"]]
    syn, _, _ = ask_json(SYNTH_PROMPT.format(topic=topic, items="\n".join(dict.fromkeys(items))[:30000]))
    raw["verdict"] = syn.get("verdict", "")
    raw["subject"] = syn.get("subject", "")
    raw["do_not_say"] = syn.get("do_not_say") or []
    raw["brands"] = syn.get("brands") or raw["brands"]
    return raw


def extract_into(raw, pages, topic):
    """Ask Gemini to copy the figures/facts out of each page (checked word for word later)."""
    for url, text in pages:
        try:
            got, _, model = ask_json(EXTRACT_PROMPT.format(topic=topic, url=url, text=excerpt(text)))
        except SystemExit:
            raise
        except Exception as e:  # noqa: BLE001
            say(f"couldn't read {url}: {e}")
            continue
        for k in ("figures", "facts", "said_no"):
            for x in got.get(k) or []:
                if isinstance(x, dict):
                    x["source_url"] = url
                    raw.setdefault(k, []).append(x)
        raw.setdefault("brands", [])
        raw["brands"] += [b for b in got.get("brands") or [] if isinstance(b, dict) and b.get("name")]
        say(f"read {url[:90]}: {len(got.get('figures') or [])} figures, {len(got.get('facts') or [])} facts")


def match_brand(name, brands):
    """'Ford Motor Co.' -> 'Ford' so a figure lands on the brand's own segment."""
    bn = str(name or "").lower().strip()
    for b in brands:
        k = b["name"].lower()
        if k == bn or bn.startswith(k + " ") or bn.startswith(k + "'"):
            return b["name"]
    return name


def brand_money_pass(brands, research, topic, work, per_brand=3, total=14):
    """Second research pass, per brand: the brand's (and its product's) Wikipedia pages, plus Wikipedia's search
    for pages naming both the work and the brand. Sources those pages cite about the work are read and every
    number is checked on its page, same as the first pass. Finds e.g. 'Ford reportedly paid $35 million'."""
    already = {u for u, _ in SOURCE_TEXTS}
    chosen = []
    for b in brands:
        if any(f["brand"] == b["name"] and f.get("status") in ("confirmed", "disputed") for f in research["figures"]):
            continue
        titles = [b.get("wikipedia") or "", b.get("product") or "", b["name"]]
        try:
            wt_ = re.sub(r"\(\d{4}\)", "", b.get("work") or "").strip()
            q_ = f'"{wt_}" {b["brand"]}' if wt_ else f'"{work}" {b["name"]}'
            hits = wiki_api({"action": "query", "list": "search", "srlimit": 3,
                             "srsearch": q_})["query"]["search"]
            titles += [x["title"] for x in hits]
        except Exception:  # noqa: BLE001
            pass
        picked = {}
        for t in list(dict.fromkeys(t_ for t_ in titles if t_))[:5]:
            real, paras = wiki_paragraphs(t)
            if not real or not paras:
                continue
            for u, why in cited_about_work(paras):
                if u not in already:
                    picked[u] = max(picked.get(u, 0), why)
            if real not in WIKI_READ:
                WIKI_READ.add(real)
                txt = "\n".join(p_["text"] for p_ in paras if not p_.get("cites_only") and about_work(p_["text"]))
                if txt:
                    SOURCE_TEXTS.append(("https://en.wikipedia.org/wiki/" + urllib.parse.quote(real.replace(" ", "_")), txt))
        for u in rank_sources(picked)[:per_brand]:
            if u not in chosen and u not in already:
                chosen.append(u)
        say(f"{b['name']}: {len(picked)} more sources about the work")
    pages = []
    for u in chosen[:total]:
        text, used = page_text(u)
        if len(text) >= 800:
            pages.append((u, text))
    SOURCE_TEXTS.extend(pages)
    raw = {"figures": [], "facts": [], "said_no": []}
    extract_into(raw, pages, topic)
    for f in raw["figures"]:
        f["brand"] = match_brand(f.get("brand", ""), brands)
    more, report = verify_research(raw, topic, [])
    for line in report:
        say("  " + line)
    for f in more["figures"]:
        if f["status"] == "none":
            continue
        if any(g["brand"] == f["brand"] and g["tag"] == f["tag"] and g.get("value") and rs._close(g["value"], f["value"])
               for g in research["figures"]):
            continue
        research["figures"] = [g for g in research["figures"]
                               if not (g["brand"] == f["brand"] and g["tag"] == f["tag"] and g["status"] == "none")]
        while any(g["id"] == f["id"] for g in research["figures"]):
            f["id"] += "-2"
        research["figures"].append(f)
    research["facts"] += [x for x in more["facts"] if x["text"] not in {y["text"] for y in research["facts"]}]
    research["could_not_verify"] += more["could_not_verify"]
    say(f"brand pass: read {len(pages)} more sources; figures now: " +
        ", ".join(f"{f['brand']} {f['tag']} {f.get('display', '')}" for f in research["figures"] if f["status"] != "none"))


DEAL_WORDS = re.compile(r"\b(pa(?:y|id|ys|ying)|fees?|deals?|spen[dt]|spending|invest\w*|promot\w*|campaigns?|tie-?ins?|"
                        r"placements?|marketing|advertis\w*|sponsor\w*|worth|exposure|licen[cs]\w*|rights|partners?|"
                        r"commercials?|official)\b", re.I)
WORK_WORDS = re.compile(r"\b(film|movie|picture|release[ds]?|premiere|cinemas?|box office|screen)\b", re.I)


def _near_quote(quote, text, span=600):
    """The page text around the quote (to see what the sentence is about)."""
    if not text or not quote:
        return ""
    w = _words(quote)[:6]
    m = re.search(r"\W+".join(re.escape(x) for x in w), text, re.I) if w else None
    if not m:
        return ""
    return text[max(0, m.start() - span): m.end() + span + len(quote)]


def src_guess(f):
    return f.get("source_url") or ""


def off_topic(f, tag):
    """Why a figure isn't about this work's placements (None when it is). Stops e.g. a company's sale price,
    a yearly loss or a suit's shop price from being shown as a placement fee."""
    q = f.get("quote") or ""
    page = next((t for u, t in SOURCE_TEXTS if u == f.get("source_url")), "")
    ctx = q + " " + _near_quote(q, page)
    if tag in ("CASH", "PROMO", "VALUE"):
        if not DEAL_WORDS.search(q):
            return "the sentence isn't about paying for or promoting a placement"
        if not (about_work(ctx) or WORK_WORDS.search(q)):
            return "the sentence isn't about this work"
    if tag == "VALUE" and not re.search(r"\b(worth|value[ds]?|exposure|equivalent|estimat\w*|media value|"
                                        r"impressions?)\b", q, re.I):
        return "a VALUE figure must be what the exposure was worth"
    if tag == "SALES" and re.search(r"\b(auction\w*|sold for|sale price|bids?|hammer|resale|price[ds]?|"
                                    r"starting at|costs?|msrp)\b", q, re.I):
        return "one car's sale price is a fact, not a sales figure"
    if tag == "SALES" and not re.search(r"\b(sales?|sold|sell\w*|orders?|units|registrations|deliveries|demand|"
                                        r"revenue|bookings|market share)\b", q, re.I):
        return "it isn't a sales number (views, followers and web traffic aren't sales)"
    if tag == "SALES" and not (about_work(q) or WORK_WORDS.search(q)):
        return "the sales figure isn't tied to the work in its own sentence"
    return None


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
        # the sentence itself must be about this brand (stops a total being credited to one brand)
        bwords = [w for w in _words(brand) if len(w) > 2 and w not in ("the", "and", "inc", "ltd", "company")]
        qwords = set(_words(f.get("quote", "")))
        named = bool(bwords) and (all(w in qwords for w in bwords[:2]) or
                                  re.sub(r"[^a-z]", "", brand.lower()) in re.sub(r"[^a-z]", "", (f.get("quote") or "").lower()))
        if not named:
            cnv.append({"claim": f"{brand}: {f.get('display') or value} ({tag.lower()})", "number": str(f.get("display") or value),
                        "tried": "the source sentence doesn't name this brand"})
            report.append(f"left out (sentence doesn't name {brand}): {f.get('display')} {tag}")
            continue
        if tag == "CASH" and re.search(r"\b(commercials?|ads?|adverts?|airtime|air time|spots?|super bowl|campaign)\b",
                                       f.get("quote") or "", re.I) and not re.search(
                r"\b(placement|to appear|appear(?:s|ed)? in|in the (?:film|movie|show|series|video))\b", f.get("quote") or "", re.I):
            tag = "PROMO"   # the cost of the brand's own ad / airtime is its own spend, not a placement fee
            f["tag"] = "PROMO"
        why_not = off_topic(f, tag)
        if why_not:
            cnv.append({"claim": f"{brand}: {f.get('display') or value} ({tag.lower()})", "number": str(f.get("display") or value),
                        "tried": why_not})
            report.append(f"left out ({why_not}): {brand} {tag} {f.get('display')} - {f.get('what', '')}")
            continue
        src = None if "wikipedia.org" in (f.get("source_url") or "") else check(f, value)
        if not src:
            cnv.append({"claim": f"{brand}: {f.get('display') or value} ({tag.lower()})",
                        "number": str(f.get("display") or value),
                        "tried": f.get("source_url") or "no source given"})
            report.append(f"not checkable, left out: {brand} {tag} {f.get('display')} ({f.get('source_url')})")
            continue
        # the same amount written in two currencies on one page ("$70m (£44m)"): keep the dollar one
        def cur(x):
            d_ = str(x.get("display") or "").strip()
            return "£" if d_.startswith("£") else "€" if d_.startswith("€") else "$" if d_.startswith("$") else ""
        twin = next((g for g in figures if g["brand"] == brand and g["tag"] == tag and g.get("source") == src
                     and g.get("value") and {cur(g), cur(f)} in ({"$", "£"}, {"$", "€"})
                     and 1.05 <= max(g["value"], value) / max(1e-9, min(g["value"], value)) <= 1.9), None)
        if twin:
            if cur(f) == "$":
                figures.remove(twin)
            else:
                report.append(f"same amount in another currency, kept once: {brand} {tag} {f.get('display')}")
                continue
        what_w = {w for w in _words(f.get("what") or "") if len(w) > 3}
        dup = next((g for g in figures if g["tag"] == tag and g.get("value") and rs._close(g["value"], value)
                    and (g["brand"] == brand or set(_words(g["brand"])) & set(_words(brand)))
                    and (g.get("source") == src_guess(f) or not what_w
                         or what_w & {w for w in _words(g.get("what") or "") if len(w) > 3})), None)
        if dup:
            dup.setdefault("also", []).append(src)
            report.append(f"same figure again (kept once): {brand} {tag} {f.get('display')} <- {src}")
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
    for name in [n for n in names if not re.search(r"logo|wordmark|icon|\.svg$|emblem|flag", n, re.I)][:5]:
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
# ------------------------------------------------------------------ clips: real lines from real sources
def clip_pool(work, aliases, brands, ep, min_h, max_sources=4, kind="film"):
    """Find the work's trailers, TV spots and tie-in ads on the Internet Archive, keep the sharp ones
    with sound, listen to them, and return their spoken lines with times. The script can only pick
    from these, so every clip it chooses exists."""
    import engine
    names = [work] + [a for a in aliases if a and len(a) > 2][:2]
    queries = [f"{work} trailer", work, f"{work} tv spot", f"{work} featurette"]
    for b in brands[:6]:
        for n in names[:2]:
            queries.append(f"{b} {n}")
    want = [" ".join(_words(n)) for n in names]
    seen, cands = set(), []
    # exact-title searches first (reliable), then the looser ones
    plan_q = [(n, True) for n in names] + [(q, False) for q in queries]
    for q, exact in plan_q:
        try:
            hits = clipfind.ia_search(q, title_only=exact)
        except Exception:  # noqa: BLE001
            continue
        for score, ident, title, cols in hits[:20 if exact else 10]:
            t = " ".join(_words(title))
            if ident in seen or not any(w and w in t for w in want):
                continue
            # the work's own promo material only: trailers, TV spots, featurettes, tie-in ads
            promo = any(c.startswith("movie_trailers") for c in cols) or \
                re.search(r"\b(trailer|teaser|tv spot|featurette|commercial|advert|ad|promo|clip|scene)\b", t)
            if kind == "film" and re.search(r"\b(promo only|music video|official video|lyrics?|remix|"
                                            r"karaoke|cover|live at|concert)\b", t):
                continue
            game = re.search(r"\b(legends|gameplay|walkthrough|playstation|xbox|wii|ps[2-5]|gta|mod|nintendo|"
                             r"let s play|speedrun|review)\b", t) or \
                any(re.search(r"g4video|computersandtech|gtasdb|gaming|game", c, re.I) for c in cols) or \
                ident.startswith(("gtasdb", "g4tv"))
            if not promo or (game and kind != "game"):
                continue
            seen.add(ident)
            cands.append((score, ident, title, cols))
    say(f"clip sources to check: {len(cands)}")
    pool = []
    for score, ident, title, cols in cands[:14]:
        try:
            md, vids, info = clipfind._ia_files(ident)
        except Exception:  # noqa: BLE001
            continue
        vids = [v for v in vids if 8 <= (v["length"] or 60) <= clipfind.MAX_SOURCE_SEC and v["size"] <= clipfind.MAX_BYTES]
        if not vids:
            continue
        best = max(vids, key=lambda v: v["size"] / max(1.0, v["length"] or 60.0))
        pool.append((score, best["size"] / max(1.0, best["length"] or 60.0), ident, title, cols, best, info))
    pool.sort(key=lambda x: (-round(x[0]), -x[1]))
    sources = []
    for score, rate, ident, title, cols, best, info in pool:
        if len(sources) >= max_sources:
            break
        key = f"src{len(sources) + 1}"
        rel = f"clips/{ep}/{key}.mp4"
        dest = os.path.join(HERE, rel)
        try:
            clipfind.download(best["url"], dest)
        except Exception as e:  # noqa: BLE001
            say(f"clip source {ident}: download failed ({e})")
            continue
        dur, has_v, has_a = clipfind._probe(dest)
        h = engine.content_crop(dest, min(10, dur / 3), 6)[3]
        if not has_a or h < min_h:
            say(f"clip source {title[:50]}: skipped ({'no sound' if not has_a else f'only {h} lines of picture'})")
            os.remove(dest)
            continue
        words = engine.transcript_words(dest)
        lines, cur = [], []
        for w in words:   # sentences: split on punctuation or a pause
            ends = cur and cur[-1]["w"].endswith((".", "?", "!")) and \
                cur[-1]["w"].lower().rstrip(".") not in ("mr", "mrs", "ms", "dr", "st", "no")
            if cur and (w["s"] - cur[-1]["e"] > 0.7 or ends):
                lines.append(cur)
                cur = []
            cur.append(w)
        if cur:
            lines.append(cur)
        segs = []
        for ln in lines:
            text = " ".join(x["w"] for x in ln).strip()
            if len(_words(text)) >= 3 and 0.8 <= ln[-1]["e"] - ln[0]["s"] <= 7.5:
                segs.append({"id": f"{key}-{len(segs) + 1}", "start": ln[0]["s"], "end": ln[-1]["e"], "text": text})
        if not segs:
            os.remove(dest)
            continue
        official = any(c in ("movie_trailers", "movie_trailers_unsorted") for c in cols) or \
            bool(re.search(r"trailer|tv spot|official|featurette|commercial", title, re.I))
        sources.append({"key": key, "src": rel, "title": title, "page": f"https://archive.org/details/{ident}",
                        "download_url": best["url"], "official": official, "height": h, "segments": segs,
                        "credit": f"{title[:44].upper()} · ARCHIVE.ORG"})
        say(f"clip source {key}: {title[:60]} ({h} lines, {len(segs)} lines of dialogue) <- archive.org/details/{ident}")
    return sources


PLAN_PROMPT = """Write the script plan for a 30-40 second vertical short in the series "THE BRAND THAT SAID NO"
(faceless, punchy, viral; the hook is a surprising money twist; ends looping back to the start).
TOPIC: {topic}

You may ONLY use these checked facts and figures. Do not state anything else as fact.
FIGURES (refer to them by id; never type a number yourself unless it appears in a fact below):
{figures}
FACTS:
{facts}
DO NOT SAY: {dns}

PHOTOS you can show (by key): {photos}
REAL CLIPS you can use (each id is one spoken line in an official trailer / TV spot / ad; the shot plays
with its own sound, no narration over it; you may NOT claim what is on screen in a clip):
{clips}

Beat types:
- {{"type":"photo","photo":"<key>","headline":["2-4 WORDS","2-4 WORDS"],"say":"<=14 words"}}  (use for the hook)
- {{"type":"clip","clip":"<clip id, e.g. src1-3>"}}  (a real moment; each id once; ids from the same source
  must not be next to each other; put a spoken beat before AND after every clip)
- {{"type":"money","figure":"<figure id, confirmed only>","photo":"<key>","say":"..."}}
- {{"type":"bars","mode":"paid","say":"..."}}   (who paid what: fees, and 'no documented fee' notes)
- {{"type":"bars","mode":"growth","say":"..."}} (only if there are SALES figures)
- {{"type":"statement","photo":"<key>","big":["3-4 WORDS","3-4 WORDS"],"say":"..."}}
The finished video must run {tmin}-{tmax} seconds: use {clips_max} clips at most (each plays about 6 seconds;
use every clip listed if it fits) and about {w_lo}-{w_hi} spoken words in total, in {b_lo}-{b_hi} beats (not
counting the end card). Short sentences, numbers
written as words in "say" (e.g. "three million dollars"). Never say a brand "paid" anything unless a
confirmed CASH figure says so. Disputed numbers can only be called disputed.
STYLE: the first sentence is the hook: under 10 words, a surprising money twist. Each spoken beat 1-2 short
sentences (under 4 seconds). Plain, punchy, natural; no trailing "...". Every bars/money beat's words must
match what the chart shows.
WORDING RULES (the checks reject anything else):
- A brand whose CASH figure is [none]: say "no fee on record". Never "zero", "$0", "nothing", "free", "for free".
- Call something a record only if a FACT above calls that exact thing a record.
- Don't add explanations, motives or "never disclosed"-type claims that aren't in the facts.
- Each sentence should be traceable to one figure or fact above.
- Say numbers in words, whole numbers only (no "point five"); years like "nineteen ninety-five".

Return ONLY JSON:
{{"title": "<=60 chars, hooky, with the work and brand", "share_line": "one line", "description":
"2-3 plain sentences (no hashtags)", "pinned_comment": "a question to drive comments",
"brand_handle": "@<main brand's official handle>", "next": "NEXT: <idea> · FOLLOW", "beats": [ ... ]}}
{fix}"""


def build_story(plan, research, photos, clips, ep, sid):
    beats = []
    segs = {sg["id"]: (k, sg) for k, v in clips.items() for sg in v.get("_segments", [])}
    used_segs = set()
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
        elif t == "clip" and b.get("clip") in segs:
            src_key, seg = segs[b["clip"]]
            if b["clip"] in used_segs:
                continue
            used_segs.add(b["clip"])
            start = max(0.0, seg["start"] - 0.25)
            dur = min(8.0, max(4.0, seg["end"] - seg["start"] + 1.0))
            beats.append({"visual": "clip", "clip": src_key, "start": round(start, 2), "dur": round(dur, 2)})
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


SELLOUT = re.compile(r"\b(sell[- ]?outs?|selling out|sold out|sells out|cash[- ]grabs?|shill\w*|greed\w*|"
                     r"bought and paid for|money[- ]grab)\b", re.I)


def style_problems(story, research=None):
    """Cheap checks before the full one: no unfinished lines, no repeated sentences, a short hook."""
    out, seen = [], {}
    says = [(i, b.get("say", "")) for i, b in enumerate(story["beats"], 1) if b.get("visual") != "endcard"]
    # house rule: placement is smart money that funds films, never "selling out" (in our own words anywhere)
    ours = [("title", story.get("title", "")), ("description", story.get("description", "")),
            ("pinned comment", story.get("pinned_comment", "")), ("share line", story.get("share_line", ""))] + \
        [(f"beat {i}", " ".join(str(x) for x in [b.get("say", ""), b.get("product", ""), b.get("headline", "")]
                                if isinstance(x, str)) + " " + " ".join(b.get("headline") or [] if isinstance(b.get("headline"), list) else []))
         for i, b in enumerate(story["beats"], 1)]
    for where, txt in ours:
        m = SELLOUT.search(txt or "")
        if m:
            out.append(f'{where}: "{m.group(0)}" breaks the house rule. Placement is smart money that funds films; '
                       f'never call it selling out. Say what the brands paid or did instead.')
    for i, t in says:
        if re.search(r"(\.\.\.|…)\s*$", t) or re.search(r"\b(where|while|and|but|because|after|before)\W*$", t.strip(), re.I):
            out.append(f'beat {i}: "{t}" is unfinished. End it as a full sentence.')
        for sent in re.split(r"(?<=[.!?])\s+", t):
            key = " ".join(_words(sent))
            if len(key.split()) >= 6 and "no fee on record" not in key:   # that phrase has its own limit
                for k2, j in seen.items():
                    if difflib.SequenceMatcher(None, key, k2).ratio() > 0.8:
                        out.append(f'beat {i} repeats beat {j} ("{sent}"). Say each thing once.')
                        break
                seen[key] = i
    figs = {f["id"]: f for f in (research or {}).get("figures") or []}
    for i, b in enumerate(story["beats"], 1):
        f = figs.get(b.get("figure")) if b.get("visual") == "money" else None
        if f and f.get("value") is not None:
            nums = [v for _, v in rs.extract_numbers(b.get("say", ""))]
            if nums and not any(rs._close(v, f["value"]) for v in nums):
                out.append(f'beat {i}: the screen shows {f.get("display")} ({f.get("what", "")}) but the line says a '
                           f'different number. Say {f.get("display")} or no number.')
    if says and len(_words(re.split(r"(?<=[.!?])\s+", says[0][1])[0])) > 10:
        out.append("the hook (first sentence) is too long: 10 words or fewer.")
    allsay = " ".join(t for _, t in says).lower()
    m = re.search(r"\b(paying no|paid no|pays no|no cash fee|without (?:a|any|paying)[\w ]{0,12}fee|"
                  r"didn'?t pay|did not pay|never paid|for free|free of charge|paid nothing|zero dollars|"
                  r"at no cost|no money changed)\b", allsay)
    sourced_zero = any(f.get("tag") == "CASH" and f.get("status") == "confirmed" and f.get("value") == 0
                       for f in (research or {}).get("figures") or []) or any(
        re.search(r"\b(did not pay|didn'?t pay|never paid|not pay for|paid nothing|no money)\b", x.get("text", ""), re.I)
        for x in (research or {}).get("facts") or [])
    if m and not sourced_zero:
        out.append(f'"{m.group(0)}" claims they paid nothing. The sources only show no fee ON RECORD: '
                   f'say "no fee on record", or just describe the moment.')
    keys = [" ".join(_words(t)[:5]) for _, t in says if len(_words(t)) >= 5]
    for k_ in set(keys):
        if keys.count(k_) > 1:
            out.append(f'two lines start with the same five words ("{k_}"): don\'t restate the hook or a line.')
    m = re.search(r"\b(with|bringing|carrying|having|and|while|for) no fee on record\b", allsay)
    if m:
        out.append(f'"{m.group(0)}" reads badly. Make it its own short sentence: "No fee on record." '
                   f'(or leave it out: the card shows it)')
    if re.search(r"\b(acts as|serves as|plays the role of)\b", allsay):
        out.append('"acts as" / "serves as" is stiff: say what happens ("Jinx drives a coral Thunderbird").')
    for i, b in enumerate(story["beats"], 1):   # a reported fee is always said with its hedge
        if b.get("status_kind") == "disputed" and re.search(r"\bpaid\b", b.get("say", ""), re.I) and \
                not rs.HEDGE.search(b.get("say", "")):
            out.append(f'beat {i}: the fee is only reported: say "reportedly paid" (never just "paid").')
    for i, b in enumerate(story["beats"], 1):
        if b.get("_no_line"):
            out.append(f'beat {i}: no line was written for "{b.get("brand_name")}". Write one for every item, '
                       f'using its exact name in "item".')
    for i, b in enumerate(story["beats"], 1):   # each brand's own line says the brand's name out loud
        if b.get("visual") == "brand" and b.get("seq"):
            bw = [w for w in _words(b.get("brand_name", "")) if w not in ("champagne", "the", "a", "an")]
            sw = _words(b.get("say", ""))
            also = [w for w in _words(b.get("also_name", "")) if len(w) > 2]
            if bw and not any(w in sw for w in bw[:2]) and not (also and all(w in sw for w in also)):
                out.append(f'beat {i}: the {b.get("brand_name")} line never says "{b.get("brand_name")}". Name the brand.')
    m = re.search(r"\b(key tool|(?:a |the )?staple (?:of|in)|its presence|cultural (?:impact|icon)|lasting (?:impact|legacy)|in the spotlight|reach new (?:drivers|audiences|fans)|connects? with (?:audiences|fans)|part of his (?:lifestyle|arsenal|kit)|plays? (?:a|an) (?:key |big )?role|"
                  r"during the (?:mission|action|film)|through(?:out)? the (?:film|movie)|it engages in|"
                  r"historical arrangement|has long been|is a classic choice|adds? to the (?:style|glamour))\b", allsay)
    if m:
        out.append(f'"{m.group(0)}" is filler. Swap it for a real detail from the facts, or end the line earlier.')
    hook_nums = {v for _, v in rs.extract_numbers(says[0][1])} if says else set()
    for i, b in enumerate(story["beats"], 1):
        if b.get("visual") == "bars" and any(rs._close(v, h) for _, v in rs.extract_numbers(b.get("say", ""))
                                             for h in hook_nums):
            out.append(f"beat {i}: the chart line repeats the hook's number. Introduce the chart instead "
                       f"(e.g. \"So who actually paid?\").")
    if allsay.count("no fee on record") > 2:
        out.append('"no fee on record" is said more than twice: the card shows it; lead with the moment instead.')
    if re.search(r"\b(features|is featured|are featured)\b", allsay):
        out.append('don\'t use "features" / "is featured": say what the product does on screen.')
    starts = [" ".join(_words(t)[:2]) for _, t in says if t]
    dup = {x for x in starts if starts.count(x) > 2 and x}
    if dup:
        out.append(f"several lines start the same way ({', '.join(sorted(dup))}): vary them.")
    return out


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
        out, _, _ = ask_json(CLAIM_PROMPT.format(figures=figs_txt, facts=facts_txt, script="\n".join(lines)), kind="write")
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
    raw = research_topic(topic)
    links = []
    say(f"research: {len(raw.get('figures') or [])} figures, {len(raw.get('facts') or [])} facts found in the sources")
    # 2. source check
    research, report = verify_research(raw, topic, links)
    for line in report:
        say("  " + line)
    # the one-line verdict is Gemini's summary, so it may only carry numbers that were checked
    checked_vals = [f["value"] for f in research["figures"] if f.get("status") == "confirmed" and f.get("value")] + \
        [v for x in research["facts"] for _, v in rs.extract_numbers(x["text"])]
    if any(not any(rs._close(v, c) for c in checked_vals) for _, v in rs.extract_numbers(research["verdict"])) or \
            re.search(r"said no|turned down|refused", research["verdict"], re.I) and \
            not any(x.get("kind") == "said_no" for x in research["facts"]):
        say(f"verdict dropped (not fully backed by checked items): {research['verdict']}")
        research["verdict"] = ""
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

    # 4. clips: real lines from the work's trailers, TV spots and tie-in ads
    brand_names = [b.get("name", "") for b in research["brands"] if b.get("name")]
    sources = clip_pool(raw.get("title_of_work") or topic, raw.get("aliases") or [], brand_names, epd,
                        min_clip_height, max_sources=shp["clips_max"] + 1, kind=(raw.get("kind") or "film"))
    clips = {}
    for src in sources:
        clips[src["key"]] = {"src": src["src"], "official": src["official"], "credit": src["credit"],
                             "url": src["download_url"], "scene": src["title"], "_segments": src["segments"],
                             "_rec": {"via": "archive.org (autopilot clip pool)", "page": src["page"],
                                      "download_url": src["download_url"], "title": src["title"],
                                      "official": src["official"], "height": src["height"]}}
    say(f"clips: {len(sources)} sources, {sum(len(x['segments']) for x in sources)} usable lines")
    pins = [dict(v["_rec"], name=k, src=v["src"]) for k, v in clips.items()]
    if pins:   # the render reuses these exact copies (no second search)
        clipfind.write_log(HERE, epd, "autopilot", pins, [])

    # 5. script, checked by the engine's gates, fixed up to twice
    if mode == "brand":
        def about_item(b, text):
            t = " ".join(_words(text))
            return " ".join(_words(b["name"])) in t or " ".join(_words(re.sub(r"\(\d{4}\)", "", b["work"]))) in t
        brands_txt = "\n".join(
            f"- {b['name']} ({b.get('kind')}, {b.get('year')}; {b['work']}; product: {b['product']}; "
            + (f"checked: {b['checked']}" if b.get("checked") else "has a clip; describe only what's on screen")
            + ") - facts: " + "; ".join(x["text"] for x in research["facts"] if about_item(b, x["text"]))[:500]
            for b in brands)
    res_path = os.path.join(HERE, "stories", f"{sid}.research.json")
    story_path = os.path.join(HERE, "stories", f"{sid}.json")
    research_out = {k: v for k, v in research.items()}
    research_out["scenes"] = [{"id": k, "clip": k, "what": v.get("scene", ""), "page": v["_rec"]["page"]}
                              for k, v in clips.items()]
    json.dump(research_out, open(res_path, "w"), indent=2, ensure_ascii=False)
    figs_txt = "\n".join(f"- {f['id']}: {f['brand']} {f['tag']} {f.get('display') or ''} [{f['status']}] {f.get('what', '')}"
                         for f in research["figures"])
    facts_txt = "\n".join(f"- {x['text']}" for x in research["facts"]) or "- (none)"
    photos_txt = ", ".join(f"{k} ({v['src'].rsplit('/', 1)[-1]})" for k, v in photos.items())
    clips_txt = "\n".join(f"- {sg['id']} [{v['scene'][:40]}] \"{sg['text']}\"" for k, v in clips.items()
                          for sg in v["_segments"][:25]) or "(none found: use photos only)"
    hero = hero_figure(research)
    hero_txt = (f"The screen shows {hero['display']} ({hero['brand']}: {hero.get('what', '')}) as it starts: "
                f"say THAT number, in words, and what it was for." if hero else
                "The most surprising checked fact or twist (no number unless it's in the figures).")
    fix, problems = "", []
    for attempt in range(5):
        plan, _, _ = ask_json(kind="write", prompt=PLAN_PROMPT.format(topic=topic, verdict=research["verdict"], figures=figs_txt,
                                                 facts=facts_txt, dns=json.dumps(research["do_not_say"]),
                                                 photos=photos_txt, clips=clips_txt, fix=fix, **shp))
        story = build_story(plan, research, photos, clips, ep, sid)
        story["target_sec"] = [length[0], length[1]]
        story["min_clip_height"] = min_clip_height
        json.dump(story, open(story_path, "w"), indent=2, ensure_ascii=False)
        errors = style_problems(story)
        warnings, secs = [], None
        if not errors:
            errors, warnings, secs = gate(story_path)
        if not errors:
            errors = claim_check(story, figs_txt, facts_txt)
        if not errors:
            say(f"script passes every check (attempt {attempt + 1}): {secs}s, {len(warnings)} warnings")
            break
        say(f"script attempt {attempt + 1} blocked: " + " | ".join(errors)[:600])
        problems += [e for e in errors if e not in problems]
        fix = ("\nEARLIER PLANS WERE REJECTED BY THE CHECKS. Your new plan must avoid ALL of these problems "
               "(not just the latest), keeping everything else that passed:\n- " + "\n- ".join(problems[-14:]))
    else:
        raise SystemExit("AUTOPILOT STOPPED: the script still breaks the checks after 5 tries:\n- " + "\n- ".join(errors))
    for p in (story_path, res_path):
        with open(p, "a") as f:
            f.write("\n")
    log = os.path.join(HERE, "stories", f"{sid}.autopilot-log.txt")
    open(log, "w").write("\n".join(LOG) + "\n")
    print(f"STORY={os.path.relpath(story_path, HERE)}")
    return story_path


# ================================================================== v5: one segment per brand
OFFICIAL_CHANNELS = ("james bond 007", "mgm", "movieclips", "sony pictures", "warner bros", "paramount",
                     "universal pictures", "20th century", "disney", "lionsgate", "netflix", "hbo", "rotten tomatoes")
JUNK = re.compile(r"\b(reaction|review|explained|ranking|top \d+|tier list|gameplay|walkthrough|fan made|fanmade|"
                  r"edit|amv|parody|recap|analysis|breakdown|podcast|interview|behind the scenes|unboxing|"
                  r"lego|toy|model kit|diecast|1:\d+|scale model|rc car|gta|forza|need for speed|pop culture|"
                  r"retrospective|ranked|history of|essay|documentary|auction|for sale|museum|exhibit\w*|replica)\b", re.I)


def youtube_candidates(query, n=10):
    """Search YouTube's listing (titles, channels, lengths). The server only reads the search page;
    it never opens or downloads a video."""
    r = subprocess.run(["yt-dlp", "--flat-playlist", "--no-warnings", "--print",
                        "%(id)s\t%(channel)s\t%(duration)s\t%(title)s", f"ytsearch{n}:{query}"],
                       capture_output=True, text=True, timeout=120)
    out = []
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 4:
            vid, ch, dur, title = parts
            try:
                dur = float(dur)
            except ValueError:
                dur = 0.0
            out.append({"id": vid, "channel": ch, "duration": dur, "title": title,
                        "url": f"https://www.youtube.com/watch?v={vid}"})
    return out


def pick_video(work, brand, product, cands, scene=""):
    """Best video showing this product in this work: official channels first, then HD scene uploads."""
    ww, bw = set(_words(work)) - {"the", "a", "of"}, set(_words(f"{brand} {product}")) - {"the", "a", "of"}
    best, best_s = None, -1e9
    for c in cands:
        t = set(_words(c["title"]))
        ch = c["channel"].lower()
        if JUNK.search(c["title"]) or not (20 <= c["duration"] <= 900) or \
                re.search(r"music video|official video|lyrics?|\bfeat\b|\blive at\b|concert|cover|remix|"
                          r"contest|giveaway|sweepstake|karaoke|arena", c["title"], re.I):
            continue
        s_ = 3 * len(ww & t) / max(1, len(ww)) + 4 * len(bw & t) / max(1, len(bw))
        ch = c["channel"].lower()
        official = any(o in ch for o in OFFICIAL_CHANNELS) or any(w in _words(ch) for w in _words(brand))
        s_ += 4 if official else 0
        s_ += 1 if re.search(r"1080|4k|hd", c["title"], re.I) else 0
        s_ += 1 if re.search(r"scene|clip|commercial|ad\b|chase|official", c["title"], re.I) else 0
        phrase = " ".join(_words(work))
        if phrase not in " ".join(_words(c["title"])):   # the video must name this exact work (no "Die Hard")
            continue
        brand_named = bool(set(_words(brand)) & t) or any(w in _words(ch) for w in _words(brand))
        prod_named = len((set(_words(product)) - set(_words(brand)) - {"the", "a", "of"}) & t) > 0
        stop = {"the", "a", "of", "and", "in", "to", "his", "her", "with", "bond", "james", "during", "while", "from",
                "for", "on", "at", "uses", "drives", "scene", "film", "movie"}
        scene_hits = len((set(_words(scene)) - stop) & t)
        if not (brand_named or prod_named or scene_hits >= 2):   # this brand, its product or its scene
            continue
        s_ += 1.5 * min(scene_hits, 3)
        if s_ > best_s:
            best, best_s = dict(c, official=official, score=round(s_, 1)), s_
    return best if best and best_s >= 4 else None


BRAND_PLAN_PROMPT = """You write a punchy vertical short in the series "THE BRAND THAT SAID NO" about product
placement. TOPIC: {topic}
Use ONLY these checked figures and facts; never state anything else as fact.
FIGURES (ids):
{figures}
FACTS:
{facts}
DO NOT SAY: {dns}

THE BRANDS, in the order they appear in the video (each gets its own segment: a real clip of the product in
the film, then a card with the brand's name and its status, then your line):
{brands}

Return ONLY JSON:
{{"title": "<=60 chars, names the work + the money, e.g. 'Die Another Day: $70 Million in Brands' (a number only from the figures)",
 "description": "2-3 plain sentences, no hashtags",
 "pinned_comment": "a question that makes people comment",
 "brand_handle": "@official handle of the most important brand",
 "next": "NEXT: <another film with famous placements> · FOLLOW",
 "hook": "the first words heard: 8 words or fewer. {hero}",
 "setup": "1-2 short sentences (under 20 words) that set up the record / the money",
 "brands": [{{"brand": "exact name from the list", "line": "1-2 sentences, 10-18 words: say the brand name, what its product does in the film, and its money status in plain words"}}],
 "growth": {{"<SALES figure id>": "one sentence under 14 words about what happened to that brand's sales"}},
 "money_line": "under 10 words introducing the who-paid-what chart, no number (the chart shows them), e.g. 'So who actually paid?'",
 "headline": ["2-3 WORDS", "2-3 WORDS"]}}

WORDING RULES (automatic checks reject anything else):
- Status NO FEE ON RECORD: say "no fee on record" (never "zero", "$0", "nothing", "free", "paying no fee",
  "without a fee", "no cash fee": nobody has shown they paid nothing, only that no fee is on record).
- Never say a brand paid unless its status says PAID. Status REPORTEDLY $X: say "reportedly paid" (or
  "is said to have paid") with the amount, every time; never "paid" on its own.
- Call something a record only if a fact calls that exact thing a record.
- Numbers in words, whole numbers only; years like "nineteen ninety-five".
- No trailing "...", no repeated sentences, no motives or claims that aren't in the facts.
- Talk like a person on a viral short: plain, quick, a little attitude. Every brand line names its brand.
- The card already SHOWS each brand's status, so say "no fee on record" at most twice in the whole script.
  Lead each brand line with the moment itself (what the product DOES on screen), then the money angle.
- HOUSE RULE: product placement is smart money that funds films. Never frame it as selling out, greed or a cash
  grab, in the title, description, hook or any line ("sellout", "sold out", "shill", "cash grab" are banned).
  A critics' nickname from the time (e.g. "Buy Another Day") may be quoted as history.
- Never use "features" or "is featured". Mix up how lines start. Never repeat the hook.
- Never say model numbers (747, 300M, V12, 007 edition): name the product without its number ("the jumbo jet",
  "his Seamaster"). Don't say a brand "provided" or "supplied" something unless a fact says so.
- When there's no money story for a brand, don't mention money at all: tell the moment (the card shows the
  status). Only 1-2 lines in the whole script may say "no fee on record".
- Write each line the way you'd say it to a friend: subject first, natural word order, no odd inversions.
- Each brand line is a mini story in 2 beats: the moment (what the product DOES, who uses it, where) + a
  twist from the facts (since when, how many made, what it cost, who it replaced). Say the brand's name.
- Example lines (style only, don't copy the facts): "Bond's Aston Martin turns invisible on the ice. Aston
  Martin's fee? None on record." / "That watch fires a laser. That's Omega, on Bond's wrist since GoldenEye."
  / "Twenty brands. One Bond film. Seventy million dollars."
{fix}"""


EVIDENCE_PROMPT = """Work: {work}. Brand: {brand} (product: {product}).
Below are passages from sources. Based ONLY on them: is this brand's product shown or used IN the work itself?
- "on_screen": a passage says it appears / is used / is placed in the work
- "not_in_film": a passage says it was replaced, dropped, lost the deal, or only advertised outside the work
- "unclear": the passages don't say
Return ONLY JSON: {{"verdict": "on_screen|not_in_film|unclear", "quote": "the exact sentence that shows it, word for
word", "what": "how it appears, in plain words (only what the quote says)"}}

PASSAGES:
{passages}"""


def brand_evidence(work, brand, product, extra_titles=()):
    """What the sources say about this brand in this work: shown, not in it, or unclear (+ the checked sentence)."""
    pages = list(SOURCE_TEXTS)
    for t in dict.fromkeys([t_ for t_ in [product, brand, *extra_titles] if t_]):   # the product's / brand's / work's own article
        try:
            real, paras = wiki_paragraphs(t)
        except Exception:  # noqa: BLE001
            real, paras = None, []
        if real:
            pages.append(("https://en.wikipedia.org/wiki/" + urllib.parse.quote(real.replace(" ", "_")),
                          "\n".join(p_["text"] for p_ in paras)))
    names = [n for n in dict.fromkeys([brand, product]) if n]
    snips = []
    for url, text in pages:
        low = text.lower()
        for n in names:
            for m in re.finditer(re.escape(n.lower()), low):
                a, b = max(0, m.start() - 400), min(len(text), m.end() + 400)
                chunk = text[a:b]
                wk = " ".join(_words(re.sub(r"\(\d{4}\)", "", work)))
                if wk in " ".join(_words(chunk)) or about_work(chunk) and WORK["work"] != " ".join(_words(brand)) \
                        or url.endswith(urllib.parse.quote(re.sub(r"\s*\(\d{4}\)", "", work).replace(" ", "_"))):
                    snips.append((url, chunk))
                if len(snips) > 10:
                    break
    if not snips:
        return {"verdict": "unclear"}
    got, _, _ = ask_json(EVIDENCE_PROMPT.format(work=work, brand=brand, product=product,
                                                passages="\n---\n".join(f"[{u}] {c}" for u, c in snips[:10])))
    v = got.get("verdict", "unclear")
    if v in ("on_screen", "not_in_film") and got.get("quote"):
        src = next((u for u, c in snips if sentence_on_page(got["quote"], c)), None)
        if not src:
            return {"verdict": "unclear"}
        got["source"] = src
        return got
    return {"verdict": "unclear"}


VIDEO_PICK_PROMPT = """For each brand below, pick the YouTube video most likely to show that product BEING USED ON
SCREEN in {work} (or in the work named on the item, when it names one: then a music video / ad item may pick
the official music video / the ad itself). Order of preference:
  1. a real scene from the film on the official studio channel (e.g. "James Bond 007") where the product is
     used: a car in a chase, a watch on the hero's wrist in an action scene, the drink in his hand. A watch,
     suit or phone can be in almost any scene with the hero, so a big official scene is a good pick for it;
  2. the same scene uploaded by someone else, in good quality;
  3. only if nothing above shows it: the brand's own tie-in commercial for the film.
Two brands may share one scene video (e.g. two cars in the same chase). Never pick reactions, reviews,
trailers, compilations of other films, music videos or games. Use -1 when none fits.
{items}
Return ONLY JSON: {{"picks": {{"<brand>": <video number or -1>}}}}"""


def choose_videos(work, brands):
    """Search YouTube's listing for every brand, then let the AI choose the best video per brand."""
    phrase = " ".join(_words(work))
    pool, items = {}, []
    for b in brands:
        scene_q = " ".join([w for w in _words(b.get("scene", "")) if len(w) > 3][:5])
        cands = []
        w_ = b.get("work") or work
        for q in ([b.get("search"), f"{w_} {b['product']}", f"{w_} {b.get('brand', '')} scene",
                   f"{w_} {scene_q}" if scene_q else None] if b.get("work") else
                  [b.get("search"), f"{work} {b['product']} scene", f"{work} {b['name']}",
                   f"{work} {scene_q} scene" if scene_q else None, f"{b['name']} {work} commercial"]):
            if q:
                cands += youtube_candidates(q, 8)
        keep, seen = [], set()
        ph = " ".join(_words(re.sub(r"\(\d{4}\)", "", b.get("work") or ""))) or phrase
        mv = b.get("kind") in ("music video", "ad", "commercial")
        for c in cands:
            if c["id"] in seen or ph not in " ".join(_words(c["title"])) or JUNK.search(c["title"]) or \
                    not (15 <= c["duration"] <= 900) or (not mv and re.search(
                        r"music video|official video|lyrics?|\bfeat\b|\blive at\b|concert|cover|remix|contest|"
                        r"giveaway|sweepstake|karaoke|arena", c["title"], re.I)) or (mv and re.search(
                        r"lyrics?|\blive at\b|concert|cover|remix|karaoke|reaction", c["title"], re.I)):
                continue
            seen.add(c["id"])
            keep.append(c)
        pool[b["name"]] = keep[:12]
    # official film scenes found for any brand are offered to every brand (the watch is in the car chase too)
    scenes = [c for k in pool.values() for c in k
              if any(o in c["channel"].lower() for o in OFFICIAL_CHANNELS)
              and not re.search(r"commercial|\bad\b|advert|trailer|teaser|tv spot", c["title"], re.I)]
    for b in brands:
        own = pool[b["name"]]
        ids = {c["id"] for c in own}
        pool[b["name"]] = own + [c for c in dict((c["id"], c) for c in scenes).values() if c["id"] not in ids][:16 - len(own)]
        lines = "\n".join(f"  {i}. \"{c['title']}\" - {c['channel']} - {int(c['duration'])}s"
                          for i, c in enumerate(pool[b["name"]]))
        items.append(f"BRAND: {b['name']} (product: {b['product']}; scene: {b.get('scene', '')}"
                     + (f"; in: {b['work']} ({b.get('kind', '')})" if b.get("work") else "") + f")\n{lines or '  (none)'}")
    if not any(pool.values()):
        return {}
    got, _, _ = ask_json(VIDEO_PICK_PROMPT.format(work=work, items="\n\n".join(items)), kind="write")
    picks = {}
    for name, idx in (got.get("picks") or {}).items():
        try:
            idx = int(idx)
        except (TypeError, ValueError):
            continue
        if name in pool and 0 <= idx < len(pool[name]):
            c = pool[name][idx]
            ch = c["channel"].lower()
            official = any(o in ch for o in OFFICIAL_CHANNELS) or any(w in _words(ch) for w in _words(name))
            picks[name] = dict(c, official=official)
    return picks


APPEARANCES_PROMPT = """List the most famous ON-SCREEN appearances of {brand} products across films, TV series,
music videos and the brand's own film-like ads: the ones people remember, most famous first, at most {n}.
Mix eras and kinds (films, TV, music videos). Only real, well-documented appearances where the product is
clearly seen and used (driven, worn, drunk), not passing background shots.
Put FIRST the appearances these checked facts talk about (they come with numbers the video can use):
{facts}
Return ONLY JSON: {{"appearances": [{{"work": "Austin Powers: International Man of Mystery", "short": "Austin Powers",
"year": 1997, "kind": "film|tv|music video|ad", "product": "Jaguar E-Type 'Shaguar'", "scene": "Austin drives
the Union Jack E-Type", "search": "Austin Powers Shaguar scene", "wikipedia": "Austin Powers: International Man
of Mystery"}}]}}"""


LINEUP_PROMPT = """List the brands whose products are clearly SEEN ON SCREEN in {work} ({year}).
Only brands visibly in the film/show itself (not brands that were replaced, lost the deal, or only advertised
around it). The most famous / most important placements first, at most {n}.
For each: the product as seen, the scene, and a YouTube search phrase that would find that scene.
Return ONLY JSON: {{"brands": [{{"name": "Omega", "product": "Omega Seamaster watch", "scene": "Bond uses the
watch's laser to escape", "search": "{work} Omega watch laser scene", "wikipedia": "Omega Seamaster",
"handle": "@omega"}}]}}"""


def brand_status(research, brand):
    figs = [f for f in research["figures"] if f["brand"] == brand]
    cash = next((f for f in figs if f["tag"] == "CASH"), None)
    promo = next((f for f in figs if f["tag"] == "PROMO" and f["status"] == "confirmed"), None)
    if cash and cash["status"] == "confirmed":
        return f"PAID {rs.figure_display(cash)}", "paid", cash["id"]
    if cash and cash["status"] == "disputed":
        if cash.get("value") is not None:
            return f"REPORTEDLY {rs.figure_display(cash)}", "disputed", cash["id"]
        return "FEE DISPUTED", "disputed", None
    if promo:
        return f"OWN CAMPAIGN {rs.figure_display(promo)}", "promo", promo["id"]
    return "NO FEE ON RECORD", "none", None


def hero_figure(research):
    """The number on screen in the first second: the biggest confirmed fee (or brand ad spend)."""
    money = [f for f in research["figures"] if f.get("status") == "confirmed" and f["tag"] in ("CASH", "PROMO")
             and f.get("value")]
    return max(money, key=lambda f: (f["tag"] == "CASH", f["value"])) if money else None


APPEAR_PLAN_PROMPT_HEAD = """You write a punchy vertical short in the series "THE BRAND THAT SAID NO" about product
placement: ONE brand, {brand}, across the films, shows and music videos it shows up in. TOPIC: {topic}
Use ONLY these checked figures and facts; never state anything else as fact.
FIGURES (ids):
{figures}
FACTS:
{facts}
DO NOT SAY: {dns}

THE APPEARANCES, in the order they appear in the video (each gets a segment: a real clip of the product in that
work, then a card with the work's name, the product and a short chip, then your line):
{items}

Return ONLY JSON:
{{"title": "<=60 chars, names the brand + the money or the count, e.g. 'Jaguar: 8 Screen Roles, $880K Car'
 (numbers only from the figures/facts)",
 "description": "2-3 plain sentences, no hashtags",
 "pinned_comment": "a question that makes people comment",
 "brand_handle": "@official handle of {brand}",
 "next": "NEXT: <another brand or film with famous placements> · FOLLOW",
 "hook": "the first words heard: 8 words or fewer: the most surprising checked fact (a screen car's sale price,
   a song a car ad turned into a hit, a show it starred in every episode of). {hero}",
 "setup": "1-2 short sentences (under 20 words): a concrete checked fact about why it keeps showing up (no filler)",
 "items": [{{"item": "exact name from the list", "line": "1-2 sentences, 10-18 words, starting with the work's name
   ('In Austin Powers, ...'): what the {brand} does in it, and one checked twist (what it sold for, how many
   episodes, who paid, what it did for a song)",
   "chip": "2-4 WORDS IN CAPS for the card, a checked number if there is one, e.g. 'ALL 33 EPISODES' or
   'SOLD FOR $880,000'; otherwise the role, e.g. 'THE VILLAIN'S CAR'"}}],
 "growth": {{"<SALES figure id>": "one sentence under 14 words about what happened to sales"}},
 "money_line": "under 10 words introducing the money chart, no number, e.g. 'So what did it pay off?'",
 "headline": ["2-3 WORDS", "2-3 WORDS"]}}

"""


APPEAR_PLAN_PROMPT = APPEAR_PLAN_PROMPT_HEAD + BRAND_PLAN_PROMPT[BRAND_PLAN_PROMPT.index("WORDING RULES"):]


def build_appearance_story(plan, research, items, photos, clips, ep, sid, brand):
    """One brand across many works: hook -> setup -> per appearance (clip + card) -> money chart -> end card."""
    beats = []
    hero = hero_figure(research)
    confirmed = {f["id"]: f for f in research["figures"] if f.get("status") == "confirmed"}
    first_clip = next((b["key"] for b in items if b["key"] in clips), None)
    any_photo = next(iter(photos), None)

    def backdrop(beat, rank=2):
        if first_clip:
            beat.update({"clip": first_clip, "moment": clips[first_clip]["_moment"], "moment_rank": rank})
        elif any_photo:
            beat["backdrop"] = {"photo": any_photo, "dim": 0.45, "blur": 8}
        return beat
    if hero and hero["tag"] == "CASH":
        beats.append(backdrop({"visual": "money", "figure": hero["id"], "say": plan.get("hook", "")}))
    else:
        beats.append(backdrop({"visual": "brand", "brand_name": brand, "product": "ON SCREEN",
                               "say": plan.get("hook", "")}))
    beats.append(backdrop({"visual": "brand", "brand_name": brand, "product": " ".join(plan.get("headline") or []),
                           "say": plan.get("setup", "")}, rank=3))
    sales = next((f for f in confirmed.values() if f["tag"] == "SALES" and (plan.get("growth") or {}).get(f["id"])), None)
    if sales:
        beats.append({"visual": "chart", "figure": sales["id"], "say": plan["growth"][sales["id"]]})
    lst = [x for x in (plan.get("items") or plan.get("appearances") or plan.get("brands") or []) if isinstance(x, dict)]

    def find(b, idx):
        key = " ".join(_words(b["name"]))
        for x in lst:
            if (x.get("item") or x.get("name") or x.get("brand")) == b["name"]:
                return x
        for x in lst:
            k2 = " ".join(_words(x.get("item") or x.get("name") or x.get("brand") or ""))
            if k2 and (key in k2 or k2 in key):
                return x
        return lst[idx] if len(lst) == len(items) else {}
    n = len(items)
    for i, b in enumerate(items, 1):
        x = find(b, i - 1)
        card = {"visual": "brand", "brand_name": b["name"],
                "product": f"{b['product']} · {b['year']}" if b.get("year") else b["product"],
                "status": (x.get("chip") or "").upper()[:34], "status_kind": "fact", "seq": f"{i} OF {n}",
                "also_name": brand,
                "say": x.get("line") or f"{b['name']}: {b['product']}."}
        if not x.get("line"):
            card["_no_line"] = True
        if not card["status"]:
            card.pop("status")
        if b["key"] in clips:
            beats.append({"visual": "clip", "clip": b["key"], "moment": clips[b["key"]]["_moment"], "optional": True})
            card.update({"clip": b["key"], "after_shot": True})
        elif b["key"] in photos:
            card["backdrop"] = {"photo": b["key"], "dim": 0.45, "blur": 8}
        else:
            backdrop(card, rank=4)
        beats.append(card)
    rows = [f for f in confirmed.values() if f["tag"] in ("CASH", "PROMO", "VALUE")] + \
        [f for f in research["figures"] if f["tag"] == "CASH" and f["status"] == "disputed" and f.get("value")]
    if len(rows) >= 2:
        tags = sorted({f["tag"] for f in rows}, key=["CASH", "PROMO", "VALUE"].index)
        beats.append({"visual": "bars", "mode": "paid", "tags": tags, "say": plan.get("money_line", "")})
    beats.append({"visual": "endcard", "line1": "DON'T BE THE BRAND", "line1b": "THAT SAID NO.",
                  "line2": "Brands + filmmakers meet here", "url": "filmmortal.com",
                  "next": plan.get("next") or "NEXT EPISODE · FOLLOW",
                  "say": "Filmmortal dot com. Don't be the brand that said no.",
                  "speak": "Film mortal dot com. Don't be the brand that said no."})
    handle = plan.get("brand_handle") or ""
    sources = sorted({f["source"] for f in research["figures"] if str(f.get("source", "")).startswith("http")} |
                     {f["source"] for f in research["facts"] if str(f.get("source", "")).startswith("http")})
    secs = 5 + 5 + (4 if sales else 0) + 9.5 * len(items) + (6 if len(rows) >= 2 else 0) + 6
    return {
        "id": sid, "episode": ep, "series": "THE BRAND THAT SAID NO", "look": "violet", "loop": True,
        "tts": "natural", "narrator": "Charon", "voice": "am_michael", "speed": 1.05, "clip_lane": True,
        "title": plan.get("title", sid), "share_line": "", "description": re.sub(r"#\w+", "", plan.get("description", "")).strip(),
        "pinned_comment": plan.get("pinned_comment", ""), "brand_handle": handle,
        "hashtags": [handle] if handle else [], "sources": sources,
        "photos": {k: {kk: v[kk] for kk in ("src", "url", "credit")} for k, v in photos.items()},
        "clips": {k: {kk: v[kk] for kk in v if not kk.startswith("_")} for k, v in clips.items()},
        "beats": beats, "made_by": "autopilot v5 (brand episode)", "topic": research["topic"],
        "target_sec": [int(secs * 0.8), int(secs * 1.25)],
    }


def build_brand_story(plan, research, brands, photos, clips, ep, sid, work, year):
    beats = []
    hero = hero_figure(research)
    confirmed = {f["id"]: f for f in research["figures"] if f.get("status") == "confirmed"}
    first_clip = next((b["key"] for b in brands if b["key"] in clips), None)
    any_photo = next(iter(photos), None)

    def backdrop(beat, rank=2):
        if first_clip:
            beat.update({"clip": first_clip, "moment": clips[first_clip]["_moment"], "moment_rank": rank})
        elif any_photo:
            beat["backdrop"] = {"photo": any_photo, "dim": 0.45, "blur": 8}
        return beat
    # 1. hook: the big number on screen at once, over real footage
    if hero:
        beats.append(backdrop({"visual": "money", "figure": hero["id"], "say": plan.get("hook", "")}))
    else:
        beats.append(backdrop({"visual": "brand", "brand_name": work, "product": str(year or ""),
                               "say": plan.get("hook", "")}))
    # 2. setup
    beats.append(backdrop({"visual": "brand", "brand_name": work, "product": " ".join(plan.get("headline") or []),
                           "say": plan.get("setup", "")}, rank=3))
    # 3. one segment per brand
    lines = {x.get("brand"): x.get("line", "") for x in plan.get("brands") or []}
    # "X has no fee on record." tacked onto every line: keep the first two, drop the rest (the card shows it)
    nf = 0
    for k in list(lines):
        sents = re.split(r"(?<=[.!?])\s+", lines[k] or "")
        keep = []
        for snt in sents:
            if "no fee on record" in snt.lower() or "none on record" in snt.lower():
                nf += 1
                if nf > 2 and len(sents) > 1:
                    continue
            keep.append(snt)
        lines[k] = " ".join(keep)
    n = len(brands)
    for i, b in enumerate(brands, 1):
        status, kind, fid = brand_status(research, b["name"])
        card = {"visual": "brand", "brand_name": b["name"], "product": b.get("product") or "",
                "status": status, "status_kind": kind, "seq": f"BRAND {i} OF {n}",
                "say": lines.get(b["name"]) or f"{b['name']}. {status.lower()}."}
        if fid:
            card["figure"] = fid
        if b["key"] in clips:
            beats.append({"visual": "clip", "clip": b["key"], "moment": clips[b["key"]]["_moment"], "optional": True})
            card.update({"clip": b["key"], "after_shot": True})
        elif b["key"] in photos:
            card["backdrop"] = {"photo": b["key"], "dim": 0.45, "blur": 8}
        else:
            backdrop(card, rank=4)
        beats.append(card)
        sales = next((f for f in confirmed.values() if f["brand"] == b["name"] and f["tag"] == "SALES"), None)
        if sales and (plan.get("growth") or {}).get(sales["id"]):
            beats.append({"visual": "chart", "figure": sales["id"], "say": plan["growth"][sales["id"]]})
    # 4. who paid what
    rows = [f for f in confirmed.values() if f["tag"] in ("CASH", "PROMO", "VALUE")] + \
        [f for f in research["figures"] if f["tag"] == "CASH" and f["status"] == "disputed" and f.get("value")]
    if len(rows) + sum(1 for f in research["figures"] if f["tag"] == "CASH" and f["status"] == "none") >= 2 \
            and rows:
        tags = sorted({f["tag"] for f in rows}, key=["CASH", "PROMO", "VALUE"].index)
        beats.append({"visual": "bars", "mode": "paid", "tags": tags, "say": plan.get("money_line", "")})
    beats.append({"visual": "endcard", "line1": "DON'T BE THE BRAND", "line1b": "THAT SAID NO.",
                  "line2": "Brands + filmmakers meet here", "url": "filmmortal.com",
                  "next": plan.get("next") or "NEXT EPISODE · FOLLOW",
                  "say": "Filmmortal dot com. Don't be the brand that said no.",
                  "speak": "Film mortal dot com. Don't be the brand that said no."})
    handle = plan.get("brand_handle") or next((b.get("handle") for b in brands if b.get("handle")), "")
    sources = sorted({f["source"] for f in research["figures"] if str(f.get("source", "")).startswith("http")} |
                     {f["source"] for f in research["facts"] if str(f.get("source", "")).startswith("http")})
    secs = 5 + 5 + sum(9.5 + (4 if any(f["brand"] == b["name"] and f["tag"] == "SALES" for f in confirmed.values())
                              else 0) for b in brands) + 6 + 6
    return {
        "id": sid, "episode": ep, "series": "THE BRAND THAT SAID NO", "look": "violet", "loop": True,
        "tts": "natural", "narrator": "Charon", "voice": "am_michael", "speed": 1.05, "clip_lane": True,
        "title": plan.get("title", sid), "share_line": "", "description": re.sub(r"#\w+", "", plan.get("description", "")).strip(),
        "pinned_comment": plan.get("pinned_comment", ""), "brand_handle": handle,
        "hashtags": [handle] if handle else [], "sources": sources,
        "photos": {k: {kk: v[kk] for kk in ("src", "url", "credit")} for k, v in photos.items()},
        "clips": {k: {kk: v[kk] for kk in v if not kk.startswith("_")} for k, v in clips.items()},
        "beats": beats, "made_by": "autopilot v5", "topic": research["topic"],
        "target_sec": [int(secs * 0.8), int(secs * 1.25)],
    }


def run_brands(topic, episode=None, max_brands=8, min_clip_height=480):
    """Research -> brand line-up -> the exact YouTube video for each brand's scene (for Muse to save) ->
    a script with one segment per brand, checked. Rendering happens once the videos are in the repo."""
    ep = int(episode or next_episode())
    epd = f"{ep:03d}"
    say(f"autopilot: episode {epd}: {topic}")
    raw = research_topic(topic)
    research, report = verify_research(raw, topic, [])
    for line in report:
        say("  " + line)
    research["verdict"] = ""
    work = raw.get("title_of_work") or topic
    year = raw.get("year")
    sid = f"{epd}-{slug(work, 30)}"
    research["id"] = sid
    research["made_by"] = "autopilot " + datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ")

    mode = "brand" if str(raw.get("kind") or "").startswith("brand") else "work"
    brand_name = work if mode == "brand" else None
    if mode == "work":
        # brand line-up: the brands actually seen on screen (the moment finder later proves each one)
        lineup_raw, _, _ = ask_json(LINEUP_PROMPT.format(work=work, year=year or "", n=max_brands + 2), kind="write")
        research_by = {(b.get("name") or "").lower(): b for b in research["brands"]}
        for b in lineup_raw.get("brands") or []:
            if b.get("name"):
                research_by.setdefault(b["name"].lower(), {}).update({k: v for k, v in b.items() if v})
        listed = [research_by[(b.get("name") or "").lower()] for b in lineup_raw.get("brands") or [] if b.get("name")]
        # brands the checked facts put on screen ("Zao drives a new Jaguar") stay even if the line-up forgot them
        names_ = {(b.get("name") or "").lower() for b in listed}
        for b in research["brands"]:
            nm = (b.get("name") or "").strip()
            if nm and nm.lower() not in names_ and any(
                    " ".join(_words(nm)) in " ".join(_words(x["text"])) for x in research["facts"]):
                listed.append(b)
                names_.add(nm.lower())
        research["brands"] = listed or research["brands"]

        def mentioned(name):
            n = " ".join(_words(name))
            return sum(1 for x in research["facts"] if n and n in " ".join(_words(x["text"])))
        seen, lineup = set(), []
        for b in research["brands"]:
            name = (b.get("name") or "").strip()
            if not name or name.lower() in seen or re.search(r"compan|partner|brands|unnamed|multiple", name, re.I):
                continue
            seen.add(name.lower())
            has_money = any(f["brand"] == name and f["status"] == "confirmed" for f in research["figures"])
            lineup.append((has_money, mentioned(name), b))
        lineup.sort(key=lambda x: -x[0] * 0)   # keep the on-screen order (most famous first)
        brands = []
        for _, _, b in lineup[:max_brands]:
            brands.append({"name": b["name"], "product": b.get("product") or b["name"], "handle": b.get("handle", ""),
                           "wikipedia": b.get("wikipedia", ""), "key": slug(b["name"], 24),
                           "scene": b.get("scene", ""), "search": b.get("search", "")})
        if not brands:
            raise SystemExit("AUTOPILOT STOPPED: the research found no brands to feature.")
        say("brands: " + ", ".join(b["name"] for b in brands))
        for f in research["figures"]:
            f["brand"] = match_brand(f["brand"], brands)
        brand_money_pass(brands, research, topic, work)
        for b in brands:
            if not any(f["brand"] == b["name"] and f["tag"] == "CASH" for f in research["figures"]):
                research["figures"].append({"id": slug(f"{b['name']}-cash", 40), "brand": b["name"], "tag": "CASH",
                                            "status": "none", "what": "Fee paid for the placement",
                                            "source": "no documented fee found in the research pass"})
    else:
        # ONE brand across many works: each segment is one famous appearance (film, TV, music video, ad)
        facts_hint = "\n".join(f"- {x['text']}" for x in research["facts"])[:6000] or "- (none)"
        app_raw, _, _ = ask_json(APPEARANCES_PROMPT.format(brand=work, n=max_brands + 3, facts=facts_hint), kind="write")
        brands, seen_ = [], set()
        for x in app_raw.get("appearances") or []:
            t_ = (x.get("work") or "").strip()
            if not t_ or t_.lower() in seen_:
                continue
            seen_.add(t_.lower())
            yr_ = x.get("year")
            brands.append({"name": x.get("short") or t_, "work": f"{t_} ({yr_})" if yr_ else t_, "year": yr_,
                           "kind": x.get("kind", "film"), "brand": work,
                           "product": re.sub(r"^(?:19|20)\d\d\s+", "", x.get("product") or work),
                           "wikipedia": x.get("wikipedia", ""), "key": slug(x.get("short") or t_, 24),
                           "scene": x.get("scene", ""), "search": x.get("search", ""), "handle": ""})
        brands = brands[:max_brands]
        if not brands:
            raise SystemExit("AUTOPILOT STOPPED: the research found no on-screen appearances to feature.")
        say("appearances: " + ", ".join(f"{b['name']} ({b.get('year')})" for b in brands))
        brand_money_pass(brands, research, topic, work)
        research["figures"] = [f for f in research["figures"] if f["status"] != "none"]   # other brands' "no fee" rows
        for f in research["figures"]:   # charts label each number by what it was, not the (single) brand
            f.setdefault("label", (f.get("what") or f["brand"])[:28])

    # the exact video for each brand (Muse saves these; the engine finds the moment inside)
    clips, needed = {}, []
    by_url = {}
    picks = choose_videos(work, brands)
    # a brand stays only if a source shows it in the work, or (unclear) its video will prove it on screen
    kept = []
    for b in brands:
        ev = (brand_evidence(b["work"], brand_name, b["product"], extra_titles=[b.get("wikipedia")])
              if mode == "brand" else brand_evidence(work, b["name"], b["product"]))
        if ev["verdict"] == "not_in_film":
            say(f"dropped {b['name']}: source says it isn't in the film ({ev.get('quote', '')[:90]})")
            continue
        if ev["verdict"] == "on_screen":
            b["checked"] = ev.get("what") or ev.get("quote")
            research["facts"].append({"text": ev.get("what") or ev["quote"], "source": ev["source"], "kind": "on_screen"})
            say(f"checked: {b['name']} is in the film <- {ev['source']}")
        elif b["name"] not in picks:
            say(f"dropped {b['name']}: no source and no video to prove it's in the film")
            continue
        kept.append(b)
    brands[:] = kept
    for b in brands:
        pick = picks.get(b["name"])
        if not pick:
            say(f"no video found for {b['name']}: it gets a photo card")
            continue
        rel = by_url.get(pick["url"]) or f"clips/{epd}/{b['key']}.mp4"
        shared = pick["url"] in by_url
        by_url[pick["url"]] = rel
        # music videos and songs: their own audio must stay short (engine SONG_MAX), or YouTube blocks the episode
        is_song = bool(re.search(r"music|song|single|album", b.get("kind") or "", re.I)
                       or re.search(r"official (music )?video|lyric video|official audio|\(audio\)", pick["title"] or "", re.I))
        clips[b["key"]] = {"src": rel, "youtube": pick["url"], "official": pick["official"], "brand": b["name"], "song": is_song,
                           "scene": pick["title"], "credit": f"{pick['channel'].upper()} · YOUTUBE",
                           "min_height": min_clip_height, "_moment": f"the {b['product']}"
                           + (f" ({b['scene']})" if b.get("scene") else "")}
        if shared:
            next(x for x in needed if x["save_as"] == rel)["brand"] += f" + {b['name']}"
        else:
            needed.append({"brand": b["name"], "url": pick["url"], "save_as": rel, "title": pick["title"],
                           "channel": pick["channel"], "seconds": int(pick["duration"]), "official": pick["official"]})
        say(f"video for {b['name']}: {pick['title'][:70]} ({pick['channel']}, {int(pick['duration'])}s) {pick['url']}")

    photos = {}
    for b in brands:
        got = commons_photo((b["product"] if mode == "brand" else b.get("wikipedia")) or b["product"], epd, b["key"])
        if got:
            photos[b["key"]] = got

    figs_txt = "\n".join(f"- {f['id']}: {f['brand']} {f['tag']} {f.get('display') or ''} [{f['status']}] {f.get('what', '')}"
                         for f in research["figures"])
    facts_txt = "\n".join(f"- {x['text']}" for x in research["facts"]) or "- (none)"
    brands_txt = "\n".join(
        f"- {b['name']} (product: {b['product']}; "
        + (f"checked: {b['checked']}" if b.get("checked") else "has a clip of the product; describe only the product")
        + ") - "
        f"status: {brand_status(research, b['name'])[0]} - "
        f"facts: " + "; ".join(x["text"] for x in research["facts"]
                              if " ".join(_words(b["name"])) in " ".join(_words(x["text"])))[:400]
        for b in brands)
    if mode == "brand":
        def about_item(b, text):
            t = " ".join(_words(text))
            return " ".join(_words(b["name"])) in t or " ".join(_words(re.sub(r"\(\d{4}\)", "", b["work"]))) in t
        brands_txt = "\n".join(
            f"- {b['name']} ({b.get('kind')}, {b.get('year')}; {b['work']}; product: {b['product']}; "
            + (f"checked: {b['checked']}" if b.get("checked") else "has a clip; describe only what's on screen")
            + ") - facts: " + "; ".join(x["text"] for x in research["facts"] if about_item(b, x["text"]))[:500]
            for b in brands)
    res_path = os.path.join(HERE, "stories", f"{sid}.research.json")
    story_path = os.path.join(HERE, "stories", f"{sid}.json")
    json.dump(dict(research, brands_lineup=brands, clips_needed=needed), open(res_path, "w"), indent=2, ensure_ascii=False)
    hero = hero_figure(research)
    hero_txt = (f"The screen shows {hero['display']} ({hero['brand']}: {hero.get('what', '')}) as it starts: "
                f"say THAT number, in words, and what it was for." if hero else
                "The most surprising checked fact or twist (no number unless it's in the figures).")
    if mode == "brand" and not (hero and hero["tag"] == "CASH"):
        hero_txt = "No number on screen yet: the line alone carries it."
    fix, problems = "", []
    for attempt in range(5):
        if mode == "brand":
            plan, _, _ = ask_json(kind="write", prompt=APPEAR_PLAN_PROMPT.format(
                topic=topic, brand=work, figures=figs_txt, facts=facts_txt, dns=json.dumps(research["do_not_say"]),
                items=brands_txt, fix=fix, hero=hero_txt))
            story = build_appearance_story(plan, research, brands, photos, clips, ep, sid, work)
        else:
            plan, _, _ = ask_json(kind="write", prompt=BRAND_PLAN_PROMPT.format(
                topic=topic, figures=figs_txt, facts=facts_txt, dns=json.dumps(research["do_not_say"]),
                brands=brands_txt, fix=fix, hero=hero_txt))
            story = build_brand_story(plan, research, brands, photos, clips, ep, sid, work, year)
        json.dump(story, open(story_path, "w"), indent=2, ensure_ascii=False)
        import engine
        errors, _warn = engine.static_checks(story, rs.load_research(story_path, story))
        errors = [e for e in errors if "has nothing to find it with" not in e] + style_problems(story, research)
        if not errors:
            errors = claim_check(story, figs_txt, facts_txt)
        if not errors:
            say(f"script passes the checks (attempt {attempt + 1}); about {sum(story['target_sec']) // 2}s")
            break
        say(f"script attempt {attempt + 1} blocked: " + " | ".join(errors)[:600])
        problems += [e for e in errors if e not in problems]
        fix = ("\nEARLIER PLANS WERE REJECTED BY THE CHECKS. Avoid ALL of these problems:\n- "
               + "\n- ".join(problems[-14:]))
    else:
        raise SystemExit("AUTOPILOT STOPPED: the script still breaks the checks after 5 tries:\n- " + "\n- ".join(errors))
    for p_ in (story_path, res_path):
        open(p_, "a").write("\n")
    open(os.path.join(HERE, "stories", f"{sid}.autopilot-log.txt"), "w").write("\n".join(LOG) + "\n")
    missing = [x for x in needed if not os.path.exists(os.path.join(HERE, x["save_as"]))]
    print(f"STORY={os.path.relpath(story_path, HERE)}")
    print("CLIPS_NEEDED=" + json.dumps(missing))
    return story_path, missing


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("topic")
    ap.add_argument("--episode", type=int)
    ap.add_argument("--length", default="30-40", help="target seconds, e.g. 45-60")
    ap.add_argument("--min-clip-height", type=int, default=320, help="sharpness floor for clips (picture lines)")
    ap.add_argument("--research-only", action="store_true", help="research + source check only; print it")
    ap.add_argument("--max-brands", type=int, default=8, help="how many brands get a segment")
    a = ap.parse_args()
    if a.research_only:
        raw_ = research_topic(a.topic)
        res_, rep_ = verify_research(raw_, a.topic, [])
        for line in rep_:
            say("  " + line)
        print(json.dumps(res_, indent=2, ensure_ascii=False))
        sys.exit(0)
    path, missing = run_brands(a.topic, a.episode, max_brands=a.max_brands)
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a") as f:
            f.write(f"story={os.path.relpath(path, HERE)}\n")
    sys.exit(0)
