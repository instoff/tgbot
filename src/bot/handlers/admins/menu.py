from aiogram import F
from aiogram.types import Message, CallbackQuery
from bot.lexicon.ru import RU_LEXICON
from bot.keyboards.user import get_welcome_kb
from aiogram.filters import Command
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from database.core import engine, async_session_factory
from database.models import Chat
import math

from .router import router
from .utils import is_admin
from .keyboards import get_groups_pagination_kb, ITEMS_PER_PAGE

@router.message(Command("start"), F.chat.type == "private", F.from_user.id.func(lambda user_id: is_admin(user_id)))
async def cmd_admin_start(message: Message):

    
    bot_info = await message.bot.get_me()
    text = RU_LEXICON["welcome_owner"]
    await message.answer(text, reply_markup=get_welcome_kb(bot_info.username))

@router.callback_query(F.data == "admin_home")
async def cb_admin_home(callback: CallbackQuery):
    bot_info = await callback.message.bot.get_me()
    text = RU_LEXICON["welcome_owner"]
    await callback.message.edit_text(text, reply_markup=get_welcome_kb(bot_info.username))

@router.callback_query(F.data.startswith("groups_page_"))
async def cb_groups_page(callback: CallbackQuery):
    page = int(callback.data.split("_")[2])
    user_id = callback.from_user.id
    
    from bot.utils.access import is_superadmin
    from database.models import GroupAdmin
    from sqlalchemy import or_
    
    async with async_session_factory() as session:
        if is_superadmin(user_id):
            base_query = select(Chat)
            count_query = select(func.count()).select_from(Chat)
        else:
            admin_chat_ids = select(GroupAdmin.chat_id).where(GroupAdmin.user_id == user_id)
            filter_cond = or_(
                Chat.owner_id == user_id,
                Chat.id.in_(admin_chat_ids)
            )
            base_query = select(Chat).where(filter_cond)
            count_query = select(func.count()).select_from(Chat).where(filter_cond)
        
        count_res = await session.execute(count_query)
        total_items = count_res.scalar()
        
        offset = page * ITEMS_PER_PAGE
        result = await session.execute(
            base_query.offset(offset).limit(ITEMS_PER_PAGE).order_by(Chat.created_at.desc())
        )
        chats = result.scalars().all()
        
    if not chats and page == 0:
        return await callback.answer("Нет активных групп. Добавьте бота в чат и напишите /execute", show_alert=True)
        
    total_pages = math.ceil(total_items / ITEMS_PER_PAGE)
    
    await callback.message.edit_text(
        "Выберите группу для настройки:",
        reply_markup=get_groups_pagination_kb(chats, page, total_pages)
    )

@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery):
    await callback.answer()
