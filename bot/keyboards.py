from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.icons import button



def keyboard(buttons: list[tuple[str, str]], width: int = 1) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for label, data in buttons:
        builder.add(button(label, data, data))
    return builder.adjust(width).as_markup()


def actions(booking_id: str, approve: bool = False) -> InlineKeyboardMarkup:
    buttons = [("Подтвердить", f"approve:{booking_id}")] if approve else []
    buttons.append(("Отменить запись", f"cancel:{booking_id}"))
    return keyboard(buttons)
