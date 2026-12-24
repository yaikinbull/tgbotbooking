import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from services.booking import Booking

STATUS = {"pending": "Ожидает подтверждения", "confirmed": "Подтверждено", "cancelled": "Отменено"}


def summary(booking: Booking, name: str) -> str:
    return f"{name} · {booking.date} в {booking.time}\n{STATUS[booking.status]}"


async def notify(bot: Bot, chat_id: int, text: str, markup=None):
    try:
        await bot.send_message(chat_id, text, reply_markup=markup)
    except TelegramAPIError:
        logging.warning("Не удалось доставить уведомление")
