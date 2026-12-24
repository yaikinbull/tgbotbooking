import logging

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message

from bot.cards import BOOK, HOME, MINE, render


class PrivateChatMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        message = event.message if isinstance(event, CallbackQuery) else event
        if not isinstance(message, Message) or message.chat.type != "private":
            if isinstance(event, CallbackQuery):
                await event.answer()
            return
        try:
            return await handler(event, data)
        except Exception as exc:
            # API errors can include credentials, spreadsheet rows or personal data.
            logging.error("Ошибка обработки запроса: %s", type(exc).__name__)
            if isinstance(event, CallbackQuery) and (event.data or "").startswith("ui:"):
                await render(data["bot"], event.from_user.id, data["state"], "error",
                             "Проверьте записи перед повторной попыткой.", [[MINE], [BOOK, HOME]])
                return
            await message.answer(
                "Не удалось выполнить запрос. Проверьте /my перед повторной записью. "
                "Начать заново — /start."
            )


class RateLimit(BaseMiddleware):
    """Fixed ten-second window per Telegram user, shared by messages and callbacks."""
    def __init__(self, redis=None, limit=15):
        self.redis = redis
        self.limit = limit
        self.window = None
        self.counts = {}

    async def allowed(self, bot_id, user_id):
        import time

        window = int(time.time()) // 10
        if self.redis is not None:
            async with self.redis.pipeline(transaction=True) as pipe:
                key = f"rate:{bot_id}:{user_id}:{window}"
                count, _ = await pipe.incr(key).expire(key, 20).execute()
        else:
            if self.window != window:
                self.window = window
                self.counts.clear()
            key = (bot_id, user_id)
            count = self.counts[key] = self.counts.get(key, 0) + 1
        return count <= self.limit

    async def __call__(self, handler, event, data):
        if event.from_user and await self.allowed(data["bot"].id, event.from_user.id):
            return await handler(event, data)
        if isinstance(event, CallbackQuery):
            await event.answer()


class CleanPrivateInput(BaseMiddleware):
    """Delete only the newly received user message, never a callback's bot card."""
    async def __call__(self, handler, event, data):
        try:
            return await handler(event, data)
        finally:
            if (isinstance(event, Message) and event.chat.type == "private"
                    and event.from_user and not event.from_user.is_bot
                    and event.from_user.id == event.chat.id
                    and not (event.text or "").startswith("/admin")):
                try:
                    await event.delete()
                except TelegramAPIError as exc:
                    logging.warning("Не удалось удалить сообщение: %s", type(exc).__name__)
