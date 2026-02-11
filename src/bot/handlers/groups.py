import asyncio
import logging
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from database.core import async_session_factory
from database.models import Chat
from config import settings

router = Router()

@router.message(Command("execute"))
async def cmd_execute(message: Message, bot: Bot):
    # logging.info(f"Получена команда /execute от пользователя {message.from_user.id} в чате {message.chat.id}")
    
    if message.chat.type not in ["group", "supergroup"]:
        return await message.answer("Эта команда работает только в группах.")

    is_anonymous = (
        message.sender_chat and message.sender_chat.id == message.chat.id
    ) or message.from_user.id == 1087968824
    
    # Проверяем права юзера (должен быть админом группы)
    if not is_anonymous:
        user_member = await bot.get_chat_member(message.chat.id, message.from_user.id)
        if user_member.status not in ["administrator", "creator"]:
            return
        
        # Защита: команду может юзать только владелец бота (или супер-админ)
        from bot.utils.access import is_owner
        if not await is_owner(message.from_user.id):
            return
    
    # Проверяем права бота (он должен быть админом, чтобы работать)
    bot_member = await bot.get_chat_member(message.chat.id, bot.id)
    if bot_member.status not in ["administrator", "creator"]:
        msg = await message.reply("Сделайте меня администратором, прежде чем активировать.")
        await asyncio.sleep(5)
        try:
            await msg.delete() # Удаляем уведомление, чтобы не висело
        except:
            pass
        return

    async with async_session_factory() as session:
        existing_chat = await session.get(Chat, message.chat.id)
        if existing_chat:
            try:
                await message.delete()
            except:
                pass
            return

        if is_anonymous:
            chat_db = Chat(
                id=message.chat.id,
                title=message.chat.title,
                owner_id=None,
                delete_service_msg_delay=0
            )
            session.add(chat_db)
            await session.commit()
            
            try:
                await message.delete()
            except:
                pass
            
            bot_info = await bot.get_me()
            claim_kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="🔐 Подтвердить владение",
                    url=f"https://t.me/{bot_info.username}?start=claim_{message.chat.id}"
                )]
            ])
            msg = await message.answer(
                "✅ Бот активирован!\n\n"
                "Админ, нажмите кнопку ниже чтобы подтвердить владение группой:",
                reply_markup=claim_kb
            )
            await asyncio.sleep(5)
            try:
                await msg.delete()
            except:
                pass
            return
        
        chat_db = Chat(
            id=message.chat.id,
            title=message.chat.title,
            owner_id=message.from_user.id,
            delete_service_msg_delay=0
        )
        session.add(chat_db)
        await session.commit()
    
    try:
        await message.delete()
    except:
        pass
    
    try:
        await bot.send_message(
            message.from_user.id, 
            f"✅ Бот активирован в группе: {message.chat.title}"
        )
    except:
        msg = await message.answer(f"{message.from_user.first_name}, напишите мне в ЛС для отчетов.")
        await asyncio.sleep(10)
        try:
            await msg.delete()
        except:
            pass


@router.message(Command("start"), F.chat.type.in_(["group", "supergroup"]))
async def cmd_start_in_group(message: Message):
    try:
        await message.delete()
    except:
        pass

