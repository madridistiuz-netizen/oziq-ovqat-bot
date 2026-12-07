import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo
from aiohttp import web

import db
from config import ADMIN_IDS, BOT_TOKEN, ORDERS_CHANNEL_ID, PORT, WEBAPP_URL
from handlers import routers
from handlers.stats import daily_report_loop
from web import create_app

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("main")


async def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN o'rnatilmagan")
    if not WEBAPP_URL.startswith("https://"):
        log.warning("WEBAPP_URL https:// bilan boshlanishi kerak. Hozir: %r", WEBAPP_URL)
    if not ORDERS_CHANNEL_ID:
        log.warning("ORDERS_CHANNEL_ID o'rnatilmagan — buyurtmalar kanalga bormaydi")
    if not ADMIN_IDS:
        log.warning("ADMIN_IDS o'rnatilmagan — admin panel ishlamaydi")

    await db.init_db()
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    for r in routers:
        dp.include_router(r)

    await bot.set_my_commands([
        BotCommand(command="start", description="Do'konni ochish"),
        BotCommand(command="buyurtmalarim", description="Mening buyurtmalarim"),
    ])
    if WEBAPP_URL.startswith("https://"):
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="🛒 Do'kon", web_app=WebAppInfo(url=WEBAPP_URL + "/"))
        )

    runner = web.AppRunner(create_app(bot))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    log.info("Veb-server %s portda ishga tushdi. Mini App: %s", PORT, WEBAPP_URL)

    report_task = asyncio.create_task(daily_report_loop(bot))
    try:
        await bot.delete_webhook(drop_pending_updates=False)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        report_task.cancel()
        await runner.cleanup()
        await db.close_db()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
