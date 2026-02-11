from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, func, delete
from database.core import async_session_factory
from database.models import BotUser, AdminLog
from config import settings
import math

router = Router()

USERS_PER_PAGE = 5


def is_superadmin(user_id: int) -> bool:
    return user_id in settings.ADMIN_IDS


class AddUserState(StatesGroup):
    waiting_for_user = State()


def get_access_menu(page: int = 0, total_pages: int = 1) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить пользователя", callback_data="sa_access_add")],
        [
            InlineKeyboardButton(text="⬅️", callback_data=f"sa_access_page_{max(0, page-1)}"),
            InlineKeyboardButton(text=f"{page+1}/{max(1, total_pages)}", callback_data="noop"),
            InlineKeyboardButton(text="➡️", callback_data=f"sa_access_page_{min(total_pages-1, page+1)}")
        ],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="sa_home")]
    ])


async def build_access_page(page: int = 0):
    async with async_session_factory() as session:
        total = await session.scalar(select(func.count(BotUser.id)))
        total_pages = max(1, math.ceil(total / USERS_PER_PAGE))
        
        result = await session.execute(
            select(BotUser)
            .order_by(BotUser.granted_at.desc())
            .offset(page * USERS_PER_PAGE)
            .limit(USERS_PER_PAGE)
        )
        users = result.scalars().all()
    
    if not users:
        text = "👥 <b>Управление доступом</b>\n\n<i>Нет пользователей с доступом</i>"
    else:
        lines = ["👥 <b>Управление доступом</b>\n"]
        for u in users:
            name = u.full_name or u.username or str(u.id)
            username = f"@{u.username}" if u.username else ""
            lines.append(f"• <code>{u.id}</code> — {name} {username}")
        text = "\n".join(lines)
    
    kb_rows = []
    for u in users:
        name = (u.full_name or u.username or str(u.id))[:20]
        kb_rows.append([InlineKeyboardButton(text=f"❌ {name}", callback_data=f"sa_access_del_{u.id}")])
    
    kb_rows.append([InlineKeyboardButton(text="➕ Добавить пользователя", callback_data="sa_access_add")])
    
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text="⬅️", callback_data=f"sa_access_page_{page-1}"))
    nav_row.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton(text="➡️", callback_data=f"sa_access_page_{page+1}"))
    kb_rows.append(nav_row)
    
    kb_rows.append([InlineKeyboardButton(text="🔙 Назад", callback_data="sa_home")])
    
    return text, InlineKeyboardMarkup(inline_keyboard=kb_rows), total_pages


@router.callback_query(F.data == "sa_access")
async def cb_access_list(callback: CallbackQuery):
    if not is_superadmin(callback.from_user.id):
        return await callback.answer("Нет доступа", show_alert=True)
    
    text, kb, _ = await build_access_page(0)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)


@router.callback_query(F.data.startswith("sa_access_page_"))
async def cb_access_page(callback: CallbackQuery):
    if not is_superadmin(callback.from_user.id):
        return await callback.answer("Нет доступа", show_alert=True)
    
    page = int(callback.data.split("_")[-1])
    text, kb, _ = await build_access_page(page)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)


@router.callback_query(F.data == "sa_access_add")
async def cb_access_add(callback: CallbackQuery, state: FSMContext):
    if not is_superadmin(callback.from_user.id):
        return await callback.answer("Нет доступа", show_alert=True)
    
    await state.set_state(AddUserState.waiting_for_user)
    await state.update_data(menu_msg_id=callback.message.message_id)
    await callback.message.edit_text(
        "➕ <b>Добавить пользователя</b>\n\n"
        "Отправьте <b>ID</b> или <b>@username</b> пользователя:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Отмена", callback_data="sa_access_cancel")]
        ])
    )


@router.callback_query(F.data == "sa_access_cancel")
async def cb_access_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    text, kb, _ = await build_access_page(0)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)


@router.message(AddUserState.waiting_for_user, F.chat.type == "private")
async def msg_add_user(message: Message, state: FSMContext, bot: Bot):
    if not is_superadmin(message.from_user.id):
        return
    
    data = await state.get_data()
    menu_msg_id = data.get("menu_msg_id")
    
    user_input = message.text.strip()
    user_id = None
    username = None
    full_name = None
    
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
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔙 Назад", callback_data="sa_access")]
                    ])
                )
            except:
                pass
    
    if user_input.isdigit():
        user_id = int(user_input)
        try:
            chat = await bot.get_chat(user_id)
            username = chat.username
            full_name = chat.full_name or chat.first_name
        except Exception:
            pass
    elif user_input.startswith("@"):
        search_username = user_input[1:].lower()
        async with async_session_factory() as session:
            from database.models import User
            result = await session.execute(
                select(User).where(func.lower(User.username) == search_username)
            )
            found_user = result.scalar_one_or_none()
        
        if found_user:
            user_id = found_user.id
            username = found_user.username
            full_name = found_user.full_name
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
        await message.delete()
    except:
        pass
    
    async with async_session_factory() as session:
        existing = await session.get(BotUser, user_id)
        if existing:
            await state.clear()
            await show_error("⚠️ Пользователь уже имеет доступ")
            return
        
        bot_user = BotUser(
            id=user_id,
            username=username,
            full_name=full_name,
            granted_by=message.from_user.id
        )
        session.add(bot_user)
        
        log = AdminLog(
            user_id=message.from_user.id,
            action="grant_bot_access",
            target_user_id=user_id,
            details=f"Выдан доступ пользователю {full_name or 'unknown'} (@{username or 'none'})"
        )
        session.add(log)
        await session.commit()
    
    await state.clear()
    name = full_name or username or str(user_id)
    
    text, kb, _ = await build_access_page(0)
    success_text = f"✅ Доступ выдан: <b>{name}</b> (<code>{user_id}</code>)\n\n{text}"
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



@router.callback_query(F.data.startswith("sa_access_del_"))
async def cb_access_del(callback: CallbackQuery):
    if not is_superadmin(callback.from_user.id):
        return await callback.answer("Нет доступа", show_alert=True)
    
    user_id = int(callback.data.split("_")[-1])
    
    async with async_session_factory() as session:
        user = await session.get(BotUser, user_id)
        if user:
            name = user.full_name or user.username or str(user_id)
            await session.delete(user)
            
            log = AdminLog(
                user_id=callback.from_user.id,
                action="revoke_bot_access",
                target_user_id=user_id,
                details=f"Отозван доступ у {name}"
            )
            session.add(log)
            await session.commit()
            await callback.answer(f"❌ Доступ отозван: {name}")
        else:
            await callback.answer("Пользователь не найден")
    
    text, kb, _ = await build_access_page(0)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
