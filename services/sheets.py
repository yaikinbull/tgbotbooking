"""One shared calendar. Call synchronous operations via asyncio.to_thread."""

from services.clients import Master, LocalProfiles, Profile
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Literal, Protocol
from uuid import uuid4
from zoneinfo import ZoneInfo

import gspread
from services.booking import Booking, Calendar, Service, Slot, free_slots

from config import Settings

class Storage(Protocol):
    def read(self) -> Calendar: ...
    def append(self, calendar: Calendar, booking: Booking) -> None: ...
    def update(self, calendar: Calendar, index: int) -> None: ...


class JsonStorage:
    def __init__(self, path: Path, zone: ZoneInfo, demo=False):
        self.demo = demo
        self.path = path
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            today = datetime.now(zone).date()
            self.save(Calendar(
                services=[Service(id="cut", name="Стрижка"), Service(id="style", name="Укладка")],
                schedule=[
                    Slot(date=(today + timedelta(days=i)).isoformat(), time=t)
                    for i in range(1, 8) for t in ("10:00", "12:00", "15:00", "17:00")
                ],
                bookings=[], masters=self.demo_masters() if demo else [],
            ))

    def read(self) -> Calendar:
        calendar = Calendar.model_validate_json(self.path.read_bytes())
        if self.demo and "masters" not in calendar.model_fields_set:
            calendar.masters = self.demo_masters()
        return calendar

    @staticmethod
    def demo_masters():
        return [Master(id=1, name="Александр"), Master(id=2, name="Анна")]

    def save(self, calendar: Calendar):
        temp = self.path.with_suffix(".tmp")
        temp.write_text(calendar.model_dump_json(indent=2), encoding="utf-8")
        temp.replace(self.path)

    def append(self, calendar: Calendar, booking: Booking):
        calendar.bookings.append(booking)
        self.save(calendar)

    def update(self, calendar: Calendar, index: int):
        self.save(calendar)


class GoogleStorage:
    tables = {"Services": Service, "Schedule": Slot, "Bookings": Booking}

    def __init__(self, settings: Settings):
        client = gspread.service_account(
            filename=str(settings.credentials_path),
            scopes=["https://www.googleapis.com/auth/spreadsheets"],
        )
        client.set_timeout(20)
        self.book = client.open_by_key(settings.spreadsheet_id)
        self.bookings = self.book.worksheet("Bookings")

    def read(self) -> Calendar:
        result = self.book.values_batch_get(list(self.tables))
        data = {}
        for (name, model), table in zip(self.tables.items(), result["valueRanges"], strict=True):
            rows = table.get("values", [])
            fields = [key for key in model.model_fields if key != "master_id"]
            if not rows or rows[0] != fields:
                raise ValueError(f"{name}: ожидаются заголовки {fields}")
            # Reject incomplete and blank rows to preserve physical row numbers.
            data[name.lower()] = [dict(zip(fields, row, strict=True)) for row in rows[1:]]
        return Calendar.model_validate(data)

    def append(self, calendar: Calendar, booking: Booking):
        self.bookings.append_row(
            [str(value) for value in booking.model_dump(exclude={"master_id"}).values()], value_input_option="RAW"
        )

    def update(self, calendar: Calendar, index: int):
        column = list(Booking.model_fields).index("status") + 1
        self.bookings.update_cell(index + 2, column, calendar.bookings[index].status)


class Sheets:
    def __init__(self, storage: Storage, zone: ZoneInfo):
        self.storage = storage
        self.zone = zone
        self.lock = Lock()
        directory = storage.path.parent if isinstance(storage, JsonStorage) else Path("data/google")
        self.profiles = LocalProfiles(directory / "clients")

    @classmethod
    def from_settings(cls, settings: Settings):
        zone = ZoneInfo(settings.timezone)
        storage = (JsonStorage(Path("data/calendar.json"), zone, demo=True)
                   if settings.use_mock_sheets else GoogleStorage(settings))
        return cls(storage, zone)

    def read(self) -> Calendar:
        with self.lock:
            return self.storage.read()

    def services(self) -> list[Service]:
        calendar = self.read()
        return [s for s in calendar.services if s.id not in calendar.hidden_services]

    def staff_upcoming(self, actor: int, owner: int | None):
        return self.upcoming(None) if actor == owner else None

    def act(self, actor: int, owner: int | None, booking_id: str, status: str):
        admin = actor == owner
        if status not in ("confirmed", "cancelled"):
            return None, False
        return self.change_status(booking_id, status, None if admin else actor), admin

    def upcoming(self, owner: int | None) -> list[tuple[Booking, str]]:
        calendar = self.read()
        names = {s.id: s.name for s in calendar.services}
        now = datetime.now(self.zone).strftime("%Y-%m-%d %H:%M")
        active = sorted(
            (b for b in calendar.bookings if (owner is None or b.user_id == owner)
             and b.status != "cancelled" and f"{b.date} {b.time}" >= now),
            key=lambda b: (b.date, b.time),
        )
        return [(b, names.get(b.service_id, b.service_id)) for b in active]

    def profile(self, user_id: int):
        return self.profiles.get(user_id)

    def save_profile(self, user_id: int, profile: Profile | None):
        self.profiles.save(user_id, profile)

    def history(self, user_id: int):
        calendar = self.read()
        names = {s.id: s.name for s in calendar.services}
        now = datetime.now(self.zone).strftime("%Y-%m-%d %H:%M")
        rows = [b for b in calendar.bookings if b.user_id == user_id and
                (b.status == "cancelled" or f"{b.date} {b.time}" < now)]
        return [(b, names.get(b.service_id, b.service_id))
                for b in sorted(rows, key=lambda b: (b.date, b.time), reverse=True)]

    @staticmethod
    def _masters(calendar, service_id):
        masters = calendar.masters or [Master(id=1, name="Основной мастер")]
        if service_id is None:
            return masters
        if service_id in calendar.hidden_services:
            return []
        return [m for m in masters if m.id not in calendar.inactive_masters
                and (m.services is None or service_id in m.services)]

    def masters(self, service_id=None):
        return self._masters(self.read(), service_id)

    def _slots(self, calendar, service_id, master_id):
        now = datetime.now(self.zone)
        for master in self._masters(calendar, service_id):
            if master.id in calendar.inactive_masters or (master_id is not None and master.id != master_id):
                continue
            bookings = [b for b in calendar.bookings if b.master_id == master.id]
            yield master.id, free_slots(calendar.model_copy(update={"bookings": bookings}), now)

    def available(self, service_id=None, master_id=None):
        slots = {(s.date, s.time) for _, times in self._slots(self.read(), service_id, master_id)
                 for s in times}
        return [Slot(date=d, time=t) for d, t in sorted(slots)]

    def reserve(self, service_id, slot, user_id, auto_confirm, master_id=None):
        with self.lock:
            calendar = self.storage.read()
            if not any(s.id == service_id for s in calendar.services):
                return None
            chosen = next((mid for mid, times in self._slots(calendar, service_id, master_id)
                           if slot in times), None)
            if chosen is None:
                return None
            if calendar.manual_approval is not None:
                auto_confirm = not calendar.manual_approval
            booking = Booking(
                **slot.model_dump(), id=uuid4().hex, service_id=service_id, user_id=user_id,
                status="confirmed" if auto_confirm else "pending", master_id=chosen,
            )
            self.storage.append(calendar, booking)
            return booking

    def change_status(self, booking_id: str, status: Literal["confirmed", "cancelled"],
                      owner: int | None = None) -> Booking | None:
        with self.lock:
            calendar = self.storage.read()
            for index, booking in enumerate(calendar.bookings):
                if booking.id != booking_id:
                    continue
                if owner is not None and (booking.user_id != owner or status != "cancelled"):
                    return None
                if booking.status in ("cancelled", status):
                    return None
                booking.status = status
                self.storage.update(calendar, index)
                return booking
            return None
