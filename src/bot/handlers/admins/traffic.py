from aiogram import F
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from database.core import engine, async_session_factory
from database.models import Chat, TrafficChannel
from .router import router
from .router import router
from ...utils.formatting import get_markdown_text
from bot.utils.logger import log_admin_action
from bot.middlewares.subscription import invalidate_settings_cache

class TrafficStates(StatesGroup):
    waiting_for_channel = State()
    waiting_for_text = State()

from bot.keyboards.admin import get_traffic_kb

from bot.lexicon.ru import RU_LEXICON

@router.callback_query(F.data.startswith("traffic_"))
async def cb_traffic(callback: CallbackQuery, state: FSMContext, predetermined_chat_id: int = None): 
    await state.clear()

    if predetermined_chat_id:
        chat_id = predetermined_chat_id
    else:
        parts = callback.data.split("_")
        if len(parts) > 2 and parts[1] == "settings":
            chat_id = int(parts[2])
        else:
            try:
                chat_id = int(parts[1])
            except (IndexError, ValueError):
                await callback.answer("Ошибка данных callback", show_alert=True)
                return

    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        if not chat: return
        
        result = await session.execute(select(TrafficChannel).where(TrafficChannel.chat_id == chat_id))
        channels = result.scalars().all()
        
        has_custom_text = "✅ Установлен" if chat.traffic_warning_text else "❌ По умолчанию"

        text = (
            f"♻️ <b>Перелив трафика</b>\n\n"
            f"📌 <b>Группа:</b> {chat.title}\n"
            f"🔢 <b>Каналов:</b> {len(channels)}/5\n"
            f"📝 <b>Текст предупреждения:</b> {has_custom_text}\n\n"
            f"ℹ️ <b>Инструкция:</b>\n"
            f"1. Добавьте бота в канал/группу (для каналов/групп).\n"
            f"2. <b>Обязательно</b> сделайте бота администратором (для каналов/групп).\n"
            f"3. Нажмите <b>➕ Добавить канал</b> и отправьте @username или ID (канала, группы или бота)."
        )
        
        try:
            await callback.message.edit_text(
                text,
                reply_markup=get_traffic_kb(chat_id, channels),
                parse_mode="HTML"
            )
        except:
             await callback.message.answer(
                text,
                reply_markup=get_traffic_kb(chat_id, channels),
                parse_mode="HTML"
            )

@router.callback_query(F.data.startswith("add_channel_"))
async def cb_add_channel_prompt(callback: CallbackQuery, state: FSMContext):
    chat_id = int(callback.data.split("_")[2])
    
    async with async_session_factory() as session:
        stmt = select(func.count()).select_from(TrafficChannel).where(TrafficChannel.chat_id == chat_id)
        count = await session.scalar(stmt) or 0
        
        if count >= 5:
            return await callback.answer("❌ Максимум 5 каналов!", show_alert=True)

    await state.update_data(editing_chat_id=chat_id, menu_message_id=callback.message.message_id)
    await state.set_state(TrafficStates.waiting_for_channel)
    
    msg = await callback.message.answer(
        "📝 <b>Введите Username канала (через @) или его ID.</b>\n"
        "<i>Бот должен быть администратором в этом канале!</i>",
        parse_mode="HTML"
    )
    await state.update_data(prompt_message_id=msg.message_id)
    await callback.answer()

@router.message(TrafficStates.waiting_for_channel)
async def input_channel(message: Message, state: FSMContext):
    data = await state.get_data()
    chat_id = data.get("editing_chat_id")
    menu_message_id = data.get("menu_message_id")
    prompt_message_id = data.get("prompt_message_id")
    
    channel_input = message.text.strip()
    
    # Пытаемся удалить сообщение юзера и наше меню, чтобы не засорять чат
    try:
        await message.delete()
        if prompt_message_id:
            await message.bot.delete_message(message.chat.id, prompt_message_id)
    except:
        pass

    error_text = None
    channel_id = None
    channel_title = "Unknown"
    channel_url = None

    # Разбираем что ввел юзер: ID, юзернейм или ссылку
    try:
        if channel_input.isdigit() or (channel_input.startswith("-") and channel_input[1:].isdigit()):
            channel_id = int(channel_input)
            try:
                chat = await message.bot.get_chat(channel_id)
                # Проверяем, что это не личка с юзером (хотя боты технически private, их пускаем)
                if chat.type not in ["channel", "supergroup", "group", "private"]:
                    error_text = "❌ Это не канал, не группа и не бот! Отправьте ID, тег или ссылку."
                else:
                    channel_title = chat.title or chat.first_name
                    channel_url = chat.username
                    if chat.username:
                        channel_url = f"https://t.me/{chat.username}"
            except Exception:
                error_text = "❌ Бот не видит этот канал/группу/бота (ID). Проверьте ID или админку."
        elif channel_input.startswith("@"):
            # Ввод через @username
            try:
                chat = await message.bot.get_chat(channel_input)
                if chat.type not in ["channel", "supergroup", "group", "private"]:
                    error_text = "❌ Это не канал, не группа и не бот!"
                else:
                    channel_id = chat.id
                    channel_title = chat.title or chat.first_name
                    channel_url = f"https://t.me/{chat.username}" if chat.username else None
            except Exception as e:
                # Тут часто ошибка, если бот не знаком с каналом
                import logging
                logging.error(f"Failed to get_chat for {channel_input}: {e}")
                error_text = (
                    "❌ <b>Не удалось найти канал/бота по @username.</b>\n\n"
                    "Возможные причины:\n"
                    "1. Неверный юзернейм.\n"
                    "2. Бот не видит этого бота/юзера (ограничение Telegram).\n\n"
                    "👉 <b>Попробуйте отправить ID канала/бота.</b>\n"
                    "<i>(Узнать ID можно через @userinfobot или переслав сообщение)</i>"
                )
        else:
            # Попытка распарсить ссылку (t.me/...)
            if "t.me/" in channel_input:
                username = channel_input.split("t.me/")[-1].split("?")[0].split("/")[0]
                try:
                    chat = await message.bot.get_chat(f"@{username}")
                    channel_id = chat.id
                    channel_title = chat.title or chat.first_name
                    channel_url = channel_input # Сохраняем как есть, вдруг там диплинк
                except:
                     error_text = "❌ Некорректная ссылка."
            else:
                error_text = "❌ Введите ID, @username или ссылку."

        if not error_text and channel_id:
            try:
                target_chat = await message.bot.get_chat(channel_id)
                if target_chat.type != "private":
                    member = await message.bot.get_chat_member(channel_id, message.bot.id)
                    if member.status != "administrator":
                        error_text = f"❌ Бот не админ в канале <b>{channel_title}</b>!"
            except:
                 target_chat = await message.bot.get_chat(channel_id)
                 if target_chat.type != "private":
                    error_text = "❌ Не могу проверить права админа (или бот не добавлен)."

        if error_text:
            msg = await message.answer(error_text, parse_mode="HTML")
            await state.update_data(prompt_message_id=msg.message_id)
            return

        async with async_session_factory() as session:
            existing = await session.execute(
                select(TrafficChannel).where(TrafficChannel.chat_id == chat_id, TrafficChannel.channel_id == channel_id)
            )
            if existing.scalars().first():
                msg = await message.answer("⚠️ Этот канал уже добавлен!", parse_mode="HTML")
                await state.update_data(prompt_message_id=msg.message_id)
                return

            new_ch = TrafficChannel(
                chat_id=chat_id,
                channel_id=channel_id,
                channel_title=channel_title,
                channel_url=channel_url
            )
            session.add(new_ch)
            
            await log_admin_action(
                user_id=message.from_user.id,
                action="admin_add_channel",
                target_chat_id=chat_id,
                details=f"Канал добавлен: {channel_title} ({channel_id})",
                session=session
            )
            await session.commit()
            
            invalidate_settings_cache(chat_id)
            
            chat_group = await session.get(Chat, chat_id)
            if chat_group:
                 res = await session.execute(select(TrafficChannel).where(TrafficChannel.chat_id == chat_id))
                 channels = res.scalars().all()
                 has_custom_text = "✅ Установлен" if chat_group.traffic_warning_text else "❌ По умолчанию"

                 text = (
                    f"♻️ <b>Перелив трафика</b>\n\n"
                    f"📌 <b>Группа:</b> {chat_group.title}\n"
                    f"🔢 <b>Каналов:</b> {len(channels)}/5\n"
                    f"📝 <b>Текст предупреждения:</b> {has_custom_text}\n\n"
                    f"ℹ️ <b>Инструкция:</b>\n"
                    f"1. Добавьте бота в канал/группу.\n"
                    f"2. <b>Обязательно</b> сделайте бота администратором.\n"
                    f"3. Нажмите <b>➕ Добавить канал</b> и отправьте @username или ID."
                )
                 
                 kb = get_traffic_kb(chat_id, channels)
                 
                 try:
                    await message.bot.edit_message_text(
                        text=text,
                        chat_id=message.chat.id,
                        message_id=menu_message_id,
                        reply_markup=kb,
                        parse_mode="HTML"
                    )
                 except:
                     await message.answer("✅ Канал добавлен!")
        
        await state.clear()

    except Exception as e:
        await message.answer(f"Ошибка: {e}")

@router.callback_query(F.data.startswith("rm_channel_"))
async def cb_rm_channel(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    chat_id = int(parts[2])
    db_id = int(parts[3])
    
    async with async_session_factory() as session:
        ch = await session.get(TrafficChannel, db_id)
        if ch:
            await session.delete(ch)
            
            await log_admin_action(
                user_id=callback.from_user.id,
                action="admin_del_channel",
                target_chat_id=chat_id,
                details=f"Канал удален: {ch.channel_title} ({ch.channel_id})",
                session=session
            )
            await session.commit()
            
    await callback.answer("Канал удален.")
    await cb_traffic(callback, state, predetermined_chat_id=chat_id)

@router.callback_query(F.data.startswith("edit_traffic_text_"))
async def cb_edit_traffic_text(callback: CallbackQuery, state: FSMContext):
    chat_id = int(callback.data.split("_")[3])
    
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        current_text = chat.traffic_warning_text if chat and chat.traffic_warning_text else "<i>Не установлен (используется стандартный)</i>"

    text = (
        f"📝 <b>Редактирование текста предупреждения</b>\n\n"
        f"👇 <b>Текущий текст:</b>\n"
        f"<code>{current_text}</code>\n\n"
        "Отправьте новый текст сообщения (поддерживается MarkdownV2).\n"
        "Для сброса к заводскому отправьте /reset."
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"traffic_{chat_id}")]
    ])
    
    await state.update_data(editing_chat_id=chat_id, menu_message_id=callback.message.message_id)
    
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    await state.set_state(TrafficStates.waiting_for_text)
    await callback.answer()

@router.message(TrafficStates.waiting_for_text)
async def input_traffic_text(message: Message, state: FSMContext):
    data = await state.get_data()
    chat_id = data.get("editing_chat_id")
    menu_message_id = data.get("menu_message_id")
    prompt_message_id = data.get("prompt_message_id")
    
    text_input = message.text.strip()
    if not text_input: return 
    
    try:
        await message.delete()
        if prompt_message_id:
            await message.bot.delete_message(message.chat.id, prompt_message_id)
    except: pass
    
    new_text = None
    if text_input != "-":
        new_text = get_markdown_text(message)
    
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        if chat:
            chat.traffic_warning_text = new_text
            
            await log_admin_action(
                user_id=message.from_user.id,
                action="admin_settings_change",
                target_chat_id=chat_id,
                details="Обновлен текст предупреждения о трафике",
                session=session
            )
            await session.commit()
            invalidate_settings_cache(chat_id)
            
    await state.clear()
    
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        res = await session.execute(select(TrafficChannel).where(TrafficChannel.chat_id == chat_id))
        channels = res.scalars().all()
        has_custom_text = "✅ Установлен" if chat.traffic_warning_text else "❌ По умолчанию"
        
        info = (
            f"♻️ <b>Перелив трафика</b>\n\n"
            f"📌 <b>Группа:</b> {chat.title}\n"
            f"🔢 <b>Каналов:</b> {len(channels)}/5\n"
            f"📝 <b>Текст предупреждения:</b> {has_custom_text}\n\n"
            f"ℹ️ <b>Инструкция:</b>\n"
            f"1. Добавьте бота в канал/группу (для каналов/групп).\n"
            f"2. <b>Обязательно</b> сделайте бота администратором (для каналов/групп).\n"
            f"3. Нажмите <b>➕ Добавить канал</b> и отправьте @username или ID (канала, группы или бота)."
        )
        
        try:
            await message.bot.edit_message_text(
                text=info,
                chat_id=message.chat.id,
                message_id=menu_message_id,
                reply_markup=get_traffic_kb(chat_id, channels),
                parse_mode="HTML"
            )
        except:
            await message.answer("✅ Текст сохранен!")

@router.callback_query(F.data.startswith("edit_traffic_delay_"))
async def cb_edit_traffic_delay(callback: CallbackQuery):
    chat_id = int(callback.data.split("_")[3])
    
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        current_delay = chat.traffic_warning_delete_delay if chat else 0
        
    text = (
        f"⏱ <b>Настройка автоудаления предупреждения</b>\n\n"
        f"Текущая задержка: <b>{current_delay} сек.</b>\n"
        f"0 - выключено (сообщение остается навсегда)."
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="0 (Выкл)", callback_data=f"set_traffic_delay_{chat_id}_0")],
        [InlineKeyboardButton(text="5 сек", callback_data=f"set_traffic_delay_{chat_id}_5")],
        [InlineKeyboardButton(text="15 сек", callback_data=f"set_traffic_delay_{chat_id}_15")],
        [InlineKeyboardButton(text="30 сек", callback_data=f"set_traffic_delay_{chat_id}_30")],
        [InlineKeyboardButton(text="60 сек", callback_data=f"set_traffic_delay_{chat_id}_60")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"traffic_{chat_id}")]
    ])
    
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data.startswith("set_traffic_delay_"))
async def cb_set_traffic_delay(callback: CallbackQuery):
    parts = callback.data.split("_")
    chat_id = int(parts[3])
    delay = int(parts[4])
    
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        if chat:
            chat.traffic_warning_delete_delay = delay
            
            await log_admin_action(
                user_id=callback.from_user.id,
                action="admin_settings_change",
                target_chat_id=chat_id,
                details=f"Изменена задержка удаления предупреждения: {delay} сек",
                session=session
            )
            await session.commit()
            invalidate_settings_cache(chat_id)
            
    await callback.answer(f"✅ Установлено: {delay} сек")
    await cb_edit_traffic_delay(callback)
