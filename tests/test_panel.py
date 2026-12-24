import asyncio
from unittest.mock import AsyncMock

from aiogram import Bot
from aiogram.methods import AnswerCallbackQuery, SendPhoto
from aiogram.types import Message, Update

from bot.__main__ import dispatcher
from config import Settings
from services.management import edit_calendar
from services.sheets import Sheets


def test_separate_owner_panel(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = Settings(_env_file=None, _secrets_dir=None, bot_token="123456:offline",
                        panel_owner_id=55, admin_chat_id=None, auto_delete_input=False,
                        rate_limit=100, redis_url=None, database_url=None, use_mock_sheets=True)
    bot = Bot(settings.bot_token.get_secret_value())
    dp = dispatcher(settings)
    sheets = Sheets.from_settings(settings)
    messages = {}
    sent = []
    alerts = []

    async def api(bot, method, **kwargs):
        if isinstance(method, AnswerCallbackQuery):
            alerts.append(method.text)
            return True
        if isinstance(method, SendPhoto):
            sent.append(method.chat_id)
            mid = len(sent)
        else:
            mid = getattr(method, "message_id", None) or 100
        media = getattr(method, "media", method)
        if hasattr(media, "media") and hasattr(media.media, "path"):
            assert media.media.path.is_file()
        msg = Message.model_validate(dict(
            message_id=mid, date=1700000000, chat=dict(id=method.chat_id, type="private"),
            text=getattr(media, "caption", None) or getattr(method, "text", ""),
            reply_markup=method.reply_markup), context={"bot":bot})
        messages[mid] = msg
        return msg

    bot.session.make_request = AsyncMock(side_effect=api)

    async def send(value, uid=55, mid=2):
        sender = dict(id=uid, first_name="Test", is_bot=False)
        if isinstance(value, tuple):
            msg = messages[mid]
            i, j = value
            callback = msg.reply_markup.inline_keyboard[i][j].callback_data
            payload = dict(callback_query=dict(id="q", chat_instance="chat", from_user=sender,
                                               message=msg, data=callback))
        else:
            payload = dict(message=dict(message_id=7, date=1700000000, chat=dict(id=uid, type="private"),
                                        from_user=sender, text=value))
        await dp.feed_update(bot, Update(update_id=9, **payload), sheets=sheets, settings=settings)

    async def scenario():
        await send("/book")
        await send("/admin")
        assert "Панель владельца" in messages[2].text
        await send((2,0), uid=66)
        assert alerts[-1] == "Нет доступа"
        await send("/admin", uid=66)
        assert "администратору" in messages[100].text
        await send((2,0))
        await send((0,0))
        await send("Массаж")
        assert sheets.services()[-1].name == "Массаж"
        await send((0,0), mid=1)
        assert "К кому" in messages[1].text
        await send("/admin")
        await send((3,1))
        await send((0,0))
        booking = sheets.reserve("cut", sheets.available()[0], 66, True)
        assert booking.status == "pending"
        await send("/admin")
        await send((0,1))
        await send((2,0))
        await send((0,0))
        assert sheets.upcoming(66)[0][0].status == "confirmed"
        assert sent == [55,55]
        assert "К кому" in messages[1].text

    asyncio.run(scenario())


def test_schedule_management(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = Settings(bot_token="123:test", use_mock_sheets=True, _env_file=None)
    sheets = Sheets.from_settings(settings)
    edit_calendar(sheets, "team", "Иван")
    edit_calendar(sheets, "assign:3:cut")
    assert not sheets.available("cut", 3)
    assert sheets.available("style", 3)
    edit_calendar(sheets, "activity:3")
    assert not sheets.available("style", 3)
    edit_calendar(sheets, "addtime", "25.12.2099 18:30 18:30")
    slot = sheets.available()[-1]
    assert slot.date == "2099-12-25"
    edit_calendar(sheets, "visibility:cut")
    assert not sheets.reserve("cut", slot, 111, True)
    b = sheets.reserve("style", slot, 111, True)
    import pytest
    with pytest.raises(ValueError):
        edit_calendar(sheets, "remove:2099-12-25T18:30")
    sheets.change_status(b.id, "cancelled", 111)
    edit_calendar(sheets, "remove:2099-12-25T18:30")
    assert slot not in sheets.available()
