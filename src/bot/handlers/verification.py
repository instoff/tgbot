from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery
from aiogram.exceptions import TelegramBadRequest
from services.traffic_service import subscription_cache, clear_user_subscription_cache, get_traffic_settings, check_user_subscriptions
from sqlalchemy.ext.asyncio import AsyncSession
from database.core import engine, async_session_factory
from services.traffic_service import generate_warning_message
import asyncio

router = Router()

@router.callback_query(F.data.startswith("check_sub_"))
async def cb_check_subscription(callback: CallbackQuery, bot: Bot):
    try:
        parts = callback.data.split("_")
        user_id = int(parts[2])
        chat_id = int(parts[3])
    except (IndexError, ValueError):
        await callback.answer("❌ Ошибка данных кнопки.")
        return

    clear_user_subscription_cache(user_id)
    
    
    async with async_session_factory() as session:
        settings = await get_traffic_settings(session, chat_id)
        
        channels = settings.get('channels', [])
        if not channels:
            missing_channels = []
        else:
            missing_channels = await check_user_subscriptions(bot, session, chat_id, user_id, channels)
            
            if missing_channels:
                
                text, parse_mode, kb = generate_warning_message(
                    chat_id=chat_id,
                    chat_title=settings.get('chat_title', 'Чат'),
                    warning_text=settings.get('user_warning'),
                    missing_channels=missing_channels,
                    user_id=user_id
                )
                
                try:
                    await callback.message.edit_text(
                        text=text,
                        parse_mode=parse_mode,
                        reply_markup=kb
                    )
                except TelegramBadRequest:
                    pass
                
                await callback.answer("❌ Осталось подписаться на некоторые каналы.", show_alert=True)
                return
            else:

                from sqlalchemy import select
                from database.models import ApprovedMember
                
                res = await session.execute(
                    select(ApprovedMember).where(ApprovedMember.chat_id == chat_id, ApprovedMember.user_id == user_id)
                )
                if not res.scalar_one_or_none():
                    approved_member = ApprovedMember(chat_id=chat_id, user_id=user_id)
                    session.add(approved_member)
                    await session.commit()
    
    try:
        await callback.message.edit_text(
            "✅ <b>Спасибо!</b>\nТеперь вы можете писать в группе.",
            parse_mode="HTML",
            reply_markup=None 
        )


        asyncio.create_task(delete_later(bot, callback.message.chat.id, callback.message.message_id, 10))
            
    except TelegramBadRequest:
        await callback.answer("✅ Готово!")

async def delete_later(bot: Bot, chat_id: int, message_id: int, delay: int):
    await asyncio.sleep(delay)
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except Exception as e:
        print(f"Failed to auto-delete: {e}")
