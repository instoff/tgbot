from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from bot.lexicon.ru import RU_LEXICON

def get_welcome_kb(bot_username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить группу", url=f"https://t.me/{bot_username}?startgroup=true")],
        [InlineKeyboardButton(text="⚙️ Настроить группу", callback_data="groups_page_0")]
    ])

def get_verification_kb(missing_channels: list, chat_id: int, user_id: int) -> InlineKeyboardMarkup:
    kb = []
    for ch in missing_channels:
        url = ch.get('url')
        if not url:
            url = "https://t.me/"
        elif not url.startswith(('http://', 'https://')):
            url = f"https://t.me/{url}"
            
        title = ch.get('title') or "Канал"
        kb.append([InlineKeyboardButton(text=f"Подписаться на {title}", url=url)])
    
    kb.append([InlineKeyboardButton(text="✅ Проверить подписку", callback_data=f"check_sub_{user_id}_{chat_id}")])
    return InlineKeyboardMarkup(inline_keyboard=kb)
