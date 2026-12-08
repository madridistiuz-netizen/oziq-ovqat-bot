"""Admin paneli: mahsulot qo'shish, narx o'zgartirish, tugadi/bor belgilash, rasm, bo'limlar."""
from functools import partial
import re
from html import escape as _escape

escape = partial(_escape, quote=False)

from aiogram import F, Router
from aiogram.filters import Command, Filter, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, Message,
                           ReplyKeyboardMarkup)

import db
from config import ADMIN_IDS, STATS_ENABLED, UNITS
from orders import money

router = Router(name="admin")


class IsAdmin(Filter):
    async def __call__(self, event) -> bool:
        return bool(event.from_user) and event.from_user.id in ADMIN_IDS


router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

BTN_ADD = "➕ Mahsulot qo'shish"
BTN_LIST = "📋 Mahsulotlar"
BTN_CATS = "🗂 Bo'limlar"
BTN_CANCEL = "❌ Bekor qilish"


class AddProduct(StatesGroup):
    name = State()
    price = State()
    photo = State()


class EditProduct(StatesGroup):
    price = State()
    name = State()
    photo = State()


class AddCategory(StatesGroup):
    name = State()


class VariantEdit(StatesGroup):
    add = State()
    price = State()
    name = State()


def admin_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=BTN_ADD), KeyboardButton(text=BTN_LIST)],
                  [KeyboardButton(text=BTN_CATS)] + ([KeyboardButton(text="📊 Hisobot")] if STATS_ENABLED else [])],
        resize_keyboard=True,
    )


def cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=BTN_CANCEL)]], resize_keyboard=True)


def parse_price(text: str) -> int | None:
    digits = "".join(ch for ch in (text or "") if ch.isdigit())
    if not digits:
        return None
    n = int(digits)
    return n if 0 < n < 100_000_000 else None


def ikb(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d) for t, d in row]
                                                 for row in rows])


# ---------- Umumiy ----------

@router.message(Command("admin"))
async def admin_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🔧 <b>Admin panel</b>\n\n"
        "• <b>Mahsulot qo'shish</b> — yangi mahsulot rasmi bilan\n"
        "• <b>Mahsulotlar</b> — narxni o'zgartirish, \"tugadi\" deb belgilash, rasm almashtirish\n"
        "• <b>Bo'limlar</b> — yangi bo'lim ochish\n"
        + ("• <b>Hisobot</b> — bugun / hafta / oy bo'yicha buyurtmalar, mijozlar va tushum\n" if STATS_ENABLED else "")
        + "\n"
        "Buyurtmalar kanalga tushadi. Mijozga javob berish uchun kanaldagi buyurtmaga reply qiling.",
        reply_markup=admin_kb(),
    )


@router.message(Command("cancel"))
@router.message(F.text == BTN_CANCEL)
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi.", reply_markup=admin_kb())


# ---------- Mahsulot qo'shish ----------

@router.message(F.text == BTN_ADD)
async def add_start(message: Message, state: FSMContext):
    await state.clear()
    cats = await db.get_categories()
    if not cats:
        await message.answer("Avval bo'lim oching: 🗂 Bo'limlar")
        return
    rows = [[(f"{c['emoji']} {c['name']}", f"ap:{c['id']}")] for c in cats]
    await message.answer("Mahsulot qaysi bo'limga qo'shiladi?", reply_markup=ikb(rows))


@router.callback_query(F.data.startswith("ap:"))
async def add_pick_cat(cb: CallbackQuery, state: FSMContext):
    cid = int(cb.data.split(":")[1])
    cat = await db.get_category(cid)
    if not cat:
        await cb.answer("Bo'lim topilmadi", show_alert=True)
        return
    await state.set_state(AddProduct.name)
    await state.update_data(category_id=cid)
    await cb.message.edit_text(f"Bo'lim: {cat['emoji']} <b>{escape(cat['name'])}</b>")
    await cb.message.answer("Mahsulot nomini yozing (masalan: <i>Qizil olma</i>):", reply_markup=cancel_kb())
    await cb.answer()


@router.message(AddProduct.name, F.text)
async def add_name(message: Message, state: FSMContext):
    name = message.text.strip()[:60]
    await state.update_data(name=name)
    await state.set_state(AddProduct.price)
    await message.answer(f"<b>{escape(name)}</b> narxini yozing (so'mda, masalan: <code>12000</code>):")


@router.message(AddProduct.price, F.text)
async def add_price(message: Message, state: FSMContext):
    price = parse_price(message.text)
    if not price:
        await message.answer("Narxni faqat raqam bilan yozing, masalan: <code>12000</code>")
        return
    await state.update_data(price=price)
    rows = [[(u, f"au:{u}") for u in UNITS[:3]], [(u, f"au:{u}") for u in UNITS[3:]]]
    await message.answer("O'lchov birligini tanlang — narx nimaga?", reply_markup=ikb(rows))


@router.callback_query(AddProduct.price, F.data.startswith("au:"))
async def add_unit(cb: CallbackQuery, state: FSMContext):
    unit = cb.data.split(":", 1)[1]
    await state.update_data(unit=unit)
    await state.set_state(AddProduct.photo)
    await cb.message.edit_text(f"O'lchov: <b>1 {escape(unit)}</b>")
    await cb.message.answer("📷 Endi mahsulot rasmini yuboring.\nRasmsiz qo'shish uchun /skip yozing.")
    await cb.answer()


@router.message(AddProduct.photo, F.photo)
@router.message(AddProduct.photo, Command("skip"))
async def add_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    file_id = unique_id = None
    if message.photo:
        file_id = message.photo[-1].file_id
        unique_id = message.photo[-1].file_unique_id
    pid = await db.add_product(data["category_id"], data["name"], data["price"], data["unit"], file_id, unique_id)
    await state.clear()
    await message.answer("✅ Mahsulot qo'shildi va Mini App'da ko'rinadi.", reply_markup=admin_kb())
    await send_product_card(message, pid)


@router.message(AddProduct.photo)
async def add_photo_wrong(message: Message):
    await message.answer("Rasm yuboring (fayl emas, oddiy rasm) yoki /skip yozing.")


# ---------- Bo'limlar ro'yxati va mahsulotlar ----------

async def categories_markup(prefix: str) -> InlineKeyboardMarkup:
    cats = await db.get_categories()
    rows = []
    for c in cats:
        prods = await db.get_products(c["id"])
        off = sum(1 for p in prods if not p["available"])
        label = f"{c['emoji']} {c['name']} ({len(prods)})" + (f" · ⛔{off}" if off else "")
        rows.append([(label, f"{prefix}:{c['id']}")])
    return ikb(rows)


@router.message(F.text == BTN_LIST)
async def list_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Qaysi bo'lim?", reply_markup=await categories_markup("pl"))


async def products_markup(cid: int) -> InlineKeyboardMarkup:
    rows = []
    for p in await db.get_products(cid):
        mark = "✅" if p["available"] else "⛔"
        vs = await db.get_variants(p["id"])
        if vs:
            label = f"{mark} {p['name']} ({len(vs)} tur)"
        else:
            label = f"{mark} {p['name']} — {money(p['price'])}/{p['unit']}"
        rows.append([(label, f"pv:{p['id']}")])
    rows.append([("⬅️ Bo'limlar", "plb")])
    return ikb(rows)


@router.callback_query(F.data.startswith("pl:"))
async def list_cat(cb: CallbackQuery):
    cid = int(cb.data.split(":")[1])
    cat = await db.get_category(cid)
    if not cat:
        await cb.answer("Bo'lim topilmadi", show_alert=True)
        return
    text = (f"{cat['emoji']} <b>{escape(cat['name'])}</b>\n✅ — sotuvda, ⛔ — vaqtincha yo'q\n"
            "Mahsulotni tanlang:")
    markup = await products_markup(cid)
    if cb.message.photo:
        await cb.message.delete()
        await cb.message.answer(text, reply_markup=markup)
    else:
        await cb.message.edit_text(text, reply_markup=markup)
    await cb.answer()


@router.callback_query(F.data == "plb")
async def list_back(cb: CallbackQuery):
    await cb.message.edit_text("Qaysi bo'lim?", reply_markup=await categories_markup("pl"))
    await cb.answer()


def product_caption(p: dict, cat: dict | None, variants: list[dict]) -> str:
    status = "✅ Sotuvda" if p["available"] else "⛔ Vaqtincha yo'q (savatga qo'shib bo'lmaydi)"
    if variants:
        vlines = "\n".join(f"  {'✅' if v['available'] else '⛔'} {escape(v['name'])} — {money(v['price'])}"
                           for v in variants)
        price_line = f"Turlari ({len(variants)}), narx 1 {escape(p['unit'])} uchun:\n{vlines}\n"
    else:
        price_line = f"Narx: <b>{money(p['price'])}</b> / {escape(p['unit'])}\n"
    return (f"{p['emoji'] or '🛍'} <b>{escape(p['name'])}</b>\n"
            f"Bo'lim: {escape(cat['name']) if cat else '—'}\n"
            f"{price_line}"
            f"Holat: {status}\n"
            f"Rasm: {'bor' if p['photo_file_id'] else 'yo‘q'}")


def product_kb(p: dict, variants: list[dict]) -> InlineKeyboardMarkup:
    toggle = ("⛔ Tugadi deb belgilash", f"pt:{p['id']}") if p["available"] else \
        ("✅ Sotuvga qaytarish", f"pt:{p['id']}")
    if variants:
        price_row = [(f"🔀 Turlari ({len(variants)})", f"vl:{p['id']}"), ("🖼 Rasm", f"pf:{p['id']}")]
    else:
        price_row = [("💰 Narx", f"pp:{p['id']}"), ("🖼 Rasm", f"pf:{p['id']}")]
    return ikb([
        [toggle],
        price_row,
        [("🔀 Turlar qo'shish", f"va:{p['id']}")] if not variants else [("➕ Tur qo'shish", f"va:{p['id']}")],
        [("✏️ Nomi", f"pn:{p['id']}"), ("🗑 O'chirish", f"pd:{p['id']}")],
        [("⬅️ Ro'yxatga", f"pl:{p['category_id']}")],
    ])


async def send_product_card(message: Message, pid: int):
    p = await db.get_product(pid)
    if not p:
        await message.answer("Mahsulot topilmadi.")
        return
    cat = await db.get_category(p["category_id"])
    vs = await db.get_variants(pid)
    if p["photo_file_id"]:
        await message.answer_photo(p["photo_file_id"], caption=product_caption(p, cat, vs),
                                   reply_markup=product_kb(p, vs))
    else:
        await message.answer(product_caption(p, cat, vs), reply_markup=product_kb(p, vs))


@router.callback_query(F.data.startswith("pv:"))
async def product_view(cb: CallbackQuery):
    pid = int(cb.data.split(":")[1])
    await cb.message.delete()
    await send_product_card(cb.message, pid)
    await cb.answer()


@router.callback_query(F.data.startswith("pt:"))
async def product_toggle(cb: CallbackQuery):
    pid = int(cb.data.split(":")[1])
    p = await db.get_product(pid)
    if not p:
        await cb.answer("Topilmadi", show_alert=True)
        return
    await db.update_product(pid, available=0 if p["available"] else 1)
    p = await db.get_product(pid)
    cat = await db.get_category(p["category_id"])
    vs = await db.get_variants(pid)
    if cb.message.photo:
        await cb.message.edit_caption(caption=product_caption(p, cat, vs), reply_markup=product_kb(p, vs))
    else:
        await cb.message.edit_text(product_caption(p, cat, vs), reply_markup=product_kb(p, vs))
    await cb.answer("⛔ Vaqtincha yo'q" if not p["available"] else "✅ Sotuvda")


@router.callback_query(F.data.startswith("pp:"))
async def product_price_ask(cb: CallbackQuery, state: FSMContext):
    pid = int(cb.data.split(":")[1])
    p = await db.get_product(pid)
    await state.set_state(EditProduct.price)
    await state.update_data(pid=pid)
    await cb.message.answer(f"<b>{escape(p['name'])}</b> — hozirgi narx {money(p['price'])}/{p['unit']}.\n"
                            "Yangi narxni yozing:", reply_markup=cancel_kb())
    await cb.answer()


@router.message(EditProduct.price, F.text)
async def product_price_set(message: Message, state: FSMContext):
    price = parse_price(message.text)
    if not price:
        await message.answer("Faqat raqam yozing, masalan: <code>15000</code>")
        return
    pid = (await state.get_data())["pid"]
    await db.update_product(pid, price=price)
    await state.clear()
    await message.answer(f"✅ Narx yangilandi: {money(price)}", reply_markup=admin_kb())
    await send_product_card(message, pid)


@router.callback_query(F.data.startswith("pn:"))
async def product_name_ask(cb: CallbackQuery, state: FSMContext):
    await state.set_state(EditProduct.name)
    await state.update_data(pid=int(cb.data.split(":")[1]))
    await cb.message.answer("Yangi nomni yozing:", reply_markup=cancel_kb())
    await cb.answer()


@router.message(EditProduct.name, F.text)
async def product_name_set(message: Message, state: FSMContext):
    pid = (await state.get_data())["pid"]
    await db.update_product(pid, name=message.text.strip()[:60])
    await state.clear()
    await message.answer("✅ Nomi yangilandi", reply_markup=admin_kb())
    await send_product_card(message, pid)


@router.callback_query(F.data.startswith("pf:"))
async def product_photo_ask(cb: CallbackQuery, state: FSMContext):
    await state.set_state(EditProduct.photo)
    await state.update_data(pid=int(cb.data.split(":")[1]))
    await cb.message.answer("📷 Yangi rasmni yuboring:", reply_markup=cancel_kb())
    await cb.answer()


@router.message(EditProduct.photo, F.photo)
async def product_photo_set(message: Message, state: FSMContext):
    pid = (await state.get_data())["pid"]
    ph = message.photo[-1]
    await db.update_product(pid, photo_file_id=ph.file_id, photo_unique_id=ph.file_unique_id)
    await state.clear()
    await message.answer("✅ Rasm yangilandi", reply_markup=admin_kb())
    await send_product_card(message, pid)


@router.message(EditProduct.photo)
async def product_photo_wrong(message: Message):
    await message.answer("Oddiy rasm yuboring (fayl sifatida emas).")


@router.callback_query(F.data.startswith("pd:"))
async def product_delete_ask(cb: CallbackQuery):
    pid = int(cb.data.split(":")[1])
    p = await db.get_product(pid)
    kb = ikb([[("🗑 Ha, o'chirish", f"pdy:{pid}"), ("Yo'q", f"pv:{pid}")]])
    await cb.message.answer(f"<b>{escape(p['name'])}</b> butunlay o'chirilsinmi?\n"
                            "<i>Vaqtincha yo'q bo'lsa, o'chirish o'rniga \"Tugadi\" deb belgilang.</i>",
                            reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("pdy:"))
async def product_delete(cb: CallbackQuery):
    pid = int(cb.data.split(":")[1])
    p = await db.get_product(pid)
    if p:
        await db.delete_product(pid)
    await cb.message.edit_text("🗑 O'chirildi.")
    if p:
        await cb.message.answer("Bo'lim:", reply_markup=await products_markup(p["category_id"]))
    await cb.answer()


# ---------- Turlar (masalan: Ko'katlar → Ukrop, Kashnich, Petrushka) ----------

VARIANT_LINE = re.compile(r"^(.*?\D)[\s\-–—:=]*(\d[\d\s.,]*)\s*(so['’`ʻ]?m|sum|сум)?\.?\s*$", re.I)


def parse_variant_lines(text: str, default_price: int) -> list[tuple[str, int]]:
    """Har qator: "Ukrop 3000", "Ukrop - 3 000 so'm" yoki faqat "Ukrop" (mahsulot narxi olinadi)."""
    result = []
    for line in (text or "").splitlines():
        line = line.strip().lstrip("-•*·").strip()
        if not line:
            continue
        m = VARIANT_LINE.match(line)
        price = parse_price(m.group(2)) if m else None
        if m and price:
            name = m.group(1).strip(" -–—:=")
        else:
            name, price = line, default_price
        if name:
            result.append((name[:40], price))
    return result


async def variants_markup(pid: int) -> InlineKeyboardMarkup:
    rows = []
    for v in await db.get_variants(pid):
        mark = "✅" if v["available"] else "⛔"
        rows.append([(f"{mark} {v['name']} — {money(v['price'])}", f"vv:{v['id']}")])
    rows.append([("➕ Tur qo'shish", f"va:{pid}")])
    rows.append([("⬅️ Mahsulotga", f"pv:{pid}")])
    return ikb(rows)


async def show_variants(message: Message, pid: int, edit: bool = False):
    p = await db.get_product(pid)
    text = (f"🔀 <b>{escape(p['name'])}</b> turlari (narx 1 {escape(p['unit'])} uchun)\n"
            "✅ — sotuvda, ⛔ — tugagan. Turni bosib narxini o'zgartiring yoki tugadi deb belgilang.")
    markup = await variants_markup(pid)
    if edit and not message.photo:
        await message.edit_text(text, reply_markup=markup)
    else:
        if edit:
            await message.delete()
        await message.answer(text, reply_markup=markup)


@router.callback_query(F.data.startswith("vl:"))
async def variants_list(cb: CallbackQuery):
    await show_variants(cb.message, int(cb.data.split(":")[1]), edit=True)
    await cb.answer()


@router.callback_query(F.data.startswith("va:"))
async def variant_add_ask(cb: CallbackQuery, state: FSMContext):
    pid = int(cb.data.split(":")[1])
    p = await db.get_product(pid)
    await state.set_state(VariantEdit.add)
    await state.update_data(pid=pid)
    await cb.message.answer(
        f"<b>{escape(p['name'])}</b> uchun turlarni yozing — <b>har birini yangi qatorda</b>, nomi va narxi bilan:\n\n"
        "<code>Ukrop 3000\nKashnich 3000\nPetrushka 4000</code>\n\n"
        f"Narx yozilmasa, mahsulot narxi ({money(p['price'])}) olinadi.",
        reply_markup=cancel_kb())
    await cb.answer()


@router.message(VariantEdit.add, F.text)
async def variant_add(message: Message, state: FSMContext):
    pid = (await state.get_data())["pid"]
    p = await db.get_product(pid)
    items = parse_variant_lines(message.text, p["price"])
    if not items:
        await message.answer("Hech narsa topilmadi. Masalan: <code>Ukrop 3000</code>")
        return
    for name, price in items:
        await db.add_variant(pid, name, price)
    await state.clear()
    added = "\n".join(f"• {escape(n)} — {money(pr)}" for n, pr in items)
    await message.answer(f"✅ Qo'shildi:\n{added}", reply_markup=admin_kb())
    await show_variants(message, pid)


def variant_kb(v: dict) -> InlineKeyboardMarkup:
    toggle = ("⛔ Tugadi deb belgilash", f"vt:{v['id']}") if v["available"] else \
        ("✅ Sotuvga qaytarish", f"vt:{v['id']}")
    return ikb([
        [toggle],
        [("💰 Narx", f"vp:{v['id']}"), ("✏️ Nomi", f"vn:{v['id']}")],
        [("🗑 O'chirish", f"vd:{v['id']}"), ("⬅️ Turlar", f"vl:{v['product_id']}")],
    ])


async def variant_text(v: dict) -> str:
    p = await db.get_product(v["product_id"])
    return (f"🔀 <b>{escape(p['name'])} — {escape(v['name'])}</b>\n"
            f"Narx: <b>{money(v['price'])}</b> / {escape(p['unit'])}\n"
            f"Holat: {'✅ Sotuvda' if v['available'] else '⛔ Tugagan'}")


@router.callback_query(F.data.startswith("vv:"))
async def variant_view(cb: CallbackQuery):
    v = await db.get_variant(int(cb.data.split(":")[1]))
    if not v:
        await cb.answer("Topilmadi", show_alert=True)
        return
    if cb.message.photo:
        await cb.message.delete()
        await cb.message.answer(await variant_text(v), reply_markup=variant_kb(v))
    else:
        await cb.message.edit_text(await variant_text(v), reply_markup=variant_kb(v))
    await cb.answer()


@router.callback_query(F.data.startswith("vt:"))
async def variant_toggle(cb: CallbackQuery):
    vid = int(cb.data.split(":")[1])
    v = await db.get_variant(vid)
    if not v:
        await cb.answer("Topilmadi", show_alert=True)
        return
    await db.update_variant(vid, available=0 if v["available"] else 1)
    v = await db.get_variant(vid)
    await cb.message.edit_text(await variant_text(v), reply_markup=variant_kb(v))
    await cb.answer("✅ Sotuvda" if v["available"] else "⛔ Tugagan")


@router.callback_query(F.data.startswith("vp:"))
async def variant_price_ask(cb: CallbackQuery, state: FSMContext):
    await state.set_state(VariantEdit.price)
    await state.update_data(vid=int(cb.data.split(":")[1]))
    await cb.message.answer("Yangi narxni yozing:", reply_markup=cancel_kb())
    await cb.answer()


@router.message(VariantEdit.price, F.text)
async def variant_price_set(message: Message, state: FSMContext):
    price = parse_price(message.text)
    if not price:
        await message.answer("Faqat raqam yozing, masalan: <code>3000</code>")
        return
    vid = (await state.get_data())["vid"]
    await db.update_variant(vid, price=price)
    await state.clear()
    v = await db.get_variant(vid)
    await message.answer(f"✅ Narx yangilandi: {money(price)}", reply_markup=admin_kb())
    await message.answer(await variant_text(v), reply_markup=variant_kb(v))


@router.callback_query(F.data.startswith("vn:"))
async def variant_name_ask(cb: CallbackQuery, state: FSMContext):
    await state.set_state(VariantEdit.name)
    await state.update_data(vid=int(cb.data.split(":")[1]))
    await cb.message.answer("Yangi nomni yozing:", reply_markup=cancel_kb())
    await cb.answer()


@router.message(VariantEdit.name, F.text)
async def variant_name_set(message: Message, state: FSMContext):
    vid = (await state.get_data())["vid"]
    await db.update_variant(vid, name=message.text.strip()[:40])
    await state.clear()
    v = await db.get_variant(vid)
    await message.answer("✅ Nomi yangilandi", reply_markup=admin_kb())
    await message.answer(await variant_text(v), reply_markup=variant_kb(v))


@router.callback_query(F.data.startswith("vd:"))
async def variant_delete(cb: CallbackQuery):
    v = await db.get_variant(int(cb.data.split(":")[1]))
    if v:
        await db.delete_variant(v["id"])
        await show_variants(cb.message, v["product_id"], edit=True)
    await cb.answer("🗑 O'chirildi")


# ---------- Bo'limlar ----------

@router.message(F.text == BTN_CATS)
async def cats_start(message: Message, state: FSMContext):
    await state.clear()
    cats = await db.get_categories()
    rows = [[(f"{c['emoji']} {c['name']}", "noop"), ("🗑", f"cd:{c['id']}")] for c in cats]
    rows.append([("➕ Yangi bo'lim", "ca")])
    await message.answer("🗂 Bo'limlar (Mini App'da alohida tab bo'lib chiqadi):", reply_markup=ikb(rows))


@router.callback_query(F.data == "noop")
async def noop(cb: CallbackQuery):
    await cb.answer()


@router.callback_query(F.data == "ca")
async def cat_add_ask(cb: CallbackQuery, state: FSMContext):
    await state.set_state(AddCategory.name)
    await cb.message.answer("Yangi bo'lim nomini yozing. Boshiga emoji qo'yish mumkin, masalan:\n"
                            "<code>🥛 Sut mahsulotlari</code>", reply_markup=cancel_kb())
    await cb.answer()


@router.message(AddCategory.name, F.text)
async def cat_add(message: Message, state: FSMContext):
    text = message.text.strip()
    emoji, name = "", text
    first = text.split(" ", 1)
    if len(first) == 2 and not first[0][0].isalnum():
        emoji, name = first[0], first[1].strip()
    await db.add_category(name[:40], emoji[:8])
    await state.clear()
    await message.answer(f"✅ Bo'lim qo'shildi: {escape(text)}", reply_markup=admin_kb())


@router.callback_query(F.data.startswith("cd:"))
async def cat_delete(cb: CallbackQuery):
    ok = await db.delete_category(int(cb.data.split(":")[1]))
    if not ok:
        await cb.answer("Bo'limda mahsulotlar bor. Avval ularni o'chiring.", show_alert=True)
        return
    await cb.message.edit_text("🗑 Bo'lim o'chirildi. Ro'yxat uchun 🗂 Bo'limlar ni bosing.")
    await cb.answer()


@router.message(StateFilter(AddProduct, EditProduct, AddCategory, VariantEdit))
async def wrong_input(message: Message):
    await message.answer("Kutilgan ma'lumotni yuboring yoki ❌ Bekor qilish ni bosing.")
