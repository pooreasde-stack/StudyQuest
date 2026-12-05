"""
پنل مدیریت ادمین — ارسال سیگنال به کانال با دکمه‌های شیشه‌ای.

  /panel  → باز کردن پنل (فقط ادمین‌ها)
  /id     → نمایش آیدی عددی خودت (برای پر کردن ADMIN_IDS)

همه‌ی تنظیمات داخل همین فایل هست (بخش «تنظیمات» پایین) — نیازی به Secret یا .env نیست.
"""
import asyncio
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aiogram import F, Router
from aiogram.client.bot import Bot
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import (
    BotCommand,
    BotCommandScopeChat,
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Message,
    ReplyParameters,
)

import images as im
import stats
from signals import PAIRS, TIMEFRAMES, generate_signal

log = logging.getLogger("novabot.panel")
router = Router()

# ───────────────────────── تنظیمات ─────────────────────────
# 👑 مالک‌ها (با یوزرنیم): دسترسی کامل پنل + مدیریت ادمین‌ها. اولین باری که پیام بدن شناخته میشن.
OWNER_USERNAMES = ["CodsIeman", "idavaidin"]
# 🛡 ادمین‌های ثابت با یوزرنیم (دسترسی به پنل، بدون مدیریت دسترسی‌ها)
ADMIN_USERNAMES = []
# اگه آیدی عددی داری می‌تونی اینجا هم بذاری (اختیاری)
OWNER_IDS = []
ADMIN_IDS = []
# 📢 کانال سیگنال: "@username" یا آیدی عددی مثل -1001234567890
CHANNEL = "@jsbsvaha"

STYLED = True  # دکمه‌های رنگی؛ اگه مشکل داشت False کن
BOT_USERNAME = ""  # از bot.py موقع اجرا پر میشه
TZ = timezone(timedelta(hours=3, minutes=30))  # تهران

STATE_FILE = Path(__file__).with_name("state.json")
STATE = {"history": [], "auto_on": False, "auto_every": 60, "last_auto": 0.0, "extra_admins": [], "daily_limit": 10}
DRAFTS: dict[int, dict] = {}   # پیش‌نویس سیگنال هر ادمین
WAIT: dict[int, str] = {}      # ادمین‌هایی که منتظر دریافت متن پیام کانال هستیم
PENDING: dict[int, str] = {}   # متن در انتظار تایید ارسال
_HOME_IMG: bytes | None = None
USERS: dict = {}  # bot.py اینو به دیتای کاربران وصل می‌کنه


class LimitReached(RuntimeError):
    pass


def load_state():
    try:
        STATE.update(json.loads(STATE_FILE.read_text(encoding="utf-8")))
    except Exception:  # noqa
        pass


def save_state():
    try:
        STATE_FILE.write_text(json.dumps(STATE, ensure_ascii=False), encoding="utf-8")
    except Exception as e:  # noqa
        log.warning("state save failed: %s", e)


load_state()

_OWN_U = {u.lstrip("@").lower() for u in OWNER_USERNAMES}
_ADM_U = {u.lstrip("@").lower() for u in ADMIN_USERNAMES}
OWNERS = set(OWNER_IDS)
ADMINS = OWNERS | set(ADMIN_IDS) | set(STATE["extra_admins"])  # set مشترک؛ bot.py هم همینو می‌خونه


# ───────────────────────── ابزارها ─────────────────────────
def B(text, data=None, url=None, style=None):
    kw = {"style": style} if (STYLED and style) else {}
    return InlineKeyboardButton(text=text, callback_data=data, url=url, **kw)


def KB(rows):
    return InlineKeyboardMarkup(inline_keyboard=rows)


def photo(b: bytes):
    return BufferedInputFile(b, filename="card.jpg")


async def run(fn, *a, **k):
    return await asyncio.to_thread(fn, *a, **k)


async def show(call: CallbackQuery, img: bytes, caption: str, kb):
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


def now_str(ts=None):
    return datetime.fromtimestamp(ts or time.time(), TZ).strftime("%H:%M")


def today_count():
    d0 = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    return sum(1 for h in STATE["history"] if h["ts"] >= d0)


def every_label(m):
    return f"{m} دقیقه" if m < 60 else f"{m // 60} ساعت"


# ───────────────────────── سیگنال: کپشن و ارسال ─────────────────────────
def signal_caption(d, info, vip):
    dot = "🟢" if d["side"] == "LONG" else "🔴"
    tp23 = (f"✅ TP2: <code>{info['tp2']}</code>\n✅ TP3: <code>{info['tp3']}</code>" if vip
            else "🔒 TP2 / TP3: <tg-spoiler>فقط برای اعضای VIP</tg-spoiler>")
    return (
        f"📡 <b>سیگنال جدید · {d['pair']}</b>\n"
        f"{dot} <b>{d['side']}</b>  ·  تایم‌فریم {d['tf']}  ·  R/R <b>{info['rr']}</b>\n\n"
        f"🎯 ورود: <code>{info['entry']}</code>\n"
        f"✅ TP1: <code>{info['tp1']}</code>\n{tp23}\n"
        f"🛑 حد ضرر: <code>{info['sl']}</code>\n\n"
        f"<blockquote expandable>📝 تحلیل: {d['note']}</blockquote>\n"
        "⚡ <b>NOVA TRADE</b>"
    )


async def post_signal(bot: Bot, d: dict, lock: bool = True, by: int = 0) -> Message:
    """سیگنال رو (کارت + کپشن) توی کانال می‌فرسته و توی تاریخچه ثبت می‌کنه."""
    if not CHANNEL:
        raise RuntimeError("CHANNEL تنظیم نشده")
    lim = STATE["daily_limit"]
    if lim and today_count() >= lim:
        raise LimitReached(f"سقف روزانه ({lim} سیگنال) پر شده. از بخش آمار افزایشش بده.")
    vip = not lock
    img, info = await run(im.signal_card, d["pair"], d["side"], d["seed"], d["base"], d["tf"], vip)
    kb = KB([[B("🔓 باز کردن TP2 و TP3 (VIP)", url=f"https://t.me/{BOT_USERNAME}?start=vip", style="success")]]) \
        if (lock and BOT_USERNAME) else None
    m = await bot.send_photo(CHANNEL, photo(img), caption=signal_caption(d, info, vip), reply_markup=kb)
    STATE["history"].append(dict(ts=time.time(), pair=d["pair"], side=d["side"], tf=d["tf"], msg_id=m.message_id, by=by, result=None))
    STATE["history"] = STATE["history"][-500:]
    save_state()
    return m


# ───────────────────────── صفحه‌ها ─────────────────────────
def draft(uid) -> dict:
    if uid not in DRAFTS:
        DRAFTS[uid] = {**generate_signal(), "lock": True}
    return DRAFTS[uid]


async def home_img() -> bytes:
    global _HOME_IMG
    if _HOME_IMG is None:
        _HOME_IMG = await run(im.section_card, "Admin Panel", "Signal Control Center", "AD", im.GOLD)
    return _HOME_IMG


def home_caption():
    ch = f"<code>{CHANNEL}</code>" if CHANNEL else "❌ تنظیم نشده (CHANNEL_ID)"
    auto = f"🟢 روشن · هر {every_label(STATE['auto_every'])}" if STATE["auto_on"] else "⚪️ خاموش"
    return (f"⚙️ <b>پنل مدیریت NOVA</b>\n\n📢 کانال: {ch}\n🤖 ارسال خودکار: {auto}\n"
            f"📨 سیگنال‌های امروز: <b>{today_count()}</b> / {STATE['daily_limit'] or '∞'}")


def home_kb(uid=0):
    rows = [
        [B("📡 ارسال سیگنال", "adm:new", style="success"), B("📢 پیام به کانال", "adm:post", style="primary")],
        [B("📊 آمار و گزارش", "adm:stats", style="primary"), B("📜 تاریخچه", "adm:hist")],
        [B("🤖 ارسال خودکار", "adm:auto"), B("🩺 وضعیت کانال", "adm:status")],
    ]
    if uid in OWNERS:
        rows.append([B("👥 دسترسی‌ها", "adm:access")])
    rows.append([B("🏠 منوی کاربر", "home")])
    return KB(rows)


def stats_data():
    h = STATE["history"]
    t0 = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    days, labels = [], []
    for i in range(6, -1, -1):
        d0 = t0 - timedelta(days=i)
        d1 = d0 + timedelta(days=1)
        days.append(sum(1 for x in h if d0.timestamp() <= x["ts"] < d1.timestamp()))
        labels.append(d0.strftime("%m/%d"))
    closed = [x for x in h if x.get("result")]
    wins = sum(1 for x in closed if x["result"].startswith("TP"))
    return dict(
        days=days, labels=labels, today=today_count(), limit=STATE["daily_limit"],
        win_rate=round(wins * 100 / len(closed)) if closed else None, closed=len(closed),
        long_n=sum(1 for x in h if x["side"] == "LONG"), short_n=sum(1 for x in h if x["side"] == "SHORT"),
        users=len(USERS), vip=sum(1 for u in USERS.values() if u.get("tier", "FREE") != "FREE"),
    )


async def show_stats(call: CallbackQuery):
    s = await run(stats_data)
    img = await run(stats.stats_card, **s)
    wr = f"{s['win_rate']}٪ ({s['closed']} سیگنال بسته‌شده)" if s["win_rate"] is not None else "هنوز نتیجه‌ای ثبت نشده"
    cap = (f"📊 <b>آمار و گزارش</b>\n\n📨 امروز: <b>{s['today']}</b> / {s['limit'] or '∞'}\n"
           f"📅 ۷ روز اخیر: <b>{sum(s['days'])}</b>\n🏆 نرخ موفقیت: <b>{wr}</b>\n"
           f"👥 کاربران ربات: <b>{s['users']}</b> · VIP: <b>{s['vip']}</b>\n\n"
           "<i>سقف روزانه‌ی ارسال سیگنال رو از دکمه‌های پایین تنظیم کن (۰ = نامحدود).</i>")
    kb = KB([
        [B("➖5", "adm:lim:-5"), B("➖1", "adm:lim:-1"), B(f"سقف: {s['limit'] or '∞'}", "adm:noop"),
         B("➕1", "adm:lim:1"), B("➕5", "adm:lim:5")],
        [B("🎯 ثبت نتیجه سیگنال", "adm:result", style="success"), B("🔄 بروزرسانی", "adm:stats")],
        [B("⬅️ پنل", "adm:home")],
    ])
    await show(call, img, cap, kb)


def access_view():
    fixed = [i for i in ADMIN_IDS if i not in OWNERS]
    extra = STATE["extra_admins"]
    cap = ("👥 <b>دسترسی‌ها</b>\n\n👑 مالک (دسترسی کامل):\n" + "\n".join([f"  @{u}" for u in OWNER_USERNAMES] + [f"  <code>{i}</code>" for i in OWNER_IDS])
           + "\n\n🛡 ادمین ثابت (داخل کد):\n" + ("\n".join(f"  <code>{i}</code>" for i in fixed) or "  —")
           + "\n\n➕ ادمین اضافه‌شده از پنل:\n" + ("\n".join(f"  <code>{i}</code>" for i in extra) or "  —")
           + "\n\n<blockquote>ادمین‌های اضافه‌شده از پنل توی state.json ذخیره میشن. برای دائمی بودن "
             "آیدیشون رو بالای panel.py توی ADMIN_IDS بذار.</blockquote>")
    rows = [[B("➕ افزودن ادمین", "adm:addadmin", style="success")]]
    rows += [[B(f"🗑 حذف {i}", f"adm:rmadmin:{i}", style="danger")] for i in extra]
    rows.append([B("⬅️ پنل", "adm:home")])
    return cap, KB(rows)


def preview_kb(d):
    return KB([
        [B("🎲 سیگنال جدید", "adm:new"), B(f"🪙 {d['pair']}", "adm:pairs")],
        [B(f"↕️ {d['side']}", "adm:side"), B(f"⏱ {d['tf']}", "adm:tf"),
         B("🔒 قفل VIP" if d["lock"] else "🔓 باز", "adm:lock")],
        [B("✅ ارسال به کانال", "adm:send", style="success")],
        [B("⬅️ پنل", "adm:home")],
    ])


async def show_home(call: CallbackQuery):
    await show(call, await home_img(), home_caption(), home_kb(call.from_user.id))


async def show_preview(call: CallbackQuery, d: dict):
    img, info = await run(im.signal_card, d["pair"], d["side"], d["seed"], d["base"], d["tf"], not d["lock"])
    cap = "👁 <b>پیش‌نمایش پست کانال</b>\n──────────\n" + signal_caption(d, info, not d["lock"])
    await show(call, img, cap, preview_kb(d))


async def channel_status(bot: Bot) -> str:
    if not CHANNEL:
        return "❌ CHANNEL_ID تنظیم نشده."
    try:
        chat = await bot.get_chat(CHANNEL)
        me = await bot.get_me()
        mem = await bot.get_chat_member(CHANNEL, me.id)
    except TelegramAPIError as e:
        return f"❌ به کانال دسترسی ندارم:\n<code>{e.message}</code>"
    is_admin = mem.status in ("administrator", "creator")
    can_post = is_admin and getattr(mem, "can_post_messages", True) is not False
    return (f"📢 <b>{chat.title}</b>\n"
            f"{'✅' if is_admin else '❌'} ربات ادمین کانال است\n"
            f"{'✅' if can_post else '❌'} اجازه‌ی ارسال پیام دارد")


async def sync_user(bot: Bot, user):
    """اگه یوزرنیم کاربر توی لیست مالک/ادمین بود، آیدی عددیش رو یاد می‌گیره."""
    if not user or not user.username:
        return
    u = user.username.lower()
    if u in _OWN_U and user.id not in OWNERS:
        OWNERS.add(user.id)
        ADMINS.add(user.id)
    elif u in _ADM_U and user.id not in ADMINS:
        ADMINS.add(user.id)
    else:
        return
    try:  # /panel توی منوی دستورهای خودش بیاد
        await bot.set_my_commands(
            [BotCommand(command="start", description="⚡ شروع"), BotCommand(command="menu", description="📋 منوی اصلی"),
             BotCommand(command="panel", description="⚙️ پنل مدیریت")], scope=BotCommandScopeChat(chat_id=user.id))
    except TelegramAPIError:
        pass


# ───────────────────────── دستورها ─────────────────────────
@router.message(Command("id"))
async def cmd_id(msg: Message):
    await msg.answer(f"🆔 آیدی عددی تو: <code>{msg.from_user.id}</code>")


@router.message(Command("panel", "admin"))
async def cmd_panel(msg: Message):
    await sync_user(msg.bot, msg.from_user)
    if msg.from_user.id not in ADMINS:
        return await msg.answer("⛔ این بخش مخصوص ادمینه.")
    WAIT.pop(msg.from_user.id, None)
    await msg.answer_photo(photo(await home_img()), caption=home_caption(), reply_markup=home_kb(msg.from_user.id))


# ───────────────────────── دکمه‌ها ─────────────────────────
@router.callback_query(F.data.startswith("adm:"))
async def adm_cb(call: CallbackQuery):
    await sync_user(call.bot, call.from_user)
    if call.from_user.id not in ADMINS:
        return await call.answer("⛔ دسترسی نداری", show_alert=True)
    _, act, *arg = call.data.split(":")
    await dispatch(call, act, arg[0] if arg else None)


async def dispatch(call: CallbackQuery, act: str, arg: str | None = None):
    uid = call.from_user.id
    d = draft(uid)

    if act == "home":
        WAIT.pop(uid, None)
        PENDING.pop(uid, None)
        await call.answer()
        return await show_home(call)

    if act == "new":
        DRAFTS[uid] = d = {**generate_signal(), "lock": True}
        await call.answer("🎲 سیگنال نمونه ساخته شد")
        return await show_preview(call, d)

    if act == "pairs":
        await call.answer()
        rows = [[B(("• " if p == d["pair"] else "") + p, f"adm:pair:{i}") for i, (p, _) in enumerate(PAIRS[j:j + 2], j)]
                for j in range(0, len(PAIRS), 2)]
        rows.append([B("⬅️ برگشت", "adm:pv")])
        return await edit_cap(call, "🪙 <b>جفت‌ارز رو انتخاب کن</b>", KB(rows))

    if act == "pair":
        name, base = PAIRS[int(arg)]
        d.update(pair=name, base=base)
        await call.answer()
        return await show_preview(call, d)

    if act == "pv":
        await call.answer()
        return await show_preview(call, d)

    if act == "side":
        d["side"] = "SHORT" if d["side"] == "LONG" else "LONG"
        await call.answer()
        return await show_preview(call, d)

    if act == "tf":
        d["tf"] = TIMEFRAMES[(TIMEFRAMES.index(d["tf"]) + 1) % len(TIMEFRAMES)] if d["tf"] in TIMEFRAMES else TIMEFRAMES[0]
        await call.answer()
        return await show_preview(call, d)

    if act == "lock":
        d["lock"] = not d["lock"]
        await call.answer("🔒 TP2/TP3 قفل شد" if d["lock"] else "🔓 همه‌ی TPها باز نمایش داده میشن")
        return await show_preview(call, d)

    if act == "send":
        try:
            await post_signal(call.bot, d, lock=d["lock"], by=uid)
        except RuntimeError as e:
            return await call.answer(f"❌ {e}", show_alert=True)
        except TelegramAPIError as e:
            return await call.answer(f"❌ ارسال نشد: {e.message[:150]}", show_alert=True)
        await call.answer("✅ توی کانال ارسال شد")
        return await edit_cap(call, f"✅ <b>سیگنال {d['pair']} {d['side']} به کانال ارسال شد.</b>",
                              KB([[B("📡 سیگنال بعدی", "adm:new", style="success")], [B("⬅️ پنل", "adm:home")]]))

    if act == "auto":
        await call.answer()
        on = STATE["auto_on"]
        row = [B(("• " if STATE["auto_every"] == m else "") + every_label(m), f"adm:every:{m}") for m in (15, 60, 240)]
        cap = (f"🤖 <b>ارسال خودکار سیگنال</b>\n\nوضعیت: {'🟢 روشن' if on else '⚪️ خاموش'}\n"
               f"فاصله: <b>{every_label(STATE['auto_every'])}</b>\n\n"
               "<blockquote>هر بار یک سیگنال (فعلاً نمونه) با قفل VIP توی کانال ارسال میشه.</blockquote>")
        return await edit_cap(call, cap, KB([
            [B("⏹ خاموش کردن" if on else "▶️ روشن کردن", "adm:autotoggle", style="danger" if on else "success")],
            row, [B("⬅️ پنل", "adm:home")]]))

    if act == "autotoggle":
        STATE["auto_on"] = not STATE["auto_on"]
        STATE["last_auto"] = time.time()
        save_state()
        return await dispatch(call, "auto")

    if act == "every":
        STATE["auto_every"] = int(arg)
        save_state()
        return await dispatch(call, "auto")

    if act == "stats":
        await call.answer()
        return await show_stats(call)

    if act == "lim":
        STATE["daily_limit"] = max(0, STATE["daily_limit"] + int(arg))
        save_state()
        await call.answer(f"سقف روزانه: {STATE['daily_limit'] or 'نامحدود'}")
        return await show_stats(call)

    if act == "result":
        open_ = [x for x in STATE["history"] if not x.get("result")]
        if not open_:
            return await call.answer("سیگنال بازی برای ثبت نتیجه نیست", show_alert=True)
        x = open_[-1]
        await call.answer()
        return await edit_cap(call, f"🎯 <b>نتیجه‌ی سیگنال</b>\n\n{x['pair']} · {x['side']} · {x['tf']} ({now_str(x['ts'])})\n\n"
                              "نتیجه رو انتخاب کن؛ یه پیام ریپلای زیر پست کانال هم ارسال میشه.",
                              KB([[B("✅ TP1", "adm:res:TP1", style="success"), B("✅ TP2", "adm:res:TP2", style="success"),
                                   B("✅ TP3", "adm:res:TP3", style="success")],
                                  [B("🛑 SL", "adm:res:SL", style="danger")], [B("⬅️ برگشت", "adm:stats")]]))

    if act == "res":
        open_ = [x for x in STATE["history"] if not x.get("result")]
        if not open_:
            return await call.answer("سیگنال بازی نیست", show_alert=True)
        x = open_[-1]
        x["result"] = arg
        save_state()
        txt = (f"✅ <b>{arg} رسید!</b> 🎉\n{x['pair']} · {x['side']}" if arg != "SL"
               else f"🛑 <b>حد ضرر فعال شد</b>\n{x['pair']} · {x['side']}\nمدیریت ریسک یعنی همین؛ سراغ فرصت بعدی.")
        try:
            await call.bot.send_message(CHANNEL, txt, reply_parameters=ReplyParameters(message_id=x["msg_id"]))
            await call.answer("✅ ثبت و توی کانال اعلام شد")
        except TelegramAPIError:
            await call.answer("ثبت شد، ولی پیام کانال ارسال نشد", show_alert=True)
        return await show_stats(call)

    if act == "hist":
        await call.answer()
        h = STATE["history"][-10:][::-1]
        lines = "\n".join(f"{'🟢' if x['side'] == 'LONG' else '🔴'} <code>{now_str(x['ts'])}</code> · {x['pair']} · {x['side']} · {x['tf']} · "
                          f"{('✅ ' if x.get('result', '') .startswith('TP') else '🛑 ') + x['result'] if x.get('result') else '⏳'}"
                          for x in h) or "هنوز سیگنالی ارسال نشده."
        return await edit_cap(call, f"📜 <b>۱۰ سیگنال آخر</b>\n\n{lines}", KB([
            [B("🗑 حذف آخرین سیگنال از کانال", "adm:dellast", style="danger")],
            [B("⬅️ پنل", "adm:home")]]))

    if act == "dellast":
        if not STATE["history"]:
            return await call.answer("چیزی برای حذف نیست", show_alert=True)
        last = STATE["history"][-1]
        try:
            await call.bot.delete_message(CHANNEL, last["msg_id"])
        except TelegramAPIError as e:
            return await call.answer(f"❌ حذف نشد: {e.message[:150]}", show_alert=True)
        STATE["history"].pop()
        save_state()
        return await dispatch(call, "hist")

    if act == "status":
        await call.answer("🩺 در حال بررسی…")
        return await edit_cap(call, "🩺 <b>وضعیت کانال</b>\n\n" + await channel_status(call.bot),
                              KB([[B("🔄 بررسی دوباره", "adm:status")], [B("⬅️ پنل", "adm:home")]]))

    if act in ("access", "addadmin", "rmadmin") and uid not in OWNERS:
        return await call.answer("⛔ فقط مالک", show_alert=True)

    if act == "access":
        await call.answer()
        cap, kb = access_view()
        return await edit_cap(call, cap, kb)

    if act == "addadmin":
        await call.answer()
        WAIT[uid] = "addadmin"
        return await edit_cap(call, "➕ <b>آیدی عددی فرد رو بفرست</b>\n\nیا یه پیام ازش فوروارد کن، یا کانتکتش رو بفرست.\n"
                              "(خودش می‌تونه آیدیش رو با /id توی ربات بگیره)",
                              KB([[B("❌ لغو", "adm:access", style="danger")]]))

    if act == "rmadmin":
        i = int(arg)
        if i in STATE["extra_admins"]:
            STATE["extra_admins"].remove(i)
            ADMINS.discard(i)
            save_state()
        await call.answer("🗑 حذف شد")
        cap, kb = access_view()
        return await edit_cap(call, cap, kb)

    if act == "post":
        await call.answer()
        WAIT[uid] = "text"
        return await edit_cap(call, "✍️ <b>متن پیام رو همین‌جا بفرست</b>\n\nفرمت تلگرام (بولد، لینک، ...) حفظ میشه.",
                              KB([[B("❌ لغو", "adm:home", style="danger")]]))

    if act == "postok":
        text = PENDING.pop(uid, None)
        if not text:
            return await call.answer("متنی برای ارسال نیست", show_alert=True)
        try:
            await call.bot.send_message(CHANNEL, text)
        except TelegramAPIError as e:
            PENDING[uid] = text
            return await call.answer(f"❌ ارسال نشد: {e.message[:150]}", show_alert=True)
        await call.answer("✅ ارسال شد")
        return await call.message.edit_text("✅ <b>پیام توی کانال ارسال شد.</b>", reply_markup=KB([[B("⬅️ پنل", "adm:home")]]))

    await call.answer()


# ───────────────────────── دریافت متن پیام کانال ─────────────────────────
@router.message(lambda m: m.from_user.id in WAIT and not (m.text or "").startswith("/"))
async def got_input(msg: Message):
    uid = msg.from_user.id
    mode = WAIT.pop(uid)
    if mode == "addadmin":
        if uid not in OWNERS:
            return
        new_id = None
        fo = getattr(msg, "forward_origin", None)
        if fo is not None and getattr(fo, "sender_user", None):
            new_id = fo.sender_user.id
        elif msg.contact and msg.contact.user_id:
            new_id = msg.contact.user_id
        elif msg.text and msg.text.strip().isdigit():
            new_id = int(msg.text.strip())
        if not new_id:
            WAIT[uid] = "addadmin"
            return await msg.answer("❌ آیدی عددی معتبر نبود. دوباره بفرست (یا از دکمه‌ی لغو برگرد).")
        if new_id not in ADMINS:
            STATE["extra_admins"].append(new_id)
            ADMINS.add(new_id)
            save_state()
            try:  # اگه ربات رو استارت کرده باشه، /panel توی منوش میاد و خبر می‌گیره
                await msg.bot.set_my_commands(
                    [BotCommand(command="start", description="⚡ شروع"), BotCommand(command="menu", description="📋 منوی اصلی"),
                     BotCommand(command="panel", description="⚙️ پنل مدیریت")], scope=BotCommandScopeChat(chat_id=new_id))
                await msg.bot.send_message(new_id, "✅ به پنل مدیریت ربات دسترسی گرفتی. /panel رو بزن.")
            except TelegramAPIError:
                pass
        cap, kb = access_view()
        return await msg.answer(f"✅ <code>{new_id}</code> ادمین شد.\n\n" + cap, reply_markup=kb)

    if not msg.text:
        WAIT[uid] = "text"
        return await msg.answer("❌ فقط متن پشتیبانی میشه. دوباره بفرست.")
    PENDING[uid] = msg.html_text
    await msg.answer("👁 <b>پیش‌نمایش پیام کانال:</b>\n──────────\n" + msg.html_text,
                     reply_markup=KB([[B("✅ ارسال به کانال", "adm:postok", style="success"),
                                       B("❌ لغو", "adm:home", style="danger")]]))


# ───────────────────────── ارسال خودکار ─────────────────────────
async def auto_loop(bot: Bot):
    while True:
        await asyncio.sleep(20)
        try:
            if STATE["auto_on"] and CHANNEL and time.time() - STATE["last_auto"] >= STATE["auto_every"] * 60:
                STATE["last_auto"] = time.time()
                await post_signal(bot, generate_signal(), lock=True)
        except LimitReached:
            pass
        except Exception:  # noqa
            log.exception("auto signal failed")
