# 🛒 Oziq-ovqat do'koni — Telegram Mini App bot

Mijoz Mini App'da sabzavot va mevalarni tanlab savatga soladi, telefon va manzilini yozib buyurtma beradi. Buyurtma alohida kanalga tushadi. Kanalda buyurtmaga **reply** qilinsa, javob mijozga yetib boradi.

## Imkoniyatlar

**Mijoz uchun (Mini App)**
- Alohida bo'limlar: 🥕 Sabzavotlar, 🍎 Mevalar (admin yangi bo'lim qo'sha oladi)
- Rasmli mahsulot kartalari, qidiruv (tur nomi bo'yicha ham)
- Turli mahsulot (masalan, Ko'katlar) bitta karta bo'ladi, bosilganda turlar ro'yxati ochiladi
- Savat: kg uchun 0.5 qadam, dona/bog' uchun 1 qadam
- Tugagan mahsulot "Tugagan" belgisi bilan ko'rinadi, uni savatga qo'shib bo'lmaydi
- Rasmiylashtirish: ism, telefon (📱 Ulashish tugmasi bilan), manzil, izoh
- Buyurtma tasdig'i bot chatiga keladi; `/buyurtmalarim` — oxirgi buyurtmalar

**Admin uchun (bot ichida `/admin`)**
- ➕ Mahsulot qo'shish: bo'lim → nom → narx → o'lchov birligi → rasm
- 📋 Mahsulotlar: narxni o'zgartirish, ⛔ "Tugadi" / ✅ "Sotuvga qaytarish", rasm almashtirish, nomini o'zgartirish, o'chirish
- 🗂 Bo'limlar: yangi bo'lim qo'shish yoki bo'sh bo'limni o'chirish
- 📊 Hisobot: bugun, kecha, 7 kun, shu oy, o'tgan oy — buyurtmalar soni, mijozlar (yangi/qaytgan), onlayn buyurtmalar summasi, o'rtacha chek, eng ko'p sotilganlar, kunlar kesimida; 📥 Excel (CSV) yuklab olish
- 🌙 Har kuni 22:00 da kunlik hisobot adminlarga avtomatik keladi
- 🔀 Turlar: bitta mahsulot ichida bir nechta tur (masalan, Ko'katlar → Ukrop, Kashnich, Petrushka). Mahsulot kartasida **🔀 Turlar qo'shish** ni bosib, bir xabarda har bir turni yangi qatorga yozing: `Ukrop 3000`. Har bir turning narxi va "tugadi" belgisi alohida

**Buyurtmalar kanali**
- Har bir buyurtma: mahsulotlar, jami summa, ism, telefon, manzil, mijozning Telegram havolasi
- Holat tugmalari: ✅ Qabul · 🚚 Yo'lda · 📦 Yetkazildi · ❌ Bekor. Bosilganda mijozga avtomatik xabar boradi
- Buyurtmaga **reply** qilinsa (matn, rasm, ovozli xabar), javob mijozga boradi
- Mijoz buyurtmadan keyin 3 kun ichida botga yozsa, xabari kanalda o'z buyurtmasiga reply bo'lib chiqadi

Narxlar har doim serverda qayta hisoblanadi. Mini App so'rovlari Telegram imzosi (initData) bilan tekshiriladi.

## O'rnatish

### 1. Bot va kanal
1. @BotFather → `/newbot` → token oling.
2. Yopiq (private) kanal oching. Botni kanalga **admin** qiling, "Post messages" va "Edit messages" ruxsatlari bilan.
3. Kanal ID sini oling: kanaldagi biror xabarni @userinfobot yoki @getidsbot ga forward qiling. ID `-100...` bilan boshlanadi.
4. O'zingizning Telegram ID ingizni @userinfobot dan oling. Kanalda holat tugmalarini bosadigan har bir xodim ID si `ADMIN_IDS` da bo'lishi kerak.

### 2. Railway
1. Railway → **New Project → Deploy from GitHub repo** → shu repo.
2. **Settings → Networking → Generate Domain**. Shu domen Mini App manzili bo'ladi.
3. **Volume** qo'shing va uni `/data` ga ulang. Usiz har deployda mahsulotlar va buyurtmalar o'chib ketadi.
4. **Variables**:

| O'zgaruvchi | Misol | Izoh |
|---|---|---|
| `BOT_TOKEN` | `123456:ABC...` | BotFather'dan |
| `ADMIN_IDS` | `111111111,222222222` | vergul bilan |
| `ORDERS_CHANNEL_ID` | `-1001234567890` | buyurtmalar kanali |
| `DATA_DIR` | `/data` | Volume yo'li |
| `WEBAPP_URL` | `https://xxx.up.railway.app` | bo'sh qolsa, Railway domeni avtomatik olinadi |
| `STATS_ENABLED` | `1` | 📊 Hisobot bo'limi va kunlik hisobotni yoqadi (yo'q bo'lsa — o'chiq) |
| `REPORT_TIME` | `22:00` | kunlik avtomatik hisobot vaqti (Toshkent) |
| `REPORT_TO` | `admins` | hisobot kimga: `admins`, `channel`, `both` yoki `off` |
| `SHOP_NAME` | `Oziq-ovqat do'koni` | Mini App sarlavhasi |

Bot ishga tushganda chat menyusiga "🛒 Do'kon" tugmasini o'zi qo'yadi.

### 3. Birinchi ishga tushirish
- Botga `/start` yozing. Admin bo'lsangiz `/admin` ko'rinadi.
- Boshlang'ich 22 ta mahsulot (12 sabzavot, 10 meva) taxminiy narxlar bilan va rasmsiz (emoji bilan) qo'shilgan. `/admin → 📋 Mahsulotlar` orqali haqiqiy narx va rasmlarni kiriting.

## Lokal ishga tushirish
```bash
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r requirements.txt
copy .env.example .env         # .env ni to'ldiring
python main.py
```
Mini App faqat `https://` manzilda ishlaydi, shuning uchun lokal sinov uchun ngrok kabi tunnel kerak.

## Tuzilishi
```
main.py            — bot + veb-server ishga tushirish
config.py          — sozlamalar (.env)
db.py              — SQLite (bo'limlar, mahsulotlar, buyurtmalar)
seed.py            — boshlang'ich sabzavot va mevalar
orders.py          — buyurtma matni, holatlar, kanalga yuborish
web.py             — Mini App API: /api/products, /api/order, /api/photo/{id}
handlers/admin.py  — admin panel
handlers/user.py   — mijoz: /start, yozishmalar
handlers/channel.py— kanal: reply → mijozga, holat tugmalari
webapp/index.html  — Mini App
```
