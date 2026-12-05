"""
NOVA TRADE — ربات تلگرام نمونه‌کار (aiogram 3.x)

افکت‌ها و طراحی:
  • انیمیشن بوت (نوار پیشرفت) + افکت تمام‌صفحه‌ی 🔥 / 🎉  (message effects)
  • ری‌اکشن روی پیام کاربر (🔥 👀)
  • ناوبری تک‌پیامی: عکس + کپشن + دکمه‌ها فقط ادیت میشن (بدون شلوغی چت)
  • کارت‌های گرافیکی نئونی ساخته‌شده با Pillow (سیگنال زنده، اندیکاتور، عملکرد، کارت VIP)
  • دکمه‌های رنگی (Bot API 9.4: سبز / آبی / قرمز)
  • بلوک‌های جمع‌شونده (expandable blockquote) و اسپویلر
  • حالت «Thinking…» + دکمه Stop + تایپ استریمی برای پیام‌های متنی
  • انیمیشن پرداخت و تایید
"""
import asyncio
import html
import logging
import os
import random
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatAction, ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BotCommand,
    BotCommandScopeChat,
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    MenuButtonCommands,
    Message,
    ReactionTypeEmoji,
)

import images as im


# ───────────────────────── تنظیمات ─────────────────────────
def load_env():
    p = Path(__file__).with_name(".env")
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


load_env()
import panel  # noqa: E402  (بعد از load_env تا ADMIN_IDS / CHANNEL_ID خونده بشن)

DEFAULT_TOKEN = "9226385461:AAFiFwhki-AvOom1SWBWfX3pb0u8QcXLCCc"
BOT_TOKEN = os.getenv("BOT_TOKEN") or DEFAULT_TOKEN
SUPPORT_URL = os.getenv("SUPPORT_URL", "https://t.me/telegram")
CHANNEL_URL = os.getenv("CHANNEL_URL", "https://t.me/telegram")
WALLET = os.getenv("WALLET", "TXxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx")
STYLED = os.getenv("STYLED_BUTTONS", "1") == "1"  # دکمه‌های رنگی

# آیدی افکت‌های تمام‌صفحه‌ی تلگرام (فقط در چت خصوصی کار می‌کنن)
FX = {"fire": "5104841245755180586", "party": "5046509860389126442", "like": "5107584321108051014"}

log = logging.getLogger("novabot")
router = Router()

SPIN = ["◐", "◓", "◑", "◒"]
USERS: dict[int, dict] = {}  # دیتای نمونه (در حافظه). برای پروژه واقعی: SQLite/DB
STOPS: set[str] = set()

PLANS = {
    "silver": dict(emoji="🥈", title="Silver", tier="SILVER", price=19, per="ماهانه",
                   perks=["سیگنال‌های روزانه", "اندیکاتورهای پایه", "چت جامعه تریدرها"]),
    "gold": dict(emoji="🥇", title="Gold", tier="GOLD", price=49, per="ماهانه",
                 perks=["سیگنال نامحدود + TP کامل", "همه‌ی اندیکاتورها", "کانال خصوصی VIP", "پشتیبانی اولویت‌دار"]),
    "platinum": dict(emoji="💎", title="Platinum", tier="PLATINUM", price=149, per="مادام‌العمر",
                     perks=["همه‌ی امکانات Gold", "منتورینگ یک‌به‌یک", "دسترسی زودهنگام به ابزارها", "آپدیت مادام‌العمر"]),
}
INDS = [
    dict(name="Ghost Trend Pro", tag="TREND", price=39, accent=im.GREEN, style="supertrend", seed=41,
         desc="تشخیص ترند با خط سوپرترند هوشمند و سیگنال تغییر جهت"),
    dict(name="Quantum Oscillator", tag="MOMENTUM", price=29, accent=im.PURPLE, style="osc", seed=42,
         desc="نوسان‌گر مومنتوم با هیستوگرام و واگرایی خودکار"),
    dict(name="Whale Radar", tag="VOLUME", price=59, accent=im.CYAN, style="bands", seed=43,
         desc="ردیابی ورود و خروج حجم نهنگ‌ها با باندهای پویا"),
    dict(name="Liquidity Sniper", tag="SMC", price=69, accent=im.GOLD, style="ribbon", seed=44,
         desc="شناسایی نقدینگی و Order Block به سبک Smart Money"),
]
PAIRS = [("BTC/USDT", 97000), ("ETH/USDT", 3400), ("SOL/USDT", 210), ("XAU/USD", 2650), ("EUR/USD", 1.0850)]
ANSWERS = [
    "قبل از هر ورود، حد ضرر رو مشخص کن و ریسک هر معامله رو زیر ۲٪ سرمایه نگه دار. ترید یعنی مدیریت ریسک، نه پیش‌بینی بازار. "
    "سیگنال‌های ما همیشه با ورود، حد سود و حد ضرر دقیق ارسال میشن.",
    "ترند دوست توئه، مگر اینکه تایید شکست ببینی. صبر کن تا کندل بسته بشه، بعد وارد شو. "
    "برای دیدن سیگنال لحظه‌ای از منوی اصلی «سیگنال زنده» رو بزن.",
    "بهترین استراتژی اینه که ساده باشه و تکرارپذیر. اندیکاتورهای ما برای همین ساخته شدن: خوانا، سریع و بدون شلوغی.",
]


# ───────────────────────── ابزارها ─────────────────────────
def B(text, data=None, url=None, style=None):
    kw = {}
    if STYLED and style:
        kw["style"] = style  # success | primary | danger
    return InlineKeyboardButton(text=text, callback_data=data, url=url, **kw)


def KB(rows):
    return InlineKeyboardMarkup(inline_keyboard=rows)


def photo(b: bytes, name="card.jpg"):
    return BufferedInputFile(b, filename=name)


async def run(fn, *a, **k):
    return await asyncio.to_thread(fn, *a, **k)


def bar(p, n=10):
    f = round(p / 100 * n)
    return "▰" * f + "▱" * (n - f)


def user(uid) -> dict:
    return USERS.setdefault(uid, {"tier": "FREE", "promo": False, "bought": []})


def get_item(iid):
    if iid in PLANS:
        p = PLANS[iid]
        return dict(id=iid, title=f"{p['emoji']} {p['title']}", price=p["price"], plan=True, data=p)
    i = int(iid[3:])
    d = INDS[i]
    return dict(id=iid, title=f"🧩 {d['name']}", price=d["price"], plan=False, data=d, idx=i)


def price_of(it, uid):
    return round(it["price"] * 0.8) if user(uid)["promo"] else it["price"]


async def react(msg: Message, emoji: str):
    try:
        await msg.bot.set_message_reaction(
            chat_id=msg.chat.id, message_id=msg.message_id, reaction=[ReactionTypeEmoji(emoji=emoji)])
    except Exception as e:  # noqa
        log.debug("reaction failed: %s", e)


async def send_card(msg: Message, img: bytes, caption: str, kb=None, fx=None):
    try:
        return await msg.answer_photo(photo(img), caption=caption, reply_markup=kb, message_effect_id=FX.get(fx))
    except (TelegramBadRequest, TypeError):
        return await msg.answer_photo(photo(img), caption=caption, reply_markup=kb)


async def show(call: CallbackQuery, img: bytes, caption: str, kb):
    """ناوبری تک‌پیامی: عکس و کپشن و دکمه‌ها همه در یک پیام جایگزین میشن."""
    media = InputMediaPhoto(media=photo(img), caption=caption, parse_mode=ParseMode.HTML)
    try:
        await call.message.edit_media(media=media, reply_markup=kb)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            raise


async def edit_cap(call: CallbackQuery, caption: str, kb=None):
    try:
        await call.message.edit_caption(caption=caption, reply_markup=kb)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            raise


# ───────────────────────── صفحه‌ی اصلی ─────────────────────────
def home_caption(name):
    return (
        f"<b>⚡ به NOVA TRADE خوش اومدی، {html.escape(name)}!</b>\n\n"
        "سیگنال‌های لحظه‌ای، اندیکاتورهای حرفه‌ای و کانال VIP — همه‌چیز یک‌جا.\n\n"
        "<blockquote expandable>🔹 سیگنال با ورود، حد سود و حد ضرر دقیق\n"
        "🔹 اندیکاتورهای اختصاصی TradingView\n"
        "🔹 هشدار آنی روی تلگرام\n"
        "🔹 پشتیبانی ۲۴ ساعته</blockquote>\n"
        "👇 یکی از گزینه‌ها رو انتخاب کن"
    )


def home_kb():
    return KB([
        [B("📈 سیگنال زنده", "sig", style="success"), B("💎 اشتراک VIP", "plans", style="primary")],
        [B("🧩 فروشگاه اندیکاتور", "shop:0"), B("📊 عملکرد ما", "perf:MONTH")],
        [B("👤 کارت عضویت من", "profile"), B("🎓 آکادمی", "academy")],
        [B("💬 پشتیبانی", url=SUPPORT_URL), B("📢 کانال", url=CHANNEL_URL)],
    ])


async def boot(msg: Message):
    await react(msg, "🔥")
    await msg.bot.send_chat_action(msg.chat.id, ChatAction.TYPING)
    loader = await msg.answer("⚡ <b>NOVA TRADE</b>\n<code>" + bar(0) + " 0%</code>")
    steps = [(12, "اتصال به سرور سیگنال"), (35, "همگام‌سازی بازار"), (60, "بارگذاری اندیکاتورها"),
             (85, "فعال‌سازی هشدارها"), (100, "آماده‌ست 🚀")]
    for i, (p, label) in enumerate(steps):
        await asyncio.sleep(0.55)
        try:
            await loader.edit_text(f"{SPIN[i % 4]} <b>NOVA TRADE</b>\n<code>{bar(p)} {p}%</code>\n<i>{label}</i>")
        except TelegramBadRequest:
            pass
    await asyncio.sleep(0.4)
    await loader.delete()
    await msg.bot.send_chat_action(msg.chat.id, ChatAction.UPLOAD_PHOTO)
    img = await run(im.home_banner)
    await send_card(msg, img, home_caption(msg.from_user.full_name), home_kb(), fx="fire")


@router.message(CommandStart())
async def start(msg: Message, command: CommandObject):
    user(msg.from_user.id)
    if command.args == "vip":  # دکمه‌ی «باز کردن TP2 و TP3» زیر پست‌های کانال
        img = await run(im.plans_banner)
        cap, kb = plans_view()
        return await send_card(msg, img, cap, kb)
    await boot(msg)


@router.message(Command("menu"))
async def menu_cmd(msg: Message):
    img = await run(im.home_banner)
    await send_card(msg, img, home_caption(msg.from_user.full_name), home_kb())


@router.callback_query(F.data == "home")
async def cb_home(call: CallbackQuery):
    await call.answer()
    img = await run(im.home_banner)
    await show(call, img, home_caption(call.from_user.full_name), home_kb())


@router.callback_query(F.data == "home_new")
async def cb_home_new(call: CallbackQuery):
    await call.answer()
    img = await run(im.home_banner)
    await send_card(call.message, img, home_caption(call.from_user.full_name), home_kb())


@router.callback_query(F.data == "noop")
async def cb_noop(call: CallbackQuery):
    await call.answer()


# ───────────────────────── سیگنال زنده ─────────────────────────
@router.callback_query(F.data == "sig")
async def cb_signal(call: CallbackQuery):
    await call.answer("📡 در حال اسکن بازار…")
    pair, base = random.choice(PAIRS)
    side = random.choice(["LONG", "SHORT"])
    seed = random.randint(1, 99999)
    vip = user(call.from_user.id)["tier"] != "FREE"
    img, info = await run(im.signal_card, pair, side, seed, base, "H4", vip)
    dot = "🟢" if side == "LONG" else "🔴"
    tp23 = (f"✅ TP2: <code>{info['tp2']}</code>\n✅ TP3: <code>{info['tp3']}</code>" if vip
            else "🔒 TP2 / TP3: <tg-spoiler>فقط برای اعضای VIP</tg-spoiler>")
    cap = (
        f"📡 <b>سیگنال زنده · {pair}</b>\n"
        f"{dot} <b>{side}</b>  ·  تایم‌فریم H4  ·  R/R <b>{info['rr']}</b>\n\n"
        f"🎯 ورود: <code>{info['entry']}</code>\n"
        f"✅ TP1: <code>{info['tp1']}</code>\n{tp23}\n"
        f"🛑 حد ضرر: <code>{info['sl']}</code>\n\n"
        "<blockquote expandable>📝 تحلیل: ساختار بازار در تایم‌فریم بالاتر هم‌جهت با سیگنال است. "
        "پس از رسیدن به TP1، حد ضرر را به نقطه‌ی ورود منتقل کنید.</blockquote>"
    )
    rows = [[B("🔄 سیگنال جدید", "sig", style="success"), B("📊 عملکرد", "perf:MONTH")]]
    if not vip:
        rows.append([B("🔓 باز کردن TP2 و TP3 (VIP)", "plans", style="primary")])
    rows.append([B("⬅️ منوی اصلی", "home")])
    await show(call, img, cap, KB(rows))


# ───────────────────────── اشتراک و پرداخت ─────────────────────────
def plans_view():
    cap = ("💎 <b>اشتراک VIP</b>\n\nپلن مناسب خودت رو انتخاب کن — هر لحظه می‌تونی ارتقا بدی.\n\n"
           "<blockquote expandable>✅ فعال‌سازی آنی بعد از پرداخت\n✅ گارانتی بازگشت وجه ۷ روزه\n"
           "✅ پرداخت امن با USDT</blockquote>")
    kb = KB([
        [B("🥈 Silver", "item:silver", style="primary"), B("🥇 Gold", "item:gold", style="success"),
         B("💎 Platinum", "item:platinum", style="primary")],
        [B("⬅️ منوی اصلی", "home")],
    ])
    return cap, kb


@router.callback_query(F.data == "plans")
async def cb_plans(call: CallbackQuery):
    await call.answer()
    img = await run(im.plans_banner)
    cap, kb = plans_view()
    await show(call, img, cap, kb)


@router.callback_query(F.data.startswith("item:"))
async def cb_item(call: CallbackQuery):
    await call.answer()
    await render_item(call, call.data.split(":")[1])


async def render_item(call: CallbackQuery, iid: str):
    it = get_item(iid)
    uid = call.from_user.id
    price = price_of(it, uid)
    old = f"<s>${it['price']}</s> → " if price != it["price"] else ""
    if it["plan"]:
        d = it["data"]
        img = await run(im.vip_card, d["tier"], call.from_user.full_name, uid)
        perks = "\n".join(f"✅ {p}" for p in d["perks"])
        cap = (f"{it['title']} <b>پلن {d['title']}</b>\n\n💰 قیمت: {old}<b>${price}</b> · {d['per']}\n\n"
               f"<blockquote expandable>{perks}</blockquote>\n\n<i>پیش‌نمایش کارت عضویت شما 👆</i>")
        back = B("⬅️ پلن‌ها", "plans")
    else:
        d = it["data"]
        img = await run(im.indicator_card, d["name"], d["tag"], d["price"], d["accent"], d["style"], d["seed"])
        cap = (f"{it['title']}\n\n{d['desc']}\n\n💰 قیمت: {old}<b>${price}</b> · خرید یک‌بار\n"
               "<blockquote expandable>✅ لینک دانلود/دسترسی بلافاصله بعد از پرداخت\n"
               "✅ آپدیت رایگان\n✅ راهنمای نصب ویدیویی</blockquote>")
        back = B("⬅️ فروشگاه", f"shop:{it['idx']}")
    kb = KB([
        [B(f"💳 پرداخت ${price}", f"pay:{it['id']}", style="success")],
        [B("🎟 کد تخفیف", f"promo:{it['id']}"), back],
    ])
    await show(call, img, cap, kb)


@router.callback_query(F.data.startswith("promo:"))
async def cb_promo(call: CallbackQuery):
    user(call.from_user.id)["promo"] = True
    await call.answer("🎟 کد NOVA20 اعمال شد — ۲۰٪ تخفیف 🔥", show_alert=True)
    await render_item(call, call.data.split(":")[1])


@router.callback_query(F.data.startswith("pay:"))
async def cb_pay(call: CallbackQuery):
    await call.answer()
    iid = call.data.split(":")[1]
    it = get_item(iid)
    price = price_of(it, call.from_user.id)
    cap = (f"🧾 <b>فاکتور پرداخت</b>\n\n📦 {it['title']}\n💵 مبلغ: <b>{price} USDT</b>\n🌐 شبکه: <b>TRC20</b>\n\n"
           f"📬 آدرس کیف پول (برای کپی بزن روش):\n<code>{WALLET}</code>\n\n"
           "⏳ این فاکتور تا ۳۰ دقیقه معتبره.")
    kb = KB([
        [B("✅ پرداخت کردم", f"paid:{iid}", style="success")],
        [B("❌ انصراف", f"item:{iid}", style="danger")],
    ])
    await edit_cap(call, cap, kb)


@router.callback_query(F.data.startswith("paid:"))
async def cb_paid(call: CallbackQuery):
    await call.answer()
    iid = call.data.split(":")[1]
    it = get_item(iid)
    uid = call.from_user.id
    steps = [("🔎 جستجوی تراکنش در بلاکچین", 20), ("⛓ دریافت تاییدیه‌ی شبکه", 55),
             ("🔐 بررسی امضا و مبلغ", 85), ("✅ تراکنش تایید شد", 100)]
    for i, (label, p) in enumerate(steps):
        await edit_cap(call, f"{SPIN[i % 4]} <b>در حال تایید پرداخت…</b>\n\n<code>{bar(p)} {p}%</code>\n<i>{label}</i>")
        await asyncio.sleep(0.8)
    u = user(uid)
    if it["plan"]:
        u["tier"] = it["data"]["tier"]
    else:
        u["bought"].append(iid)
    img = await run(im.success_card)
    cap = (f"🎉 <b>پرداخت موفق!</b>\n\n{it['title']} فعال شد.\n"
           "کارت عضویت اختصاصی شما همین حالا ارسال میشه 👇")
    kb = KB([[B("👤 کارت عضویت من", "profile", style="primary")], [B("🏠 منوی اصلی", "home")]])
    await show(call, img, cap, kb)
    tier = u["tier"]
    card = await run(im.vip_card, tier, call.from_user.full_name, uid)
    await send_card(call.message, card, f"💳 <b>کارت عضویت {tier}</b> شما آماده‌ست. خوش اومدی به باشگاه! 🏆",
                    fx="party")


# ───────────────────────── فروشگاه ─────────────────────────
@router.callback_query(F.data.startswith("shop:"))
async def cb_shop(call: CallbackQuery):
    await call.answer()
    i = int(call.data.split(":")[1]) % len(INDS)
    d = INDS[i]
    img = await run(im.indicator_card, d["name"], d["tag"], d["price"], d["accent"], d["style"], d["seed"])
    cap = (f"🧩 <b>{d['name']}</b>\n{d['desc']}\n\n💰 قیمت: <b>${d['price']}</b>\n"
           "<blockquote expandable>برای دیدن جزئیات و پرداخت روی «خرید» بزن.</blockquote>")
    n = len(INDS)
    kb = KB([
        [B("◀️", f"shop:{(i - 1) % n}"), B(f"{i + 1} / {n}", "noop"), B("▶️", f"shop:{(i + 1) % n}")],
        [B(f"🛒 خرید  ${d['price']}", f"item:ind{i}", style="success")],
        [B("⬅️ منوی اصلی", "home")],
    ])
    await show(call, img, cap, kb)


# ───────────────────────── عملکرد / پروفایل / آکادمی ─────────────────────────
@router.callback_query(F.data.startswith("perf:"))
async def cb_perf(call: CallbackQuery):
    await call.answer()
    period = call.data.split(":")[1]
    img = await run(im.performance_card, period, random.randint(1, 9999))
    cap = ("📊 <b>عملکرد سیگنال‌ها</b>\n\nنتایج به‌صورت شفاف و ثبت‌شده در کانال منتشر میشه.\n"
           "<blockquote expandable>⚠️ این صفحه نمونه است. عملکرد گذشته تضمین‌کننده‌ی آینده نیست.</blockquote>")
    tabs = [("WEEK", "هفته"), ("MONTH", "ماه"), ("YEAR", "سال")]
    row = [B(("• " if p == period else "") + t, f"perf:{p}", style="primary" if p == period else None) for p, t in tabs]
    await show(call, img, cap, KB([row, [B("⬅️ منوی اصلی", "home")]]))


@router.callback_query(F.data == "profile")
async def cb_profile(call: CallbackQuery):
    await call.answer()
    u = user(call.from_user.id)
    img = await run(im.vip_card, u["tier"], call.from_user.full_name, call.from_user.id)
    status = "رایگان" if u["tier"] == "FREE" else u["tier"]
    cap = (f"👤 <b>پروفایل من</b>\n\n🏷 سطح عضویت: <b>{status}</b>\n"
           f"🧩 اندیکاتورهای خریداری‌شده: <b>{len(u['bought'])}</b>")
    kb = KB([[B("💎 ارتقا / تمدید", "plans", style="primary")], [B("⬅️ منوی اصلی", "home")]])
    await show(call, img, cap, kb)


@router.callback_query(F.data == "academy")
async def cb_academy(call: CallbackQuery):
    await call.answer()
    img = await run(im.section_card, "Trading Academy", "Learn · Practice · Profit", "A+", im.CYAN)
    cap = (
        "🎓 <b>آکادمی NOVA</b>\n\nدرس‌ها رو باز کن 👇\n\n"
        "<blockquote expandable><b>۱ · مدیریت سرمایه</b>\nریسک هر معامله زیر ۲٪؛ حجم رو از روی فاصله‌ی حد ضرر حساب کن.</blockquote>\n"
        "<blockquote expandable><b>۲ · ساختار بازار</b>\nHH/HL در روند صعودی، LH/LL در روند نزولی؛ شکست ساختار = هشدار تغییر ترند.</blockquote>\n"
        "<blockquote expandable><b>۳ · روان‌شناسی ترید</b>\nقانون‌مند باش؛ انتقام از بازار نگیر و بعد از دو ضرر پشت‌سرهم استراحت کن.</blockquote>"
    )
    await show(call, img, cap, KB([[B("⬅️ منوی اصلی", "home")]]))


# ───────────────────────── چت متنی: ری‌اکشن + Thinking + تایپ استریمی ─────────────────────────
@router.callback_query(F.data.startswith("stop:"))
async def cb_stop(call: CallbackQuery):
    STOPS.add(call.data.split(":", 1)[1])
    await call.answer("⏹ متوقف شد")


@router.message(F.text & ~F.text.startswith("/"))
async def chat(msg: Message):
    await react(msg, "👀")
    await msg.bot.send_chat_action(msg.chat.id, ChatAction.TYPING)
    key = f"{msg.chat.id}:{msg.message_id}"
    stop_kb = KB([[B("⏹ توقف", f"stop:{key}", style="danger")]])
    status = await msg.reply("🧠 <b>Thinking…</b>", reply_markup=stop_kb)

    async def alive(txt):
        if key in STOPS:
            STOPS.discard(key)
            await status.edit_text("⏹ <i>متوقف شد.</i>", reply_markup=KB([[B("🏠 منو", "home_new")]]))
            return False
        try:
            await status.edit_text(txt, reply_markup=stop_kb)
        except TelegramBadRequest:
            pass
        return True

    for i in range(5):
        if not await alive(f"{SPIN[i % 4]} <b>Thinking…</b> <code>{i * 0.5:.1f}s</code>"):
            return
        await asyncio.sleep(0.5)
    answer = random.choice(ANSWERS)
    words = answer.split()
    for i in range(3, len(words) + 3, 3):
        if not await alive(" ".join(words[:i]) + " ▍"):
            return
        await asyncio.sleep(0.6)
    await status.edit_text(
        answer + "\n\n<i>⚡ NOVA AI</i>",
        reply_markup=KB([[B("🏠 منوی اصلی", "home_new", style="success")]]))
    await react(msg, "🔥")


@router.message(F.text.startswith("/"))
async def unknown_cmd(msg: Message):
    """دستور ناشناس: به‌جای سکوت، منو رو نشون بده."""
    await react(msg, "🤔")
    await msg.reply("این دستور رو نمی‌شناسم 🤔\nاز منوی زیر ادامه بده 👇", reply_markup=home_kb())


# ───────────────────────── اجرا ─────────────────────────
async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN تنظیم نشده. فایل .env.example رو به .env کپی کن و توکن رو بذار.")
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(panel.router)  # اول پنل ادمین، بعد بقیه
    dp.include_router(router)
    base_cmds = [
        BotCommand(command="start", description="⚡ شروع"),
        BotCommand(command="menu", description="📋 منوی اصلی"),
    ]
    await bot.set_my_commands(base_cmds)
    for admin_id in panel.ADMINS:  # دستور /panel فقط توی منوی ادمین‌ها
        try:
            await bot.set_my_commands(base_cmds + [BotCommand(command="panel", description="⚙️ پنل مدیریت")],
                                      scope=BotCommandScopeChat(chat_id=admin_id))
        except TelegramBadRequest:
            log.warning("admin %s هنوز ربات رو استارت نکرده", admin_id)
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    me = await bot.get_me()
    panel.BOT_USERNAME = me.username
    panel.USERS = USERS  # برای آمار کاربران توی پنل
    asyncio.create_task(panel.auto_loop(bot))
    log.info("Bot started: @%s", me.username)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
