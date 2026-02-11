from sqlalchemy import String, Integer, BigInteger, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime
from database.core import Base

class User(Base):
    __tablename__ = "users"
    
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # User ID
    username: Mapped[str] = mapped_column(String, nullable=True)
    full_name: Mapped[str] = mapped_column(String, nullable=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Channel(Base):
    __tablename__ = "channels"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Channel ID
    title: Mapped[str] = mapped_column(String)
    invite_link: Mapped[str] = mapped_column(String)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

class ScheduledPost(Base):
    __tablename__ = "scheduled_posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=True) # Target chat
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=True) # Admin ID
    content_text: Mapped[str] = mapped_column(Text, nullable=True)
    media_file_id: Mapped[str] = mapped_column(String, nullable=True)
    media_type: Mapped[str] = mapped_column(String, nullable=True)  # photo, video
    scheduled_time: Mapped[datetime] = mapped_column(DateTime)
    repeat_interval: Mapped[int] = mapped_column(Integer, default=0) # в минутах
    is_sent: Mapped[bool] = mapped_column(Boolean, default=False)

class Chat(Base):
    __tablename__ = "chats"
    
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=True)
    owner_id: Mapped[int] = mapped_column(BigInteger, nullable=True, index=True)  # Кто активировал /execute
    delete_service_msg_delay: Mapped[int] = mapped_column(Integer, default=0)
    is_service_msg_cleanup_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    
    traffic_channels: Mapped[list["TrafficChannel"]] = relationship(back_populates="chat", cascade="all, delete-orphan", lazy="selectin")
    traffic_warning_text: Mapped[str] = mapped_column(Text, nullable=True)
    traffic_warning_delete_delay: Mapped[int] = mapped_column(Integer, default=0) # 0 = не удалятьь
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class TrafficChannel(Base):
    __tablename__ = "traffic_channels"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("chats.id"))
    channel_id: Mapped[int] = mapped_column(BigInteger) # Канал, на который надо подписаться
    channel_title: Mapped[str] = mapped_column(String, nullable=True) # Кешируем название
    channel_url: Mapped[str] = mapped_column(String, nullable=True) # Кешируем ссылку
    
    chat: Mapped["Chat"] = relationship(back_populates="traffic_channels")
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class ApprovedMember(Base):
    # Таблица для старичков(кто выполнил подписку)
    __tablename__ = "approved_members"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("chats.id"), index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    approved_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_active_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class BotSettings(Base):
    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_message_delete_delay: Mapped[int] = mapped_column(Integer, default=0)


class BotUser(Base):
    __tablename__ = "bot_users"
    
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # user_id
    username: Mapped[str] = mapped_column(String, nullable=True)
    full_name: Mapped[str] = mapped_column(String, nullable=True)
    granted_by: Mapped[int] = mapped_column(BigInteger)  # Суперадмин который выдал
    granted_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class GroupAdmin(Base):
    __tablename__ = "group_admins"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("chats.id"), index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    username: Mapped[str] = mapped_column(String, nullable=True)
    granted_by: Mapped[int] = mapped_column(BigInteger)  # Владелец который выдал
    granted_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AdminLog(Base):
    __tablename__ = "admin_logs"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)  # Кто совершил действие
    action: Mapped[str] = mapped_column(String(100))  # н.п. "add_channel", "grant_access"
    target_chat_id: Mapped[int] = mapped_column(BigInteger, nullable=True)
    target_user_id: Mapped[int] = mapped_column(BigInteger, nullable=True)
    details: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class TrafficLog(Base):
    __tablename__ = "traffic_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    action: Mapped[str] = mapped_column(String(50))  # "approved", "rejected"
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
