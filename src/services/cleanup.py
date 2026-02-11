from sqlalchemy import delete
from database.models import Chat, ApprovedMember, GroupAdmin, TrafficChannel, ScheduledPost

async def cleanup_chat_data(session, chat_id: int):

    await session.execute(delete(ApprovedMember).where(ApprovedMember.chat_id == chat_id))
    await session.execute(delete(GroupAdmin).where(GroupAdmin.chat_id == chat_id))
    await session.execute(delete(TrafficChannel).where(TrafficChannel.chat_id == chat_id))
    await session.execute(delete(ScheduledPost).where(ScheduledPost.chat_id == chat_id))
    
    chat = await session.get(Chat, chat_id)
    if chat:
        await session.delete(chat)
    