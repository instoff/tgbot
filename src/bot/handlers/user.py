from aiogram import Router, F
from aiogram.filters import CommandStart, CommandObject
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession
from database.models import User
from database.core import async_session_factory
from services.traffic_service import get_traffic_settings, check_user_subscriptions, generate_warning_message, warning_msg_cache, clear_user_subscription_cache
from bot.filters.role import IsBotOwner
from bot.keyboards.user import get_welcome_kb
from bot.lexicon.ru import RU_LEXICON

router = Router()

async def register_user(user_obj):
    # Регистрируем юзера в БД, если его еще нет
    async with async_session_factory() as session:
        user = await session.get(User, user_obj.id)
        if user:
            # Если уже есть - обновляем данные (вдруг ник сменил)
            user.username = user_obj.username
            user.full_name = user_obj.full_name
        else:
            # Если новый - создаем
            user = User(
                id=user_obj.id,
                username=user_obj.username,
                full_name=user_obj.full_name
            )
            session.add(user)
        await session.commit()

@router.message(CommandStart(deep_link=True), F.chat.type == "private")
async def cmd_start_deep_link(message: Message, command: CommandObject):
    args = command.args
    
    if args.startswith("claim_"):
        try:
            chat_id = int(args.replace("claim_", ""))
            user_id = message.from_user.id
            
            # Проверяем, что юзер реально админ в этой группе
            try:
                member = await message.bot.get_chat_member(chat_id, user_id)
                if member.status not in ["administrator", "creator"]:
                    await message.answer(RU_LEXICON["user_must_be_admin"])
                    return
            except Exception:
                await message.answer(RU_LEXICON["error_generic"])
                return
            
            # Проверка на владельца бота (чтобы левые люди не клеймили группы)
            from bot.utils.access import is_owner
            if not await is_owner(user_id):
                await message.answer(RU_LEXICON["access_denied"])
                return
            
            async with async_session_factory() as session:
                from database.models import Chat
                chat = await session.get(Chat, chat_id)
                if not chat:
                    await message.answer(RU_LEXICON["group_not_found"])
                    return
                
                # Если у группы уже есть владелец - не даем перехватить
                if chat.owner_id:
                    await message.answer(RU_LEXICON["group_owned"])
                    return
                
                # Назначаем владельца
                chat.owner_id = user_id
                await session.commit()
                
                await message.answer(RU_LEXICON["now_owner"].format(title=chat.title))
            return
        except Exception:
            await message.answer(RU_LEXICON["error_generic"])
            return
    
    if args.startswith("verify_"):
        try:
            payload = args.replace("verify_", "")
            parts = payload.rsplit("_", 1)
            target_chat_id = int(parts[0])
            group_message_id = int(parts[1]) if len(parts) > 1 else None
            user_id = message.from_user.id
            
            if group_message_id:
                try:
                    await message.bot.delete_message(chat_id=target_chat_id, message_id=group_message_id)
                except Exception:
                    pass
            
            clear_user_subscription_cache(user_id)

            async with async_session_factory() as session:
                settings = await get_traffic_settings(session, target_chat_id)
                
            channels = settings['channels']
            if not channels:
                await message.answer(RU_LEXICON["no_subs_needed"])
                return

            missing_channels = await check_user_subscriptions(message.bot, async_session_factory, target_chat_id, user_id, channels)
            
            async with async_session_factory() as session:
                 missing_channels = await check_user_subscriptions(message.bot, session, target_chat_id, user_id, channels)
            
            if not missing_channels:
                prev_msg_id = warning_msg_cache.get((target_chat_id, user_id))
                if prev_msg_id:
                    try:
                        await message.bot.delete_message(chat_id=target_chat_id, message_id=prev_msg_id)
                        del warning_msg_cache[(target_chat_id, user_id)]
                    except: pass

                sent_msg = await message.answer(RU_LEXICON["sub_check_success"])
                
                delete_delay = settings.get('delete_delay', 0)
                if delete_delay > 0:
                    async def delete_success_msg(chat_id, msg_id, delay):
                        await asyncio.sleep(delay)
                        try:
                            await message.bot.delete_message(chat_id=chat_id, message_id=msg_id)
                        except: pass
                    import asyncio
                    asyncio.create_task(delete_success_msg(message.chat.id, sent_msg.message_id, delete_delay))
                
                return
                
            text, parse_mode, kb = generate_warning_message(
                chat_id=target_chat_id,
                chat_title=settings.get('chat_title') or "Группе",
                warning_text=settings.get('user_warning'),
                missing_channels=missing_channels,
                user_id=user_id
            )
            
            prev_msg_id = warning_msg_cache.get((target_chat_id, user_id))
            if prev_msg_id:
                try:
                   await message.bot.delete_message(chat_id=target_chat_id, message_id=prev_msg_id)
                except: pass

            sent = await message.answer(text, reply_markup=kb, parse_mode=parse_mode)
            warning_msg_cache[(target_chat_id, user_id)] = sent.message_id
            return

        except Exception:
            await message.answer(RU_LEXICON["sub_check_error"])
            return

@router.message(CommandStart(), F.chat.type == "private", IsBotOwner())
async def cmd_start_owner(message: Message):
    await register_user(message.from_user)
    
    bot_info = await message.bot.get_me()
    text = RU_LEXICON["welcome_owner"]
    await message.answer(text, reply_markup=get_welcome_kb(bot_info.username))

@router.message(CommandStart(), F.chat.type == "private")
async def cmd_start_default(message: Message):
    await register_user(message.from_user)
    
    from bot.utils.access import is_owner
    if not await is_owner(message.from_user.id):
        return

    await message.answer(RU_LEXICON["welcome_user"].format(name=message.from_user.full_name))

@router.message()
async def echo_handler(message: Message):
    if message.chat.type != "private":
        return

    from bot.utils.access import is_owner
    if not await is_owner(message.from_user.id):
        return

    await message.answer(RU_LEXICON["unknown_command"])
