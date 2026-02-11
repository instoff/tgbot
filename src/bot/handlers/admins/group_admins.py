from aiogram import F, Bot
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, func
from database.core import async_session_factory
from database.models import GroupAdmin, BotUser, Chat
from bot.utils.logger import log_admin_action
from config import settings
import math

from .router import router


ADMINS_PER_PAGE = 5


async def is_owner_of_chat(user_id: int, chat_id: int) -> bool:
    if user_id in settings.ADMIN_IDS:
        return True
    
    async with async_session_factory() as session:
        bot_user = await session.get(BotUser, user_id)
        return bot_user is not None


class AddGroupAdminState(StatesGroup):
    waiting_for_user = State()
    chat_id: int = None


from bot.keyboards.admin import get_group_admins_kb, get_cancel_kb, get_back_kb
from bot.lexicon.ru import RU_LEXICON

async def build_admins_page(chat_id: int, page: int = 0):
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        chat_title = chat.title if chat else str(chat_id)
        
        total = await session.scalar(
            select(func.count(GroupAdmin.id)).where(GroupAdmin.chat_id == chat_id)
        )
        total_pages = max(1, math.ceil(total / ADMINS_PER_PAGE))
        
        result = await session.execute(
            select(GroupAdmin)
            .where(GroupAdmin.chat_id == chat_id)
            .order_by(GroupAdmin.granted_at.desc())
            .offset(page * ADMINS_PER_PAGE)
            .limit(ADMINS_PER_PAGE)
        )
        admins = result.scalars().all()
    
    if not admins:
        text = f"👤 <b>Админы группы</b>\n<i>{chat_title}</i>\n\n<i>Нет назначенных админов</i>"
    else:
        lines = [f"👤 <b>Админы группы</b>\n<i>{chat_title}</i>\n"]
        for a in admins:
            name = a.username or str(a.user_id)
            lines.append(f"• <code>{a.user_id}</code> — @{name}")
        text = "\n".join(lines)
    
    kb = get_group_admins_kb(chat_id, admins, page, total_pages)
    
    return text, kb


@router.callback_query(F.data.startswith("admins_"))
async def cb_group_admins(callback: CallbackQuery):
    chat_id = int(callback.data.split("_")[1])
    
    if not await is_owner_of_chat(callback.from_user.id, chat_id):
        return await callback.answer(RU_LEXICON["only_owner_manage_admins"], show_alert=True)
    
    text, kb = await build_admins_page(chat_id, 0)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)


@router.callback_query(F.data.startswith("ga_page_"))
async def cb_admins_page(callback: CallbackQuery):
    parts = callback.data.split("_")
    chat_id = int(parts[2])
    page = int(parts[3])
    
    if not await is_owner_of_chat(callback.from_user.id, chat_id):
        return await callback.answer("Нет доступа", show_alert=True)
    
    text, kb = await build_admins_page(chat_id, page)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)


@router.callback_query(F.data.startswith("ga_add_"))
async def cb_add_admin(callback: CallbackQuery, state: FSMContext):
    chat_id = int(callback.data.split("_")[2])
    
    if not await is_owner_of_chat(callback.from_user.id, chat_id):
        return await callback.answer("Нет доступа", show_alert=True)
    
    await state.set_state(AddGroupAdminState.waiting_for_user)
    await state.update_data(chat_id=chat_id, menu_msg_id=callback.message.message_id)
    
    await callback.message.edit_text(
        RU_LEXICON["add_admin_prompt"],
        parse_mode="HTML",
        reply_markup=get_cancel_kb(f"admins_{chat_id}")
    )


@router.message(AddGroupAdminState.waiting_for_user, F.chat.type == "private")
async def msg_add_admin(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    chat_id = data.get("chat_id")
    
    if not chat_id:
        await state.clear()
        return
    
    if not await is_owner_of_chat(message.from_user.id, chat_id):
        await state.clear()
        return
    
    user_input = message.text.strip()
    user_id = None
    username = None
    menu_msg_id = data.get("menu_msg_id")
    
    async def show_error(error_text: str):
        try:
            await message.delete()
        except:
            pass
        if menu_msg_id:
            try:
                await message.bot.edit_message_text(
                    chat_id=message.chat.id,
                    message_id=menu_msg_id,
                    text=error_text,
                    parse_mode="HTML",
                    reply_markup=get_back_kb(f"admins_{chat_id}")
                )
            except:
                pass
    
    if user_input.isdigit():
        user_id = int(user_input)
    elif user_input.startswith("@"):
        search_username = user_input[1:].lower()
        async with async_session_factory() as session:
            from database.models import User
            from sqlalchemy import func
            result = await session.execute(
                select(User).where(func.lower(User.username) == search_username)
            )
            found_user = result.scalar_one_or_none()
        
        if found_user:
            user_id = found_user.id
            username = found_user.username
        else:
            await show_error(
                f"❌ Пользователь @{search_username} не найден в базе.\n\n"
                "Он должен сначала написать боту /start.\n"
                "<i>Либо укажите числовой ID.</i>"
            )
            return
    else:
        await show_error("❌ Неверный формат. Отправьте ID или @username")
        return
    
    try:
        chat_member = await bot.get_chat_member(chat_id, user_id)
        if not username and hasattr(chat_member.user, 'username'):
            username = chat_member.user.username
    except Exception:
        await show_error(RU_LEXICON["user_not_found"])
        return
    
    if chat_member.status not in ["administrator", "creator"]:
        await show_error(RU_LEXICON["user_must_be_admin"])
        return
    
    try:
        await message.delete()
    except:
        pass
    
    async with async_session_factory() as session:
        existing = await session.execute(
            select(GroupAdmin).where(GroupAdmin.chat_id == chat_id, GroupAdmin.user_id == user_id)
        )
        if existing.scalar_one_or_none():
            await state.clear()
            await show_error(RU_LEXICON["user_already_admin"])
            return
        
        group_admin = GroupAdmin(
            chat_id=chat_id,
            user_id=user_id,
            username=username,
            granted_by=message.from_user.id
        )
        session.add(group_admin)
        
        await log_admin_action(
            user_id=message.from_user.id,
            action="admin_add_group_admin",
            target_chat_id=chat_id,
            target_user_id=user_id,
            details=f"Добавлен админ @{username or user_id}",
            session=session
        )
        await session.commit()
    
    await state.clear()
    
    text, kb = await build_admins_page(chat_id, 0)
    success_text = RU_LEXICON["admin_added"].format(name=username or user_id) + f"\n\n{text}"
    if menu_msg_id:
        try:
            await message.bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=menu_msg_id,
                text=success_text,
                parse_mode="HTML",
                reply_markup=kb
            )
        except:
            pass


@router.callback_query(F.data.startswith("ga_del_"))
async def cb_del_admin(callback: CallbackQuery):
    parts = callback.data.split("_")
    chat_id = int(parts[2])
    user_id = int(parts[3])
    
    if not await is_owner_of_chat(callback.from_user.id, chat_id):
        return await callback.answer("Нет доступа", show_alert=True)
    
    async with async_session_factory() as session:
        result = await session.execute(
            select(GroupAdmin).where(GroupAdmin.chat_id == chat_id, GroupAdmin.user_id == user_id)
        )
        admin = result.scalar_one_or_none()
        
        if admin:
            name = admin.username or str(user_id)
            await session.delete(admin)
            
            await log_admin_action(
                user_id=callback.from_user.id,
                action="admin_del_group_admin",
                target_chat_id=chat_id,
                target_user_id=user_id,
                details=f"Удален админ @{name}",
                session=session
            )
            await session.commit()
            await callback.answer(RU_LEXICON["admin_deleted"].format(name=name))
        else:
            await callback.answer(RU_LEXICON["admin_not_found"])
    
    text, kb = await build_admins_page(chat_id, 0)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
