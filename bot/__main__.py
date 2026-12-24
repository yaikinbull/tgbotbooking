import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.fsm.storage.memory import SimpleEventIsolation

from aiogram.fsm.storage.redis import RedisStorage, DefaultKeyBuilder
from bot.handlers import router
from bot.middleware import RateLimit, CleanPrivateInput
from bot.icons import retry_without_icons
from services.reminders import Reminders
from database.postgres import PostgresBookings
from config import Settings
from services.factory import booking_service


def dispatcher(settings=None) -> Dispatcher:
    storage = None
    if settings and settings.redis_url:
        storage = RedisStorage.from_url(
            settings.redis_url.get_secret_value(), key_builder=DefaultKeyBuilder(with_bot_id=True, with_destiny=True),
            state_ttl=86400, data_ttl=86400,
        )
    dp = Dispatcher(storage=storage, events_isolation=(
        storage.create_isolation(lock_kwargs={"timeout": 120}) if storage else SimpleEventIsolation()
    ))
    limiter = RateLimit(storage.redis if storage else None, settings.rate_limit if settings else 15)
    if not settings or settings.auto_delete_input:
        dp.message.outer_middleware(CleanPrivateInput())
    dp.message.outer_middleware(limiter)
    dp.callback_query.outer_middleware(limiter)
    dp.include_router(router())
    return dp


async def main():
    settings = Settings()
    sheets = booking_service(settings)
    logging.info("Услуг: %d", len(sheets.services()))
    session = AiohttpSession()
    session.middleware(retry_without_icons)
    if proxy := os.getenv("HTTPS_PROXY") or os.getenv("https_proxy"):
        client = await session.create_session()
        client._default_proxy = proxy
    # aiogram 3 uses its own certifi context, even when SSL_CERT_FILE is set.
    if ca_file := os.getenv("SSL_CERT_FILE"):
        session._connector_init["ssl"].load_verify_locations(cafile=ca_file)
    async with Bot(settings.bot_token.get_secret_value(), session=session) as bot:
        dp = dispatcher(settings)
        if settings.redis_url:
            await dp.storage.redis.ping()
        worker = None
        if settings.reminders_enabled:
            if not isinstance(sheets, PostgresBookings):
                raise ValueError("Для напоминаний требуется PostgreSQL")
            worker = asyncio.create_task(Reminders(sheets.engine, sheets.zone).run(bot))
        try:
            await dp.start_polling(bot, sheets=sheets, settings=settings, close_bot_session=False)
        finally:
            if worker:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
