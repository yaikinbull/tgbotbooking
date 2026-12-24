import asyncio
from unittest.mock import AsyncMock

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMessage
from aiogram.types import Message

from bot.icons import IDS, ASSETS, SYMBOLS, retry_without_icons
from bot.keyboards import actions
from bot.middleware import CleanPrivateInput


def test_pack_and_fallback():
    assert set(IDS) == set(SYMBOLS)
    assert len(set(IDS.values())) == 24
    for name in IDS:
        png = (ASSETS / (name + ".png")).read_bytes()
        assert png[16:24] == (100).to_bytes(4, "big") * 2
    request = SendMessage(chat_id=42, text="Заявка", reply_markup=actions("abc", True))
    api = AsyncMock(side_effect=[TelegramBadRequest(method=request, message="CUSTOM_EMOJI_INVALID"), True])
    assert asyncio.run(retry_without_icons(api, None, request))
    original = request.reply_markup.inline_keyboard[0][0]
    fallback = api.call_args.args[1].reply_markup.inline_keyboard[0][0]
    assert original.icon_custom_emoji_id == IDS["confirm"]
    assert fallback.icon_custom_emoji_id is None
    assert original.callback_data == fallback.callback_data == "approve:abc"


def test_delete_scope_and_failure():
    async def scenario():
        handler = AsyncMock(return_value="ok")
        bot = AsyncMock()
        bot.side_effect = TelegramBadRequest(method=SendMessage(chat_id=42, text="x"),
                                            message="message to delete not found")
        for kind, body in [("group", "test"), ("private", "/admin"), ("private", "test")]:
            message = Message.model_validate(dict(
                message_id=10, date=1700000000, chat=dict(id=42, type=kind),
                from_user=dict(id=42, first_name="test", is_bot=False), text=body,
            ), context={"bot": bot})
            assert await CleanPrivateInput()(handler, message, {}) == "ok"
        assert bot.await_count == 1
        assert bot.call_args.args[0].message_id == 10

    asyncio.run(scenario())
