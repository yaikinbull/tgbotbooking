from asyncio import to_thread

from aiogram import Bot, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.types import CallbackQuery, Message

from bot.admin import entering, owner, panel
from bot.client import menu
from bot.keyboards import actions
from bot.middleware import PrivateChatMiddleware
from config import Settings
from services.booking import BookingService

from bot.notifications import notify, summary


async def listing(message: Message, sheets: BookingService, settings: Settings):
    active = await to_thread(sheets.staff_upcoming, message.from_user.id, owner(settings))
    if active is None:
        await message.answer("Команда доступна администратору.")
        return
    if not active:
        await message.answer("Предстоящих записей нет. Записаться — /start.")
    masters = {m.id: m.name for m in await to_thread(sheets.masters)}
    for b, name in active:
        profile = await to_thread(sheets.profile, b.user_id)
        prefix = f"Клиент {b.user_id}\n"
        if profile:
            prefix += profile.card() + "\n"
        prefix += f"Мастер: {masters.get(b.master_id, b.master_id)}\n"
        await message.answer(prefix + summary(b, name),
                             reply_markup=actions(b.id, b.status == "pending"))


async def change(query: CallbackQuery, sheets: BookingService, settings: Settings, bot: Bot):
    action, booking_id = query.data.split(":", 1)
    status = "confirmed" if action == "approve" else "cancelled"
    booking, admin = await to_thread(sheets.act, query.from_user.id, owner(settings),
                                     booking_id, status)
    if action == "approve" and not admin:
        await query.answer("Только для администратора")
        return
    await query.answer()
    if not booking:
        await query.message.edit_text("Запись недоступна или уже изменена. Проверьте /my или /admin.")
        return
    text = summary(booking, booking.service_id)
    recipient = booking.user_id if admin else settings.admin_chat_id
    if recipient and recipient != query.from_user.id:
        await notify(bot, recipient, text + "\n" + ("/my" if admin else "/admin"))
    markup = actions(booking.id) if status == "confirmed" else None
    await query.message.edit_text(text, reply_markup=markup)


async def expired(query: CallbackQuery):
    await query.answer("Меню устарело. Нажмите /start.")


async def open_panel(message: Message, sheets: BookingService, settings: Settings,
                     state, bot: Bot):
    if message.from_user.id == owner(settings):
        return await panel(message, state, settings, sheets, bot)
    return await listing(message, sheets, settings)


def router() -> Router:
    result = Router()
    result.message.outer_middleware(PrivateChatMiddleware())
    result.callback_query.outer_middleware(PrivateChatMiddleware())
    result.message.register(menu, Command("start", "book", "my", "id", "cancel"))
    result.message.register(open_panel, Command("admin"))
    result.message.register(panel, entering)
    result.callback_query.register(panel, F.data.startswith("adm:"))
    result.message.register(menu, StateFilter("Client:name", "Client:phone", "Client:note"),
                            F.text | F.contact)
    result.callback_query.register(menu, F.data.startswith("ui:"))
    result.callback_query.register(change, F.data.startswith(("approve:", "cancel:")))
    result.callback_query.register(expired)
    return result
