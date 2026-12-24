"""Owner dashboard. Its message ID, buttons and form are independent of client FSM."""
from asyncio import to_thread
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta

from aiogram import Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.cards import render
from bot.notifications import notify, summary
from config import Settings
from services.booking import BookingService
from services.management import edit_calendar
from services.sheets import JsonStorage

ROOT = ("Панель", "dashboard")
SIZE = 6


def owner(settings):
    return settings.panel_owner_id or settings.admin_chat_id


def workspace(state):
    return FSMContext(storage=state.storage, key=replace(state.key, destiny="admin"))


async def entering(message: Message, state: FSMContext, settings: Settings):
    if (message.from_user.id != owner(settings) or not message.text
            or message.text.startswith("/")):
        return False
    return bool((await workspace(state).get_data()).get("input_op"))


async def leave_input(state):
    admin = workspace(state)
    if (await admin.get_data()).get("input_op"):
        await admin.update_data(input_op=None)


def pages(items, route, index):
    index = min(index, max(0, (len(items)-1)//SIZE))
    rows = [[item] for item in items[index*SIZE:(index+1)*SIZE]]
    arrows = []
    if index:
        arrows.append(("‹ Назад", f"{route}@{index-1}"))
    if (index+1)*SIZE < len(items):
        arrows.append(("Далее ›", f"{route}@{index+1}"))
    if arrows:
        rows.append(arrows)
    return rows


async def panel(event: Message | CallbackQuery, state: FSMContext, settings: Settings,
                sheets: BookingService, bot: Bot):
    uid = event.from_user.id
    if uid != owner(settings):
        if isinstance(event, CallbackQuery):
            return await event.answer("Нет доступа", show_alert=True)
        return await event.answer("Команда доступна владельцу.")
    admin = workspace(state)
    data = await admin.get_data()
    editable = isinstance(getattr(sheets, "storage", None), JsonStorage)
    action = "dashboard"
    if isinstance(event, CallbackQuery):
        action = data.get("actions", {}).get(event.data)
        if not action or data.get("prompt") != event.message.message_id:
            return await event.answer("Кнопка устарела. Откройте /admin.")
        await event.answer()
    elif not event.text.startswith("/"):
        action = "input"

    async def show(screen, text, rows, **context):
        await render(bot, uid, admin, screen, text, rows, panel=True, **context)

    async def fail(text):
        await show("admin", text, [[ROOT]])

    if action.startswith("input:"):
        op = action[6:]
        hint = "Введите новое название или имя (2–48 символов)."
        if op == "addtime":
            hint = "Введите дату и время для всех мастеров одним сообщением.\nНапример: 25.12.2030 10:00 12:30 17:00"
        if op == "search":
            hint = "Введите имя, часть телефона или Telegram ID."
        return await show("admin_edit", hint, [[("Прервать ввод", "dashboard")]], input_op=op)
    search = ""
    if action == "input":
        op = data.get("input_op")
        if not op:
            return
        if op == "search":
            search = event.text.strip().casefold()[:60]
            action = "clients"
        else:
            action = "write:" + op
    if action.startswith("write:"):
        if not editable:
            return await fail("Изменения доступны только в локальном режиме.")
        op = action[6:]
        await admin.update_data(actions={}, input_op=None)
        try:
            value = event.text if isinstance(event, Message) else ""
            if op.startswith("approval:"):
                value = op.split(":")[1]
            await to_thread(edit_calendar, sheets, op, value)
        except ValueError as exc:
            if isinstance(event, Message):
                return await show("admin_edit", str(exc) + "\nПопробуйте ещё раз.",
                                  [[ROOT]], input_op=op)
            return await fail(str(exc))
        kind, _, key = op.partition(":")
        action = {"approval": "settings", "activity": "team", "visibility": "catalog",
                  "addtime": "schedule", "remove": "schedule",
                  "assign": "links:" + key.split(":")[0]}.get(kind, kind)

    if action.startswith(("approve:", "revoke:")):
        status = "confirmed" if action.startswith("approve:") else "cancelled"
        await admin.update_data(actions={})
        booking, allowed = await to_thread(sheets.act, uid, owner(settings), action.split(":")[1], status)
        if not booking or not allowed:
            return await fail("Запись уже изменилась. Обновите список.")
        text = summary(booking, booking.service_id)
        if booking.user_id != uid:
            await notify(bot, booking.user_id, text + "\n/my")
        return await show("appointments", text, [[("К записям", "list:all"), ROOT]])

    route, _, page = action.partition("@")
    page = int(page or 0)
    key, _, arg = route.partition(":")
    calendar = await to_thread(sheets.read)
    masters = await to_thread(sheets.masters)
    names = {m.id: m.name for m in masters}
    services = {s.id: s.name for s in calendar.services}
    now = datetime.now(sheets.zone)
    today = now.date().isoformat()
    tomorrow = (now.date() + timedelta(days=1)).isoformat()
    current = now.strftime("%Y-%m-%d %H:%M")
    active = sorted([b for b in calendar.bookings if b.status != "cancelled"
                     and f"{b.date} {b.time}" >= current], key=lambda b: (b.date, b.time))
    pending = sum(b.status == "pending" for b in active)
    manual = calendar.manual_approval if calendar.manual_approval is not None else bool(settings.admin_chat_id)
    if key == "dashboard":
        text = (f"Панель владельца · {now:%d.%m.%Y}\nСегодня осталось: {sum(b.date == today for b in active)}"
                f"   ·   Ожидают решения: {pending}\nВсего впереди: {len(active)}\n\n"
                "Клиентское меню — /start  ·  Панель — /admin")
        await show("admin", text, [
            [("Записи", "list:all"), ("Заявки · " + str(pending), "list:pending")],
            [("Клиенты", "clients"), ("Расписание", "schedule")],
            [("Услуги", "catalog"), ("Мастера", "team")],
            [("Статистика", "stats"), ("Настройки", "settings")],
            [("Обновить", "dashboard")]])
    elif key == "list":
        visits = [b for b in active if arg == "all" or (arg == "pending" and b.status == "pending")
                  or (arg == "today" and b.date == today) or (arg == "tomorrow" and b.date == tomorrow)]
        items = [(f"{b.date[8:]}.{b.date[5:7]} {b.time} · {names.get(b.master_id,'')} · {services.get(b.service_id,b.service_id)}",
                  f"visit:{b.id}") for b in visits]
        labels = {"all":"Предстоящие", "today":"Сегодня", "tomorrow":"Завтра", "pending":"Ожидают решения"}
        await show("appointments", f"{labels[arg]} · {len(items)}", [
            [("Сегодня", "list:today"), ("Завтра", "list:tomorrow")],
            [("Все", "list:all"), ("Заявки", "list:pending")],
        ] + pages(items, route, page) + [[ROOT]])
    elif key in ("visit", "ask"):
        b = next((b for b in active if b.id == arg), None)
        if not b:
            return await fail("Запись больше не активна.")
        profile = await to_thread(sheets.profile, b.user_id)
        text = (summary(b, services.get(b.service_id, b.service_id)) +
                f"\nМастер: {names.get(b.master_id, '—')}\n\nКлиент {b.user_id}\n" +
                (profile.card() if profile else "Без анкеты"))
        if key == "ask":
            return await show("cancel", text, [[("Да, отменить", "revoke:"+arg)],
                                                [("‹ К записи", "visit:"+arg), ROOT]])
        rows = [[("Подтвердить", "approve:"+arg)]] if b.status == "pending" else []
        await show("client_card", text, rows + [[("Отменить запись", "ask:"+arg)],
                   [("Карточка клиента", f"person:{b.user_id}")], [("‹ Записи", "list:all"), ROOT]])
    elif key == "clients":
        if page or "@" in action:
            search = data.get("search", "")
        def directory():
            ids = {b.user_id for b in calendar.bookings}
            if editable:
                ids.update(int(p.stem) for p in sheets.profiles.path.glob("*.json") if p.stem.isdigit())
            entries = []
            for client in sorted(ids):
                profile = sheets.profile(client)
                title = profile.name if profile else "Без анкеты"
                phone = profile.phone if profile else ""
                if search in f"{title} {client} {phone}".casefold():
                    entries.append((f"{title} · {client}", f"person:{client}"))
            return entries
        items = await to_thread(directory)
        await show("clients", f"Клиентов: {len(items)}", [[("Поиск", "input:search"), ("Все", "clients")]]
                   + pages(items, route, page) + [[ROOT]], search=search)
    elif key == "person":
        client = int(arg)
        profile = await to_thread(sheets.profile, client)
        history = await to_thread(sheets.history, client)
        visits = [b for b in active if b.user_id == client]
        text = (profile.card() if profile else "Без анкеты") + f"\nID: {client}\nВпереди: {len(visits)} · В истории: {len(history)}"
        for b, title in history[:3]:
            text += f"\n{b.date} · {title[:45]} · " + ("Отмена" if b.status == "cancelled" else "Прошлая")
        items = [(f"{b.date} · {b.time}", "visit:"+b.id) for b in visits]
        await show("client_card", text, pages(items, route, page) + [[("‹ Клиенты", "clients"), ROOT]])
    elif key in ("catalog", "team"):
        catalog = key == "catalog"
        entries = services if catalog else names
        hidden = calendar.hidden_services if catalog else calendar.inactive_masters
        items = [(("Пауза · " if i in hidden else "") + name, f"item:{key}:{i}") for i,name in entries.items()]
        rows = [[("Добавить", "input:"+key)]] if editable else []
        await show(key, f"Всего: {len(items)}", rows + pages(items, route, page) + [[ROOT]])
    elif key == "item":
        section, item = arg.split(":")
        catalog = section == "catalog"
        title = services[item] if catalog else names[int(item)]
        hidden = item in calendar.hidden_services if catalog else int(item) in calendar.inactive_masters
        rows = []
        if editable:
            toggle = "visibility" if catalog else "activity"
            rows = [[("Переименовать", "input:"+arg)],
                    [("Вернуть в запись" if hidden else "Скрыть из записи", f"write:{toggle}:{item}")]]
            if not catalog:
                rows.append([("Назначить услуги", "links:"+item)])
        await show(section, title, rows + [[("‹ К списку", section), ROOT]])
    elif key == "links":
        master = next(m for m in masters if m.id == int(arg))
        items = [(("✓ " if master.services is None or sid in master.services else "– ") + name,
                  f"write:assign:{arg}:{sid}") for sid,name in services.items()]
        await show("team", master.name + " · Нажмите для включения или отключения услуги.",
                   pages(items, route, page) + [[("‹ Мастера", "team"), ROOT]])
    elif key == "schedule":
        if editable:
            slots = sorted({f"{s.date}T{s.time}" for s in calendar.schedule if f"{s.date} {s.time}" > current})
            items = [(s.replace("T"," · "), "slotinfo:"+s) for s in slots]
            await show("schedule", "Начало сеансов для всех мастеров. Выберите время для управления.",
                       [[("Добавить время", "input:addtime")]] + pages(items, route, page) + [[ROOT]])
        else:
            slots = await to_thread(sheets.available)
            text = "\n".join(f"{s.date} · {s.time}" for s in slots[page*SIZE:(page+1)*SIZE])
            await show("schedule", text or "Свободных мест нет.", [[ROOT]])
    elif key == "slotinfo":
        count = sum(f"{b.date}T{b.time}" == arg for b in active)
        rows = [] if count else [[("Убрать у всех мастеров", "write:remove:"+arg)]]
        await show("schedule", arg.replace("T"," · ") + f"\nЗанято: {count}",
                   rows + [[("‹ Расписание", "schedule"), ROOT]])
    elif key == "stats":
        counts = Counter(b.status for b in calendar.bookings)
        text = (f"За всё время · {len(calendar.bookings)} записей\n"
                f"Подтверждено: {counts['confirmed']} · Отменено: {counts['cancelled']}\n"
                f"Уникальных клиентов: {len({b.user_id for b in calendar.bookings})}\n\nПредстоящие по мастерам")
        for mid, count in Counter(b.master_id for b in active).most_common(8):
            text += f"\n{names.get(mid, '—')} · {count}"
        await show("stats", text, [[ROOT]])
    elif key == "settings":
        mode = "вручную" if manual else "автоматически"
        rows = [[("Включить автоподтверждение" if manual else "Подтверждать вручную",
                  "write:approval:" + ("auto" if manual else "manual"))]] if editable else []
        await show("settings", f"Часовой пояс: {sheets.zone.key}\nПодтверждение: {mode}\n"
                   f"Хранилище: {'JSON' if editable else 'PostgreSQL' if settings.database_url else 'Google Sheets'}",
                   rows + [[ROOT]])
