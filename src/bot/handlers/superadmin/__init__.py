from aiogram import Router
from bot.handlers.superadmin import panel, access, stats, broadcast, logs

router = Router()
router.include_router(panel.router)
router.include_router(access.router)
router.include_router(stats.router)
router.include_router(broadcast.router)
router.include_router(logs.router)
