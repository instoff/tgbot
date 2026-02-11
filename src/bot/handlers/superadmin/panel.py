from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from config import settings

router = Router()

from bot.keyboards.superadmin import get_superadmin_menu


from bot.filters.role import IsSuperAdmin
from bot.lexicon.ru import RU_LEXICON

@router.message(Command("admin"), F.chat.type == "private", IsSuperAdmin())
async def cmd_superadmin(message: Message):

    
    await message.answer(
        RU_LEXICON["superadmin_panel"],
        parse_mode="HTML",
        reply_markup=get_superadmin_menu()
    )


@router.callback_query(F.data == "sa_home", IsSuperAdmin())
async def cb_superadmin_home(callback: CallbackQuery):
    
    await callback.message.edit_text(
        RU_LEXICON["superadmin_panel"],
        parse_mode="HTML",
        reply_markup=get_superadmin_menu()
    )