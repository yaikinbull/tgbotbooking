"""One editable Telegram photo per private dialog."""
from pathlib import Path
from secrets import token_hex

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import FSInputFile, InlineKeyboardMarkup, InputMediaPhoto

from bot.icons import button

ASSETS = Path(__file__).with_name("assets")
FILE_IDS = {}
PAGE_SIZE = 8
HOME = ("Главное меню", "home")
MINE = ("Мои записи", "mine")
BOOK = ("Записаться", "service")


def options(items, page, width=2):
    offset = page * PAGE_SIZE
    visible = items[offset:offset + PAGE_SIZE]
    rows = [visible[i:i + width] for i in range(0, len(visible), width)]
    pages = []
    if offset:
        pages.append(("‹ Ранее", f"page:{page-1}"))
    if offset + PAGE_SIZE < len(items):
        pages.append(("Далее ›", f"page:{page+1}"))
    if pages:
        rows.append(pages)
    return rows


async def render(bot, chat, state, screen, caption, rows, *, panel=False, **context):
    prefix = "adm" if panel else "ui"
    old = await state.get_data()
    prompt = old.get("prompt")
    revision = token_hex(5)
    actions = {}
    markup = []
    for row in rows:
        buttons = []
        for label, action in row:
            key = f"{prefix}:{revision}:{len(actions)}"
            actions[key] = action
            buttons.append(button(label, action, key))
        markup.append(buttons)
    keyboard = InlineKeyboardMarkup(inline_keyboard=markup)
    file_key = (bot.id, screen)
    photo = FILE_IDS.get(file_key) or FSInputFile(ASSETS / f"{screen}.jpg")
    if prompt:
        try:
            if old.get("screen") == screen:
                result = await bot.edit_message_caption(
                    chat_id=chat, message_id=prompt, caption=caption, reply_markup=keyboard)
            else:
                result = await bot.edit_message_media(
                    chat_id=chat, message_id=prompt, reply_markup=keyboard,
                    media=InputMediaPhoto(media=photo, caption=caption))
        except TelegramBadRequest as exc:
            if not any(reason in exc.message.lower() for reason in (
                "message to edit not found", "message can't be edited", "there is no media")):
                raise
            prompt = None
    if not prompt:
        result = await bot.send_photo(chat, photo, caption=caption, reply_markup=keyboard)
    if result.photo:
        FILE_IDS[file_key] = result.photo[-1].file_id
    await state.set_data(dict(prompt=result.message_id, actions=actions, screen=screen, **context))
    await state.set_state(f"Admin:{screen}" if panel else f"Client:{screen}")
