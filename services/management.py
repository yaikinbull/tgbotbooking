"""Owner edits for the single-process JSON calendar."""
from datetime import datetime
from uuid import uuid4

from services.booking import Service, Slot
from services.clients import Master


def edit_calendar(sheets, operation: str, value: str = ""):
    from services.sheets import JsonStorage

    if not isinstance(sheets.storage, JsonStorage):
        raise ValueError("Редактирование доступно для локального календаря.")
    with sheets.lock:
        calendar = sheets.storage.read()
        kind, _, key = operation.partition(":")
        if kind in {"catalog", "team"}:
            name = " ".join(value.split())
            if not 2 <= len(name) <= 48 or name.startswith("/"):
                raise ValueError("Введите от 2 до 48 символов.")
            items = calendar.services if kind == "catalog" else calendar.masters
            if any(item.name.casefold() == name.casefold() and str(item.id) != key for item in items):
                raise ValueError("Такое название уже существует.")
            if key:
                item = next((i for i in items if str(i.id) == key), None)
                if not item:
                    raise ValueError("Элемент уже недоступен.")
                item.name = name
            elif kind == "catalog":
                items.append(Service(id=uuid4().hex, name=name))
            else:
                items.append(Master(id=max((m.id for m in items), default=0)+1, name=name))
        elif kind in {"visibility", "activity"}:
            ids = calendar.hidden_services if kind == "visibility" else calendar.inactive_masters
            target = key if kind == "visibility" else int(key)
            if target in ids:
                ids.remove(target)
            else:
                ids.append(target)
        elif kind == "assign":
            mid, sid = key.split(":")
            master = next(m for m in calendar.masters if m.id == int(mid))
            services = [s.id for s in calendar.services]
            if master.services is None:
                master.services = services.copy()
            if sid in master.services:
                master.services.remove(sid)
            elif sid in services:
                master.services.append(sid)
        elif kind == "addtime":
            parts = value.replace(",", " ").split()
            if not 2 <= len(parts) <= 25:
                raise ValueError("Укажите дату и от 1 до 24 времён начала.")
            try:
                day = datetime.strptime(parts[0], "%d.%m.%Y").date()
                slots = [Slot(date=day.isoformat(), time=t) for t in parts[1:]]
            except ValueError:
                raise ValueError("Проверьте дату и время. Формат ДД.ММ.ГГГГ ЧЧ:ММ.") from None
            now = datetime.now(sheets.zone).replace(tzinfo=None)
            if any(datetime.fromisoformat(f"{s.date}T{s.time}") <= now for s in slots):
                raise ValueError("Можно добавить только будущее время.")
            for slot in slots:
                if slot not in calendar.schedule:
                    calendar.schedule.append(slot)
            calendar.schedule.sort(key=lambda s: (s.date, s.time))
        elif kind == "remove":
            day, time = key.split("T")
            if any(b.date == day and b.time == time and b.status != "cancelled"
                   for b in calendar.bookings):
                raise ValueError("На это время уже есть запись. Слот сохранён.")
            calendar.schedule = [s for s in calendar.schedule if (s.date, s.time) != (day, time)]
        elif kind == "approval":
            calendar.manual_approval = value == "manual"
        else:
            raise ValueError("Неизвестная операция")
        sheets.storage.save(calendar)
