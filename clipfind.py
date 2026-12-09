"""
Clip finder: gets every scene clip onto the render server by itself, so nobody
downloads clips by hand.

A clip entry in the story can carry any of these (the more, the better):

    "goldeneye-martini": {
      "src": "clips/007/goldeneye-martini.mp4",       # where the file lands
      "youtube": "https://www.youtube.com/watch?v=XXXX", # the scene you found on YouTube
      "search": "goldeneye trailer 1995",              # words to search the archives with
      "url": "https://.../direct.mp4",                 # a direct link (press room, studio page)
      "official": true,                                # studio / brand / trailer upload
      "credit": "GOLDENEYE (1995), MGM"
    }

and the beat that plays it says "find": "<a line spoken in the shot>".

Ladder, first hit wins:
  1. the file is already in the repo
  2. pinned: the exact copy a previous render used (clips/<ep>/clip-log.json)
  3. "url": a direct, non-YouTube link
  4. "youtube": the Internet Archive's copy of that same YouTube video
     (archive.org keeps copies of millions of YouTube uploads, free to download)
  5. "search": Internet Archive movie trailers, TV commercials, clips
  6. "search": Wikimedia Commons videos
Every search hit is checked by the speech model: the scene's line must be heard
in it, otherwise it is skipped. The server never downloads from YouTube itself.
"""
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request

UA = "FilmmortalVideos/1.0 (https://filmmortal.com; render engine)"
YOUTUBE = re.compile(r"(youtube\.com|youtu\.be)", re.I)
VIDEO_EXT = (".mp4", ".m4v", ".webm", ".mkv", ".mov", ".ogv")
MAX_SOURCE_SEC = 20 * 60     # search hits longer than this (full films) are skipped
MAX_BYTES = 400 * 1024 * 1024
GOOD_COLLECTIONS = {"movie_trailers": 3, "mirrortube": 2, "classic_tv_commercials": 2,
                    "television": 1, "tvarchive": 1, "opensource_movies": 0}


class NotFound(Exception):
    def __init__(self, tried):
        super().__init__("; ".join(tried))
        self.tried = tried


def youtube_id(url):
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", url or "")
    if m:
        return m.group(1)
    return url if re.fullmatch(r"[A-Za-z0-9_-]{11}", url or "") else None


def _get_json(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def height(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=height",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
    try:
        return int(out.split(",")[0])
    except ValueError:
        return 0


def _probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                          "-of", "json", path], capture_output=True, text=True).stdout
    try:
        d = json.loads(out)
    except ValueError:
        return 0.0, False, False
    types = {s.get("codec_type") for s in d.get("streams", [])}
    return float(d.get("format", {}).get("duration") or 0), "video" in types, "audio" in types


def direct_link(url):
    """Share links -> the file itself: Google Drive, Dropbox, OneDrive-style ?download, or as-is."""
    m = re.search(r"drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:export=download&)?id=)([\w-]{20,})", url) or \
        re.search(r"drive\.usercontent\.google\.com/.*[?&]id=([\w-]{20,})", url)
    if m:   # confirm=t skips Drive's "too big to scan for viruses" page
        return f"https://drive.usercontent.google.com/download?id={m.group(1)}&export=download&confirm=t"
    if "dropbox.com" in url:
        base = re.sub(r"([?&])dl=0(&|$)", lambda m_: m_.group(1) if m_.group(2) else "", url).rstrip("?&")
        return base + ("&" if "?" in base else "?") + "dl=1"
    return url


def download(url, dest):
    """Download a video and leave a plain mp4 (H.264 + AAC, sound kept) at dest."""
    url = direct_link(url)
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    tmp = dest + ".part"
    subprocess.run(["curl", "-sSfL", "--retry", "3", "-A", UA, "--max-filesize", str(MAX_BYTES), "-o", tmp, url],
                   check=True)
    dur, has_v, _ = _probe(tmp)
    if not has_v or dur <= 0:
        os.remove(tmp)
        raise RuntimeError(f"not a playable video: {url}")
    ok_mp4 = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=format_name", "-of", "csv=p=0", tmp],
                            capture_output=True, text=True).stdout.strip().startswith("mov,mp4")
    if ok_mp4:
        os.replace(tmp, dest)
    else:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", tmp, "-c:v", "libx264", "-crf", "16",
                        "-preset", "veryfast", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", dest],
                       check=True)
        os.remove(tmp)
    return dest


# ---------------------------------------------------------------- Internet Archive
def _ia_files(identifier):
    meta = _get_json(f"https://archive.org/metadata/{urllib.parse.quote(identifier)}")
    files = meta.get("files") or []
    vids = []
    for f in files:
        name = f.get("name", "")
        if not name.lower().endswith(VIDEO_EXT):
            continue
        try:
            length = float(f.get("length") or 0)
        except ValueError:
            length = 0.0
        if ":" in str(f.get("length", "")):   # "mm:ss" style
            parts = [float(x) for x in str(f["length"]).split(":")]
            length = sum(p * 60 ** i for i, p in enumerate(reversed(parts)))
        size = int(f.get("size") or 0)
        # prefer original mp4 > h.264 derivative > anything else
        rank = 0 if name.lower().endswith(".mp4") and f.get("source") == "original" else \
            1 if name.lower().endswith(".mp4") else 2
        vids.append({"name": name, "length": length, "size": size, "rank": rank,
                     "url": f"https://archive.org/download/{urllib.parse.quote(identifier)}/{urllib.parse.quote(name)}"})
    vids.sort(key=lambda v: (v["rank"], -v["size"]))
    info = {}
    for f in files:
        if f.get("name", "").endswith(".info.json"):
            try:
                info = _get_json(f"https://archive.org/download/{urllib.parse.quote(identifier)}/"
                                 f"{urllib.parse.quote(f['name'])}")
            except Exception:  # noqa: BLE001
                info = {}
            break
    return meta.get("metadata") or {}, vids, info


def ia_youtube_copy(video_id):
    """The Internet Archive's copy of one YouTube video, if it has one."""
    ident = f"youtube-{video_id}"
    try:
        md, vids, info = _ia_files(ident)
    except Exception:  # noqa: BLE001
        return None
    if not vids:
        return None
    v = vids[0]
    return {"download_url": v["url"], "page": f"https://archive.org/details/{ident}",
            "title": md.get("title") or info.get("title", ""), "length": v["length"],
            "uploader": info.get("channel") or info.get("uploader") or "",
            "original": f"https://www.youtube.com/watch?v={video_id}"}


def _tokens(s):
    return set(re.findall(r"[a-z0-9]+", (s or "").lower())) - {"the", "a", "of", "and", "in", "to", "with"}


def ia_search(terms, rows=50, title_only=False):
    q = (f'title:("{terms}")' if title_only else f"({terms})") + " AND mediatype:movies"
    url = ("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
        {"q": q, "rows": rows, "output": "json"}) + "&fl[]=identifier&fl[]=title&fl[]=collection")
    docs = _get_json(url).get("response", {}).get("docs", [])
    want = _tokens(terms)
    scored = []
    for d in docs:
        title = str(d.get("title") or "")
        cols = d.get("collection") or []
        cols = [cols] if isinstance(cols, str) else cols
        overlap = len(want & _tokens(title)) / max(1, len(want))
        bonus = max([GOOD_COLLECTIONS.get(c, 0) for c in cols] or [0])
        if overlap < 0.5:   # the title must actually match at least half the search words
            continue
        scored.append((overlap * 4 + bonus, d["identifier"], title, cols))
    scored.sort(reverse=True)
    return scored


# ---------------------------------------------------------------- Wikimedia Commons
def commons_search(terms, limit=8):
    url = ("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": f"filetype:video {terms}", "gsrlimit": limit, "prop": "imageinfo",
        "iiprop": "url|size|mediatype|extmetadata"}))
    pages = (_get_json(url).get("query") or {}).get("pages") or {}
    out = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        if not ii.get("url"):
            continue
        lic = ((ii.get("extmetadata") or {}).get("LicenseShortName") or {}).get("value", "")
        out.append({"download_url": ii["url"], "page": ii.get("descriptionurl", ""), "title": p.get("title", ""),
                    "license": lic})
    return out


# ---------------------------------------------------------------- the ladder
def resolve(here, name, cdef, lines, pins, verify, log=print):
    """Make cdef["src"] exist. Returns a record for the clip log.
    verify(path, line) -> True/False (the speech model clearly hears the line in the file:
    callers must require a close match, at least 80%)."""
    dest = os.path.join(here, cdef["src"])
    min_h = int(cdef.get("min_height") or 320)   # the source's own height; bars are removed later
    rec = {"name": name, "src": cdef["src"], "official": bool(cdef.get("official")),
           "credit": cdef.get("credit", ""), "brand": cdef.get("brand", ""), "scene": cdef.get("scene", "")}
    tried = []

    def ok(path):
        dur, has_v, has_a = _probe(path)
        return has_v and dur > 0, has_a, dur

    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        p = pins.get(name) or {}
        rec.update({k: p[k] for k in ("via", "page", "download_url", "title", "uploader", "original") if k in p})
        rec.setdefault("via", "in repo")
        return rec

    def take(cand, via, check_lines=True):
        tmp = os.path.join(here, ".work", "candidates",
                           re.sub(r"[^A-Za-z0-9]+", "_", cand["download_url"])[-90:] + ".mp4")
        if not os.path.exists(tmp):
            download(cand["download_url"], tmp)
        good, has_a, dur = ok(tmp)
        if not good:
            tried.append(f"{via}: {cand.get('page') or cand['download_url']} isn't a playable video")
            return None
        if not has_a:
            tried.append(f"{via}: {cand.get('title') or cand['download_url']} has no sound")
            return None
        hgt = height(tmp)
        if hgt < min_h:
            tried.append(f"{via}: '{(cand.get('title') or '')[:50]}' is only {hgt}p (needs {min_h}p or better)")
            return None
        if check_lines and lines and not all(verify(tmp, ln) for ln in lines):
            tried.append(f"{via}: '{(cand.get('title') or '')[:60]}' doesn't contain \"{lines[0][:40]}\"")
            return None
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(tmp, dest)
        r = dict(rec)
        r.update({"via": via, "seconds_in_source": round(dur, 1), "audio_confirmed": True, "height": hgt,
                  "verified_lines": lines if (check_lines and lines) else [], "_cand": tmp})
        r.update({k: cand[k] for k in ("page", "download_url", "title", "uploader", "original", "license") if cand.get(k)})
        log(f"clip '{name}': {via} -> {r.get('page') or r.get('download_url')}")
        return r

    # 2. pinned copy from an earlier render (same file, no searching), unless a different link has been
    #    pasted on the card since: a newly pasted link always wins over what the last render used
    p = pins.get(name)
    card_url = cdef.get("url") or ""
    if p and card_url and not YOUTUBE.search(card_url) and _same_link(card_url, p.get("download_url", "")) is False:
        log(f"clip '{name}': a new link was pasted on the card; not reusing the earlier render's file")
        p = None
    if p and p.get("download_url") and not YOUTUBE.search(p["download_url"]):
        try:
            got = take(p, "pinned (" + p.get("via", "earlier render") + ")", check_lines=False)
            if got:
                got["via"] = p.get("via", got["via"])
                return got
        except Exception as e:  # noqa: BLE001
            tried.append(f"pinned link failed ({e})")

    # 3. direct link
    url = cdef.get("url") or ""
    if url and not YOUTUBE.search(url):
        sec = cdef.get("section")
        if sec:   # one slice of a long file (keeps the sound)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(sec[0]), "-i", url, "-t", str(sec[1]),
                            "-c:v", "libx264", "-crf", "14", "-c:a", "aac", "-b:a", "192k", dest], check=True)
            r = dict(rec)
            r.update({"via": "direct link (section)", "download_url": url, "section": sec,
                      "audio_confirmed": ok(dest)[1]})
            return r
        try:
            got = take({"download_url": url, "page": url}, "direct link", check_lines=False)
            if got:
                return got
        except Exception as e:  # noqa: BLE001
            tried.append(f"direct link failed ({e})")

    # 4. the Internet Archive's copy of the YouTube video
    yt = cdef.get("youtube") or (url if YOUTUBE.search(url) else "")
    vid = youtube_id(yt)
    if vid:
        cand = ia_youtube_copy(vid)
        if cand:
            try:
                got = take(cand, "archive.org copy of the YouTube video")
                if got:
                    return got
            except Exception as e:  # noqa: BLE001
                tried.append(f"archive.org copy of {vid} failed ({e})")
        else:
            tried.append(f"archive.org has no copy of YouTube video {vid}")

    # 5./6. search the archives, keep only a hit where the line is heard
    for terms in ([cdef["search"]] if isinstance(cdef.get("search"), str) else cdef.get("search") or []):
        try:
            hits = ia_search(terms)
        except Exception as e:  # noqa: BLE001
            hits = []
            tried.append(f"archive.org search '{terms}' failed ({e})")
        # look at the best-matching hits, then try the sharpest copies first (bytes per second)
        pool = []
        for score, ident, title, cols in hits[:8]:
            if score < 2:
                break
            try:
                md, vids, info = _ia_files(ident)
            except Exception:  # noqa: BLE001
                continue
            vids = [v for v in vids if (v["length"] or 0) <= MAX_SOURCE_SEC and v["size"] <= MAX_BYTES]
            if not vids:
                continue
            best = max(vids, key=lambda v: v["size"] / max(1.0, v["length"] or 60.0))
            rate = best["size"] / max(1.0, best["length"] or 60.0)
            pool.append((round(score), rate, best, ident, title, info))
        pool.sort(key=lambda x: (-x[0], -x[1]))
        checked = 0
        for score, rate, best, ident, title, info in pool:
            if checked >= 5:
                break
            checked += 1
            cand = {"download_url": best["url"], "page": f"https://archive.org/details/{ident}", "title": title,
                    "uploader": info.get("channel") or info.get("uploader") or ""}
            if not lines:
                tried.append(f"archive.org '{title[:50]}' looks right but the beat has no \"find\" line to check it")
                continue
            try:
                got = take(cand, f"archive.org search '{terms}'")
                if got:
                    return got
            except Exception as e:  # noqa: BLE001
                tried.append(f"archive.org {ident} failed ({e})")
        if not checked:
            tried.append(f"archive.org search '{terms}': nothing short enough to use")
        try:
            for cand in commons_search(terms)[:3]:
                if not lines:
                    break
                got = take(cand, f"Wikimedia Commons search '{terms}'")
                if got:
                    return got
        except Exception as e:  # noqa: BLE001
            tried.append(f"Wikimedia search '{terms}' failed ({e})")
    if not (url or vid or cdef.get("search")):
        tried.append("no \"youtube\", \"search\" or \"url\" given to look for it")
    raise NotFound(tried)


def _drive_id(u):
    m = re.search(r"/d/([A-Za-z0-9_-]{10,})|[?&]id=([A-Za-z0-9_-]{10,})", u or "")
    return (m.group(1) or m.group(2)) if m else None


def _same_link(a, b):
    """True/False when both links can be compared (Google Drive file ids, or the same URL); None if unknown."""
    if not a or not b:
        return None
    ia, ib = _drive_id(a), _drive_id(b)
    if ia and ib:
        return ia == ib
    return a.split("?")[0].rstrip("/") == b.split("?")[0].rstrip("/")


def load_pins(here, ep):
    path = os.path.join(here, "clips", ep, "clip-log.json")
    try:
        with open(path) as f:
            return {c["name"]: c for c in json.load(f).get("clips", [])}
    except (FileNotFoundError, ValueError, KeyError):
        return {}


def write_log(here, ep, story_id, clips, shots):
    """Per-episode clip log: where every clip came from, which seconds were used,
    and whether its sound was confirmed. Lets any clip be swapped in one step."""
    path = os.path.join(here, "clips", ep, "clip-log.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = {"episode": story_id, "clips": clips, "shots": shots}
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return path
