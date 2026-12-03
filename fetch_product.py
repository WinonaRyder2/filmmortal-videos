#!/usr/bin/env python3
"""
Get a real product photo for an episode, with a fallback chain, and record
where it came from so the credit goes into the posting JSON automatically.

Usage:
    python3 fetch_product.py assets/<ep>/product-<name>.png \
        [--page  <brand product page URL>] \
        [--image <direct image URL>  (e.g. an official press-kit image)] \
        [--query "<product name for Wikimedia Commons>"] \
        [--brand "<Brand>"]

Order tried:
  1. --image   a direct image link (official press / media-kit assets)
  2. --page    the brand's own product page (its og:image share photo)
  3. --query   Wikimedia Commons (free licence; author + licence recorded)
Brand sites often block automated requests (ray-ban.com, casio.com answer 403):
that is expected, the chain simply moves on. If nothing lands, make a clean
product shot in Flow (no logos, no people) and pass it with --image file://...

Writes:
  <dest>.png   the photo (background cut out when it's plain white)
  <dest>.json  {"source", "url", "page", "license", "author", "credit_line"}
The engine adds credit_line to the video description and lists every
asset in the posting JSON ("asset_credits").
"""
import argparse
import html
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

UA = "FilmmortalEngine/1.0 (https://filmmortal.com; info@webtronaut.com)"


def get(url, accept=None, tries=4):
    if url.startswith("file://"):
        return open(url[7:], "rb").read()
    h = {"User-Agent": UA}
    if accept:
        h["Accept"] = accept
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=40).read()
        except urllib.error.HTTPError as e:
            # Wikimedia asks busy clients to slow down (429/503): wait as told, then retry.
            if e.code in (429, 503) and i < tries - 1:
                wait = e.headers.get("Retry-After")
                time.sleep(min(30, float(wait)) if wait and wait.isdigit() else 4 * (i + 1))
                continue
            raise


# ---------------------------------------------------------------- sources
def from_image(url, brand):
    data = get(url)
    return data, {"source": "image", "url": url, "page": "", "license": "official press asset",
                  "author": brand or "", "credit_line": f"Product photo: {brand}" if brand else "Product photo: official press image"}


def from_page(page, brand):
    page_html = get(page, "text/html").decode("utf-8", "ignore")
    m = re.search(r'property=["\']og:image["\'][^>]*content=["\']([^"\']+)', page_html) or \
        re.search(r'content=["\']([^"\']+)["\'][^>]*property=["\']og:image', page_html)
    if not m:
        raise RuntimeError("no og:image on the page")
    url = urllib.parse.urljoin(page, html.unescape(m.group(1)))
    host = urllib.parse.urlparse(page).hostname or ""
    b = brand or host.replace("www.", "")
    return get(url), {"source": "brand_page", "url": url, "page": page, "license": "brand's own product image",
                      "author": b, "credit_line": f"Product photo: {b}"}


def strip_tags(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def from_commons(query):
    api = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrnamespace": 6, "gsrsearch": query, "gsrlimit": 12,
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1400, "format": "json"})
    d = json.loads(get(api))
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 1]
    bad = re.compile(r"counterfeit|fake|replica|knock.?off|bootleg|broken|damaged|disassembl|teardown|"
                     r"inside|interior|circuit|pcb|battery|repair|mod(ded|ified)?\b|parody|logo|advert|"
                     r"store|shop|display case|box\b|packaging|manual|custom", re.I)

    def score(p):
        t = p.get("title", "").lower()
        return (-sum(w in t for w in words), p.get("index", 99))

    pages = [p for p in (d.get("query") or {}).get("pages", {}).values() if not bad.search(p.get("title", ""))]
    pages.sort(key=score)
    alts = [p.get("title", "") for p in pages[:5]]
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        if min(ii.get("width", 0), ii.get("height", 0)) < 500:
            continue
        meta = ii.get("extmetadata", {})
        lic = strip_tags(meta.get("LicenseShortName", {}).get("value", ""))
        if not lic or "fair use" in lic.lower() or "non-free" in lic.lower():
            continue
        author = strip_tags(meta.get("Artist", {}).get("value", "")) or "Wikimedia Commons contributor"
        url = ii.get("thumburl") or ii.get("url")
        credit = f"Product photo: {author} / Wikimedia Commons, {lic}"
        return get(url), {"source": "wikimedia_commons", "url": url, "page": ii.get("descriptionurl", ""),
                          "license": lic, "author": author, "credit_line": credit, "title": p.get("title", ""),
                          "alternatives": [a for a in alts if a != p.get("title", "")]}
    raise RuntimeError(f"no usable free-licence image on Commons for '{query}'")


# ---------------------------------------------------------------- cutout
def plain_background(im):
    a = np.asarray(im.convert("RGB"), dtype=np.int16)
    h, w = a.shape[:2]
    pts = [a[0, 0], a[0, w - 1], a[h - 1, 0], a[h - 1, w - 1], a[0, w // 2], a[h - 1, w // 2]]
    return all(p.min() > 232 for p in pts)


def cutout(img):
    im = img.convert("RGB")
    w, h = im.size
    work = im.copy()
    mark = (255, 0, 255)
    for xy in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]:
        ImageDraw.floodfill(work, xy, mark, thresh=38)
    a = np.array(work)
    bg = (a[..., 0] == 255) & (a[..., 1] == 0) & (a[..., 2] == 255)
    alpha = Image.fromarray(np.where(bg, 0, 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    out = im.convert("RGBA")
    out.putalpha(alpha)
    box = alpha.point(lambda v: 255 if v > 20 else 0).getbbox()
    return out.crop(box) if box else out


def rounded(img, r=36):
    im = img.convert("RGBA")
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, im.width - 1, im.height - 1], r, fill=255)
    im.putalpha(m)
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dest")
    ap.add_argument("--image")
    ap.add_argument("--page")
    ap.add_argument("--query")
    ap.add_argument("--brand", default="")
    # backwards compatible: fetch_product.py <page> <dest>
    if len(sys.argv) == 3 and sys.argv[1].startswith("http"):
        sys.argv = [sys.argv[0], sys.argv[2], "--page", sys.argv[1]]
    a = ap.parse_args()

    tries = []
    if a.image:
        tries.append(("press image", lambda: from_image(a.image, a.brand)))
    if a.page:
        tries.append(("brand page", lambda: from_page(a.page, a.brand)))
    if a.query:
        tries.append(("Wikimedia Commons", lambda: from_commons(a.query)))
    if not tries:
        sys.exit("give at least one of --image, --page, --query")

    log = []
    for name, fn in tries:
        try:
            data, info = fn()
            img = Image.open(io.BytesIO(data))
            img.load()
            break
        except Exception as e:  # noqa: BLE001 - every failure just moves down the chain
            msg = f"{name}: {getattr(e, 'code', '') or ''} {e}".strip()
            print("  skipped ->", msg)
            log.append(msg)
    else:
        sys.exit("no product photo found. Make a clean product shot in Flow (no logos/people) "
                 "and pass it with --image file:///path/to/shot.png")

    out = cutout(img) if plain_background(img) else rounded(img)
    if max(out.size) > 1600:
        s = 1600 / max(out.size)
        out = out.resize((int(out.width * s), int(out.height * s)), Image.LANCZOS)
    os.makedirs(os.path.dirname(a.dest) or ".", exist_ok=True)
    out.save(a.dest)
    info["tried"] = log
    info["cutout"] = plain_background(img)
    side = os.path.splitext(a.dest)[0] + ".json"
    with open(side, "w") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)
    print(f"saved {a.dest} from {info['source']} ({info['license']})")
    print(f"credit: {info['credit_line']}")


if __name__ == "__main__":
    main()
