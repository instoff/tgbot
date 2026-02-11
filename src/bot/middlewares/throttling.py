from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery
from cachetools import TTLCache
import logging
from config import settings

class ThrottlingMiddleware(BaseMiddleware):
    def __init__(self, limit: float = 0.7):
        self.limit = limit
        self.cache = TTLCache(maxsize=10000, ttl=limit)

    async def __call__(
        self,
        handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: Dict[str, Any]
    ) -> Any:
        
        if not isinstance(event, (Message, CallbackQuery)):
            return await handler(event, data)
            
        user = data.get("event_from_user")
        if not user:
            return await handler(event, data)

        # Bypass throttling for superadmins
        if user.id in settings.ADMIN_IDS:
            return await handler(event, data)
        
        if user.id in self.cache:
            return
            
        self.cache[user.id] = True
        
        return await handler(event, data)
