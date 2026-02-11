from aiogram import F
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession
from database.core import async_session_factory
from database.models import Chat
from bot.utils.access import is_superadmin

from .router import router
from .keyboards import get_control_panel_kb

@router.callback_query(F.data.startswith("panel_"))
async def cb_group_panel(callback: CallbackQuery):
    chat_id = int(callback.data.split("_")[1])
    user_id = callback.from_user.id
    
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        
    if not chat:
        return await callback.answer("Группа не найдена", show_alert=True)
    
    user_is_owner = is_superadmin(user_id) or chat.owner_id == user_id
        
    await callback.message.edit_text(
        f"⚙️ <b>Панель управления группой</b>\n\n"
        f"📌 <b>Название:</b> {chat.title}\n"
        f"🆔 <b>ID:</b> <code>{chat.id}</code>\n\n"
        "👇 <i>Выберите действие ниже:</i>",
        reply_markup=get_control_panel_kb(chat_id, is_owner=user_is_owner),
        parse_mode="HTML"
    )
