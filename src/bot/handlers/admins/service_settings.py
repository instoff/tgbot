from aiogram import F
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession
from database.core import engine, async_session_factory
from database.models import Chat
from bot.utils.logger import log_admin_action

from .router import router
from .keyboards import get_service_msgs_kb, get_service_msgs_timer_kb

@router.callback_query(F.data.startswith("svc_msgs_"))
async def cb_svc_msgs(callback: CallbackQuery):
    chat_id = int(callback.data.split("_")[2])
    
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
    
    if not chat: return
    
    status = "✅ Включено" if chat.is_service_msg_cleanup_enabled else "❌ Выключено"
    
    text = (f"🗑 <b>Удаление системных сообщений</b>\n\n"
            f"📌 <b>Группа:</b> {chat.title}\n"
            f"📊 <b>Статус:</b> {status}\n"
            f"⏱ <b>Задержка:</b> <code>{chat.delete_service_msg_delay} сек</code>\n\n"
            "<i>Настройте параметры ниже:</i>")
            
    try:
        await callback.message.edit_text(
            text, 
            reply_markup=get_service_msgs_kb(chat_id, chat.is_service_msg_cleanup_enabled, chat.delete_service_msg_delay), 
            parse_mode="HTML"
        )
    except:
        await callback.message.answer(
            text, 
            reply_markup=get_service_msgs_kb(chat_id, chat.is_service_msg_cleanup_enabled, chat.delete_service_msg_delay), 
            parse_mode="HTML"
        )

@router.callback_query(F.data.startswith("svc_toggle_"))
async def cb_svc_toggle(callback: CallbackQuery):
    parts = callback.data.split("_")
    chat_id = int(parts[2])
    new_state = bool(int(parts[3]))
    
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        if chat:
            chat.is_service_msg_cleanup_enabled = new_state
            
            await log_admin_action(
                user_id=callback.from_user.id,
                action="admin_settings_change",
                target_chat_id=chat.id,
                details=f"Очистка смс: {'Вкл' if new_state else 'Выкл'}",
                session=session
            )
            await session.commit()
            
    await cb_svc_msgs(callback)

@router.callback_query(F.data.startswith("svc_timer_"))
async def cb_svc_timer(callback: CallbackQuery):
    chat_id = int(callback.data.split("_")[2])
    
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        
    text = (f"⏱ <b>Настройка таймера</b>\n\n"
            f"📌 <b>Группа:</b> {chat.title}\n"
            f"⏳ <b>Текущая задержка:</b> <code>{chat.delete_service_msg_delay} сек</code>\n\n"
            "<i>Выберите новое время задержки перед удалением:</i>")
            
    await callback.message.edit_text(
        text,
        reply_markup=get_service_msgs_timer_kb(chat_id),
        parse_mode="HTML"
    )

@router.callback_query(F.data.startswith("set_delay_"))
async def cb_set_delay(callback: CallbackQuery):
    try:
        parts = callback.data.split("_")
        chat_id = int(parts[2])
        delay = int(parts[3])
    except:
        return

    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        if chat:
            chat.delete_service_msg_delay = delay
            
            await log_admin_action(
                user_id=callback.from_user.id,
                action="admin_settings_change",
                target_chat_id=chat.id,
                details=f"Задержка очистки: {delay} сек",
                session=session
            )
            await session.commit()
            
    await callback.answer(f"Задержка установлена: {delay} сек")
    await cb_svc_msgs(callback)
