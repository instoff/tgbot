from typing import Any, Callable, Dict, Awaitable
from aiogram import BaseMiddleware, Bot
from aiogram.types import Message, TelegramObject, InlineKeyboardMarkup, InlineKeyboardButton
from cachetools import TTLCache
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from database.models import Chat, TrafficChannel, ApprovedMember, TrafficLog
from database.core import engine, async_session_factory
import logging
import asyncio
from datetime import datetime, timedelta

from services.traffic_service import (
    invalidate_settings_cache,
    get_traffic_settings,
    check_user_subscriptions,
    generate_warning_message,
    warning_msg_cache,
    pending_verification_cache,
    admin_cache
)

class SubscriptionMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        if not isinstance(event, Message): return await handler(event, data)
        message: Message = event
        if message.chat.type not in ["group", "supergroup"]: return await handler(event, data)
        if message.content_type not in ["text", "photo", "video", "sticker", "animation", "document", "voice", "audio"]:
             return await handler(event, data)

        # Проверяем, что это не пересланное сообщение и не служебный аккаунт телеграма
        if message.is_automatic_forward or (message.from_user and message.from_user.id == 777000):
            return await handler(event, data)

        # Если пишет сам канал от своего имени - игнорим
        if message.sender_chat and message.sender_chat.id == message.chat.id:
            return await handler(event, data)
            
        bot: Bot = data["bot"]
        user_id = message.from_user.id

        admin_key = (message.chat.id, user_id)
        is_group_admin = admin_cache.get(admin_key)
        
        # Кешируем статус админа, чтобы не дергать API каждый раз
        if is_group_admin is None:
            try:
                member = await bot.get_chat_member(message.chat.id, user_id)
                is_group_admin = member.status in ["administrator", "creator"]
            except Exception as e:
                logging.error(f"Не удалось проверить статус администратора группы: {e}")
                is_group_admin = False
            admin_cache[admin_key] = is_group_admin
        
        # Админов не проверяем
        if is_group_admin:
            return await handler(event, data)

        chat_id = message.chat.id
        
        async with async_session_factory() as session:
             # Авто-создание чата в БД, если его еще нет (чтобы не было ошибок FK)
             chat = await session.get(Chat, chat_id)
             if not chat:
                 try:
                     chat = Chat(id=chat_id, title=message.chat.title)
                     session.add(chat)
                     await session.commit()
                     invalidate_settings_cache(chat_id)
                 except Exception as e:
                     logging.error(f"Failed to auto-create chat {chat_id}: {e}")
                     await session.rollback()

             settings = await get_traffic_settings(session, chat_id)
             channels = settings['channels']
             
             # Если каналов для подписки нет - разрешаем всем писать
             if not channels:
                 return await handler(event, data)

             missing_channels = await check_user_subscriptions(bot, session, chat_id, user_id, channels)
             
             # Если подписан на всё, что нужно
             if not missing_channels:
                 # Проверяем, есть ли запись ApprovedMember (чтобы не проверять его снова)
                 res = await session.execute(
                    select(ApprovedMember).where(ApprovedMember.chat_id == chat_id, ApprovedMember.user_id == user_id)
                 )
                 existing_member = res.scalar_one_or_none()
                 
                 if not existing_member:
                     # Создаем запись "Одобрен", теперь он "свой" навсегда (Grandfathering)
                     approved_member = ApprovedMember(chat_id=chat_id, user_id=user_id)
                     session.add(approved_member)
                     session.add(TrafficLog(user_id=user_id, chat_id=chat_id, action="approved"))
                     await session.commit()
                 else:
                     # Просто обновляем время активности
                     now = datetime.utcnow()
                     if existing_member.last_active_at < now - timedelta(hours=1):
                         existing_member.last_active_at = now
                         await session.commit()
                 
                 return await handler(event, data)

             try:
                 session.add(TrafficLog(user_id=user_id, chat_id=chat_id, action="rejected"))
                 await session.commit()
             except Exception as e:
                 logging.error(f"Не удалось зарегистрировать отклонение: {e}")

             try:
                 await message.delete()
             except:
                 pass
                 
             text, parse_mode, kb = generate_warning_message(
                 chat_id=message.chat.id,
                 chat_title=message.chat.title,
                 warning_text=settings.get('user_warning'),
                 missing_channels=missing_channels,
                 user_id=user_id
             )
    
             try:
                 prev_msg_id = warning_msg_cache.get((chat_id, user_id))
                 if prev_msg_id:
                     try:
                         await bot.delete_message(chat_id=chat_id, message_id=prev_msg_id)
                     except:
                         pass 
    
                 sent_msg = await message.answer(text, reply_markup=kb, parse_mode=parse_mode)
                 warning_msg_cache[(chat_id, user_id)] = sent_msg.message_id

             except Exception as e:
                 logging.error(f"Не удалось отправить предупреждение в группу для {user_id}: {e}")
