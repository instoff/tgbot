
import asyncio
import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select

from database.core import async_session_factory
from database.models import BotUser, GroupAdmin
from bot.utils.access import is_superadmin
from bot.utils.logger import log_admin_action

router = Router()

class BroadcastState(StatesGroup):
    select_audience = State()
    input_content = State()
    confirm = State()

@router.callback_query(F.data == "sa_broadcast")
async def cb_broadcast_entry(callback: CallbackQuery, state: FSMContext):
    if not is_superadmin(callback.from_user.id):
        return await callback.answer("Нет доступа", show_alert=True)
    await start_broadcast_scenario(callback.message, state)
    await callback.answer()

async def start_broadcast_scenario(message: Message, state: FSMContext):
    await state.clear()
    await state.set_state(BroadcastState.select_audience)
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👥 Все (Админы + Владельцы)", callback_data="target_all")],
        [InlineKeyboardButton(text="💼 Владельцы лицензий", callback_data="target_clients")],
        [InlineKeyboardButton(text="🔙 Отмена", callback_data="broadcast_cancel_entry")]
    ])
    
    text = (
        "📣 **Рассылка**\n\n"
        "Выберите аудиторию для отправки сообщения:"
    )
    
    if message.from_user.is_bot:
        await message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
    else:
        await message.answer(text, reply_markup=kb, parse_mode="Markdown")

@router.callback_query(BroadcastState.select_audience, F.data.in_({"target_all", "target_clients"}))
async def process_audience_selection(callback: CallbackQuery, state: FSMContext):
    target_type = callback.data.split("_")[1]
    await state.update_data(target_type=target_type)
    
    await state.set_state(BroadcastState.input_content)
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Отмена", callback_data="broadcast_cancel")]
    ])
    
    msg = await callback.message.edit_text(
        "📝 **Введите содержимое**\n\n"
        "Отправьте сообщение, которое хотите разослать.\n"
        "• Текст, фото, видео, голосовые\n"
        "• Можно переслать сообщение\n\n"
        "👇 Жду ваше сообщение:",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    await state.update_data(prompt_message_id=msg.message_id)

def extract_content(message: Message) -> dict:
    content = {
        "text": message.text or message.caption,
        "entities": message.entities or message.caption_entities,
        "media_group_id": message.media_group_id,
        "has_media": False
    }
    
    if message.photo:
        content["type"] = "photo"
        content["file_id"] = message.photo[-1].file_id
        content["has_media"] = True
    elif message.video:
        content["type"] = "video"
        content["file_id"] = message.video.file_id
        content["has_media"] = True
    elif message.animation:
        content["type"] = "animation"
        content["file_id"] = message.animation.file_id
        content["has_media"] = True
    elif message.audio:
        content["type"] = "audio"
        content["file_id"] = message.audio.file_id
        content["has_media"] = True
    elif message.voice:
        content["type"] = "voice"
        content["file_id"] = message.voice.file_id
        content["has_media"] = True
    elif message.document:
        content["type"] = "document"
        content["file_id"] = message.document.file_id
        content["has_media"] = True
    else:
        content["type"] = "text"
        
    return content

async def send_content(bot: Bot, chat_id: int, content: dict, reply_markup=None):
    text = content.get("text")
    entities = content.get("entities")
    media_type = content.get("type")
    file_id = content.get("file_id")
    
    if media_type == "text":
        return await bot.send_message(
            chat_id=chat_id,
            text=text,
            entities=entities,
            reply_markup=reply_markup
        )
    elif media_type == "photo":
        return await bot.send_photo(
            chat_id=chat_id,
            photo=file_id,
            caption=text,
            caption_entities=entities,
            reply_markup=reply_markup
        )
    elif media_type == "video":
        return await bot.send_video(
            chat_id=chat_id,
            video=file_id,
            caption=text,
            caption_entities=entities,
            reply_markup=reply_markup
        )
    elif media_type == "animation":
        return await bot.send_animation(
            chat_id=chat_id,
            animation=file_id,
            caption=text,
            caption_entities=entities,
            reply_markup=reply_markup
        )
    elif media_type == "audio":
        return await bot.send_audio(
            chat_id=chat_id,
            audio=file_id,
            caption=text,
            caption_entities=entities,
            reply_markup=reply_markup
        )
    elif media_type == "voice":
        return await bot.send_voice(
            chat_id=chat_id,
            voice=file_id,
            caption=text,
            caption_entities=entities,
            reply_markup=reply_markup
        )
    elif media_type == "document":
        return await bot.send_document(
            chat_id=chat_id,
            document=file_id,
            caption=text,
            caption_entities=entities,
            reply_markup=reply_markup
        )

@router.message(BroadcastState.input_content)
async def process_content_input(message: Message, state: FSMContext, bot: Bot):
    content = extract_content(message)
    await state.update_data(content=content)
    
    data = await state.get_data()
    target_type = data['target_type']
    prompt_msg_id = data.get('prompt_message_id')
    audience_text = "Все (Админы + Владельцы)" if target_type == "all" else "Владельцы лицензий"
    
    try:
        await message.delete()
    except Exception:
        pass

    if prompt_msg_id:
        try:
            await bot.delete_message(chat_id=message.chat.id, message_id=prompt_msg_id)
        except Exception:
            pass
    
    await state.set_state(BroadcastState.confirm)
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Отправить рассылку", callback_data="broadcast_send")],
        [InlineKeyboardButton(text="🔄 Заново", callback_data="broadcast_retry")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_cancel")]
    ])
    
    try:
        preview_msg = await send_content(bot, message.chat.id, content, reply_markup=kb)
        await state.update_data(preview_message_id=preview_msg.message_id)
        
    except Exception as e:
        await message.answer(f"⚠️ Ошибка предпросмотра: {e}")
        return

@router.callback_query(BroadcastState.confirm, F.data == "broadcast_send")
async def start_sending(callback: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    content = data['content']
    target_type = data['target_type']
    preview_id = data.get('preview_message_id')
    
    await state.clear()
    
    if preview_id:
        try:
            await bot.delete_message(chat_id=callback.message.chat.id, message_id=preview_id)
        except:
            pass
    
    users_to_send = set()
    async with async_session_factory() as session:
        res = await session.execute(select(BotUser.id))
        users_to_send.update(res.scalars().all())
        
        if target_type == "all":
            res = await session.execute(select(GroupAdmin.user_id))
            users_to_send.update(res.scalars().all())
    
    total_users = len(users_to_send)
    
    if total_users == 0:
        from bot.handlers.superadmin.panel import get_superadmin_menu
        await callback.message.answer(
            "❌ Нет получателей.\n\n🔧 <b>Суперадмин-панель</b>", 
            parse_mode="HTML", 
            reply_markup=get_superadmin_menu()
        )
        return

    status_msg = await callback.message.answer(
        f"🚀 **Рассылка запущена!**\n\n"
        f"📢 Аудитория: {'Всё' if target_type == 'all' else 'Владельцы лицензий'}\n"
        f"📊 Получателей: {total_users}\n"
        f"⏳ Подготовка...",
        parse_mode="Markdown"
    )
    
    await log_admin_action(
        user_id=callback.from_user.id,
        action="broadcast_started",
        details=f"Цель: {'Все' if target_type == 'all' else 'Клиенты'}, Кол-во: {total_users}"
    )

    asyncio.create_task(run_broadcast_task(
        bot, callback.message.chat.id, status_msg.message_id, 
        list(users_to_send), content
    ))

@router.callback_query(F.data == "broadcast_retry")
async def retry_broadcast(callback: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    preview_id = data.get('preview_message_id')

    if preview_id:
        try:
            await bot.delete_message(chat_id=callback.message.chat.id, message_id=preview_id)
        except:
            pass
        
    await state.set_state(BroadcastState.input_content)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Отмена", callback_data="broadcast_cancel")]
    ])
    msg = await callback.message.answer(
        "📝 **Введите содержимое (еще одна попытка)**\n\n"
        "👇 Жду новое сообщение:",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    await state.update_data(prompt_message_id=msg.message_id)

@router.callback_query(F.data.in_({"broadcast_cancel", "broadcast_cancel_entry"}))
async def cancel_broadcast(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    preview_id = data.get('preview_message_id')
    
    await state.clear()
    from bot.handlers.superadmin.panel import get_superadmin_menu
    
    if preview_id:
        try:
            await callback.bot.delete_message(chat_id=callback.message.chat.id, message_id=preview_id)
        except:
            pass
        
    try:
        await callback.message.delete()
    except:
        pass
        
    await callback.message.answer(
        "❌ Рассылка отменена.\n\n"
        "🔧 <b>Суперадмин-панель</b>",
        parse_mode="HTML",
        reply_markup=get_superadmin_menu()
    )

async def run_broadcast_task(bot: Bot, status_chat_id: int, status_msg_id: int, users: list[int], content: dict):
    sent = 0
    blocked = 0
    failed = 0
    total = len(users)
    
    template = (
        "🚀 **Рассылка выполняется...**\n\n"
        "✅ Доставлено: {sent}\n"
        "🚫 Недоступны: {blocked}\n"
        "⚠️ Ошибки: {failed}\n"
        "⏳ Осталось: {remain}\n"
        "📊 Прогресс: {pct:.1f}%"
    )
    
    for i, user_id in enumerate(users):
        try:
            await send_content(bot, user_id, content)
            sent += 1
        except Exception as e:
            err = str(e).lower()
            if "blocked" in err or "deactivated" in err or "chat not found" in err:
                blocked += 1
            else:
                failed += 1
                logging.error(f"Ошибка {user_id}: {e}")
        
        await asyncio.sleep(0.05) 
        
        if (i+1) % 25 == 0:
            try:
                pct = ((i+1)/total)*100
                await bot.edit_message_text(
                    chat_id=status_chat_id,
                    message_id=status_msg_id,
                    text=template.format(
                        sent=sent, blocked=blocked, failed=failed, 
                        remain=total-(i+1), pct=pct
                    ),
                    parse_mode="Markdown"
                )
            except Exception:
                pass
                
    finish_text = (
        "🏁 **Рассылка завершена**\n\n"
        f"✅ Успешно: {sent}\n"
        f"🚫 Бот заблокирован: {blocked}\n"
        f"⚠️ Сбои: {failed}\n"
        f"📉 Всего: {total}"
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 В меню", callback_data="sa_home")]
    ])
    
    try:
        await bot.edit_message_text(
            chat_id=status_chat_id, 
            message_id=status_msg_id, 
            text=finish_text, 
            parse_mode="Markdown",
            reply_markup=kb
        )
    except:
        try:
             await bot.send_message(
                chat_id=status_chat_id,
                text=finish_text,
                parse_mode="Markdown",
                reply_markup=kb
             )
        except:
            pass
