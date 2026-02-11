from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy import select, func, case, union
from database.core import async_session_factory
from database.models import User, Chat, ScheduledPost, BotUser, Channel, TrafficChannel, GroupAdmin, ApprovedMember, TrafficLog
from config import settings
from datetime import datetime

router = Router()

def is_superadmin(user_id: int) -> bool:
    return user_id in settings.ADMIN_IDS

@router.callback_query(F.data == "sa_stats")
async def cb_stats_menu(callback: CallbackQuery):
    if not is_superadmin(callback.from_user.id):
        return await callback.answer("Нет доступа", show_alert=True)
    
    text = (
        "📊 <b>Статистика бота</b>\n\n"
        "Выберите раздел для просмотра детальной информации:"
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👥 Аудитория", callback_data="sa_stats_users"),
         InlineKeyboardButton(text="💬 Группы и Каналы", callback_data="sa_stats_infra")],
        [InlineKeyboardButton(text="📮 Постинг", callback_data="sa_stats_content")],
        [InlineKeyboardButton(text="🔙 В главное меню", callback_data="sa_home")]
    ])
    
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    except:
        await callback.answer()


@router.callback_query(F.data == "sa_stats_users")
async def cb_stats_users(callback: CallbackQuery):
    if not is_superadmin(callback.from_user.id): return
    
    async with async_session_factory() as session:
        total_users = await session.scalar(select(func.count(User.id)))
        total_bot_users = await session.scalar(select(func.count(BotUser.id)))
        total_group_admins = await session.scalar(select(func.count(GroupAdmin.id)))
        total_approved = await session.scalar(select(func.count(func.distinct(ApprovedMember.user_id))))
        
        import pytz
        tz = pytz.timezone(settings.TIMEZONE)
        now_local = datetime.now(tz)

    text = (
        "👥 <b>Статистика: Аудитория</b>\n"
        f"<i>Обновлено: {now_local.strftime('%H:%M:%S')}</i>\n\n"
        f"👤 <b>Запускали бота:</b> <code>{total_users}</code>\n"
        f"✅ <b>Подтвержденных:</b> <code>{total_approved}</code>\n\n"
        
        f"👑 <b>Владельцев:</b> <code>{total_bot_users}</code>\n"
        f"🛡 <b>Админов групп:</b> <code>{total_group_admins}</code>"
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="sa_stats_users")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="sa_stats")]
    ])
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    except:
        await callback.answer()


@router.callback_query(F.data == "sa_stats_infra")
async def cb_stats_infra(callback: CallbackQuery):
    if not is_superadmin(callback.from_user.id): return
    
    async with async_session_factory() as session:
        total_groups = await session.scalar(select(func.count(Chat.id)))
        total_traffic_channels = await session.scalar(select(func.count(TrafficChannel.id)))
        
        active_groups = await session.scalar(
            select(func.count(Chat.id))
            .where(select(TrafficChannel.id).where(TrafficChannel.chat_id == Chat.id).exists())
        )

    text = (
        "💬 <b>Статистика: Инфраструктура</b>\n\n"
        f"🏰 <b>Групп подключено:</b> <code>{total_groups}</code>\n"
        f"🟢 <b>Из них активных:</b> <code>{active_groups}</code>\n"
        "<i>(Активные — группы с настроенными каналами)</i>\n\n"
        
        f"📢 <b>Каналов-доноров:</b> <code>{total_traffic_channels}</code>"
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="sa_stats_infra")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="sa_stats")]
    ])
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    except:
        await callback.answer()


@router.callback_query(F.data == "sa_stats_content")
async def cb_stats_content(callback: CallbackQuery):
    if not is_superadmin(callback.from_user.id): return
    
    async with async_session_factory() as session:
        total_posts = await session.scalar(select(func.count(ScheduledPost.id)))
        
        pending = await session.scalar(select(func.count(ScheduledPost.id)).where(ScheduledPost.is_sent == False))
        sent = await session.scalar(select(func.count(ScheduledPost.id)).where(ScheduledPost.is_sent == True))
        
        text_posts = await session.scalar(select(func.count(ScheduledPost.id)).where(ScheduledPost.media_type == 'text'))
        photo_posts = await session.scalar(select(func.count(ScheduledPost.id)).where(ScheduledPost.media_type == 'photo'))
        video_posts = await session.scalar(select(func.count(ScheduledPost.id)).where(ScheduledPost.media_type == 'video'))

    text = (
        "📮 <b>Статистика: Контент</b>\n\n"
        f"📝 <b>Всего постов:</b> <code>{total_posts}</code>\n"
        f"⏳ <b>В очереди:</b> <code>{pending}</code>\n"
        f"✅ <b>Отправлено:</b> <code>{sent}</code>\n\n"
        
        "<b>По типам:</b>\n"
        f"📄 Текст: {text_posts}\n"
        f"🖼 Фото: {photo_posts}\n"
        f"📹 Видео: {video_posts}"
    )
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="sa_stats_content")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="sa_stats")]
    ])
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    except:
        await callback.answer()
