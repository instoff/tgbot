from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

ITEMS_PER_PAGE = 5



def get_groups_pagination_kb(chats, page: int, total_pages: int):
    kb = []
    
    row = []
    for chat in chats:
        title = chat.title or str(chat.id)
        if len(title) > 15: 
            title = title[:12] + "..."
        row.append(InlineKeyboardButton(text=title, callback_data=f"panel_{chat.id}"))
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text="⬅️", callback_data=f"groups_page_{page-1}"))
    
    nav_row.append(InlineKeyboardButton(text=f"{page+1}/{max(1, total_pages)}", callback_data="noop"))
    
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton(text="➡️", callback_data=f"groups_page_{page+1}"))
    
    kb.append(nav_row)
    kb.append([InlineKeyboardButton(text="🏠 На главную", callback_data="admin_home")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def get_control_panel_kb(chat_id: int, is_owner: bool = False):
    buttons = [
        [InlineKeyboardButton(text="🚫 Удаление сообщений", callback_data=f"svc_msgs_{chat_id}")],
        [InlineKeyboardButton(text="♻️ Перелив трафика", callback_data=f"traffic_{chat_id}")],
        [InlineKeyboardButton(text="📝 Автопостинг", callback_data=f"posting_{chat_id}")],
    ]
    if is_owner:
        buttons.append([InlineKeyboardButton(text="👤 Настройка админов", callback_data=f"admins_{chat_id}")])
    buttons.append([InlineKeyboardButton(text="🔙 К списку групп", callback_data="groups_page_0")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_service_msgs_kb(chat_id: int, is_enabled: bool, delay: int):
    status_text = "✅ Включено" if is_enabled else "❌ Выключено"
    toggle_cb = f"svc_toggle_{chat_id}_{int(not is_enabled)}"
    
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"Статус: {status_text}", callback_data=toggle_cb)],
        [InlineKeyboardButton(text=f"⏱ Таймер: {delay} сек", callback_data=f"svc_timer_{chat_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"panel_{chat_id}")]
    ])

def get_service_msgs_timer_kb(chat_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="0 сек (Сразу)", callback_data=f"set_delay_{chat_id}_0")],
        [InlineKeyboardButton(text="15 сек", callback_data=f"set_delay_{chat_id}_15")],
        [InlineKeyboardButton(text="30 сек", callback_data=f"set_delay_{chat_id}_30")],
        [InlineKeyboardButton(text="60 сек", callback_data=f"set_delay_{chat_id}_60")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"svc_msgs_{chat_id}")]
    ])
