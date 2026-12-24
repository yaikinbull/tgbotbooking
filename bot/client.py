from asyncio import to_thread
from datetime import date

from aiogram import Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.admin import leave_input, owner
from bot.cards import BOOK, HOME, MINE, options, render
from bot.keyboards import actions
from bot.questionnaire import questionnaire, EDIT
from services.clients import Profile
from bot.notifications import notify, summary
from config import Settings
from services.booking import BookingService, Slot


def pretty(day):
    value = date.fromisoformat(day)
    weekday = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")[value.weekday()]
    return f"{weekday}, {value:%d.%m.%Y}"


async def menu(event: Message | CallbackQuery, state: FSMContext, sheets: BookingService,
               settings: Settings, bot: Bot):
    uid = event.from_user.id
    data = await state.get_data()
    if isinstance(event, CallbackQuery):
        action = data.get("actions", {}).get(event.data)
        if not action or event.message.message_id != data.get("prompt"):
            await event.answer("Меню устарело. Откройте /start.")
            return
        await event.answer()
    elif not (event.text or "").startswith("/"):
        if data.get("screen") not in {"name", "phone", "note"}:
            return
        action = "input"
    else:
        command = event.text.split()[0].split("@")[0]
        action = {"/my": "mine", "/id": "profile", "/book": "service"}.get(command, "home")

    if uid == owner(settings):
        await leave_input(state)

    async def show(screen, caption, rows, **context):
        await render(bot, uid, state, screen, caption, rows, **context)

    async def master_name(booking):
        masters = await to_thread(sheets.masters)
        return next((m.name for m in masters if m.id == booking.master_id), f"№{booking.master_id}")

    async def review(visit):
        profile = await to_thread(sheets.profile, uid)
        if not profile:
            return await questionnaire("form", event, {"visit": visit}, sheets, show)
        await show("review", f"{visit['service']['name']} · {visit['master']['name']}\n"
                   f"{pretty(visit['day'])} в {visit['time']} ({sheets.zone.key})\n"
                   f"{profile.card(private=True)}",
                   [[("Подтвердить запись", "submit")], [EDIT], [("‹ Время", "time"), HOME]],
                   visit=visit, **visit)

    if action == "repeat":
        service = next((s for s in await to_thread(sheets.services)
                        if s.id == data["repeat_service"]), None)
        if not service:
            return await show("empty", "Услуга больше недоступна.", [[BOOK], [HOME]])
        master = next((m for m in await to_thread(sheets.masters, service.id)
                       if m.id == data["repeat_master"]), None)
        data["service"] = service.model_dump()
        action = "masters"
        if master:
            data["master"] = master.model_dump()
            action = "day"

    page = 0
    if action.startswith("page:"):
        page = int(action.split(":")[1])
        action = data["screen"]
    if action == "home":
        await show("home", "Выберите услугу и удобное время или проверьте свои записи.",
                   [[BOOK], [MINE, ("Мой профиль", "profile")]])
    elif action == "save_profile":
        await to_thread(sheets.save_profile, uid, Profile(**data["draft"]))
        if data.get("visit"):
            return await review(data["visit"])
        return await questionnaire("profile", event, {}, sheets, show)
    elif action in {"profile", "erase", "erase_yes", "form", "name", "phone", "note",
                    "input", "telegram_name", "skip_note", "consent"}:
        return await questionnaire(action, event, data, sheets, show)
    elif action == "service":
        services = await to_thread(sheets.services)
        if not services:
            return await show("empty", "Пока нет доступных услуг.", [[HOME]])
        choices = [(s.name, f"select:{i}") for i, s in enumerate(services)]
        await show("service", "На какую услугу вас записать?",
                   options(choices, page, 1) + [[HOME]],
                   services=[s.model_dump() for s in services])
    elif action.startswith("select:") or action == "masters":
        service = (data["services"][int(action.split(":")[1])]
                   if action.startswith("select:") else data["service"])
        masters = await to_thread(sheets.masters, service["id"])
        nav = [[("‹ Услуги", "service"), HOME]]
        if not masters:
            return await show("empty", "По этой услуге пока нет мастеров.", nav)
        choices = [(m.name, f"master:{i}") for i, m in enumerate(masters)]
        if len(masters) > 1:
            choices.insert(0, ("Любой свободный мастер", "master:any"))
        await show("masters", f"{service['name']}\nК кому хотите записаться?",
                   options(choices, page, 1) + nav, service=service,
                   masters=[m.model_dump() for m in masters])
    elif action.startswith("master:") or action == "day":
        service = data["service"]
        if action == "master:any":
            master = {"id": None, "name": "Любой свободный мастер"}
        elif action == "day":
            master = data["master"]
        else:
            master = data["masters"][int(action.split(":")[1])]
        slots = await to_thread(sheets.available, service["id"], master["id"])
        days = sorted({s.date for s in slots})
        nav = [[("‹ Мастера", "masters"), HOME]]
        if not days:
            return await show("empty", "Нет свободных дат. Выберите другого мастера.", nav, service=service)
        choices = [(pretty(d), f"date:{d}") for d in days]
        await show("day", f"{service['name']} · {master['name']}\nВыберите день визита.",
                   options(choices, page) + nav, service=service, master=master)
    elif action.startswith("date:") or action == "time":
        service, master = data["service"], data["master"]
        day = action[5:] if action.startswith("date:") else data["day"]
        slots = await to_thread(sheets.available, service["id"], master["id"])
        choices = [(s.time, f"slot:{s.time}") for s in slots if s.date == day]
        nav = [[("‹ Даты", "day"), HOME]]
        if not choices:
            return await show("empty", "На этот день мест нет.", nav, service=service, master=master)
        await show("time", f"{service['name']} · {master['name']}\n{pretty(day)} · {sheets.zone.key}",
                   options(choices, page) + nav, service=service, master=master, day=day)
    elif action.startswith("slot:"):
        await review(dict(service=data["service"], master=data["master"], day=data["day"], time=action[5:]))
    elif action == "submit":
        service = data["service"]
        profile = await to_thread(sheets.profile, uid)
        if not profile:
            return await review(data["visit"])
        # Invalidate the write action even if the following Telegram edit fails.
        await state.update_data(actions={})
        booking = await to_thread(sheets.reserve, service["id"],
                                   Slot(date=data["day"], time=data["time"]), uid,
                                   settings.admin_chat_id is None, data["master"]["id"])
        if not booking:
            return await show("empty", "Это время уже недоступно. Выберите другое.",
                              [[("Выбрать время", "day")], [HOME]], service=service, master=data["master"])
        text = summary(booking, service["name"]) + f"\nМастер: {await master_name(booking)}"
        recipient = owner(settings)
        if recipient and (recipient != uid or settings.admin_chat_id):
            await notify(bot, recipient, f"Клиент {uid}\n{profile.card()}\n{text}",
                         actions(booking.id, approve=booking.status == "pending"))
        await show("pending" if booking.status == "pending" else "success", text,
                   [[MINE], [("Отменить запись", "cancel")], [HOME]],
                   booking_id=booking.id, detail=text, index=0)
    elif action.startswith("history"):
        entries = await to_thread(sheets.history, uid)
        if not entries:
            return await show("history", "Прошлых и отменённых записей пока нет.", [[("‹ Профиль", "profile")], [HOME]])
        index = min(int(action.partition(":")[2] or 0), len(entries)-1)
        booking, name = entries[index]
        arrows = []
        if index:
            arrows.append(("‹ Назад", f"history:{index-1}"))
        if index + 1 < len(entries):
            arrows.append(("Далее ›", f"history:{index+1}"))
        await show("history", f"{index+1} из {len(entries)}\n{summary(booking, name)}\n"
                   f"Мастер: {await master_name(booking)}",
                   ([arrows] if arrows else []) + [[("Повторить запись", "repeat")],
                   [("‹ Профиль", "profile"), HOME]], repeat_service=booking.service_id,
                   repeat_master=booking.master_id)
    elif action.startswith("mine"):
        active = await to_thread(sheets.upcoming, uid)
        if not active:
            return await show("mine", "Предстоящих записей нет.", [[BOOK], [HOME]])
        index = min(int(action.partition(":")[2] or 0), len(active)-1)
        booking, name = active[index]
        detail = summary(booking, name) + f"\nМастер: {await master_name(booking)}"
        arrows = []
        if index:
            arrows.append(("‹ Предыдущая", f"mine:{index-1}"))
        if index + 1 < len(active):
            arrows.append(("Следующая ›", f"mine:{index+1}"))
        rows = [arrows] if arrows else []
        await show("mine", f"Запись {index+1} из {len(active)}\n{detail}",
                   rows + [[("Отменить запись", "cancel")], [BOOK, HOME]],
                   booking_id=booking.id, detail=detail, index=index)
    elif action == "cancel":
        await show("cancel", data["detail"], [[("Да, отменить", "confirm_cancel")],
                   [("Оставить запись", f"mine:{data['index']}"), HOME]],
                   booking_id=data["booking_id"])
    elif action == "confirm_cancel":
        await state.update_data(actions={})
        booking = await to_thread(sheets.change_status, data["booking_id"], "cancelled", uid)
        if not booking:
            return await show("mine", "Эта запись уже недоступна.", [[MINE], [HOME]])
        text = summary(booking, booking.service_id)
        recipient = owner(settings)
        if recipient and recipient != uid:
            await notify(bot, recipient, f"Клиент {uid}\n{text}\n/admin")
        await show("cancelled", f"Отменено · {pretty(booking.date)} в {booking.time}",
                   [[BOOK], [MINE, HOME]])
