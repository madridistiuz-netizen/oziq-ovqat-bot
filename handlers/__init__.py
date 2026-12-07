from . import admin, channel, stats, user

routers = [admin.router, stats.router, channel.router, user.router]
