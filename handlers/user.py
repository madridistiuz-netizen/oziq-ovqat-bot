"""Mijoz tomoni: /start, Mini App tugmasi, buyurtmadan keyingi yozishmalar kanalga."""
import time
from functools import partial
from html import escape as _escape

escape = partial(_escape, quote=False)

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (InlineKeyboardButton, InlineKeyboardMarkup, Message, ReplyParameters, WebAppInfo)

import db
from config import ADMIN_IDS, CLIENT_CHAT_DAYS, ORDERS_CHANNEL_ID, SHOP_NAME, WEBAPP_URL
from orders import STATUSES, money

router = Router(name="user")
router.message.filter(F.chat.type == "private")


def shop_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🛒 Do'konni ochish", web_app=WebAppInfo(url=WEBAPP_URL + "/"))
    ]])


@router.message(CommandStart())
async def start(message: Message):
    text = (f"Assalomu alaykum, {escape(message.from_user.first_name or '')}! 👋\n\n"
            f"<b>{escape(SHOP_NAME)}</b> ga xush kelibsiz.\n"
            "Sabzavot va mevalarni tanlang, savatga soling va buyurtma bering — uyingizgacha yetkazamiz.\n\n"
            "👇 Do'konni ochish uchun tugmani bosing.")
    if message.from_user.id in ADMIN_IDS:
        text += "\n\n🔧 Siz adminsiz: /admin"
    await message.answer(text, reply_markup=shop_kb())


@router.message(Command("buyurtmalarim"))
async def my_orders(message: Message):
    orders = await db.user_orders(message.from_user.id)
    if not orders:
        await message.answer("Sizda hali buyurtma yo'q.", reply_markup=shop_kb())
        return
    lines = ["📦 <b>Oxirgi buyurtmalaringiz:</b>", ""]
    for o in orders:
        lines.append(f"#{o['id']} — {money(o['total'])} — {STATUSES.get(o['status'], o['status'])}")
    await message.answer("\n".join(lines))


@router.message(F.contact)
async def got_contact(message: Message):
    # Mini App'dan "raqamni ulashish" bosilganda kontakt shu yerga ham keladi — kanalga yubormaymiz
    await message.answer("✅ Raqamingiz qabul qilindi. Buyurtmani Mini App'da yakunlang.")


@router.message(lambda m: not (m.text or "").startswith("/"))
async def client_message(message: Message, bot: Bot):
    """Buyurtma bergan mijoz yozsa — kanaldagi buyurtmasiga reply qilib yuboriladi."""
    since = int(time.time()) - CLIENT_CHAT_DAYS * 86400
    order = await db.last_user_order(message.from_user.id, since)
    if not order or not order.get("channel_msg_id"):
        await message.answer("Buyurtma berish uchun do'konni oching 👇", reply_markup=shop_kb())
        return
    reply = ReplyParameters(message_id=order["channel_msg_id"], allow_sending_without_reply=True)
    head = await bot.send_message(
        ORDERS_CHANNEL_ID,
        f"💬 <b>Mijoz xabari</b> (buyurtma #{order['id']}, {escape(order['name'] or '')}):",
        reply_parameters=reply,
    )
    copied = await bot.copy_message(ORDERS_CHANNEL_ID, message.chat.id, message.message_id,
                                    reply_parameters=ReplyParameters(message_id=head.message_id,
                                                                     allow_sending_without_reply=True))
    # Shu ikkala xabarga reply qilinsa ham javob mijozga boradi
    await db.map_channel_msg(head.message_id, order["id"])
    await db.map_channel_msg(copied.message_id, order["id"])
    await message.answer("📨 Xabaringiz do'konga yuborildi. Javobni shu yerda olasiz.")
