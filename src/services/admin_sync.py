import logging
import asyncio
from aiogram import Bot
from sqlalchemy import select, delete
from database.core import async_session_factory
from database.models import GroupAdmin, Chat, ApprovedMember, TrafficChannel
from bot.utils.logger import log_admin_action
from services.cleanup import cleanup_chat_data

async def sync_group_admins(bot: Bot):
    # logging.info("Синхронизация админов...")
    
    async with async_session_factory() as session:
        result = await session.execute(select(Chat))
        chats = result.scalars().all()
        
        for chat in chats:
            try:
                bot_member = await bot.get_chat_member(chat.id, bot.id)
                if bot_member.status in ["kicked", "left"]:
                    # logging.warning(f"Бот был удален из чата {chat.title} ({chat.id}). Очистка.")
                    await log_admin_action(
                        user_id=bot.id,
                        action="bot_kicked_auto",
                        target_chat_id=chat.id,
                        details=f"Статус: {bot_member.status}",
                        session=session
                    )
                    await cleanup_chat_data(session, chat.id)
                    continue
            except Exception as e:
                # Обработка "chat not found"
                if "chat not found" in str(e).lower():
                    # logging.warning(f"Чат {chat.id} не найден (удален). Очистка БД.")
                    await cleanup_chat_data(session, chat.id)
                else:
                    logging.error(f"Не удалось проверить статус бота в чате {chat.id}: {e}")
                continue

            if chat.owner_id:
                try:
                    owner_member = await bot.get_chat_member(chat.id, chat.owner_id)
                    if owner_member.status not in ["administrator", "creator"]:
                        # logging.warning(f"Владелец {chat.owner_id} больше не является администратором в {chat.title} ({chat.id}). Бот покидает чат.")
                        await log_admin_action(
                            user_id=bot.id,
                            action="owner_demoted_bot_left",
                            target_chat_id=chat.id,
                            target_user_id=chat.owner_id,
                            details=f"Статус владельца: {owner_member.status}",
                            session=session
                        )
                        await cleanup_and_leave(session, chat.id, bot)
                        continue
                except Exception as e:
                    if "chat not found" in str(e).lower():
                        await cleanup_chat_data(session, chat.id)
                    else:
                        logging.error(f"Не удалось проверить статус владельца в чате {chat.id}: {e}")

        result = await session.execute(select(GroupAdmin))
        admins = result.scalars().all()
        
        for admin in admins:
            try:
                member = await bot.get_chat_member(admin.chat_id, admin.user_id)
                if member.status not in ["administrator", "creator"]:
                    # logging.warning(f"Админ {admin.user_id} больше не является администратором в {admin.chat_id}. Отзыв.")
                    await log_admin_action(
                        user_id=bot.id,
                        action="admin_revoked_auto",
                        target_chat_id=admin.chat_id,
                        target_user_id=admin.user_id,
                        details=f"Статус админа: {member.status}",
                        session=session
                    )
                    await session.delete(admin)
            except Exception as e:
                 if "chat not found" in str(e).lower():
                     pass
                 else:
                     logging.error(f"Не удалось проверить статус админа в чате {admin.chat_id}: {e}")

        await session.commit()
    # logging.info("Синхронизация админов завершена.")


async def cleanup_and_leave(session, chat_id: int, bot: Bot):
    await cleanup_chat_data(session, chat_id)
    try:
        await bot.leave_chat(chat_id)
    except Exception:
        pass



