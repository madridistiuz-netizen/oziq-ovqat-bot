"""Mini App uchun veb-server va API."""
import json
import logging
import os
import re
import time

from aiogram import Bot
from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiohttp import web

import db
from config import BOT_TOKEN, PHOTO_DIR, SHOP_NAME
from orders import client_text, publish_order

log = logging.getLogger(__name__)
WEBAPP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp")
PHONE_RE = re.compile(r"^\+?\d{9,13}$")
_last_order_at: dict[int, float] = {}


def _err(msg: str, status: int = 400, **extra):
    return web.json_response({"ok": False, "error": msg, **extra}, status=status)


async def index(request: web.Request):
    return web.FileResponse(os.path.join(WEBAPP_DIR, "index.html"), headers={"Cache-Control": "no-cache"})


async def health(request: web.Request):
    return web.json_response({"ok": True})


async def api_products(request: web.Request):
    cats = await db.get_categories()
    variants: dict[int, list] = {}
    for v in await db.get_variants():
        variants.setdefault(v["product_id"], []).append(
            {"id": v["id"], "name": v["name"], "price": v["price"], "available": bool(v["available"])})
    products = []
    for p in await db.get_products():
        products.append({
            "id": p["id"],
            "category_id": p["category_id"],
            "name": p["name"],
            "price": p["price"],
            "unit": p["unit"],
            "emoji": p["emoji"] or "",
            "available": bool(p["available"]),
            "photo": f"/api/photo/{p['id']}?v={p['photo_unique_id']}" if p["photo_file_id"] else None,
            "variants": variants.get(p["id"], []),
        })
    return web.json_response({
        "shop": SHOP_NAME,
        "categories": [{"id": c["id"], "name": c["name"], "emoji": c["emoji"]} for c in cats],
        "products": products,
    }, headers={"Cache-Control": "no-cache"})


async def api_photo(request: web.Request):
    bot: Bot = request.app["bot"]
    pid = int(request.match_info["pid"])
    p = await db.get_product(pid)
    if not p or not p["photo_file_id"]:
        raise web.HTTPNotFound()
    path = os.path.join(PHOTO_DIR, f"{p['photo_unique_id']}.jpg")
    if not os.path.exists(path):
        try:
            f = await bot.get_file(p["photo_file_id"])
            await bot.download_file(f.file_path, destination=path)
        except Exception as e:  # noqa: BLE001
            log.warning("Rasmni yuklab bo'lmadi %s: %s", pid, e)
            raise web.HTTPNotFound()
    return web.FileResponse(path, headers={"Cache-Control": "public, max-age=604800"})


def _step(unit: str) -> float:
    return 0.5 if unit == "kg" else 1


async def api_order(request: web.Request):
    bot: Bot = request.app["bot"]
    try:
        data = await request.json()
    except json.JSONDecodeError:
        return _err("Noto'g'ri so'rov")

    # Telegram foydalanuvchisini tekshirish (soxta so'rovlardan himoya)
    try:
        init = safe_parse_webapp_init_data(BOT_TOKEN, data.get("initData") or "")
    except ValueError:
        return _err("Iltimos, do'konni Telegram bot orqali oching", 401)
    if not init.user or time.time() - init.auth_date.timestamp() > 86400:
        return _err("Sessiya eskirgan, Mini App'ni qayta oching", 401)
    user = init.user

    if time.time() - _last_order_at.get(user.id, 0) < 15:
        return _err("Biroz kuting va qayta urinib ko'ring", 429)

    name = (data.get("name") or "").strip()[:80]
    phone = re.sub(r"[\s\-()]", "", data.get("phone") or "")[:20]
    address = (data.get("address") or "").strip()[:300]
    comment = (data.get("comment") or "").strip()[:300]
    if not name:
        return _err("Ismingizni kiriting")
    if not PHONE_RE.match(phone):
        return _err("Telefon raqamni to'g'ri kiriting, masalan: +998901234567")
    if len(address) < 5:
        return _err("Manzilni to'liqroq yozing")

    raw_items = data.get("items") or []
    if not isinstance(raw_items, list) or not raw_items:
        return _err("Savat bo'sh")

    items, unavailable, total = [], [], 0
    for it in raw_items[:100]:
        try:
            pid = int(it["id"])
            qty = float(it["qty"])
            vid = int(it["variant_id"]) if it.get("variant_id") is not None else None
        except (KeyError, TypeError, ValueError):
            return _err("Savatda xato bor")
        key = f"{pid}:{vid}" if vid else str(pid)
        p = await db.get_product(pid)
        if not p or not p["available"]:
            unavailable.append(key)
            continue
        has_variants = bool(await db.get_variants(pid))
        item_name, price = p["name"], p["price"]
        if has_variants:
            v = await db.get_variant(vid) if vid else None
            if not v or v["product_id"] != pid or not v["available"]:
                unavailable.append(key)
                continue
            item_name, price = f"{p['name']} — {v['name']}", v["price"]
        elif vid:
            unavailable.append(key)
            continue
        step = _step(p["unit"])
        qty = round(qty / step) * step
        if qty <= 0 or qty > 1000:
            continue
        s = int(round(price * qty))
        total += s
        items.append({"id": pid, "variant_id": vid if has_variants else None, "name": item_name,
                      "unit": p["unit"], "price": price, "qty": qty, "sum": s})

    if unavailable:
        return _err("Ba'zi mahsulotlar hozir mavjud emas — ular savatdan olib tashlandi", 409,
                    unavailable=unavailable)
    if not items:
        return _err("Savat bo'sh")

    full_name = " ".join(x for x in [user.first_name, user.last_name] if x)
    order_id = await db.create_order(user.id, full_name, user.username, items, total, name, phone, address, comment)
    _last_order_at[user.id] = time.time()

    try:
        await publish_order(bot, order_id)
    except Exception as e:  # noqa: BLE001
        log.exception("Kanalga yuborib bo'lmadi: %s", e)
    try:
        await bot.send_message(user.id, client_text(await db.get_order(order_id)))
    except Exception as e:  # noqa: BLE001
        log.warning("Mijozga tasdiq yuborilmadi: %s", e)

    return web.json_response({"ok": True, "order_id": order_id, "total": total})


def create_app(bot: Bot) -> web.Application:
    app = web.Application(client_max_size=1024 * 256)
    app["bot"] = bot
    app.router.add_get("/", index)
    app.router.add_get("/health", health)
    app.router.add_get("/api/products", api_products)
    app.router.add_get("/api/photo/{pid:\\d+}", api_photo)
    app.router.add_post("/api/order", api_order)
    app.router.add_static("/static", os.path.join(WEBAPP_DIR, "static"))
    return app
