import asyncio
async def watch_loop(bot):
    # Уведомления watchlist подключим после настройки постоянного хранилища.
    while True:
        await asyncio.sleep(3600)
