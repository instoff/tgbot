from aiogram import Dispatcher
from bot.handlers import user, service, groups, admin, verification, chat_member
from bot.handlers import superadmin
from bot.middlewares.subscription import SubscriptionMiddleware
from bot.middlewares.throttling import ThrottlingMiddleware

from bot.middlewares.user_register import UserRegisterMiddleware
from bot.middlewares.album import AlbumMiddleware

def setup_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    
    # Сначала вешаем мидлвари (порядок важен!)
    # 0. Альбомы (собираем группу сообщений в одно)
    dp.message.middleware(AlbumMiddleware())
    
    # 0.1. Регистратор юзеров (чтобы статистика была верной и можно было добавлять админов по тегу)
    dp.message.middleware(UserRegisterMiddleware())
    dp.callback_query.middleware(UserRegisterMiddleware())
    
    # 1. Антиспам и троттлинг (чтобы не дудосили)
    dp.message.middleware(ThrottlingMiddleware(limit=0.7))
    dp.callback_query.middleware(ThrottlingMiddleware(limit=0.7))
    
    # 2. Проверка подписки (самое важное, не пускает без подписки)
    dp.message.middleware(SubscriptionMiddleware())
    
    # Подключаем роутеры (обработчики команд)
    dp.include_router(superadmin.router)  # Управление админами
    dp.include_router(chat_member.router) # Бот зашел/вышел из чата
    dp.include_router(service.router)     # Сервисные штуки
    dp.include_router(admin.router)       # Настройки трафика в группах
    dp.include_router(groups.router)      # Логика внутри групп
    dp.include_router(verification.router) # Капча и проверки
    dp.include_router(user.router)        # Обычные юзерские команды

    return dp

