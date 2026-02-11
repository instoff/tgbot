from typing import Any, Callable, Dict, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, TelegramObject
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import select
from database.core import async_session_factory
from database.models import User
import logging

class UserRegisterMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        user = None
        if isinstance(event, Message):
            user = event.from_user
        elif isinstance(event, CallbackQuery):
            user = event.from_user
        
        if user and not user.is_bot:
            async with async_session_factory() as session:
                try:
                    stmt = insert(User).values(
                        id=user.id,
                        username=user.username,
                        full_name=user.full_name
                    ).on_conflict_do_update(
                        index_elements=["id"],
                        set_={
                            "username": user.username,
                            "full_name": user.full_name
                        }
                    )
                    await session.execute(stmt)
                    await session.commit()
                except Exception as e:
                    logging.error(f"Failed to register user {user.id}: {e}")
        
        return await handler(event, data)
