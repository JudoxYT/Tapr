"""Genereert het Tapr-logo en de UI-iconen in assets/.

Alleen nodig voor ontwikkeling:  pip install cairocffi pillow
Daarna:  python tools/make_assets.py
"""
import io
import math
from pathlib import Path

import cairocffi as cairo
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ICONS = ASSETS / "icons"

C1 = (0.545, 0.361, 0.965)   # #8b5cf6 paars
C2 = (0.925, 0.282, 0.600)   # #ec4899 roze
DARK = (0.075, 0.063, 0.137)


def rrect(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def to_pil(surface):
    buf = io.BytesIO()
    surface.write_to_png(buf)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGBA")


def draw_logo(size, simple=False, background=True):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(s)
    ctx.scale(size / 256, size / 256)

    grad = cairo.LinearGradient(0, 0, 256, 256)
    grad.add_color_stop_rgb(0, *C1)
    grad.add_color_stop_rgb(1, *C2)

    if background:
        pad = 8 if size > 32 else 4
        rrect(ctx, pad, pad, 256 - 2 * pad, 256 - 2 * pad, 60)
        ctx.set_source(grad)
        ctx.fill()

    # cassette-body (wit)
    bx, by, bw, bh = 34, 62, 188, 132
    rrect(ctx, bx, by, bw, bh, 20)
    ctx.set_source_rgb(1, 1, 1)
    ctx.fill()

    # venster met de twee spoelen
    wx, wy, ww, wh = 58, 86, 140, 54 if not simple else 62
    rrect(ctx, wx, wy, ww, wh, wh / 2)
    ctx.set_source(grad if background else cairo.SolidPattern(*DARK))
    ctx.fill()

    cy = wy + wh / 2
    r_out = 17 if not simple else 21
    r_in = 7 if not simple else 9
    for cx in (wx + wh / 2, wx + ww - wh / 2):
        ctx.arc(cx, cy, r_out, 0, 2 * math.pi)
        ctx.set_source_rgb(1, 1, 1)
        ctx.fill()
        ctx.arc(cx, cy, r_in, 0, 2 * math.pi)
        ctx.set_source(grad if background else cairo.SolidPattern(*DARK))
        ctx.fill()

    if not simple:
        # het tapekopje onderaan
        ctx.move_to(82, by + bh)
        ctx.line_to(94, 160)
        ctx.line_to(162, 160)
        ctx.line_to(174, by + bh)
        ctx.close_path()
        ctx.set_source(grad if background else cairo.SolidPattern(*DARK))
        ctx.fill()
        for hx in (112, 144):
            ctx.arc(hx, 177, 5, 0, 2 * math.pi)
            ctx.set_source_rgb(1, 1, 1)
            ctx.fill()
    return to_pil(s)


# ---------- UI-iconen (lijnstijl, 2x resolutie) ----------
def icon(name, size=40, color=(0.86, 0.84, 0.93), stroke=2.6):
    def deco(fn):
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
        ctx = cairo.Context(s)
        ctx.scale(size / 20, size / 20)
        ctx.set_source_rgb(*color)
        ctx.set_line_width(stroke / 2)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        fn(ctx)
        to_pil(s).save(ICONS / f"{name}.png")
        return fn
    return deco


def make_icons():
    ICONS.mkdir(parents=True, exist_ok=True)
    variants = {"": (0.86, 0.84, 0.93), "_muted": (0.55, 0.53, 0.65),
                "_ok": (0.13, 0.77, 0.37), "_accent": C1}

    def paste(ctx):
        rrect(ctx, 4.5, 4, 11, 13, 2); ctx.stroke()
        rrect(ctx, 7.5, 2.5, 5, 3, 1); ctx.stroke()

    def folder(ctx):
        ctx.move_to(2.5, 6); ctx.line_to(2.5, 15.5); ctx.line_to(17.5, 15.5); ctx.line_to(17.5, 7.5)
        ctx.line_to(9.5, 7.5); ctx.line_to(8, 5); ctx.line_to(2.5, 5); ctx.close_path(); ctx.stroke()

    def gear(ctx):  # schuifregelaars
        for y, kx in ((5, 13), (10, 7), (15, 12)):
            ctx.move_to(3, y); ctx.line_to(kx - 2.2, y); ctx.move_to(kx + 2.2, y); ctx.line_to(17, y); ctx.stroke()
            ctx.arc(kx, y, 2.2, 0, 2 * math.pi); ctx.stroke()

    def close(ctx):
        ctx.move_to(5.5, 5.5); ctx.line_to(14.5, 14.5); ctx.move_to(14.5, 5.5); ctx.line_to(5.5, 14.5); ctx.stroke()

    def retry(ctx):
        ctx.arc(10, 10, 6, math.radians(-60), math.radians(250)); ctx.stroke()
        ctx.move_to(13, 2.8); ctx.line_to(13.2, 5.3); ctx.line_to(10.7, 5.6); ctx.stroke()

    def check(ctx):
        ctx.move_to(4.5, 10.5); ctx.line_to(8.5, 14); ctx.line_to(15.5, 6); ctx.stroke()

    def music(ctx):
        ctx.move_to(8, 14.5); ctx.line_to(8, 4.5); ctx.line_to(16, 3); ctx.line_to(16, 13); ctx.stroke()
        ctx.arc(6, 14.5, 2, 0, 2 * math.pi); ctx.fill()
        ctx.arc(14, 13, 2, 0, 2 * math.pi); ctx.fill()

    def video(ctx):
        rrect(ctx, 2.5, 5, 11, 10, 2); ctx.stroke()
        ctx.move_to(13.5, 8.5); ctx.line_to(17.5, 6.5); ctx.line_to(17.5, 13.5); ctx.line_to(13.5, 11.5); ctx.stroke()

    def openext(ctx):
        ctx.move_to(11, 3.5); ctx.line_to(16.5, 3.5); ctx.line_to(16.5, 9); ctx.stroke()
        ctx.move_to(16.5, 3.5); ctx.line_to(9, 11); ctx.stroke()
        ctx.move_to(14, 12); ctx.line_to(14, 16.5); ctx.line_to(3.5, 16.5); ctx.line_to(3.5, 6); ctx.line_to(8, 6); ctx.stroke()

    shapes = {"paste": paste, "folder": folder, "settings": gear, "close": close,
              "retry": retry, "check": check, "music": music, "video": video, "open": openext}
    for name, fn in shapes.items():
        for suffix, col in variants.items():
            icon(name + suffix, color=col)(fn)


def make_installer_images():
    """Afbeeldingen voor de Windows-installer (Inno Setup), op 100% en 200%."""
    out = ASSETS / "installer"
    out.mkdir(parents=True, exist_ok=True)
    for scale, suffix in ((1, ""), (2, "@2x")):
        # Grote afbeelding links (welkom- en eindscherm)
        w, h = 164 * scale, 314 * scale
        s = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
        ctx = cairo.Context(s)
        g = cairo.LinearGradient(0, 0, w * 0.6, h)
        g.add_color_stop_rgb(0, 0.10, 0.07, 0.22)
        g.add_color_stop_rgb(0.55, 0.36, 0.17, 0.66)
        g.add_color_stop_rgb(1, *C2)
        ctx.set_source(g)
        ctx.paint()
        img = to_pil(s).convert("RGB")
        logo = draw_logo(96 * scale)
        img.paste(logo, ((w - logo.width) // 2, int(h * 0.30)), logo)
        img.save(out / f"wizard-large{suffix}.bmp")
        # Klein logo rechtsboven
        sz = 55 * scale
        small = Image.new("RGB", (sz, sz), (255, 255, 255))
        lg = draw_logo(sz)
        small.paste(lg, (0, 0), lg)
        small.save(out / f"wizard-small{suffix}.bmp")


def main():
    ASSETS.mkdir(exist_ok=True)
    big = draw_logo(512)
    big.save(ASSETS / "logo.png")
    draw_logo(256).save(ASSETS / "logo-256.png")
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    imgs = [draw_logo(sz, simple=sz <= 24) for sz in sizes]
    imgs[-1].save(ASSETS / "icon.ico", format="ICO", sizes=[(s, s) for s in sizes],
                  append_images=imgs[:-1])
    make_icons()
    make_installer_images()
    print("assets klaar in", ASSETS)


if __name__ == "__main__":
    main()
