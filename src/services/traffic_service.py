from typing import Tuple, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from database.models import Chat, TrafficChannel, ApprovedMember, TrafficLog
from cachetools import TTLCache
import logging

# Кешируем настройки, чтобы не долбить БД на каждом сообщении
settings_cache = TTLCache(maxsize=1000, ttl=150) # 2.5 мин
# Кеш подписок юзера (успешных), тоже ненадолго
subscription_cache = TTLCache(maxsize=10000, ttl=150) # 2.5 мин
# Кеш для ID сообщений с предупреждениями (чтобы удалять старые)
warning_msg_cache = TTLCache(maxsize=10000, ttl=3600) # 1 час
# Временный кеш для тех, кто сейчас проходит капчу (если будет)
pending_verification_cache = TTLCache(maxsize=5000, ttl=300) 
# Кеш админов групп (чтобы их не проверять лишний раз)
admin_cache = TTLCache(maxsize=5000, ttl=300)

def invalidate_settings_cache(chat_id: int):
    if chat_id in settings_cache:
        del settings_cache[chat_id]

async def get_traffic_settings(session: AsyncSession, chat_id: int) -> dict:
    settings = settings_cache.get(chat_id)
    if settings is None:
        chat = await session.get(Chat, chat_id)
        if chat:
            res = await session.execute(select(TrafficChannel).where(TrafficChannel.chat_id == chat_id))
            db_channels = res.scalars().all()
            channels = [
                {
                    'id': ch.id, 
                    'channel_id': ch.channel_id, 
                    'title': ch.channel_title, 
                    'url': ch.channel_url,
                    'created_at': ch.created_at
                }
                for ch in db_channels
            ]
            warning_text = chat.traffic_warning_text
            settings = {
                'channels': channels, 
                'user_warning': warning_text, 
                'chat_title': chat.title,
                'delete_delay': chat.traffic_warning_delete_delay
            }
        else:
            settings = {'channels': [], 'user_warning': None, 'chat_title': None, 'delete_delay': 0}
        settings_cache[chat_id] = settings
    return settings

from datetime import datetime
from database.models import ApprovedMember

async def check_user_subscriptions(bot: Bot, session: AsyncSession, chat_id: int, user_id: int, channels: List[dict]) -> List[dict]:
    approved_member = await session.execute(
        select(ApprovedMember).where(ApprovedMember.chat_id == chat_id, ApprovedMember.user_id == user_id)
    )
    approved_record = approved_member.scalar_one_or_none()
    
    required_channels = channels
    if approved_record:
        cutoff_date = approved_record.approved_at
        required_channels = [
            ch for ch in channels 
            if ch.get('created_at') is None or ch['created_at'] <= cutoff_date
        ]
        
    missing_channels = []
    for ch in required_channels:
        channel_id = ch['channel_id']
        cache_key = (user_id, channel_id)
        if channel_id > 0:
            try:
                log_res = await session.execute(
                    select(TrafficLog)
                    .where(TrafficLog.chat_id == chat_id, TrafficLog.user_id == user_id, TrafficLog.action == 'rejected')
                    .order_by(desc(TrafficLog.created_at))
                    .limit(1)
                )
                last_log = log_res.scalar_one_or_none()
                
                # Имитация проверки для ботов
                if last_log:
                     time_diff = (datetime.utcnow() - last_log.created_at).total_seconds()
                     
                     if time_diff < 5:
                         # Слишком быстро нажал (меньше 5 сек после варнинга) -> считаем, что не подписался
                         # (защита от авто-кликеров и торопыг)
                         is_subscribed = False
                         if cache_key in subscription_cache:
                            del subscription_cache[cache_key]
                     elif time_diff > 900:
                         # Прошло больше 15 минут -> лог протух.
                         # Заставляем пройти проверку заново (чтобы не пускало по вчерашним логам)
                         is_subscribed = False
                     else:
                         # Прошло от 5 до 900 секунд -> Честная попытка, пропускаем
                         is_subscribed = True
                else:
                    # Нет логов отказа вообще -> значит он тут первый раз (или давно) -> не подписан
                    is_subscribed = False
                
                if is_subscribed:
                    subscription_cache[cache_key] = True

            except Exception as e:
                logging.error(f"Error imitating bot check: {e}")
                is_subscribed = True
                subscription_cache[cache_key] = True
        
        else:
            # Обычная проверка для каналов/групп
            is_subscribed = subscription_cache.get(cache_key)
            
            if is_subscribed is None:
                try:
                    member = await bot.get_chat_member(channel_id, user_id)
                    is_subscribed = member.status in ["member", "administrator", "creator"]
                except Exception as e:
                    logging.error(f"Не удалось проверить подписку для {channel_id}: {e}")
                    is_subscribed = True
                subscription_cache[cache_key] = is_subscribed
        
        if not is_subscribed:
            missing_channels.append(ch)
    return missing_channels

def clear_user_subscription_cache(user_id: int):
    keys_to_delete = [k for k in subscription_cache.keys() if k[0] == user_id]
    for k in keys_to_delete:
        if k in subscription_cache:
            del subscription_cache[k]

from bot.keyboards.user import get_verification_kb
from bot.lexicon.ru import RU_LEXICON

def generate_warning_message(chat_id: int, chat_title: str, warning_text: Optional[str], missing_channels: List[dict], user_id: int) -> Tuple[str, str, InlineKeyboardMarkup]:
    
    kb = get_verification_kb(missing_channels, chat_id, user_id)
    
    parse_mode = "HTML"
    if warning_text:
        text = warning_text
        parse_mode = "HTML" 
    else:
        text = RU_LEXICON["warning_default"].format(chat_title=chat_title)
        for ch in missing_channels:
             text += f"• {ch.get('title', 'Канал')}\n"
        text += "\n<i>После подписки нажмите кнопку ниже.</i>"
        
    return text, parse_mode, kb
    
    parse_mode = "HTML"
    if warning_text:
        text = warning_text
        parse_mode = "HTML" 
    else:
        text = (
            f"⛔️ <b>Доступ ограничен!</b>\n\n"
            f"Чтобы писать в группе <b>{chat_title}</b>, вы должны быть подписаны на наши каналы:\n"
        )
        
    return text, parse_mode, kb
