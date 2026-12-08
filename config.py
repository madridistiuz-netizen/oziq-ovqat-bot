import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

# Adminlar Telegram ID lari, vergul bilan: 123456,789012
ADMIN_IDS = {
    int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x.strip().lstrip("-").isdigit()
}

# Buyurtmalar tushadigan kanal ID si (-100 bilan boshlanadi)
ORDERS_CHANNEL_ID = int(os.getenv("ORDERS_CHANNEL_ID", "0") or 0)

# Mini App manzili (https://...). Railway'da bo'sh qoldirilsa, avtomatik domen olinadi.
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
if not WEBAPP_URL and os.getenv("RAILWAY_PUBLIC_DOMAIN"):
    WEBAPP_URL = "https://" + os.getenv("RAILWAY_PUBLIC_DOMAIN")

PORT = int(os.getenv("PORT", "8080"))

# Ma'lumotlar papkasi. Railway'da Volume ni /data ga ulang va DATA_DIR=/data qiling.
DATA_DIR = os.getenv("DATA_DIR", "data")
DB_PATH = os.path.join(DATA_DIR, "shop.db")
PHOTO_DIR = os.path.join(DATA_DIR, "photos")

SHOP_NAME = os.getenv("SHOP_NAME", "Z BOZOR")
CURRENCY = "so'm"

# Mijoz buyurtmadan keyin necha kun ichida botga yozsa, xabari kanalga boradi
CLIENT_CHAT_DAYS = int(os.getenv("CLIENT_CHAT_DAYS", "3"))

UNITS = ["kg", "dona", "bog'", "litr", "qadoq"]

# Kunlik hisobot: vaqt (Toshkent) va kimga — admins | channel | both | off
REPORT_TIME = os.getenv("REPORT_TIME", "22:00").strip()
REPORT_TO = os.getenv("REPORT_TO", "admins").strip().lower()

# 📊 Hisobot bo'limi va kunlik avtomatik hisobot. Yoqish uchun Railway'da STATS_ENABLED=1 qo'ying.
STATS_ENABLED = os.getenv("STATS_ENABLED", "0").strip().lower() in ("1", "true", "yes", "on", "ha")
