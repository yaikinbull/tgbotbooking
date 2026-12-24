"""Telegram button icons, with a text fallback before the pack is available."""
import json
from pathlib import Path

from aiogram.types import InlineKeyboardButton

ASSETS = Path(__file__).with_name("assets") / "emoji"
SYMBOLS = {
    "book": "📅", "mine": "📋", "profile": "👤", "home": "🏠", "cancel": "❌",
    "confirm": "✅", "master": "👤", "team": "👥", "service": "📝", "cut": "✂️",
    "style": "🪮", "day": "🗓️", "time": "🕒", "edit": "✏️", "history": "🕘",
    "delete": "🗑️", "repeat": "🔄", "back": "⬅️", "next": "➡️", "phone": "📞",
    "note": "💬", "send": "✈️", "skip": "⏭️", "save": "💾",
}
MAPPING = ASSETS / "ids.json"
IDS = json.loads(MAPPING.read_text()) if MAPPING.exists() else {}


def icon_for(label, action):
    if label == "‹ Телефон":
        return "phone"
    if label == "Оставить пожелания":
        return "note"
    if label.startswith("‹"):
        return "back"
    if label.endswith("›"):
        return "next"
    if label.startswith("Оставить"):
        return "confirm"
    if action == "master:any":
        return "team"
    if action.startswith("select:"):
        return {"стрижка": "cut", "укладка": "style"}.get(label.casefold(), "service")
    return {
        "dashboard": "home", "clients": "team", "person": "profile", "list": "mine",
        "visit": "day", "schedule": "day", "stats": "history", "settings": "edit",
        "team": "team", "catalog": "service", "input": "edit", "ask": "cancel",
        "revoke": "cancel", "slotinfo": "time", "links": "service", "write": "edit",
        "home": "home", "mine": "mine", "profile": "profile", "service": "book",
        "master": "master", "masters": "team", "day": "day", "date": "day",
        "slot": "time", "time": "time", "form": "edit", "history": "history",
        "erase": "delete", "erase_yes": "delete", "repeat": "repeat", "submit": "confirm",
        "approve": "confirm", "cancel": "cancel", "confirm_cancel": "cancel",
        "telegram_name": "send", "name": "profile", "phone": "phone", "note": "note",
        "skip_note": "skip", "save_profile": "save", "consent": "confirm",
    }.get(action.partition(":")[0], "service")


def button(label, action, callback):
    icon = icon_for(label, action)
    label = label.removeprefix("‹ ").removesuffix(" ›")
    custom = IDS.get(icon)
    style = None
    if icon in ("book", "confirm", "save"):
        style = "success"
    elif icon in ("cancel", "delete"):
        style = "danger"
    elif icon not in ("back", "next", "home"):
        style = "primary"
    return InlineKeyboardButton(text=label if custom else f"{SYMBOLS[icon]} {label}",
                                callback_data=callback, icon_custom_emoji_id=custom, style=style)


async def retry_without_icons(make_request, bot, method):
    """Retry just the rejected request if Telegram denies custom emoji access."""
    from aiogram.exceptions import TelegramBadRequest
    from aiogram.types import InlineKeyboardMarkup

    try:
        return await make_request(bot, method)
    except TelegramBadRequest as exc:
        markup = getattr(method, "reply_markup", None)
        if not isinstance(markup, InlineKeyboardMarkup) or not any(
            term in exc.message.lower() for term in ("emoji", "premium", "custom_emoji", "document_invalid")
        ):
            raise
        reverse = {value: SYMBOLS[key] for key, value in IDS.items()}
        rows = []
        changed = False
        for row in markup.inline_keyboard:
            buttons = []
            for item in row:
                if item.icon_custom_emoji_id in reverse:
                    changed = True
                    item = item.model_copy(update={
                        "text": f"{reverse[item.icon_custom_emoji_id]} {item.text}",
                        "icon_custom_emoji_id": None,
                    })
                buttons.append(item)
            rows.append(buttons)
        if not changed:
            raise
        return await make_request(bot, method.model_copy(update={
            "reply_markup": InlineKeyboardMarkup(inline_keyboard=rows)
        }))
