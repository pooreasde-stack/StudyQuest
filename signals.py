"""
منطق تولید سیگنال — فعلاً نمونه (placeholder).

هر وقت منطق واقعی آماده شد، فقط تابع generate_signal رو عوض کن.
پنل ادمین (panel.py) فقط همین تابع و لیست PAIRS / TIMEFRAMES رو استفاده می‌کنه.
"""
import random

# (نام جفت‌ارز, قیمت پایه برای کارت گرافیکی)
PAIRS = [
    ("BTC/USDT", 97000),
    ("ETH/USDT", 3400),
    ("SOL/USDT", 210),
    ("XAU/USD", 2650),
    ("EUR/USD", 1.0850),
]
TIMEFRAMES = ["M15", "H1", "H4", "D1"]

NOTE = ("ساختار بازار در تایم‌فریم بالاتر هم‌جهت با سیگنال است. "
        "پس از رسیدن به TP1، حد ضرر را به نقطه‌ی ورود منتقل کنید.")


def generate_signal(pair: str | None = None, side: str | None = None, tf: str | None = None) -> dict:
    """
    🔧 نمونه — این تابع رو با منطق واقعی خودت جایگزین کن.

    باید یک dict با این کلیدها برگردونه:
      pair  : نام جفت‌ارز (str)
      base  : قیمت پایه (برای کارت گرافیکی)
      side  : "LONG" یا "SHORT"
      tf    : تایم‌فریم (str)
      seed  : عدد برای ساخت چارت کارت (int)
      note  : متن تحلیل کوتاه (str)
    """
    name, base = next((p for p in PAIRS if p[0] == pair), None) or random.choice(PAIRS)
    return dict(
        pair=name,
        base=base,
        side=side or random.choice(["LONG", "SHORT"]),
        tf=tf or random.choice(["H1", "H4"]),
        seed=random.randint(1, 99999),
        note=NOTE,
    )
