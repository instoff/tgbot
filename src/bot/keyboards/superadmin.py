from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

def get_superadmin_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="sa_stats")],
        [InlineKeyboardButton(text="👥 Управление доступом", callback_data="sa_access")],
        [InlineKeyboardButton(text="📣 Рассылка", callback_data="sa_broadcast")],
        [InlineKeyboardButton(text="📋 Логи операций", callback_data="sa_logs")],
    ])
