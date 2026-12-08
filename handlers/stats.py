"""📊 Hisobot: kunlik / haftalik / oylik buyurtmalar, mijozlar, tushum va Excel (CSV) yuklab olish."""
import csv
from html import escape
import io
from datetime import datetime, timedelta, timezone

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import db
from handlers.admin import IsAdmin
from orders import STATUSES, money, qty_str

router = Router(name="stats")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

TZ = timezone(timedelta(hours=5))  # Toshkent vaqti
BTN_STATS = "📊 Hisobot"
MONTHS = ["", "Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr",
          "Noyabr", "Dekabr"]
PERIODS = [("today", "Bugun"), ("yesterday", "Kecha"), ("week", "7 kun"), ("month", "Shu oy"),
           ("prev_month", "O'tgan oy"), ("all", "Hammasi")]


def period_range(key: str) -> tuple[datetime, datetime, str]:
    now = datetime.now(TZ)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if key == "today":
        return today, today + timedelta(days=1), f"Bugun, {today:%d.%m.%Y}"
    if key == "yesterday":
        s = today - timedelta(days=1)
        return s, today, f"Kecha, {s:%d.%m.%Y}"
    if key == "week":
        s = today - timedelta(days=6)
        return s, today + timedelta(days=1), f"Oxirgi 7 kun ({s:%d.%m} – {today:%d.%m.%Y})"
    if key == "month":
        s = today.replace(day=1)
        return s, today + timedelta(days=1), f"{MONTHS[s.month]} {s.year}"
    if key == "prev_month":
        end = today.replace(day=1)
        s = (end - timedelta(days=1)).replace(day=1)
        return s, end, f"{MONTHS[s.month]} {s.year}"
    return datetime(2000, 1, 1, tzinfo=TZ), today + timedelta(days=1), "Butun davr"


def periods_kb(active: str | None = None) -> InlineKeyboardMarkup:
    btns = [InlineKeyboardButton(text=("• " if k == active else "") + t, callback_data=f"rep:{k}") for k, t in PERIODS]
    rows = [btns[0:2], btns[2:4], btns[4:6]]
    if active:
        rows.append([InlineKeyboardButton(text="📥 Excel'ga yuklab olish", callback_data=f"rcsv:{active}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def build_report(key: str) -> str:
    start, end, title = period_range(key)
    orders = await db.orders_between(int(start.timestamp()), int(end.timestamp()))
    ok = [o for o in orders if o["status"] != "cancelled"]
    cancelled = len(orders) - len(ok)
    done = [o for o in ok if o["status"] == "done"]
    revenue = sum(o["total"] for o in ok)
    done_sum = sum(o["total"] for o in done)
    clients = {o["user_id"] for o in ok}
    firsts = await db.first_order_times()
    new_clients = {u for u in clients if start.timestamp() <= firsts.get(u, 0) < end.timestamp()}

    lines = [f"📊 <b>Hisobot: {title}</b>", ""]
    if not orders:
        lines.append("Bu davrda buyurtma bo'lmagan.")
        return "\n".join(lines)
    lines += [
        f"🛒 Buyurtmalar: <b>{len(ok)}</b>" + (f"  (❌ bekor qilingan: {cancelled})" if cancelled else ""),
        f"👥 Mijozlar: <b>{len(clients)}</b>  (🆕 yangi: {len(new_clients)}, 🔁 qaytgan: {len(clients) - len(new_clients)})",
        f"💰 Onlayn buyurtmalar summasi: <b>{money(revenue)}</b>",
        f"📦 Yetkazilgan: {len(done)} ta — {money(done_sum)}",
        f"🧾 O'rtacha chek: {money(revenue / len(ok)) if ok else '—'}",
    ]
    by_status = {}
    for o in ok:
        by_status[o["status"]] = by_status.get(o["status"], 0) + 1
    pending = {s: n for s, n in by_status.items() if s != "done"}
    if pending:
        lines.append("⏳ Jarayonda: " + ", ".join(f"{STATUSES[s]} — {n}" for s, n in pending.items()))

    # Eng ko'p sotilgan mahsulotlar
    top: dict[str, dict] = {}
    for o in ok:
        for it in o["items"]:
            t = top.setdefault(it["name"], {"qty": 0, "sum": 0, "unit": it["unit"]})
            t["qty"] += it["qty"]
            t["sum"] += it["sum"]
    if top:
        lines += ["", "🏆 <b>Eng ko'p sotilganlar:</b>"]
        for i, (name, t) in enumerate(sorted(top.items(), key=lambda x: -x[1]["sum"])[:7], 1):
            lines.append(f"{i}. {escape(name, quote=False)} — {qty_str(round(t['qty'], 1))} {t['unit']} — {money(t['sum'])}")

    # Haftalik/oylik bo'lsa — kunlar kesimida
    if key in ("week", "month", "prev_month"):
        days: dict[str, list] = {}
        for o in ok:
            d = datetime.fromtimestamp(o["created_at"], TZ).date()
            days.setdefault(d, []).append(o["total"])
        lines += ["", "📅 <b>Kunlar bo'yicha:</b>"]
        for d in sorted(days):
            totals = days[d]
            lines.append(f"{d:%d.%m} — {len(totals)} ta — {money(sum(totals))}")
    return "\n".join(lines)


@router.message(Command("hisobot"))
@router.message(F.text == BTN_STATS)
async def stats_start(message: Message):
    await message.answer(await build_report("today"), reply_markup=periods_kb("today"))


@router.callback_query(F.data.startswith("rep:"))
async def stats_period(cb: CallbackQuery):
    key = cb.data.split(":", 1)[1]
    text = await build_report(key)
    if text != cb.message.html_text:
        await cb.message.edit_text(text, reply_markup=periods_kb(key))
    await cb.answer()


@router.callback_query(F.data.startswith("rcsv:"))
async def stats_csv(cb: CallbackQuery):
    key = cb.data.split(":", 1)[1]
    start, end, title = period_range(key)
    orders = await db.orders_between(int(start.timestamp()), int(end.timestamp()))
    if not orders:
        await cb.answer("Bu davrda buyurtma yo'q", show_alert=True)
        return
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["№", "Sana", "Vaqt", "Holat", "Mijoz", "Telefon", "Manzil", "Mahsulotlar", "Summa (so'm)", "Izoh"])
    for o in orders:
        dt = datetime.fromtimestamp(o["created_at"], TZ)
        items = ", ".join(f"{it['name']} {qty_str(it['qty'])} {it['unit']}" for it in o["items"])
        w.writerow([o["id"], dt.strftime("%d.%m.%Y"), dt.strftime("%H:%M"), STATUSES.get(o["status"], o["status"]),
                    o["name"], o["phone"], o["address"], items, o["total"], o["comment"] or ""])
    data = ("﻿" + buf.getvalue()).encode("utf-8")  # BOM — Excel o'zbekcha harflarni to'g'ri ochadi
    fname = f"buyurtmalar_{start:%Y-%m-%d}_{(end - timedelta(seconds=1)):%Y-%m-%d}.csv"
    await cb.message.answer_document(BufferedInputFile(data, filename=fname),
                                     caption=f"📥 {title}: {len(orders)} ta buyurtma")
    await cb.answer()


# ---------- Har kuni avtomatik hisobot ----------

async def daily_report_loop(bot) -> None:
    """Har kuni REPORT_TIME da (Toshkent vaqti) bugungi hisobotni yuboradi."""
    import asyncio
    import logging

    from config import ADMIN_IDS, ORDERS_CHANNEL_ID, REPORT_TIME, REPORT_TO, STATS_ENABLED

    log = logging.getLogger("daily_report")
    if not STATS_ENABLED or REPORT_TO == "off":
        return
    try:
        hh, mm = (int(x) for x in REPORT_TIME.split(":"))
    except ValueError:
        hh, mm = 22, 0
    while True:
        try:
            now = datetime.now(TZ)
            target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            today = now.strftime("%Y-%m-%d")
            # Bugungi hisobot yuborilmagan va vaqti o'tgan bo'lsa (masalan, qayta ishga tushganda) — darhol yuboramiz
            if now >= target and await db.meta_get("daily_report_sent") != today:
                text = "🌙 <b>Kunlik avtomatik hisobot</b>\n\n" + await build_report("today")
                chats = []
                if REPORT_TO in ("admins", "both"):
                    chats += list(ADMIN_IDS)
                if REPORT_TO in ("channel", "both") and ORDERS_CHANNEL_ID:
                    chats.append(ORDERS_CHANNEL_ID)
                for chat_id in chats:
                    try:
                        kb = periods_kb("today") if chat_id in ADMIN_IDS else None
                        await bot.send_message(chat_id, text, reply_markup=kb)
                    except Exception as e:  # noqa: BLE001
                        log.warning("Hisobot %s ga yuborilmadi: %s", chat_id, e)
                await db.meta_set("daily_report_sent", today)
                continue
            nxt = target if now < target else target + timedelta(days=1)
            await asyncio.sleep(min((nxt - now).total_seconds() + 1, 3600))
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            log.exception("Kunlik hisobotda xato: %s", e)
            await asyncio.sleep(60)
