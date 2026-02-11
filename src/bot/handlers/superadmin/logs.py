
from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, func, desc, or_
from database.core import async_session_factory
from database.models import AdminLog, User, Chat
from bot.utils.access import is_superadmin
import math
from datetime import datetime
from bot.utils.files import generate_logs_csv, generate_logs_txt

router = Router()
LOGS_PER_PAGE = 7


ACTION_MAP = {
    "bot_kicked_auto": "🤖 Бот удален из чата (Auto)",
    "owner_demoted_bot_left": "🤖 Владелец разжалован, бот вышел",
    "admin_revoked_auto": "🤖 Админ снят (Auto)",
    
    "grant_bot_access": "🔐 Выдача доступа",
    "revoke_bot_access": "🚫 Отзыв доступа",
    "broadcast_started": "📢 Запуск рассылки",
    
    "admin_add_channel": "➕ Добавление канала",
    "admin_del_channel": "➖ Удаление канала",
    "admin_add_post": "📝 Создание поста",
    "admin_del_post": "🗑 Удаление поста",
    "admin_settings_change": "⚙️ Изменение настроек",
    "admin_add_group_admin": "👤 Назначение админа",
    "admin_del_group_admin": "❌ Снятие админа",
}

CATEGORIES = {
    "cat_sa": ["grant_bot_access", "revoke_bot_access", "broadcast_started"],
    "cat_owner": [
        "admin_add_channel", "admin_del_channel", 
        "admin_add_post", "admin_del_post", 
        "admin_settings_change",
        "admin_add_group_admin", "admin_del_group_admin"
    ],
    "cat_sys": ["bot_kicked_auto", "owner_demoted_bot_left", "admin_revoked_auto"]
}

CATEGORY_NAMES = {
    "cat_sa": "👑 СуперАдмин",
    "cat_owner": "💼 Владельцы/Админы",
    "cat_sys": "🤖 Система",
    "all": "🌐 Все события"
}

class LogsState(StatesGroup):
    view_category = State()


async def build_logs_page(category_key: str = "all", page: int = 0):
    async with async_session_factory() as session:
        query = select(AdminLog, User, Chat).outerjoin(User, AdminLog.user_id == User.id).outerjoin(Chat, AdminLog.target_chat_id == Chat.id)
        
        if category_key != "all":
            actions = CATEGORIES.get(category_key, [])
            if actions:
                query = query.where(AdminLog.action.in_(actions))
        
        count_query = select(func.count(AdminLog.id))
        if category_key != "all":
            actions = CATEGORIES.get(category_key, [])
            if actions:
                count_query = count_query.where(AdminLog.action.in_(actions))
        
        total = await session.scalar(count_query)
        total_pages = max(1, math.ceil(total / LOGS_PER_PAGE))
        
        result = await session.execute(
            query
            .order_by(AdminLog.created_at.desc())
            .offset(page * LOGS_PER_PAGE)
            .limit(LOGS_PER_PAGE)
        )
        logs = result.all()  # [(AdminLog, User, Chat), ...]
        
    cat_name = CATEGORY_NAMES.get(category_key, "Логи")
    text_lines = [f"📜 <b>{cat_name}</b> (Всего: {total})"]
    
    if not logs:
        text_lines.append("\n<i>Нет записей</i>")
    else:
        for log, user, chat in logs:
            time_str = log.created_at.strftime("%d.%m %H:%M")
            action_desc = ACTION_MAP.get(log.action, log.action)
            details = log.details or ""
            
            user_name = "System"
            user_link = ""
            if user:
                user_name = user.full_name or user.username or str(user.id)
                if user.username:
                    user_link = f" (@{user.username})"
            elif log.user_id:
                user_name = str(log.user_id)

            icon = "🔹"
            if log.action in CATEGORIES.get("cat_sys", []):
                icon = "🤖"
            elif log.action in CATEGORIES.get("cat_sa", []):
                icon = "👑"
            
            line = f"{icon} <code>{time_str}</code> <b>{action_desc}</b>"
            line += f"\n   👤 <b>{user_name}</b>{user_link}"
            
            if chat:
                line += f"\n   📍 <b>{chat.title}</b>"
            
            if details:
                if len(details) > 50:
                    details = details[:47] + "..."
                line += f"\n   <i>{details}</i>"
            
            text_lines.append(line)
            
    text = "\n\n".join(text_lines)
    
    # Navigation
    kb_rows = []
    
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text="⬅️", callback_data=f"logs_pg_{category_key}_{page-1}"))
    nav_row.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton(text="➡️", callback_data=f"logs_pg_{category_key}_{page+1}"))
    kb_rows.append(nav_row)
    
    kb_rows.append([
        InlineKeyboardButton(text="📥 Скачать (TXT)", callback_data=f"logs_dl_txt_{category_key}"),
        InlineKeyboardButton(text="📥 (CSV)", callback_data=f"logs_dl_csv_{category_key}")
    ])
    kb_rows.append([InlineKeyboardButton(text="🔙 К категориям", callback_data="sa_logs")])
    
    return text, InlineKeyboardMarkup(inline_keyboard=kb_rows)

def get_categories_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👑 СуперАдмин", callback_data="logs_view_cat_sa")],
        [InlineKeyboardButton(text="💼 Владельцы/Админы", callback_data="logs_view_cat_owner")],
        [InlineKeyboardButton(text="🤖 Система", callback_data="logs_view_cat_sys")],
        [InlineKeyboardButton(text="🌐 Все события", callback_data="logs_view_all")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="sa_home")]
    ])


@router.callback_query(F.data == "sa_logs")
async def cb_logs_menu(callback: CallbackQuery, state: FSMContext):
    if not is_superadmin(callback.from_user.id):
        return await callback.answer("Нет доступа", show_alert=True)
    
    await state.clear()
    await callback.message.edit_text(
        "📋 <b>Логи операций</b>\n\n"
        "Выберите категорию событий:",
        parse_mode="HTML",
        reply_markup=get_categories_menu()
    )

@router.callback_query(F.data.startswith("logs_view_"))
async def cb_logs_view(callback: CallbackQuery):
    if not is_superadmin(callback.from_user.id):
        return
        
    category_key = callback.data.replace("logs_view_", "")
    text, kb = await build_logs_page(category_key, 0)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)

@router.callback_query(F.data.startswith("logs_pg_"))
async def cb_logs_page(callback: CallbackQuery):
    if not is_superadmin(callback.from_user.id):
        return
        
    parts = callback.data.split("_")
    # logs_pg_cat_sa_1 -> parts: logs, pg, cat, sa, 1
    # logs_pg_all_1 -> parts: logs, pg, all, 1
    
    page = int(parts[-1])
    category_key = "_".join(parts[2:-1])
    
    text, kb = await build_logs_page(category_key, page)
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    except:
        await callback.answer()


@router.callback_query(F.data.startswith("logs_dl_"))
async def cb_logs_download(callback: CallbackQuery):
    if not is_superadmin(callback.from_user.id):
        return
    
    parts = callback.data.split("_")
    fmt = parts[2]
    category_key = "_".join(parts[3:])
    
    await callback.answer("⏳ Формирую файл...")
    

    filename = f"logs_{category_key}_{datetime.now().strftime('%Y%m%d_%H%M')}.{fmt}"
    
    async with async_session_factory() as session:
        query = select(AdminLog, User, Chat).outerjoin(User, AdminLog.user_id == User.id).outerjoin(Chat, AdminLog.target_chat_id == Chat.id)
        if category_key != "all":
            actions = CATEGORIES.get(category_key, [])
            if actions:
                query = query.where(AdminLog.action.in_(actions))
        
        query = query.order_by(AdminLog.created_at.desc())
        
        result = await session.execute(query)
        logs = result.all()
    
    
    if fmt == "csv":
        file_buffer = generate_logs_csv(logs, ACTION_MAP)
    else:
        file_buffer = generate_logs_txt(logs, ACTION_MAP)
    
    file_buffer.seek(0)
    input_file = BufferedInputFile(file_buffer.getvalue(), filename=filename)
    
    await callback.message.answer_document(input_file, caption=f"📂 Логи: {CATEGORY_NAMES.get(category_key, 'Все')}")
