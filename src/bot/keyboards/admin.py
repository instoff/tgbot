from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from database.models import TrafficChannel

def get_traffic_kb(chat_id: int, channels: list[TrafficChannel]) -> InlineKeyboardMarkup:
    kb = []
    
    for ch in channels:
        title = ch.channel_title or str(ch.channel_id)
        kb.append([
            InlineKeyboardButton(text=f"📢 {title}", callback_data="ignore"),
            InlineKeyboardButton(text="🗑 Удалить", callback_data=f"rm_channel_{chat_id}_{ch.id}")
        ])
    
    if len(channels) < 5:
        kb.append([InlineKeyboardButton(text="➕ Добавить канал/бота", callback_data=f"add_channel_{chat_id}")])
    
    kb.append([InlineKeyboardButton(text="✏️ Текст предупреждения", callback_data=f"edit_traffic_text_{chat_id}")])
    kb.append([InlineKeyboardButton(text="⏱ Удаление сообщения (0=выкл)", callback_data=f"edit_traffic_delay_{chat_id}")])

    kb.append([InlineKeyboardButton(text="🔙 Назад", callback_data=f"panel_{chat_id}")])
    return InlineKeyboardMarkup(inline_keyboard=kb)

def get_posting_menu(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Создать пост", callback_data=f"post_create_{chat_id}")],
        [InlineKeyboardButton(text="📅 Запланированные", callback_data=f"post_list_{chat_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"panel_{chat_id}")]
    ])

def get_posting_repeat_kb(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Нет, 1 раз", callback_data="repeat_0")],
        [InlineKeyboardButton(text="🔄 Каждый час", callback_data="repeat_60")],
        [InlineKeyboardButton(text="🔄 Каждые 24 часа", callback_data="repeat_1440")],
        [InlineKeyboardButton(text="✍️ Свой интервал (мин)", callback_data="repeat_custom")],
        [InlineKeyboardButton(text="🔙 Отмена", callback_data=f"posting_{chat_id}")]
    ])

def get_posting_date_kb(today: str, tomorrow: str, chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"Сегодня ({today})", callback_data=f"date_{today}")],
        [InlineKeyboardButton(text=f"Завтра ({tomorrow})", callback_data=f"date_{tomorrow}")],
        [InlineKeyboardButton(text="✍️ Ввести вручную", callback_data="date_custom")],
        [InlineKeyboardButton(text="🔙 Отмена", callback_data=f"posting_{chat_id}")]
    ])

def get_group_admins_kb(chat_id: int, admins: list, page: int, total_pages: int) -> InlineKeyboardMarkup:
    kb_rows = []
    for a in admins:
        name = (a.username or str(a.user_id))[:20]
        kb_rows.append([InlineKeyboardButton(text=f"❌ {name}", callback_data=f"ga_del_{chat_id}_{a.user_id}")])
    
    kb_rows.append([InlineKeyboardButton(text="➕ Добавить админа", callback_data=f"ga_add_{chat_id}")])
    
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text="⬅️", callback_data=f"ga_page_{chat_id}_{page-1}"))
    nav_row.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton(text="➡️", callback_data=f"ga_page_{chat_id}_{page+1}"))
    kb_rows.append(nav_row)
    
    kb_rows.append([InlineKeyboardButton(text="🔙 Назад", callback_data=f"panel_{chat_id}")])
    
    return InlineKeyboardMarkup(inline_keyboard=kb_rows)

def get_cancel_kb(callback_data: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Отмена", callback_data=callback_data)]
    ])

def get_back_kb(callback_data: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data=callback_data)]
    ])
