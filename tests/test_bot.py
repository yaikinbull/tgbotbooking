import asyncio
from unittest.mock import AsyncMock

from aiogram import Bot
from aiogram.methods import DeleteMessage, AnswerCallbackQuery, SendPhoto, EditMessageMedia, EditMessageCaption
from aiogram.types import Message, Update

from bot.__main__ import dispatcher
from config import Settings
from services.sheets import Sheets


def test_dialog(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setitem(Settings.model_config, "secrets_dir", None)
    settings = Settings(bot_token="123456:offline", admin_chat_id=99,
                        use_mock_sheets=True, timezone="UTC", rate_limit=100, redis_url=None, _env_file=None)
    sheets = Sheets.from_settings(settings)
    bot = Bot(settings.bot_token.get_secret_value())
    dp = dispatcher(settings)
    messages = {}
    edits = []
    deleted = []

    async def telegram(bot, method, **kwargs):
        if isinstance(method, DeleteMessage):
            deleted.append(method.message_id)
            return True
        if isinstance(method, AnswerCallbackQuery):
            return True
        if isinstance(method, (SendPhoto, EditMessageMedia, EditMessageCaption)):
            if edits:
                assert isinstance(method, (EditMessageMedia, EditMessageCaption))
                assert method.message_id == 10
            else:
                assert isinstance(method, SendPhoto)
            assert all(btn.icon_custom_emoji_id for row in method.reply_markup.inline_keyboard for btn in row)
            edits.append(method)
            media = method.media if isinstance(method, EditMessageMedia) else method
            body = media.caption
            if not isinstance(method, EditMessageCaption):
                file = getattr(media, "media", None) or media.photo
                if hasattr(file, "path"):
                    assert file.path.is_file()
        else:
            body = method.text
        msg = Message.model_validate(dict(
            message_id=10, date=1700000000, chat=dict(id=method.chat_id, type="private"),
            text=body, reply_markup=method.reply_markup,
        ), context={"bot": bot})
        messages[method.chat_id] = msg
        return msg

    bot.session.make_request = AsyncMock(side_effect=telegram)

    async def send(user, command=None, button=0, previous=None):
        sender = dict(id=user, first_name="Test", is_bot=False)
        if command:
            payload = dict(message=dict(
                message_id=1, date=1700000000, chat=dict(id=user, type="private"),
                from_user=sender, text=command,
            ))
        else:
            msg = previous or messages[user]
            data = msg.reply_markup.inline_keyboard[button][0].callback_data
            payload = dict(callback_query=dict(
                id="q", chat_instance="chat", from_user=sender, message=msg, data=data,
            ))
        await dp.feed_update(bot, Update(update_id=1, **payload), sheets=sheets, settings=settings)

    async def scenario():
        slot = sheets.available()[0]
        await send(42, "/start")
        old = messages[42]
        await send(42)
        await send(42, previous=old)
        assert len(edits) == 2
        await send(42)
        await send(42, button=-1)
        assert "услугу" in messages[42].text
        await send(42)
        await send(42, button=2)
        assert "Анна" in messages[42].text
        await send(42)
        await send(42)
        await send(42, "Мария")
        await send(42, "123")
        assert "кодом страны" in messages[42].text
        await send(42, "8 (900) 000-00-00")
        await send(42, "Без лака")
        assert sheets.profile(42) is None
        await send(42)
        assert deleted == [1] * 5
        assert sheets.profile(42).name == "Мария"
        assert "Анна" in messages[42].text
        await send(42)
        assert "Мария" in messages[99].text
        assert "Ожидает" in messages[42].text
        assert slot not in sheets.available("cut", 2)
        assert slot in sheets.available("cut", 1)
        await send(99)
        assert "Подтверждено" in messages[42].text
        await send(42, "/my")
        await send(42)
        assert "Да, отменить" == messages[42].reply_markup.inline_keyboard[0][0].text
        await send(42)
        assert len(edits) > 11
        assert "Отменено" in messages[42].text
        assert slot in sheets.available("cut", 2)
        assert len(sheets.history(42)) == 1
        await send(42, "/id")
        assert "Мария" in messages[42].text
        await send(42, "/book")
        for _ in range(4):
            await send(42)
        assert "Подтвердить запись" == messages[42].reply_markup.inline_keyboard[0][0].text
        await send(42, "/id")
        await send(42, button=2)
        await send(42)
        assert sheets.profile(42) is None
        assert len(sheets.history(42)) == 1

    asyncio.run(scenario())


def test_startup(tmp_path, monkeypatch):
    from aiogram import Dispatcher
    from bot.__main__ import main

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setitem(Settings.model_config, "secrets_dir", None)
    monkeypatch.setenv("BOT_TOKEN", "123456:offline")
    monkeypatch.setenv("USE_MOCK_SHEETS", "True")
    poll = AsyncMock()
    monkeypatch.setattr(Dispatcher, "start_polling", poll)
    asyncio.run(main())
    poll.assert_awaited_once()
    assert poll.await_args.kwargs["sheets"].available()


def test_navigation_recovery(tmp_path, monkeypatch):
    from aiogram.exceptions import TelegramBadRequest
    from bot.cards import render, HOME, MINE
    from aiogram.fsm.context import FSMContext
    from aiogram.fsm.storage.memory import MemoryStorage
    from aiogram.fsm.storage.base import StorageKey

    state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=10, chat_id=45, user_id=45))
    bot = Bot("100:offline")
    calls = []

    async def api(bot, method, **kwargs):
        calls.append(method)
        if len(calls) == 4:
            raise TelegramBadRequest(method=method, message="Bad Request: message to edit not found")
        return Message.model_validate(dict(
            message_id=99 if len(calls) < 5 else 101, date=1700000000,
            chat=dict(id=45, type="private"),
            photo=[dict(file_id="cached", file_unique_id="photo", width=1280, height=600)],
        ))

    bot.session.make_request = AsyncMock(side_effect=api)

    async def scenario():
        await render(bot, 45, state, "home", "Меню", [[MINE]])
        old = await state.get_data()
        await render(bot, 45, state, "mine", "1 из 2", [[HOME]])
        await render(bot, 45, state, "mine", "2 из 2", [[HOME]])
        assert not old["actions"].keys() & (await state.get_data())["actions"].keys()
        assert isinstance(calls[2], EditMessageCaption)
        await render(bot, 45, state, "home", "Меню", [[MINE]])
        assert isinstance(calls[3], EditMessageMedia)
        assert calls[3].media.media == "cached"
        assert isinstance(calls[4], SendPhoto)
        assert (await state.get_data())["prompt"] == 101

    asyncio.run(scenario())
