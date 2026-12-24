"""Calendar models and the contract used by Telegram handlers."""
from datetime import datetime
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, model_validator

from services.clients import Master, Profile

Status = Literal["pending", "confirmed", "cancelled"]


class Service(BaseModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,32}$")
    name: str = Field(min_length=1, max_length=80)


class Slot(BaseModel):
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str = Field(pattern=r"^\d{2}:\d{2}$")

    @model_validator(mode="after")
    def valid_datetime(self):
        datetime.strptime(f"{self.date} {self.time}", "%Y-%m-%d %H:%M")
        return self


class Booking(Slot):
    id: str
    service_id: str
    user_id: int
    status: Status
    master_id: int = Field(default=1, gt=0)


class Calendar(BaseModel):
    services: list[Service]
    schedule: list[Slot]
    bookings: list[Booking]
    masters: list[Master] = Field(default_factory=list)

    inactive_masters: list[int] = Field(default_factory=list)
    hidden_services: list[str] = Field(default_factory=list)
    manual_approval: bool | None = None

    @model_validator(mode="after")
    def unique_ids(self):
        for rows in (self.services, self.bookings, self.masters):
            if len({row.id for row in rows}) != len(rows):
                raise ValueError("Повторяющийся id в таблице")
        return self


def free_slots(calendar: Calendar, now: datetime) -> list[Slot]:
    busy = {(b.date, b.time) for b in calendar.bookings if b.status != "cancelled"}
    starts = {(s.date, s.time) for s in calendar.schedule}
    current = (now.date().isoformat(), now.strftime("%H:%M"))
    return [Slot(date=d, time=t) for d, t in sorted(starts - busy) if (d, t) > current]


class BookingService(Protocol):
    zone: ZoneInfo

    def masters(self, service_id: str | None = None) -> list[Master]: ...
    def profile(self, user_id: int) -> Profile | None: ...
    def save_profile(self, user_id: int, profile: Profile | None) -> None: ...
    def history(self, user_id: int) -> list[tuple[Booking, str]]: ...
    def services(self) -> list[Service]: ...
    def staff_upcoming(self, actor: int, owner: int | None) -> list[tuple[Booking, str]] | None: ...
    def act(self, actor: int, owner: int | None, booking_id: str, status: str) -> tuple[Booking | None, bool]: ...
    def upcoming(self, owner: int | None) -> list[tuple[Booking, str]]: ...
    def available(self, service_id: str | None = None, master_id: int | None = None) -> list[Slot]: ...
    def reserve(self, service_id: str, slot: Slot, user_id: int, auto_confirm: bool, master_id: int | None = None) -> Booking | None: ...
    def change_status(self, booking_id: str, status: Literal["confirmed", "cancelled"],
                      owner: int | None = None) -> Booking | None: ...
