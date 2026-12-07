import json
import os
import time

import aiosqlite

from config import DB_PATH, PHOTO_DIR
from seed import SEED

_db: aiosqlite.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    emoji TEXT DEFAULT '',
    sort INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    name TEXT NOT NULL,
    price INTEGER NOT NULL,
    unit TEXT NOT NULL DEFAULT 'kg',
    emoji TEXT DEFAULT '',
    photo_file_id TEXT,
    photo_unique_id TEXT,
    available INTEGER NOT NULL DEFAULT 1,
    sort INTEGER DEFAULT 0,
    created_at INTEGER
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    user_name TEXT,
    username TEXT,
    items TEXT NOT NULL,
    total INTEGER NOT NULL,
    name TEXT,
    phone TEXT,
    address TEXT,
    comment TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    channel_msg_id INTEGER,
    created_at INTEGER
);
CREATE TABLE IF NOT EXISTS msg_map (
    channel_msg_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL
);
"""


async def init_db() -> None:
    global _db
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    os.makedirs(PHOTO_DIR, exist_ok=True)
    _db = await aiosqlite.connect(DB_PATH)
    _db.row_factory = aiosqlite.Row
    await _db.executescript(SCHEMA)
    await _db.commit()
    async with _db.execute("SELECT COUNT(*) FROM categories") as cur:
        (count,) = await cur.fetchone()
    if count == 0:
        await _seed()


async def close_db() -> None:
    if _db:
        await _db.close()


async def _seed() -> None:
    now = int(time.time())
    for ci, (cat_name, cat_emoji, products) in enumerate(SEED):
        cur = await _db.execute(
            "INSERT INTO categories(name, emoji, sort) VALUES (?,?,?)", (cat_name, cat_emoji, ci)
        )
        cid = cur.lastrowid
        for pi, (name, price, unit, emoji) in enumerate(products):
            await _db.execute(
                "INSERT INTO products(category_id,name,price,unit,emoji,sort,created_at) VALUES (?,?,?,?,?,?,?)",
                (cid, name, price, unit, emoji, pi, now),
            )
    await _db.commit()


def _rows(rows):
    return [dict(r) for r in rows]


# ---------- Bo'limlar ----------

async def get_categories() -> list[dict]:
    async with _db.execute("SELECT * FROM categories ORDER BY sort, id") as cur:
        return _rows(await cur.fetchall())


async def get_category(cid: int) -> dict | None:
    async with _db.execute("SELECT * FROM categories WHERE id=?", (cid,)) as cur:
        r = await cur.fetchone()
        return dict(r) if r else None


async def add_category(name: str, emoji: str = "") -> int:
    async with _db.execute("SELECT COALESCE(MAX(sort),0)+1 FROM categories") as cur:
        (sort,) = await cur.fetchone()
    cur = await _db.execute("INSERT INTO categories(name, emoji, sort) VALUES (?,?,?)", (name, emoji, sort))
    await _db.commit()
    return cur.lastrowid


async def delete_category(cid: int) -> bool:
    async with _db.execute("SELECT COUNT(*) FROM products WHERE category_id=?", (cid,)) as cur:
        (n,) = await cur.fetchone()
    if n:
        return False
    await _db.execute("DELETE FROM categories WHERE id=?", (cid,))
    await _db.commit()
    return True


# ---------- Mahsulotlar ----------

async def get_products(category_id: int | None = None) -> list[dict]:
    if category_id is None:
        sql, args = "SELECT * FROM products ORDER BY category_id, sort, id", ()
    else:
        sql, args = "SELECT * FROM products WHERE category_id=? ORDER BY sort, id", (category_id,)
    async with _db.execute(sql, args) as cur:
        return _rows(await cur.fetchall())


async def get_product(pid: int) -> dict | None:
    async with _db.execute("SELECT * FROM products WHERE id=?", (pid,)) as cur:
        r = await cur.fetchone()
        return dict(r) if r else None


async def add_product(category_id: int, name: str, price: int, unit: str,
                      photo_file_id: str | None, photo_unique_id: str | None) -> int:
    async with _db.execute(
        "SELECT COALESCE(MAX(sort),0)+1 FROM products WHERE category_id=?", (category_id,)
    ) as cur:
        (sort,) = await cur.fetchone()
    cur = await _db.execute(
        "INSERT INTO products(category_id,name,price,unit,photo_file_id,photo_unique_id,sort,created_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (category_id, name, price, unit, photo_file_id, photo_unique_id, sort, int(time.time())),
    )
    await _db.commit()
    return cur.lastrowid


_PRODUCT_FIELDS = {"name", "price", "unit", "available", "photo_file_id", "photo_unique_id", "category_id", "emoji"}


async def update_product(pid: int, **fields) -> None:
    fields = {k: v for k, v in fields.items() if k in _PRODUCT_FIELDS}
    if not fields:
        return
    sets = ", ".join(f"{k}=?" for k in fields)
    await _db.execute(f"UPDATE products SET {sets} WHERE id=?", (*fields.values(), pid))
    await _db.commit()


async def delete_product(pid: int) -> None:
    await _db.execute("DELETE FROM products WHERE id=?", (pid,))
    await _db.commit()


# ---------- Buyurtmalar ----------

def _order(r) -> dict | None:
    if not r:
        return None
    d = dict(r)
    d["items"] = json.loads(d["items"])
    return d


async def create_order(user_id: int, user_name: str, username: str | None, items: list[dict], total: int,
                       name: str, phone: str, address: str, comment: str) -> int:
    cur = await _db.execute(
        "INSERT INTO orders(user_id,user_name,username,items,total,name,phone,address,comment,created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (user_id, user_name, username, json.dumps(items, ensure_ascii=False), total,
         name, phone, address, comment, int(time.time())),
    )
    await _db.commit()
    return cur.lastrowid


async def get_order(oid: int) -> dict | None:
    async with _db.execute("SELECT * FROM orders WHERE id=?", (oid,)) as cur:
        return _order(await cur.fetchone())


async def set_order_channel_msg(oid: int, msg_id: int) -> None:
    await _db.execute("UPDATE orders SET channel_msg_id=? WHERE id=?", (msg_id, oid))
    await _db.execute("INSERT OR REPLACE INTO msg_map(channel_msg_id, order_id) VALUES (?,?)", (msg_id, oid))
    await _db.commit()


async def set_order_status(oid: int, status: str) -> None:
    await _db.execute("UPDATE orders SET status=? WHERE id=?", (status, oid))
    await _db.commit()


async def map_channel_msg(msg_id: int, oid: int) -> None:
    await _db.execute("INSERT OR REPLACE INTO msg_map(channel_msg_id, order_id) VALUES (?,?)", (msg_id, oid))
    await _db.commit()


async def order_by_channel_msg(msg_id: int) -> dict | None:
    async with _db.execute(
        "SELECT o.* FROM msg_map m JOIN orders o ON o.id=m.order_id WHERE m.channel_msg_id=?", (msg_id,)
    ) as cur:
        return _order(await cur.fetchone())


async def last_user_order(user_id: int, since_ts: int) -> dict | None:
    async with _db.execute(
        "SELECT * FROM orders WHERE user_id=? AND created_at>=? ORDER BY id DESC LIMIT 1", (user_id, since_ts)
    ) as cur:
        return _order(await cur.fetchone())


async def user_orders(user_id: int, limit: int = 5) -> list[dict]:
    async with _db.execute(
        "SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT ?", (user_id, limit)
    ) as cur:
        return [_order(r) for r in await cur.fetchall()]
