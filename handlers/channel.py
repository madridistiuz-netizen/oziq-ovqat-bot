"""Buyurtmalar kanali: reply → mijozga, holat tugmalari."""
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message, ReactionTypeEmoji, ReplyParameters

import db
from config import ADMIN_IDS, ORDERS_CHANNEL_ID
from orders import STATUS_CLIENT_TEXT, STATUSES, channel_text, status_kb

router = Router(name="channel")
log = logging.getLogger(__name__)


@router.channel_post(F.chat.id == ORDERS_CHANNEL_ID, F.reply_to_message)
async def channel_reply(post: Message, bot: Bot):
    order = await db.order_by_channel_msg(post.reply_to_message.message_id)
    if not order:
        return
    try:
        await bot.send_message(order["user_id"], f"📩 <b>Buyurtma #{order['id']}</b> bo'yicha do'kondan javob:")
        await bot.copy_message(order["user_id"], post.chat.id, post.message_id)
        await db.map_channel_msg(post.message_id, order["id"])
        try:
            await bot.set_message_reaction(post.chat.id, post.message_id, [ReactionTypeEmoji(emoji="👍")])
        except TelegramAPIError:
            pass
    except TelegramAPIError as e:
        log.warning("Mijozga yuborib bo'lmadi: %s", e)
        await bot.send_message(
            post.chat.id, "⚠️ Mijozga yetkazib bo'lmadi (botni bloklagan bo'lishi mumkin). Telefon qiling.",
            reply_parameters=ReplyParameters(message_id=post.message_id),
        )


@router.callback_query(F.data.startswith("st:"))
async def set_status(cb: CallbackQuery, bot: Bot):
    if cb.from_user.id not in ADMIN_IDS:
        await cb.answer("Faqat adminlar uchun", show_alert=True)
        return
    _, oid, status = cb.data.split(":")
    oid = int(oid)
    if status not in STATUSES:
        await cb.answer()
        return
    order = await db.get_order(oid)
    if not order:
        await cb.answer("Buyurtma topilmadi", show_alert=True)
        return
    if order["status"] == status:
        await cb.answer("Holat allaqachon shunday")
        return
    await db.set_order_status(oid, status)
    order["status"] = status
    try:
        await cb.message.edit_text(channel_text(order), reply_markup=status_kb(order))
    except TelegramAPIError:
        pass
    note = STATUS_CLIENT_TEXT.get(status)
    if note:
        try:
            await bot.send_message(order["user_id"], note.format(id=oid))
        except TelegramAPIError:
            pass
    await cb.answer(STATUSES[status])
