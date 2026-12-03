"""Bakes what the per-project share images are drawn from into brand/og-kit.bin, so the server needs nothing but the
standard library: Manrope's letters as alpha masks (a few sizes and weights), the logo and the three verdict pills.

Run it again only when the look changes:  python tools/build_og_kit.py path/to/Manrope[wght].ttf
Needs Pillow here (never on the server). Manrope is © The Manrope Project Authors, SIL Open Font License 1.1."""
import json, os, sys, zlib
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
BRAND = os.path.join(HERE, "..", "brand")
BG = (15, 20, 29)          # #0F141D, the site's background
INK = (15, 20, 29)         # the pill's words
VERDICTS = {"worth": ("Worth it", (63, 207, 142)), "maybe": ("Maybe", (242, 181, 68)), "not": ("Not worth it", (242, 109, 109))}
# style: (weight, size). Big enough to read when LinkedIn and others show the card as a small thumbnail.
# The name shrinks through three sizes before it is cut.
STYLES = {"name112": (800, 112), "name92": (800, 92), "name76": (800, 76), "owner": (600, 40), "reason": (600, 46),
          "stat": (700, 40), "meta": (600, 30)}
CHARS = [chr(c) for c in range(32, 127)] + list("·…–—’‘“”•×é")


def font(path, weight, size):
    f = ImageFont.truetype(path, size)
    f.set_variation_by_axes([weight])
    return f


def glyphs(path, weight, size, blob):
    f = font(path, weight, size)
    asc, desc = f.getmetrics()
    shape = lambda ch: (f.getbbox(ch, anchor="ls"), Image.Image()._new(f.getmask(ch)).tobytes())
    notdef = shape(chr(0xFFFF))
    out = {}
    for ch in CHARS:
        adv = f.getlength(ch)
        x0, y0, x1, y1 = f.getbbox(ch, anchor="ls")
        w, h = x1 - x0, y1 - y0
        if ch == " " or w <= 0 or h <= 0:
            out[ch] = [round(adv, 2), 0, 0, 0, 0, 0]
            continue
        if ch not in " " and shape(ch) == notdef:  # the font has no such letter
            continue
        im = Image.new("L", (w, h), 0)
        ImageDraw.Draw(im).text((-x0, -y0), ch, fill=255, font=f, anchor="ls")
        out[ch] = [round(adv, 2), x0, y0, w, h, len(blob)]
        blob += im.tobytes()
    return {"ascent": asc, "descent": desc, "g": out}


def rgb(im, blob):
    im = im.convert("RGB")
    entry = [im.width, im.height, len(blob)]
    blob += im.tobytes()
    return entry


def pill(path, word, colour, scale=4):
    f = font(path, 800, 46 * scale)
    tw = f.getlength(word)
    h, pad = 84 * scale, 36 * scale
    w = int(tw + 2 * pad)
    im = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=colour)
    d.text((w / 2, h / 2), word, fill=INK, font=f, anchor="mm")
    return im.resize((w // scale, h // scale), Image.LANCZOS)


def main(path):
    blob = bytearray()
    head = {"bg": BG, "styles": {}, "images": {}}
    for name, (weight, size) in STYLES.items():
        head["styles"][name] = glyphs(path, weight, size, blob)
    logo = Image.open(os.path.join(BRAND, "logo-dark.png")).convert("RGBA")
    logo = logo.resize((round(logo.width * 44 / logo.height), 44), Image.LANCZOS)
    flat = Image.new("RGBA", logo.size, BG + (255,))
    head["images"]["logo"] = rgb(Image.alpha_composite(flat, logo), blob)
    for v, (word, colour) in VERDICTS.items():
        head["images"]["pill_" + v] = rgb(pill(path, word, colour), blob)
    h = json.dumps(head, separators=(",", ":")).encode()
    data = zlib.compress(len(h).to_bytes(4, "big") + h + bytes(blob), 9)
    with open(os.path.join(BRAND, "og-kit.bin"), "wb") as f:
        f.write(data)
    print(f"og-kit.bin: {len(data) // 1024} KB, {sum(len(s['g']) for s in head['styles'].values())} glyphs")


if __name__ == "__main__":
    main(sys.argv[1])
