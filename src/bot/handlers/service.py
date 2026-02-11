import logging
from aiogram import Router, F
from aiogram.types import Message
import asyncio
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from database.core import async_session_factory
from database.models import Chat

router = Router()

async def get_settings(chat_id: int) -> tuple[int, bool]:
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        if chat:
            return chat.delete_service_msg_delay, chat.is_service_msg_cleanup_enabled
        return 0, False

@router.message(F.new_chat_members)
async def on_user_join(message: Message):
    delay, is_enabled = await get_settings(message.chat.id)
    # logging.info(f"Событие входа в {message.chat.id}: delay={delay}, enabled={is_enabled}")
    
    if not is_enabled:
        return

    if delay > 0:
        await asyncio.sleep(delay)
    try:
        await message.delete()
        # logging.info(f"Удалено приветственное сообщение {message.message_id} в {message.chat.id}")
    except Exception as e:
        logging.error(f"Не удалось удалить приветственное сообщение {message.message_id} в {message.chat.id}: {e}")

@router.message(F.left_chat_member)
async def on_user_left(message: Message):
    user_id = message.left_chat_member.id
    chat_id = message.chat.id
    
    async with async_session_factory() as session:
        await session.execute(
            text("DELETE FROM approved_members WHERE chat_id = :chat_id AND user_id = :user_id"),
            {"chat_id": chat_id, "user_id": user_id}
        )
        await session.commit()
    
    delay, is_enabled = await get_settings(message.chat.id)
    
    if not is_enabled:
        return

    if delay > 0:
        await asyncio.sleep(delay)
    try:
        await message.delete()
    except Exception:
        pass
