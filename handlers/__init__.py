from config import STATS_ENABLED

from . import admin, channel, stats, user

# 📊 Hisobot faqat STATS_ENABLED=1 bo'lganda ulanadi
routers = [admin.router] + ([stats.router] if STATS_ENABLED else []) + [channel.router, user.router]
