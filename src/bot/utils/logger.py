
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from database.models import AdminLog
from database.core import async_session_factory

async def log_admin_action(
    user_id: int,
    action: str,
    target_chat_id: int = None,
    target_user_id: int = None,
    details: str = None,
    session: AsyncSession = None
):
    should_close = False
    if not session:
        session = async_session_factory()
        should_close = True
        
    try:
        log_entry = AdminLog(
            user_id=user_id,
            action=action,
            target_chat_id=target_chat_id,
            target_user_id=target_user_id,
            details=details,
            created_at=datetime.utcnow()
        )
        session.add(log_entry)
        
        if should_close:
            await session.commit()
            
    except Exception as e:
        import logging
        logging.error(f"Failed to log admin action: {e}")
    finally:
        if should_close:
            await session.close()
