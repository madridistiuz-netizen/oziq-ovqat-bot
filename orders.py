"""Buyurtma matnlari, holatlar va kanalga yuborish."""
from functools import partial
from html import escape as _escape

escape = partial(_escape, quote=False)

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import db
from config import CURRENCY, ORDERS_CHANNEL_ID

STATUSES = {
    "new": "🆕 Yangi",
    "accepted": "✅ Qabul qilindi",
    "delivering": "🚚 Yo'lda",
    "done": "📦 Yetkazildi",
    "cancelled": "❌ Bekor qilindi",
}

# Holat o'zgarganda mijozga boradigan xabar
STATUS_CLIENT_TEXT = {
    "accepted": "✅ Buyurtmangiz #{id} qabul qilindi. Tez orada tayyorlaymiz!",
    "delivering": "🚚 Buyurtmangiz #{id} yo'lga chiqdi.",
    "done": "📦 Buyurtmangiz #{id} yetkazildi. Xaridingiz uchun rahmat!",
    "cancelled": "❌ Buyurtmangiz #{id} bekor qilindi. Savollar bo'lsa, shu yerga yozing.",
}


def money(n: int | float) -> str:
    return f"{int(round(n)):,}".replace(",", " ") + f" {CURRENCY}"


def qty_str(q: float) -> str:
    return str(int(q)) if float(q).is_integer() else f"{q:g}"


def items_text(items: list[dict]) -> str:
    lines = []
    for i, it in enumerate(items, 1):
        lines.append(
            f"{i}. {escape(it['name'])} — {qty_str(it['qty'])} {escape(it['unit'])} × {money(it['price'])}"
            f" = <b>{money(it['sum'])}</b>"
        )
    return "\n".join(lines)


def channel_text(o: dict) -> str:
    user_link = f'<a href="tg://user?id={o["user_id"]}">{escape(o["user_name"] or "Mijoz")}</a>'
    if o.get("username"):
        user_link += f" (@{escape(o['username'])})"
    parts = [
        f"🛒 <b>Buyurtma #{o['id']}</b> — {STATUSES.get(o['status'], o['status'])}",
        "",
        items_text(o["items"]),
        "",
        f"💰 <b>Jami: {money(o['total'])}</b>",
        "",
        f"👤 {escape(o['name'] or '')}",
        f"📞 {escape(o['phone'] or '')}",
        f"📍 {escape(o['address'] or '')}",
    ]
    if o.get("comment"):
        parts.append(f"💬 {escape(o['comment'])}")
    parts += ["", f"Telegram: {user_link}", "",
              "<i>Mijozga javob berish uchun shu xabarga reply qiling.</i>"]
    return "\n".join(parts)


def client_text(o: dict) -> str:
    return "\n".join([
        f"✅ <b>Buyurtmangiz #{o['id']} qabul qilindi!</b>",
        "",
        items_text(o["items"]),
        "",
        f"💰 <b>Jami: {money(o['total'])}</b>",
        f"📞 {escape(o['phone'] or '')}",
        f"📍 {escape(o['address'] or '')}",
        "",
        "Operatorimiz tez orada bog'lanadi. Savolingiz bo'lsa, shu yerga yozing — xabaringiz do'konga yetib boradi.",
    ])


def status_kb(o: dict) -> InlineKeyboardMarkup:
    if o["status"] in ("done", "cancelled"):
        return InlineKeyboardMarkup(inline_keyboard=[])
    rows = [
        [InlineKeyboardButton(text="✅ Qabul", callback_data=f"st:{o['id']}:accepted"),
         InlineKeyboardButton(text="🚚 Yo'lda", callback_data=f"st:{o['id']}:delivering")],
        [InlineKeyboardButton(text="📦 Yetkazildi", callback_data=f"st:{o['id']}:done"),
         InlineKeyboardButton(text="❌ Bekor", callback_data=f"st:{o['id']}:cancelled")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def publish_order(bot: Bot, order_id: int) -> None:
    o = await db.get_order(order_id)
    msg = await bot.send_message(ORDERS_CHANNEL_ID, channel_text(o), reply_markup=status_kb(o))
    await db.set_order_channel_msg(order_id, msg.message_id)
