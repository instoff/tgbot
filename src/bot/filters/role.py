from aiogram.filters import BaseFilter
from aiogram.types import Message, CallbackQuery
from config import settings
from database.core import async_session_factory
from database.models import BotUser, GroupAdmin
from sqlalchemy import select

class IsSuperAdmin(BaseFilter):
    async def __call__(self, obj: Message | CallbackQuery) -> bool:
        user_id = obj.from_user.id
        return user_id in settings.ADMIN_IDS

class IsBotOwner(BaseFilter):
    async def __call__(self, obj: Message | CallbackQuery) -> bool:
        user_id = obj.from_user.id
        if user_id in settings.ADMIN_IDS:
            return True
        
        async with async_session_factory() as session:
            bot_user = await session.get(BotUser, user_id)
            if bot_user:
                return True
            
            result = await session.execute(
                select(GroupAdmin).where(GroupAdmin.user_id == user_id).limit(1)
            )
            return result.scalar_one_or_none() is not None
