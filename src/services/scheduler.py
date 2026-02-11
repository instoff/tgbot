from datetime import datetime, timedelta
from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from database.core import engine, async_session_factory
from database.models import ScheduledPost
from config import settings
import logging
import pytz

tz = pytz.timezone(settings.TIMEZONE)
scheduler = AsyncIOScheduler(timezone=tz)


async def check_scheduled_posts(bot: Bot):
    try:
        now_aware = datetime.now(tz)
        now_naive = now_aware.replace(tzinfo=None)
        
        
        async with async_session_factory() as session:
            # Ищем посты, которые пора отправить (scheduled_time <= сейчас) и которые еще не отправлены
            result = await session.execute(
                select(ScheduledPost)
                .where(ScheduledPost.is_sent == False, ScheduledPost.scheduled_time <= now_naive)
            )
            posts = result.scalars().all()
            
            for post in posts:
                try:
                    # Отправляем в зависимости от типа медиа
                    if post.media_type == "text":
                        await bot.send_message(post.chat_id, post.content_text, parse_mode="MarkdownV2")
                    elif post.media_type == "photo":
                        await bot.send_photo(post.chat_id, post.media_file_id, caption=post.content_text, parse_mode="MarkdownV2")
                    elif post.media_type == "video":
                        await bot.send_video(post.chat_id, post.media_file_id, caption=post.content_text, parse_mode="MarkdownV2")
                    elif post.media_type == "album":
                        import json
                        from aiogram.types import InputMediaPhoto, InputMediaVideo
                        
                        media_group_data = json.loads(post.media_file_id)
                        media = []
                        for i, item in enumerate(media_group_data):
                            # Подпись добавляем только к первому элементу
                            caption = post.content_text if i == 0 else None
                            
                            if item["type"] == "photo":
                                media.append(InputMediaPhoto(media=item["file_id"], caption=caption, parse_mode="MarkdownV2"))
                            elif item["type"] == "video":
                                media.append(InputMediaVideo(media=item["file_id"], caption=caption, parse_mode="MarkdownV2"))
                        
                        if media:
                            await bot.send_media_group(post.chat_id, media)
                    
                    # Если пост повторяющийся - переносим дату следующей отправки
                    if post.repeat_interval > 0:
                        next_run = post.scheduled_time + timedelta(minutes=post.repeat_interval)
                        while next_run <= now_naive: # Чтобы не отстать, если бот лежал долго
                            next_run += timedelta(minutes=post.repeat_interval)
                        
                        post.scheduled_time = next_run
                        post.is_sent = False
                    else:
                        post.is_sent = True # Одноразовый пост - помечаем отправленным
                    
                except Exception as e:
                    logging.error(f"Не удалось отправить пост {post.id}: {e}")
                    post.is_sent = True # Чтобы не зацикливало на ошибке
            
            if posts:
                await session.commit()
    except Exception as e:
        logging.error(f"Критическая ошибка в check_scheduled_posts: {e}", exc_info=True)

from services.admin_sync import sync_group_admins

async def start_scheduler(bot: Bot):
    logging.info(f"Запуск планировщика с часовым поясом {settings.TIMEZONE}")
    
    await check_scheduled_posts(bot)
    
    scheduler.add_job(check_scheduled_posts, "interval", seconds=60, args=[bot])
    scheduler.add_job(sync_group_admins, "interval", minutes=5, args=[bot])
    
    scheduler.start()
    logging.info("Планировщик успешно запущен")
