from ...utils.formatting import get_markdown_text
from datetime import datetime, timedelta
import asyncio
from aiogram import F

from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton, ContentType
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from database.core import engine, async_session_factory
from database.models import Chat, ScheduledPost
from .router import router
from bot.utils.logger import log_admin_action

class PostingStates(StatesGroup):
    waiting_for_content = State()
    waiting_for_repeat = State()
    waiting_for_time = State()

from bot.keyboards.admin import get_posting_menu, get_posting_repeat_kb, get_posting_date_kb

@router.callback_query(F.data.startswith("posting_"))
async def cb_posting_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    chat_id = int(callback.data.split("_")[1])
    
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        if not chat: return
        
    text = (
        f"📝 <b>Автопостинг</b>\n\n"
        f"📌 <b>Группа:</b> {chat.title}\n\n"
        "Здесь можно запланировать публикацию сообщений.\n"
        "Бот отправит их в указанное время."
    )
    
    await callback.message.edit_text(text, reply_markup=get_posting_menu(chat_id), parse_mode="HTML")


@router.callback_query(F.data.startswith("post_create_"))
async def cb_post_create(callback: CallbackQuery, state: FSMContext):
    chat_id = int(callback.data.split("_")[2])
    
    msg = await callback.message.edit_text(
        "✍️ <b>Отправьте контент для поста.</b>\n\n"
        "Можно отправить:\n"
        "- Текст (поддерживается <b>MarkdownV2</b>)\n"
        "- Фото (с подписью или без)\n"
        "- Видео (с подписью или без)\n\n"
        "<i>Отправьте сообщение сейчас...</i>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Отмена", callback_data=f"posting_{chat_id}")]
        ])
    )
    
    await state.update_data(chat_id=chat_id, menu_msg_id=msg.message_id)
    await state.set_state(PostingStates.waiting_for_content)

@router.message(PostingStates.waiting_for_content)
async def input_content(message: Message, state: FSMContext, album: list[Message] = None):
    data = await state.get_data()
    chat_id = data.get("chat_id")
    menu_msg_id = data.get("menu_msg_id")
    
    content_type = "text"
    file_id = None
    text = get_markdown_text(message)
    
    # Если пришел альбом
    if album:
        content_type = "album"
        # Собираем данные о медиа
        media_group = []
        for msg in album:
            if msg.photo:
                media_group.append({"type": "photo", "file_id": msg.photo[-1].file_id})
            elif msg.video:
                media_group.append({"type": "video", "file_id": msg.video.file_id})
            
            # Если у какого-то сообщения есть подпись, берем ее (обычно у первого)
            if msg.caption and not text:
                from ...utils.formatting import get_markdown_text as get_md
                text = get_md(msg)

        import json
        file_id = json.dumps(media_group)
        
    elif message.photo:
        content_type = "photo"
        file_id = message.photo[-1].file_id
    elif message.video:
        content_type = "video"
        file_id = message.video.file_id
    elif message.text:
        content_type = "text"
    else:
        msg = await message.answer("❌ Поддерживается только текст, фото или видео.")
        await asyncio.sleep(3)
        await msg.delete()
        try: await message.delete() 
        except: pass
        return

    # Удаляем сообщения пользователя (в т.ч. все части альбома)
    if album:
        for msg in album:
            try: await msg.delete()
            except: pass
    else:
        try: await message.delete() 
        except: pass
    
    await state.update_data(
        content_type=content_type,
        file_id=file_id,
        text=text
    )
    
    repeat_kb = get_posting_repeat_kb(chat_id)

    preview = "Текст" if content_type == "text" else f"Медиа ({content_type})"

    await message.bot.edit_message_text(
        f"✅ Контент получен ({preview}).\n\n"
        "<b>Повторять этот пост?</b>\n"
        "Выберите интервал или отправьте число минут (0 - без повтора).",
        chat_id=message.chat.id,
        message_id=menu_msg_id,
        reply_markup=repeat_kb,
        parse_mode="HTML"
    )
    await state.set_state(PostingStates.waiting_for_repeat)

@router.callback_query(F.data.startswith("repeat_"), PostingStates.waiting_for_repeat)
async def cb_repeat_selection(callback: CallbackQuery, state: FSMContext):
    data_str = callback.data.split("_")[1]
    
    if data_str == "custom":
        msg = await callback.message.edit_text(
            "✍️ <b>Введите интервал повтора в минутах.</b>\n"
            "Например: <code>30</code> (полчаса) или <code>10080</code> (неделя).\n"
            "0 - без повтора.",
            parse_mode="HTML"
        )
        await state.update_data(menu_msg_id=msg.message_id)
        return 

    interval = int(data_str)
    await state.update_data(repeat_interval=interval)
    await ask_time(callback.message, state)

@router.message(PostingStates.waiting_for_repeat)
async def input_repeat_custom(message: Message, state: FSMContext):
    try:
        interval = int(message.text.strip())
        if interval < 0: raise ValueError
        
        await message.delete()
        await state.update_data(repeat_interval=interval)
        
        data = await state.get_data()
        menu_msg_id = data.get("menu_msg_id") 
        
        await ask_time(message, state, menu_msg_id)
        
    except ValueError:
        msg = await message.answer("❌ Введите целое число минут (>= 0).")
        await asyncio.sleep(3); await msg.delete(); await message.delete()

async def ask_time(message: Message, state: FSMContext, menu_msg_id: int = None):
    data = await state.get_data()
    chat_id = data.get("chat_id")
    if not menu_msg_id:
        menu_msg_id = data.get("menu_msg_id")
        
    now = datetime.now()
    today = now.strftime("%d.%m.%Y")
    tomorrow = (now + timedelta(days=1)).strftime("%d.%m.%Y")
    
    kb = get_posting_date_kb(today, tomorrow, chat_id)
    
    text_info = "<b>📅 Выберите дату публикации:</b>"
    if data.get("repeat_interval", 0) > 0:
        text_info += f"\n🔄 Повтор каждые {data.get('repeat_interval')} мин."

    await message.bot.edit_message_text(
        text_info,
        chat_id=message.chat.id,
        message_id=menu_msg_id,
        reply_markup=kb,
        parse_mode="HTML"
    )
    await state.set_state(PostingStates.waiting_for_time)

@router.callback_query(F.data.startswith("date_"), PostingStates.waiting_for_time)
async def cb_pick_date(callback: CallbackQuery, state: FSMContext):
    date_str = callback.data.split("_")[1]
    
    if date_str == "custom":
        msg = await callback.message.edit_text(
             "✍️ <b>Введите дату и время в формате:</b>\n"
             "DD.MM.YYYY HH:MM",
             parse_mode="HTML"
        )
        return
        
    await state.update_data(schedule_date=date_str)
    
    now = datetime.now()
    is_today = date_str == now.strftime("%d.%m.%Y")
    current_hour = now.hour
    
    buttons = []
    row = []
    
    start_hour = current_hour if is_today else 0
    
    for h in range(start_hour, 24):
        row.append(InlineKeyboardButton(text=f"{h:02d}", callback_data=f"hour_{h}"))
        if len(row) == 6:
            buttons.append(row)
            row = []
            
    if row:
        buttons.append(row)
    
    data = await state.get_data()
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data=f"posting_{data.get('chat_id')}")])
    
    await callback.message.edit_text(
        f"🕒 <b>Дата: {date_str}</b>\nВыберите час:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="HTML"
    )

@router.callback_query(F.data.startswith("hour_"), PostingStates.waiting_for_time)
async def cb_pick_hour(callback: CallbackQuery, state: FSMContext):
    hour = int(callback.data.split("_")[1])
    await state.update_data(schedule_hour=hour)
    
    data = await state.get_data()
    date_str = data.get("schedule_date")
    
    now = datetime.now()
    is_today = date_str == now.strftime("%d.%m.%Y")
    is_current_hour = is_today and (hour == now.hour)
    current_minute = now.minute
    
    buttons = []
    row = []
    
    for m in range(0, 60, 5): # 0, 5, 10 ... 55
        if is_current_hour and m < current_minute:
            continue
            
        row.append(InlineKeyboardButton(text=f"{m:02d}", callback_data=f"min_{m}"))
        if len(row) == 4:
            buttons.append(row)
            row = []
            
    if row:
        buttons.append(row)
            
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data=f"posting_{data.get('chat_id')}")])
    
    if not buttons[:-1]:
         await callback.answer("В этом часе уже нет доступного времени.", show_alert=True)
         return
    
    await callback.message.edit_text(
        f"🕒 <b>Дата: {date_str}, Час: {hour:02d}</b>\nВыберите минуты:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="HTML"
    )

@router.callback_query(F.data.startswith("min_"), PostingStates.waiting_for_time)
async def cb_pick_minute(callback: CallbackQuery, state: FSMContext):
    minute = int(callback.data.split("_")[1])
    data = await state.get_data()
    
    date_str = data.get("schedule_date")
    hour = data.get("schedule_hour")
    
    dt_str = f"{date_str} {hour:02d}:{minute:02d}"
    scheduled_time = datetime.strptime(dt_str, "%d.%m.%Y %H:%M")
    
    now = datetime.now()
    if scheduled_time < now:
         await callback.answer("❌ Это время уже прошло!", show_alert=True)
         return

    await finish_scheduling(callback.message, state, scheduled_time, is_edit=True)

@router.message(PostingStates.waiting_for_time)
async def input_time(message: Message, state: FSMContext):
    try:
        scheduled_time = datetime.strptime(message.text.strip(), "%d.%m.%Y %H:%M")
        if scheduled_time < datetime.now():
            msg = await message.answer("❌ Нельзя планировать в прошлое.")
            await asyncio.sleep(3); await msg.delete(); await message.delete()
            return
            
        await message.delete()
        
        data = await state.get_data()
        menu_msg_id = data.get("menu_msg_id")
        
        await finish_scheduling(message, state, scheduled_time, is_edit=False, menu_msg_id=menu_msg_id)
        
    except ValueError:
        msg = await message.answer("❌ Неверный формат. Используйте DD.MM.YYYY HH:MM")
        await asyncio.sleep(3); await msg.delete(); await message.delete()

async def finish_scheduling(message: Message, state: FSMContext, scheduled_time: datetime, is_edit: bool = True, menu_msg_id: int = None):
    data = await state.get_data()
    chat_id = data.get("chat_id")
    
    async with async_session_factory() as session:
        new_post = ScheduledPost(
            chat_id=chat_id,
            created_by=message.from_user.id,
            content_text=data.get("text"),
            media_file_id=data.get("file_id"),
            media_type=data.get("content_type"),
            scheduled_time=scheduled_time,
            repeat_interval=data.get("repeat_interval", 0),
            is_sent=False
        )
        session.add(new_post)
        await session.commit()
        await session.refresh(new_post)
        post_id = new_post.id
        
        await log_admin_action(
            user_id=message.from_user.id,
            action="admin_add_post",
            target_chat_id=chat_id,
                details=f"Запланирован пост (ID: {post_id}) на {scheduled_time}",
                session=session
            )
        
    text = (
        f"✅ <b>Пост запланирован!</b>\n"
        f"📅 Время: {scheduled_time.strftime('%d.%m.%Y %H:%M')}\n"
        f"🆔 ID запланированного поста: {post_id}"
    )
    
    kb = get_posting_menu(chat_id)
    
    if is_edit:
        await message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await message.bot.edit_message_text(
            text=text,
            chat_id=message.chat.id,
            message_id=menu_msg_id,
            reply_markup=kb,
            parse_mode="HTML"
        )
        
    await state.clear()


async def build_post_list_content(chat_id: int):
    async with async_session_factory() as session:
        result = await session.execute(
            select(ScheduledPost)
            .where(ScheduledPost.chat_id == chat_id, ScheduledPost.is_sent == False)
            .order_by(ScheduledPost.scheduled_time.asc())
        )
        posts = result.scalars().all()
        
    if not posts:
        return None, None
        
    text = f"📅 <b>Запланированные посты ({len(posts)})</b>\n\n"
    kb_rows = []
    
    row = []
    for p in posts[:10]:
        time_str = p.scheduled_time.strftime("%d.%m %H:%M")
        repeat_info = f" 🔄 {p.repeat_interval}м" if p.repeat_interval > 0 else ""
        preview = (p.content_text[:10] + "...") if p.content_text else p.media_type
        text += f"🔹 {time_str}{repeat_info} - {preview}\n"
        row.append(InlineKeyboardButton(text=f"❌ {time_str}", callback_data=f"post_del_{chat_id}_{p.id}"))
        if len(row) == 2:
            kb_rows.append(row)
            row = []
    if row:
        kb_rows.append(row)
    
    kb_rows.append([
        InlineKeyboardButton(text="🔄 Обновить", callback_data=f"post_refresh_{chat_id}"),
        InlineKeyboardButton(text="🔙 Назад", callback_data=f"posting_{chat_id}")
    ])
    
    return text, InlineKeyboardMarkup(inline_keyboard=kb_rows)

@router.callback_query(F.data.startswith("post_list_"))
async def cb_post_list(callback: CallbackQuery):
    chat_id = int(callback.data.split("_")[2])
    
    text, kb = await build_post_list_content(chat_id)
    
    if text is None:
        await callback.answer("Нет запланированных постов", show_alert=True)
        return
    
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data.startswith("post_refresh_"))
async def cb_post_refresh(callback: CallbackQuery):
    chat_id = int(callback.data.split("_")[2])
    
    text, kb = await build_post_list_content(chat_id)
    
    if text is None:
        await callback.message.edit_text(
            f"📝 <b>Автопостинг</b>\n\n"
            "Нет запланированных постов.",
            parse_mode="HTML",
            reply_markup=get_posting_menu(chat_id)
        )
        await callback.answer("Список пуст")
        return
        
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await callback.answer("✅ Обновлено")
    except:
        await callback.answer("Без изменений")

@router.callback_query(F.data.startswith("post_del_"))
async def cb_post_del(callback: CallbackQuery):
    parts = callback.data.split("_")
    chat_id = int(parts[2])
    post_id = int(parts[3])
    
    async with async_session_factory() as session:
        post = await session.get(ScheduledPost, post_id)
        if post:
            await session.delete(post)
            
            await log_admin_action(
                user_id=callback.from_user.id,
                action="admin_del_post",
                target_chat_id=chat_id,
                details=f"Удален пост (ID: {post_id})",
                session=session
            )
            await session.commit()
            await callback.answer("Пост удален")
        else:
            await callback.answer("Пост не найден", show_alert=True)
            return
    
    text, kb = await build_post_list_content(chat_id)
    
    if text is None:
        await callback.message.edit_text(
            f"📝 <b>Автопостинг</b>\n\n"
            "Все посты удалены.",
            parse_mode="HTML",
            reply_markup=get_posting_menu(chat_id)
        )
    else:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")

