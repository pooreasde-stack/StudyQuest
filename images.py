"""
NOVA TRADE - موتور تولید کارت‌های گرافیکی (نئون / گلس / چارت)
فقط Pillow + numpy. همه‌ی متن‌های داخل تصاویر لاتین هستند تا نیازی به فونت فارسی نباشه.
"""
import io
import math
import random
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H = 1280, 720
FONTS = Path(__file__).parent / "assets" / "fonts"

GREEN = (22, 242, 160)
RED = (255, 77, 109)
GOLD = (255, 200, 87)
CYAN = (56, 189, 248)
PURPLE = (139, 92, 246)
PINK = (244, 114, 182)
WHITE = (255, 255, 255)
MUTED = (150, 160, 185)


# ───────────────────────── ابزارهای پایه ─────────────────────────
def font(size, weight="Bold"):
    return ImageFont.truetype(str(FONTS / f"Poppins-{weight}.ttf"), size)


def rgba(c, a=255):
    return (c[0], c[1], c[2], a)


def make_bg(accent=GREEN, accent2=PURPLE, grid=True):
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    t = (y / H)[..., None]
    base = np.array((6, 8, 18), np.float32) * (1 - t) + np.array((11, 15, 32), np.float32) * t

    def radial(cx, cy, r, color, s):
        d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r
        a = np.clip(1 - d, 0, 1) ** 2 * s
        return a[..., None] * np.array(color, np.float32)

    base = base + radial(W * 0.88, H * 0.05, 760, accent, 0.55) + radial(W * 0.02, H * 1.0, 680, accent2, 0.5)
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")
    if grid:
        g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(g)
        for gx in range(0, W, 80):
            d.line([(gx, 0), (gx, H)], fill=(255, 255, 255, 9))
        for gy in range(0, H, 80):
            d.line([(0, gy), (W, gy)], fill=(255, 255, 255, 9))
        img = Image.alpha_composite(img, g)
    return img


def glow(img, layer, blur=14, passes=1):
    g = layer.filter(ImageFilter.GaussianBlur(blur))
    for _ in range(passes):
        img = Image.alpha_composite(img, g)
    return Image.alpha_composite(img, layer)


def text(img, xy, s, f, fill=WHITE, anchor="la", glow_color=None, blur=14, passes=1):
    if glow_color:
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).text(xy, s, font=f, fill=rgba(glow_color), anchor=anchor)
        g = layer.filter(ImageFilter.GaussianBlur(blur))
        for _ in range(passes):
            img = Image.alpha_composite(img, g)
    ImageDraw.Draw(img).text(xy, s, font=f, fill=rgba(fill), anchor=anchor)
    return img


def glass(img, box, radius=26, fill=(255, 255, 255, 14), border=(255, 255, 255, 38), shadow=True):
    if shadow:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle(
            [box[0], box[1] + 10, box[2], box[3] + 10], radius, fill=(0, 0, 0, 110))
        img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(18)))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius, fill=fill, outline=border, width=2)
    return Image.alpha_composite(img, layer)


def pill(img, center, s, f, color, filled=True, pad=(26, 12), text_color=(6, 9, 20), glow_it=True):
    d = ImageDraw.Draw(img)
    l, t, r, b = d.textbbox((0, 0), s, font=f)
    w, h = r - l + pad[0] * 2, b - t + pad[1] * 2
    x0, y0 = center[0] - w / 2, center[1] - h / 2
    box = [x0, y0, x0 + w, y0 + h]
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    if filled:
        ld.rounded_rectangle(box, h / 2, fill=rgba(color))
    else:
        ld.rounded_rectangle(box, h / 2, fill=rgba(color, 30), outline=rgba(color), width=2)
    img = glow(img, layer, 12) if glow_it else Image.alpha_composite(img, layer)
    ImageDraw.Draw(img).text(center, s, font=f, fill=rgba(text_color if filled else color), anchor="mm")
    return img, w


def dashed(draw, p0, p1, fill, width=2, dash=14, gap=10):
    x0, y0 = p0
    x1, y1 = p1
    length = math.hypot(x1 - x0, y1 - y0)
    if length == 0:
        return
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    pos = 0
    while pos < length:
        e = min(pos + dash, length)
        draw.line([(x0 + ux * pos, y0 + uy * pos), (x0 + ux * e, y0 + uy * e)], fill=fill, width=width)
        pos += dash + gap


def lin_grad(size, c1, c2, direction=(1, 1)):
    w, h = size
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (x / w * direction[0] + y / h * direction[1]) / (abs(direction[0]) + abs(direction[1]))
    t = np.clip(t, 0, 1)[..., None]
    arr = np.array(c1, np.float32) * (1 - t) + np.array(c2, np.float32) * t
    return Image.fromarray(arr.astype(np.uint8)).convert("RGBA")


def to_bytes(img):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92, optimize=True)
    return buf.getvalue()


# ───────────────────────── داده و چارت ─────────────────────────
def gen_candles(n, seed, drift=0.0, vol=1.0, start=100.0):
    rnd = random.Random(seed)
    p, out = start, []
    for _ in range(n):
        o = p
        c = o + rnd.gauss(drift, 1.7 * vol)
        hi = max(o, c) + abs(rnd.gauss(0, 0.9 * vol))
        lo = min(o, c) - abs(rnd.gauss(0, 0.9 * vol))
        out.append((o, hi, lo, c))
        p = c
    return out


def ema(values, span):
    k = 2 / (span + 1)
    out, e = [], values[0]
    for v in values:
        e = v * k + e * (1 - k)
        out.append(e)
    return out


def draw_candles(img, box, candles, lo, hi, alpha=255, width_ratio=0.58, x_end_ratio=1.0):
    x0, y0, x1, y1 = box
    x1 = x0 + (x1 - x0) * x_end_ratio

    def Y(v):
        return y1 - (v - lo) / (hi - lo) * (box[3] - y0)

    n = len(candles)
    step = (x1 - x0) / n
    bw = step * width_ratio
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i, (o, h, l, c) in enumerate(candles):
        cx = x0 + step * (i + 0.5)
        col = GREEN if c >= o else RED
        d.line([(cx, Y(h)), (cx, Y(l))], fill=rgba(col, alpha), width=2)
        top, bot = Y(max(o, c)), Y(min(o, c))
        d.rounded_rectangle([cx - bw / 2, top, cx + bw / 2, max(bot, top + 3)], radius=2, fill=rgba(col, alpha))
    img = glow(img, layer, 9)
    xs = [x0 + step * (i + 0.5) for i in range(n)]
    return img, Y, xs


def draw_line(img, pts, color, width=4, alpha=255, blur=10):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).line(pts, fill=rgba(color, alpha), width=width, joint="curve")
    return glow(img, layer, blur, passes=2)


def chart_panel(img, box, candles, style, accent, extra_pad=0.12, panel=True):
    """پنل گلس + کندل + اورلی اندیکاتور. خروجی: img, Y, xs, (lo,hi)"""
    if panel:
        img = glass(img, box, radius=30)
    px0, py0, px1, py1 = box
    inner = (px0 + 28, py0 + 28, px1 - 28, py1 - 28)
    if style == "osc":
        inner = (inner[0], inner[1], inner[2], inner[1] + (inner[3] - inner[1]) * 0.66)
    lo = min(c[2] for c in candles)
    hi = max(c[1] for c in candles)
    pad = (hi - lo) * extra_pad
    lo, hi = lo - pad, hi + pad
    img, Y, xs = draw_candles(img, inner, candles, lo, hi, alpha=235)
    closes = [c[3] for c in candles]

    if style == "ribbon":
        for span, a in zip((5, 8, 13, 21, 34), (255, 220, 190, 160, 130)):
            e = ema(closes, span)
            col = tuple(int(accent[k] * (1 - span / 50) + PURPLE[k] * span / 50) for k in range(3))
            img = draw_line(img, [(x, Y(v)) for x, v in zip(xs, e)], col, 3, a, 8)
    elif style == "bands":
        mid = ema(closes, 10)
        sd = [np.std(closes[max(0, i - 10): i + 1]) for i in range(len(closes))]
        up = [m + 2.0 * s + 0.6 for m, s in zip(mid, sd)]
        dn = [m - 2.0 * s - 0.6 for m, s in zip(mid, sd)]
        fill = Image.new("RGBA", img.size, (0, 0, 0, 0))
        poly = [(x, Y(v)) for x, v in zip(xs, up)] + [(x, Y(v)) for x, v in zip(reversed(xs), reversed(dn))]
        ImageDraw.Draw(fill).polygon(poly, fill=rgba(accent, 26))
        img = Image.alpha_composite(img, fill)
        img = draw_line(img, [(x, Y(v)) for x, v in zip(xs, up)], accent, 3, 230, 8)
        img = draw_line(img, [(x, Y(v)) for x, v in zip(xs, dn)], accent, 3, 230, 8)
        img = draw_line(img, [(x, Y(v)) for x, v in zip(xs, mid)], WHITE, 2, 150, 4)
    elif style == "supertrend":
        e = ema(closes, 9)
        for i in range(1, len(xs)):
            up = closes[i] >= e[i]
            off = -2.4 if up else 2.4
            col = GREEN if up else RED
            seg = [(xs[i - 1], Y(e[i - 1] + (-2.4 if closes[i - 1] >= e[i - 1] else 2.4))),
                   (xs[i], Y(e[i] + off))]
            img = draw_line(img, seg, col, 5, 255, 8)
    elif style == "osc":
        mom = [closes[i] - closes[max(0, i - 6)] for i in range(len(closes))]
        mx = max(abs(m) for m in mom) or 1
        oy0, oy1 = inner[3] + 34, py1 - 28
        mid_y = (oy0 + oy1) / 2
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        step = (inner[2] - inner[0]) / len(mom)
        for i, m in enumerate(mom):
            cx = xs[i]
            h = m / mx * (oy1 - oy0) / 2
            col = accent if m >= 0 else PINK
            d.rounded_rectangle([cx - step * 0.3, min(mid_y, mid_y - h), cx + step * 0.3, max(mid_y, mid_y - h)],
                                radius=2, fill=rgba(col, 230))
        d.line([(inner[0], mid_y), (inner[2], mid_y)], fill=(255, 255, 255, 50), width=1)
        img = glow(img, layer, 8)
        sm = ema(mom, 4)
        img = draw_line(img, [(x, mid_y - v / mx * (oy1 - oy0) / 2) for x, v in zip(xs, sm)], WHITE, 3, 220, 6)
    return img, Y, xs, (lo, hi)


# ───────────────────────── کارت‌ها ─────────────────────────
@lru_cache(maxsize=1)
def home_banner():
    img = make_bg(GREEN, PURPLE)
    candles = gen_candles(34, seed=7, drift=0.42, vol=1.1)
    lo, hi = min(c[2] for c in candles), max(c[1] for c in candles)
    img, Y, xs = draw_candles(img, (690, 80, 1240, 540), candles, lo - 3, hi + 3, alpha=200)
    ma = ema([c[3] for c in candles], 6)
    img = draw_line(img, [(x, Y(v)) for x, v in zip(xs, ma)], CYAN, 5, 255, 12)

    img, pw = pill(img, (186, 118), "      LIVE MARKET  ·  24/7", font(21, "Medium"), GREEN, filled=False)
    dot = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dx = 186 - pw / 2 + 34
    ImageDraw.Draw(dot).ellipse([dx - 7, 111, dx + 7, 125], fill=rgba(GREEN))
    img = glow(img, dot, 8, 2)
    img = text(img, (64, 150), "NOVA", font(150), WHITE, glow_color=GREEN, blur=26)
    img = text(img, (64, 292), "TRADE", font(150), GREEN, glow_color=GREEN, blur=30, passes=2)
    img = text(img, (70, 470), "Pro Indicators  ·  VIP Signals  ·  Smart Alerts", font(27, "Regular"), (180, 190, 215))

    stats = [("87%", "WIN RATE"), ("12K+", "TRADERS"), ("24/7", "SIGNALS")]
    for i, (big, small) in enumerate(stats):
        x = 64 + i * 262
        img = glass(img, (x, 548, x + 238, 656), radius=22)
        img = text(img, (x + 28, 566), big, font(40), WHITE, glow_color=GREEN if i == 0 else CYAN, blur=12)
        img = text(img, (x + 30, 620), small, font(15, "Medium"), MUTED)
    return to_bytes(img)


@lru_cache(maxsize=1)
def plans_banner():
    img = make_bg(GOLD, PURPLE)
    img = text(img, (W / 2, 52), "CHOOSE YOUR PLAN", font(34), WHITE, anchor="mm", glow_color=GOLD, blur=16)
    plans = [
        ("SILVER", "$19", "/ month", CYAN, ["Daily signals", "Basic indicators", "Community chat"], False),
        ("GOLD", "$49", "/ month", GOLD, ["Unlimited signals", "All indicators", "Private VIP channel", "Priority support"], True),
        ("PLATINUM", "$149", "lifetime", PURPLE, ["Everything in Gold", "1-on-1 coaching", "Early access tools", "Lifetime updates"], False),
    ]
    cw, gap, x0 = 360, 40, 60
    for i, (name, price, per, col, perks, hot) in enumerate(plans):
        x = x0 + i * (cw + gap)
        top, bot = (96, 690) if hot else (136, 668)
        img = glass(img, (x, top, x + cw, bot), radius=34,
                    fill=rgba(col, 26 if hot else 12), border=rgba(col, 220 if hot else 70))
        if hot:
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(layer).rounded_rectangle((x, top, x + cw, bot), 34, outline=rgba(col, 255), width=3)
            img = glow(img, layer, 16, 2)
            img, _ = pill(img, (x + cw / 2, top), "MOST POPULAR", font(17), col)
        ty = top + 56
        img = text(img, (x + cw / 2, ty), name, font(26), col, anchor="mm", glow_color=col, blur=10)
        img = text(img, (x + cw / 2, ty + 78), price, font(76 if hot else 68), WHITE, anchor="mm",
                   glow_color=col, blur=18)
        img = text(img, (x + cw / 2, ty + 138), per, font(20, "Regular"), MUTED, anchor="mm")
        d = ImageDraw.Draw(img)
        d.line([(x + 40, ty + 170), (x + cw - 40, ty + 170)], fill=(255, 255, 255, 40), width=1)
        for j, perk in enumerate(perks):
            py = ty + 214 + j * 52
            d.ellipse([x + 42, py - 12, x + 66, py + 12], fill=rgba(col, 255))
            d.line([(x + 48, py), (x + 53, py + 5), (x + 61, py - 5)], fill=(6, 9, 20), width=3)
            d.text((x + 82, py), perk, font=font(21, "Medium"), fill=(225, 230, 245), anchor="lm")
    return to_bytes(img)


@lru_cache(maxsize=16)
def indicator_card(name, tag, price, accent, style, seed):
    img = make_bg(accent, PURPLE)
    candles = gen_candles(38, seed=seed, drift=0.3, vol=1.0)
    img, Y, xs, _ = chart_panel(img, (500, 70, 1230, 650), candles, style, accent)
    img, _ = pill(img, (64 + 70, 122), tag, font(20), accent, filled=False)
    words = name.split()
    img = text(img, (64, 168), words[0], font(76), WHITE, glow_color=accent, blur=20)
    img = text(img, (64, 262), " ".join(words[1:]) or " ", font(76), accent, glow_color=accent, blur=24, passes=2)
    img = text(img, (68, 392), "INDICATOR  ·  TradingView", font(22, "Regular"), MUTED)
    img = glass(img, (64, 500, 330, 640), radius=26, fill=rgba(accent, 28), border=rgba(accent, 160))
    img = text(img, (84, 520), "PRICE", font(16, "Medium"), MUTED)
    img = text(img, (84, 548), f"${price}", font(62), WHITE, glow_color=accent, blur=14)
    return to_bytes(img)


def _price_fmt(p):
    if p >= 1000:
        return f"{p:,.1f}"
    if p >= 10:
        return f"{p:,.2f}"
    return f"{p:.4f}"


def signal_card(pair, side, seed, base, tf="H4", vip=False):
    long_ = side == "LONG"
    col = GREEN if long_ else RED
    img = make_bg(col, PURPLE)
    candles = gen_candles(36, seed=seed, drift=0.42 if long_ else -0.42, vol=0.9)
    entry = candles[-1][3]
    atr = 2.3
    sgn = 1 if long_ else -1
    lv = {
        "TP3": entry + sgn * atr * 5.0,
        "TP2": entry + sgn * atr * 3.0,
        "TP1": entry + sgn * atr * 1.6,
        "ENTRY": entry,
        "SL": entry - sgn * atr * 1.7,
    }
    allv = [c[1] for c in candles] + [c[2] for c in candles] + list(lv.values())
    lo, hi = min(allv) - 1.2, max(allv) + 1.2

    def price(v):
        return base * (1 + (v - 100) * 0.0035)

    box = (40, 128, 1240, 682)
    img = glass(img, box, radius=30)
    inner = (68, 150, 1000, 660)
    img, Y, xs = draw_candles(img, inner, candles, lo, hi, alpha=235, x_end_ratio=0.69)

    zone = Image.new("RGBA", img.size, (0, 0, 0, 0))
    zd = ImageDraw.Draw(zone)
    zx0 = xs[-1] + 8
    zd.rectangle([zx0, min(Y(lv["ENTRY"]), Y(lv["TP3"])), 1000, max(Y(lv["ENTRY"]), Y(lv["TP3"]))], fill=rgba(GREEN, 22))
    zd.rectangle([zx0, min(Y(lv["ENTRY"]), Y(lv["SL"])), 1000, max(Y(lv["ENTRY"]), Y(lv["SL"]))], fill=rgba(RED, 26))
    img = Image.alpha_composite(img, zone)

    d = ImageDraw.Draw(img)
    for name, v in lv.items():
        c = RED if name == "SL" else (WHITE if name == "ENTRY" else GREEN)
        y = Y(v)
        dashed(d, (inner[0], y), (1000, y), rgba(c, 150 if name != "ENTRY" else 210), 2)
    for name, v in lv.items():
        c = RED if name == "SL" else (WHITE if name == "ENTRY" else GREEN)
        y = Y(v)
        locked = vip is False and name in ("TP2", "TP3")
        label = f"{name}   " + ("VIP ONLY" if locked else _price_fmt(price(v)))
        img, _ = pill(img, (1128, y), label, font(18, "Bold" if not locked else "Medium"),
                      c if not locked else MUTED, filled=not locked, pad=(16, 7), glow_it=not locked)
    img = text(img, (60, 52), pair, font(58), WHITE, anchor="lm", glow_color=col, blur=16)
    wpair = ImageDraw.Draw(img).textlength(pair, font=font(58))
    img, _ = pill(img, (60 + wpair + 76, 52), side, font(24), col)
    img, _ = pill(img, (60 + wpair + 190, 52), tf, font(20, "Medium"), MUTED, filled=False, pad=(20, 8))
    rr = abs(lv["TP2"] - lv["ENTRY"]) / abs(lv["SL"] - lv["ENTRY"])
    img = text(img, (1240, 40), "RISK / REWARD", font(15, "Medium"), MUTED, anchor="ra")
    img = text(img, (1240, 62), f"1 : {rr:.1f}", font(34), GOLD, anchor="ra", glow_color=GOLD, blur=10)
    info = {k.lower(): _price_fmt(price(v)) for k, v in lv.items()}
    info["rr"] = f"1:{rr:.1f}"
    return to_bytes(img), info


def performance_card(period="MONTH", seed=1):
    mult = {"WEEK": (0.5, 12, "+38.2%", "91.7%", "142"),
            "MONTH": (0.55, 30, "+112.6%", "87.4%", "486"),
            "YEAR": (0.6, 90, "+412.8%", "84.9%", "1,284")}[period]
    drift, n, profit, win, count = mult
    img = make_bg(GREEN, CYAN)
    img = text(img, (60, 56), "PERFORMANCE", font(46), WHITE, anchor="lm", glow_color=CYAN, blur=14)
    img, _ = pill(img, (1180, 56), f"LAST {period}", font(20), GREEN, filled=False)
    stats = [("TOTAL PROFIT", profit, GREEN), ("WIN RATE", win, CYAN), ("SIGNALS", count, GOLD)]
    for i, (lab, val, col) in enumerate(stats):
        x = 60 + i * 400
        img = glass(img, (x, 110, x + 360, 232), radius=26, fill=rgba(col, 16), border=rgba(col, 110))
        img = text(img, (x + 30, 128), lab, font(16, "Medium"), MUTED)
        img = text(img, (x + 30, 156), val, font(52), WHITE, glow_color=col, blur=14)
    # equity
    rnd = random.Random(seed * 11 + n)
    pts, v = [], 0.0
    for _ in range(n):
        v += rnd.gauss(drift * 0.8, 1.2)
        pts.append(v)
    lo, hi = min(pts), max(pts)
    box = (60, 262, 1220, 620)
    img = glass(img, box, radius=30)
    x0, y0, x1, y1 = 100, 292, 1180, 592
    xy = [(x0 + (x1 - x0) * i / (n - 1), y1 - (p - lo) / (hi - lo) * (y1 - y0)) for i, p in enumerate(pts)]
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).polygon(xy + [(x1, y1), (x0, y1)], fill=255)
    grad = np.zeros((H, W), np.float32)
    yy = np.arange(H, dtype=np.float32)[:, None]
    grad[:] = np.clip(1 - (yy - y0) / (y1 - y0), 0, 1) * 0.55
    gmask = ImageChops.multiply(mask, Image.fromarray((grad * 255).astype(np.uint8)))
    fill = Image.new("RGBA", img.size, rgba(GREEN, 0))
    fill.putalpha(gmask)
    fill = Image.composite(Image.new("RGBA", img.size, rgba(GREEN, 255)), Image.new("RGBA", img.size, (0, 0, 0, 0)), gmask)
    fill.putalpha(gmask)
    img = Image.alpha_composite(img, fill)
    img = draw_line(img, xy, GREEN, 6, 255, 14)
    ex, ey = xy[-1]
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse([ex - 11, ey - 11, ex + 11, ey + 11], fill=rgba(WHITE))
    img = glow(img, layer, 14, 3)
    # آخرین نتایج
    rr = random.Random(seed + 5)
    d = ImageDraw.Draw(img)
    img = text(img, (60, 662), "LAST RESULTS", font(15, "Medium"), MUTED, anchor="lm")
    for i in range(14):
        win_ = rr.random() < 0.86
        cx = 250 + i * 46
        c = GREEN if win_ else RED
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse([cx - 14, 648, cx + 14, 676], fill=rgba(c))
        img = glow(img, layer, 8)
    return to_bytes(img)


def vip_card(tier, name, uid):
    palette = {
        "FREE": ((38, 48, 78), (14, 18, 36), CYAN),
        "SILVER": ((170, 190, 220), (50, 64, 96), CYAN),
        "GOLD": ((255, 205, 90), (120, 70, 10), GOLD),
        "PLATINUM": ((150, 110, 255), (30, 20, 90), PURPLE),
    }
    c1, c2, acc = palette[tier]
    img = make_bg(acc, PURPLE)
    cw, ch = 960, 540
    cx, cy = (W - cw) // 2, (H - ch) // 2
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([cx, cy + 24, cx + cw, cy + ch + 24], 44, fill=rgba(acc, 120))
    img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(46)))
    card = lin_grad((cw, ch), c1, c2, (1, 1.2))
    deco = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    for r, a in ((420, 22), (330, 28), (240, 34)):
        dd.ellipse([cw - r + 60, -r // 2 + 40, cw + 60, r // 2 + 40 + r // 2], outline=(255, 255, 255, a), width=3)
    dd.polygon([(0, ch), (cw * 0.55, ch), (cw * 0.75, 0), (cw * 0.3, 0)], fill=(255, 255, 255, 12))
    card = Image.alpha_composite(card, deco)
    mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, cw - 1, ch - 1], 44, fill=255)
    card.putalpha(mask)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    layer.paste(card, (cx, cy))
    img = Image.alpha_composite(img, layer)
    dark = tier in ("FREE", "PLATINUM", "GOLD")
    tc = WHITE if dark else (14, 20, 40)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([cx + 56, cy + 150, cx + 150, cy + 222], 14, fill=(255, 220, 140, 235) if tier != "FREE" else (120, 140, 190, 235))
    for k in range(1, 4):
        d.line([(cx + 56, cy + 150 + k * 18), (cx + 150, cy + 150 + k * 18)], fill=(90, 60, 10, 120), width=2)
    d.line([(cx + 103, cy + 150), (cx + 103, cy + 222)], fill=(90, 60, 10, 120), width=2)
    img = text(img, (cx + 56, cy + 52), "NOVA TRADE", font(34), tc, anchor="lm")
    img = text(img, (cx + cw - 56, cy + 52), f"{tier}  MEMBER", font(30), tc, anchor="rm",
               glow_color=acc if tier != "SILVER" else None, blur=10)
    digits = f"{uid:016d}"[-16:]
    num = "   ".join(digits[i:i + 4] for i in range(0, 16, 4))
    img = text(img, (cx + 56, cy + 300), num, font(44, "Medium"), tc, anchor="lm")
    img = text(img, (cx + 56, cy + 400), "MEMBER", font(15, "Medium"), tc, anchor="lm")
    shown = name.upper() if name and name.isascii() else "VIP TRADER"
    img = text(img, (cx + 56, cy + 436), shown[:22], font(32), tc, anchor="lm")
    img = text(img, (cx + cw - 56, cy + 400), "VALID THRU", font(15, "Medium"), tc, anchor="rm")
    exp = "∞" if tier == "PLATINUM" else ("--/--" if tier == "FREE" else "12/27")
    img = text(img, (cx + cw - 56, cy + 436), exp, font(32), tc, anchor="rm")
    return to_bytes(img)


@lru_cache(maxsize=1)
def success_card():
    img = make_bg(GREEN, CYAN)
    cx, cy = W // 2, 300
    for r, a in ((250, 14), (200, 22), (150, 36)):
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse([cx - r, cy - r, cx + r, cy + r], outline=rgba(GREEN, a * 4), width=4,
                                      fill=rgba(GREEN, a))
        img = glow(img, layer, 12)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse([cx - 96, cy - 96, cx + 96, cy + 96], fill=rgba(GREEN))
    img = glow(img, layer, 26, 2)
    d = ImageDraw.Draw(img)
    d.line([(cx - 44, cy + 2), (cx - 12, cy + 36), (cx + 48, cy - 34)], fill=(6, 20, 20), width=24, joint="curve")
    img = text(img, (W / 2, 548), "PAYMENT CONFIRMED", font(54), WHITE, anchor="mm", glow_color=GREEN, blur=18)
    img = text(img, (W / 2, 612), "VIP ACCESS ACTIVATED", font(26, "Medium"), GREEN, anchor="mm")
    return to_bytes(img)


@lru_cache(maxsize=8)
def section_card(title, subtitle, glyph, accent):
    img = make_bg(accent, PURPLE)
    candles = gen_candles(30, seed=len(title) * 13, drift=0.25)
    lo, hi = min(c[2] for c in candles), max(c[1] for c in candles)
    img, _, _ = draw_candles(img, (40, 360, 1240, 700), candles, lo - 2, hi + 2, alpha=60)
    cx, cy = 1010, 250
    for r, a in ((190, 14), (140, 26)):
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse([cx - r, cy - r, cx + r, cy + r], outline=rgba(accent, 180), width=3, fill=rgba(accent, a))
        img = glow(img, layer, 10)
    img = text(img, (cx, cy + 4), glyph, font(120), WHITE, anchor="mm", glow_color=accent, blur=22, passes=2)
    words = title.split()
    img = text(img, (64, 150), words[0], font(96), WHITE, glow_color=accent, blur=22)
    if len(words) > 1:
        img = text(img, (64, 262), " ".join(words[1:]), font(96), accent, glow_color=accent, blur=26, passes=2)
    img = text(img, (68, 400), subtitle, font(28, "Regular"), (185, 195, 220))
    return to_bytes(img)


if __name__ == "__main__":
    out = Path("preview")
    out.mkdir(exist_ok=True)
    (out / "home.jpg").write_bytes(home_banner())
    (out / "plans.jpg").write_bytes(plans_banner())
    for i, (n, t, p, a, s) in enumerate([
        ("Ghost Trend Pro", "TREND", 39, GREEN, "supertrend"),
        ("Quantum Oscillator", "MOMENTUM", 29, PURPLE, "osc"),
        ("Whale Radar", "VOLUME", 59, CYAN, "bands"),
        ("Liquidity Sniper", "SMC", 69, GOLD, "ribbon"),
    ]):
        (out / f"ind{i}.jpg").write_bytes(indicator_card(n, t, p, a, s, 40 + i))
    (out / "sig_long.jpg").write_bytes(signal_card("BTC/USDT", "LONG", 3, 97000)[0])
    (out / "sig_short.jpg").write_bytes(signal_card("ETH/USDT", "SHORT", 8, 3400, vip=True)[0])
    (out / "perf.jpg").write_bytes(performance_card("MONTH"))
    (out / "vip_gold.jpg").write_bytes(vip_card("GOLD", "Ali Trader", 4821093711562048))
    (out / "vip_free.jpg").write_bytes(vip_card("FREE", "", 123456789))
    (out / "success.jpg").write_bytes(success_card())
    (out / "academy.jpg").write_bytes(section_card("Trading Academy", "Learn · Practice · Profit", "A+", CYAN))
    print("ok")
