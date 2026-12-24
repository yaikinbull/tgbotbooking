from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import pytest

from services.sheets import Booking, Calendar, GoogleStorage, JsonStorage, Sheets, Slot, free_slots

NOW = datetime(2030, 5, 5, 9, 0)
DATE = "2030-05-05"
SLOT = Slot(date=DATE, time="10:00")


def test_sorted_unique_future_only():
    tomorrow = Slot(date="2030-05-06", time="08:00")
    slots = [tomorrow, SLOT, SLOT, Slot(date=DATE, time="09:00"), Slot(date=DATE, time="08:30")]
    calendar = Calendar(services=[], schedule=slots, bookings=[])
    assert free_slots(calendar, NOW) == [SLOT, tomorrow]


@pytest.mark.parametrize("status,expected", [
    ("pending", []), ("confirmed", []), ("cancelled", [SLOT]),
])
def test_busy_status(status, expected):
    booking = Booking(**SLOT.model_dump(), id="a", service_id="cut", user_id=1, status=status)
    calendar = Calendar(services=[], schedule=[SLOT], bookings=[booking])
    assert free_slots(calendar, NOW) == expected


def test_concurrent_booking_and_reopening(tmp_path):
    zone = ZoneInfo("UTC")
    path = tmp_path / "calendar.json"
    sheets = Sheets(JsonStorage(path, zone), zone)
    slot = sheets.available()[0]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda s: sheets.reserve(s, slot, 1, False), ["cut", "style"]))
    assert results.count(None) == 1
    booking = next(b for b in results if b)
    assert sheets.change_status(booking.id, "cancelled", owner=2) is None
    assert sheets.change_status(booking.id, "confirmed").status == "confirmed"
    assert slot not in sheets.available()
    assert sheets.change_status(booking.id, "cancelled", owner=1)
    assert sheets.change_status(booking.id, "confirmed") is None
    reopened = Sheets(JsonStorage(path, zone), zone)
    assert slot in reopened.available()
    assert reopened.reserve("cut", slot, 2, True).status == "confirmed"


def test_google_column_mapping(monkeypatch):
    client = Mock()
    monkeypatch.setattr("gspread.service_account", lambda **kwargs: client)
    storage = GoogleStorage(Mock())
    rows = [["date", "time", "id", "service_id", "user_id", "status"]]
    storage.book.values_batch_get.return_value = {"valueRanges": [
        {"values": [["id", "name"], ["cut", "Стрижка"]]},
        {"values": [["date", "time"], [DATE, "10:00"]]},
        {"values": rows},
    ]}
    calendar = storage.read()
    assert free_slots(calendar, NOW) == [SLOT]
    booking = Booking(**SLOT.model_dump(), id="test", service_id="cut", user_id=1, status="pending")
    storage.append(calendar, booking)
    expected = [DATE, "10:00", "test", "cut", "1", "pending"]
    storage.bookings.append_row.assert_called_once_with(expected, value_input_option="RAW")
    rows.append(expected)
    assert free_slots(storage.read(), NOW) == []
    assert Sheets(storage, ZoneInfo("UTC")).change_status("test", "confirmed")
    storage.bookings.update_cell.assert_called_once_with(2, 6, "confirmed")


def test_profile_persistence_and_any_master(tmp_path):
    from services.clients import Profile
    path = tmp_path / "calendar.json"
    zone = ZoneInfo("UTC")
    calendar = Sheets(JsonStorage(path, zone, demo=True), zone)
    profile = Profile(name="Анна", phone="+7 (900) 000-00-00")
    calendar.save_profile(777, profile)
    assert calendar.profile(777).phone == "+79000000000"
    slot = calendar.available()[0]
    assert calendar.reserve("cut", slot, 777, True, 1)
    reopened = Sheets(JsonStorage(path, zone, demo=True), zone)
    assert reopened.profile(777) == profile
    assert reopened.reserve("cut", slot, 778, True).master_id == 2
    assert reopened.reserve("cut", slot, 779, True) is None
    assert reopened.reserve("cut", reopened.available()[0], 777, True, 999) is None
