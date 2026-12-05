"""کارت گرافیکی داشبورد آمار (برای پنل ادمین) — از ابزارهای images.py استفاده می‌کنه."""
from PIL import ImageDraw

import images as im


def stats_card(days, labels, today, limit, win_rate, closed, long_n, short_n, users, vip):
    """
    days/labels : تعداد سیگنال و برچسب ۷ روز اخیر
    today/limit : امروز و سقف روزانه (limit=0 یعنی نامحدود)
    win_rate    : درصد موفقیت یا None
    """
    img = im.make_bg(im.GREEN, im.PURPLE)
    img = im.text(img, (60, 52), "Performance Dashboard", im.font(46), im.WHITE, anchor="lm",
                  glow_color=im.GREEN, blur=14)

    # ── امروز + نوار سقف روزانه ──
    img = im.glass(img, (40, 110, 470, 420), radius=28)
    img = im.text(img, (72, 150), "TODAY", im.font(18, "Medium"), im.MUTED)
    img = im.text(img, (72, 235), str(today), im.font(110), im.WHITE, anchor="lm", glow_color=im.GREEN, blur=18)
    w = ImageDraw.Draw(img).textlength(str(today), font=im.font(110))
    img = im.text(img, (72 + w + 14, 262), f"/ {limit}" if limit else "/ ∞", im.font(36, "Medium"), im.MUTED, anchor="lm")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([72, 330, 438, 350], radius=10, fill=(44, 52, 78))
    frac = min(1, today / limit) if limit else 0
    if frac:
        col = im.RED if frac >= 1 else (im.GOLD if frac >= 0.7 else im.GREEN)
        d.rounded_rectangle([72, 330, 72 + int(366 * frac), 350], radius=10, fill=col)
    img = im.text(img, (72, 385), "DAILY SIGNALS", im.font(16, "Medium"), im.MUTED)

    # ── نمودار ۷ روز اخیر ──
    img = im.glass(img, (500, 110, 1240, 420), radius=28)
    img = im.text(img, (532, 150), "LAST 7 DAYS", im.font(18, "Medium"), im.MUTED)
    d = ImageDraw.Draw(img)
    mx = max(max(days), 1)
    base_y, top_y, x0, step = 372, 190, 545, 98
    for i, (v, lb) in enumerate(zip(days, labels)):
        x = x0 + i * step
        h = int((base_y - top_y) * v / mx)
        is_today = i == len(days) - 1
        d.rounded_rectangle([x, base_y - max(h, 4), x + 56, base_y], radius=10,
                            fill=im.GREEN if is_today else (130, 140, 175))
        img = im.text(img, (x + 28, base_y - max(h, 4) - 16), str(v), im.font(20), im.WHITE, anchor="mm")
        img = im.text(img, (x + 28, base_y + 24), lb, im.font(15, "Medium"), im.MUTED, anchor="mm")
        d = ImageDraw.Draw(img)

    # ── کارت‌های پایین ──
    boxes = [(40, 450, 440, 680), (460, 450, 840, 680), (860, 450, 1240, 680)]
    for b in boxes:
        img = im.glass(img, b, radius=28)

    img = im.text(img, (72, 490), "WIN RATE", im.font(18, "Medium"), im.MUTED)
    wr = f"{win_rate}%" if win_rate is not None else "—"
    img = im.text(img, (72, 580), wr, im.font(84), im.GOLD, anchor="lm", glow_color=im.GOLD, blur=16)
    img = im.text(img, (72, 650), f"{closed} closed signals", im.font(18, "Regular"), im.MUTED)

    img = im.text(img, (492, 490), "LONG / SHORT", im.font(18, "Medium"), im.MUTED)
    img = im.text(img, (492, 580), str(long_n), im.font(64), im.GREEN, anchor="lm", glow_color=im.GREEN, blur=14)
    lw = ImageDraw.Draw(img).textlength(str(long_n), font=im.font(64))
    img = im.text(img, (492 + lw + 22, 580), "/", im.font(48, "Medium"), im.MUTED, anchor="lm")
    img = im.text(img, (492 + lw + 62, 580), str(short_n), im.font(64), im.RED, anchor="lm", glow_color=im.RED, blur=14)
    total = max(long_n + short_n, 1)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([492, 640, 808, 654], radius=7, fill=(255, 77, 109))
    d.rounded_rectangle([492, 640, 492 + int(316 * long_n / total), 654], radius=7, fill=(22, 242, 160))

    img = im.text(img, (892, 490), "BOT USERS", im.font(18, "Medium"), im.MUTED)
    img = im.text(img, (892, 580), str(users), im.font(84), im.CYAN, anchor="lm", glow_color=im.CYAN, blur=16)
    img = im.text(img, (892, 650), f"{vip} VIP members", im.font(18, "Regular"), im.MUTED)
    return im.to_bytes(img)
