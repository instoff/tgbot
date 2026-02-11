import asyncio
import logging
from aiogram import Bot
from config import settings
from bot.dispatcher import setup_dispatcher
from database.core import engine, Base
from services.scheduler import start_scheduler

async def on_startup(bot: Bot):
    await start_scheduler(bot)

async def main():
    import os
    from logging.handlers import RotatingFileHandler

    # Если папки для логов нет - создаем, чтобы не крашнулось
    if not os.path.exists("logs"):
        os.makedirs("logs")

    # Ротация логов: 5Мб файл, храним 1 бэкап
    file_handler = RotatingFileHandler(
        "logs/bot.log",
        maxBytes=5*1024*1024,
        backupCount=1,
        encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))

    # Базовая настройка: вывод и в консоль, и в файл
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(),
            file_handler
        ]
    )
    # Глушим лишний шум от шедулера
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    bot = Bot(token=settings.BOT_TOKEN.get_secret_value())
    
    dp = setup_dispatcher()
    
    dp.startup.register(on_startup)
    
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
