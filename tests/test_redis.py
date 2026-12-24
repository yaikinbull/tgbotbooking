import asyncio
import os
from uuid import uuid4

import pytest
from aiogram.fsm.storage.base import StorageKey

from bot.__main__ import dispatcher
from bot.middleware import RateLimit
from config import Settings


def test_redis_dialog_restart_and_limit(monkeypatch):
    url = os.getenv("TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TEST_REDIS_URL to run Redis integration")
    settings = Settings(_env_file=None, _secrets_dir=None, bot_token="123456:offline",
                        redis_url=url, use_mock_sheets=True)
    key = StorageKey(bot_id=uuid4().int >> 70, chat_id=77, user_id=77)

    async def scenario():
        first = dispatcher(settings).storage
        await first.set_state(key, "Form:day")
        await first.set_data(key, {"service_id": "cut"})
        await first.close()
        second = dispatcher(settings).storage
        try:
            assert await second.get_state(key) == "Form:day"
            assert await second.get_data(key) == {"service_id": "cut"}
            limiter = RateLimit(second.redis, 1)
            assert await limiter.allowed(key.bot_id, 77)
            assert not await limiter.allowed(key.bot_id, 77)
            assert await limiter.allowed(key.bot_id, 78)
        finally:
            await second.set_data(key, {})
            await second.set_state(key, None)
            await second.close()

    asyncio.run(scenario())
