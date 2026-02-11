from config import settings
from database.core import async_session_factory
from database.models import BotUser, GroupAdmin


def is_superadmin(user_id: int) -> bool:
    return user_id in settings.ADMIN_IDS


async def is_owner(user_id: int) -> bool:
    if is_superadmin(user_id):
        return True
    
    async with async_session_factory() as session:
        from sqlalchemy import select
        
        bot_user = await session.get(BotUser, user_id)
        if bot_user is not None:
            return True
        
        result = await session.execute(
            select(GroupAdmin).where(GroupAdmin.user_id == user_id).limit(1)
        )
        return result.scalar_one_or_none() is not None


async def is_group_admin(user_id: int, chat_id: int) -> bool:
    if await is_owner(user_id):
        return True
    
    async with async_session_factory() as session:
        from sqlalchemy import select
        result = await session.execute(
            select(GroupAdmin).where(
                GroupAdmin.chat_id == chat_id,
                GroupAdmin.user_id == user_id
            )
        )
        return result.scalar_one_or_none() is not None
