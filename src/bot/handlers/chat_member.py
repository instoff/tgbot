from aiogram import Router, F, Bot
from aiogram.types import ChatMemberUpdated
from aiogram.filters import ChatMemberUpdatedFilter, KICKED, LEFT, RESTRICTED, MEMBER, ADMINISTRATOR, CREATOR
from sqlalchemy import select, delete
from database.core import async_session_factory
from database.models import ApprovedMember, GroupAdmin, Chat, BotUser, TrafficChannel
from services.cleanup import cleanup_chat_data
import logging
from bot.utils.logger import log_admin_action

router = Router()


@router.chat_member(ChatMemberUpdatedFilter(member_status_changed=KICKED | LEFT))
async def on_user_left(event: ChatMemberUpdated):
    if event.chat.type not in ["group", "supergroup"]:
        return
        
    user_id = event.new_chat_member.user.id
    chat_id = event.chat.id
    
    async with async_session_factory() as session:
        await session.execute(
            delete(ApprovedMember)
            .where(ApprovedMember.chat_id == chat_id, ApprovedMember.user_id == user_id)
        )
        
        result = await session.execute(
            delete(GroupAdmin)
            .where(GroupAdmin.chat_id == chat_id, GroupAdmin.user_id == user_id)
            .returning(GroupAdmin.id)
        )
        deleted_admin = result.scalar_one_or_none()
        
        if deleted_admin:
            # logging.info(f"Автоматически отозвано право админа у пользователя {user_id} в чате {chat_id} (покинул)")
            
            await log_admin_action(
                user_id=bot.id,
                action="admin_revoked_auto",
                target_chat_id=chat_id,
                target_user_id=user_id,
                details="Пользователь покинул группу",
                session=session
            )
        
        await session.commit()


@router.chat_member(ChatMemberUpdatedFilter(member_status_changed=ADMINISTRATOR >> MEMBER))
async def on_admin_demoted(event: ChatMemberUpdated, bot: Bot):
    if event.chat.type not in ["group", "supergroup"]:
        return
    
    user_id = event.new_chat_member.user.id
    chat_id = event.chat.id
    
    async with async_session_factory() as session:
        chat = await session.get(Chat, chat_id)
        
        if chat and chat.owner_id == user_id:
            # logging.info(f"Владелец {user_id} разжалован в чате {chat_id}. Бот покидает и очищает данные.")
            
            await log_admin_action(
                user_id=bot.id,
                action="owner_demoted_bot_left",
                target_chat_id=chat_id,
                target_user_id=user_id,
                details="Создатель/Админ разжалован до участника",
                session=session
            )
            await cleanup_and_leave(session, chat_id, bot)
            return
        
        result = await session.execute(
            delete(GroupAdmin)
            .where(GroupAdmin.chat_id == chat_id, GroupAdmin.user_id == user_id)
            .returning(GroupAdmin.id)
        )
        deleted = result.scalar_one_or_none()
        if deleted:
            # logging.info(f"Автоматически отозвано право админа у пользователя {user_id} в чате {chat_id} (разжалован)")
            
            await log_admin_action(
                user_id=bot.id,
                action="admin_revoked_auto",
                target_chat_id=chat_id,
                target_user_id=user_id,
                details="Разжалован из админов",
                session=session
            )
        await session.commit()


@router.my_chat_member()
async def on_bot_status_changed(event: ChatMemberUpdated, bot: Bot):
    if event.chat.type not in ["group", "supergroup"]:
        return
    
    new_status = event.new_chat_member.status
    old_status = event.old_chat_member.status
    chat_id = event.chat.id
    
    if new_status in ["kicked", "left"]:
        # logging.info(f"Бот был удален/покинул чат {chat_id}. Очистка данных.")
        async with async_session_factory() as session:
            await log_admin_action(
                user_id=bot.id,
                action="bot_kicked_auto",
                target_chat_id=chat_id,
                details=f"Статус бота: {new_status}",
                session=session
            )
            await cleanup_chat_data(session, chat_id)
            await session.commit()
        return
    
    if old_status == "administrator" and new_status == "member":
        # logging.info(f"Бот был разжалован до участника в чате {chat_id}. Покидает и очищает данные.")
        async with async_session_factory() as session:
            await cleanup_and_leave(session, chat_id, bot)





async def cleanup_and_leave(session, chat_id: int, bot: Bot):
    await cleanup_chat_data(session, chat_id)
    await session.commit()
    
    try:
        await bot.leave_chat(chat_id)
        # logging.info(f"Бот покинул чат {chat_id}")
    except Exception as e:
        logging.warning(f"Не удалось покинуть чат {chat_id}: {e}")
