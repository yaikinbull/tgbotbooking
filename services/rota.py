"""Validated, local-time input for one master's work calendar."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, NaiveDatetime, PositiveInt, model_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Offer(Input):
    service_id: str
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    price_minor: int | None = Field(default=None, ge=0)


class Interval(Input):
    starts_at: NaiveDatetime
    ends_at: NaiveDatetime

    @model_validator(mode="after")
    def check_interval(self):
        if self.starts_at >= self.ends_at or any(
            t.second or t.microsecond for t in (self.starts_at, self.ends_at)
        ):
            raise ValueError("Ожидается положительный интервал с точностью до минуты")
        return self


class Shift(Interval):
    step_minutes: int = Field(default=30, ge=1, le=1440)


class TimeOff(Interval):
    kind: Literal["break", "day_off", "vacation"]


class Plan(Input):
    master_id: PositiveInt | None = None
    name: str = Field(min_length=1, max_length=100)
    since: NaiveDatetime
    services: list[Offer] = Field(min_length=1)
    shifts: list[Shift]
    time_off: list[TimeOff] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_dates(self):
        if any(t.starts_at < self.since for t in self.shifts + self.time_off):
            raise ValueError("Интервал начинается раньше границы замены графика")
        return self
