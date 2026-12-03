#!/usr/bin/env python3
"""
Get a real product photo for an episode and cut it out (transparent background).

Usage:
    python3 fetch_product.py <brand product page URL> assets/<ep>/product-<name>.png
    python3 fetch_product.py --image <direct image URL> assets/<ep>/product-<name>.png

Takes the page's official share image (og:image), e.g. hersheyland.com/reeses-pieces,
removes the white/plain background, trims it, and saves a PNG the engine's
"product" scene uses. Always credit the brand in the story ("credit": "PRODUCT PHOTO: <BRAND>").
"""
import io, re, sys, urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

UA = {"User-Agent": "Mozilla/5.0 (FilmmortalEngine; +https://filmmortal.com)"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read()


def og_image(page_url):
    html = get(page_url).decode("utf-8", "ignore")
    m = re.search(r'property="og:image"[^>]*content="([^"]+)"', html) or \
        re.search(r'content="([^"]+)"[^>]*property="og:image"', html)
    if not m:
        sys.exit("no og:image on that page - pass --image <url> instead")
    return m.group(1)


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


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[0] == "--image":
        url, dest = args[1], args[2]
    else:
        url, dest = og_image(args[0]), args[1]
    print("image:", url)
    cutout(Image.open(io.BytesIO(get(url)))).save(dest)
    print("saved:", dest)
