import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from database.connection import connect, migrate
from database.postgres import PostgresBookings, import_calendar
from services.booking import Booking, Calendar, Service, Slot


@pytest.fixture
def db():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests")
    engine = connect(url)
    schema = "test_" + uuid4().hex
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    from sqlalchemy import event

    engine.dispose()

    @event.listens_for(engine, "connect")
    def set_schema(conn, _):
        conn.autocommit = True
        conn.execute(f"SET search_path TO {schema}")
        conn.autocommit = False

    try:
        migrate(engine)
        migrate(engine)
        yield engine
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        engine.dispose()


def calendar():
    return Calendar(services=[Service(id="cut", name="Стрижка")], bookings=[],
                    schedule=[Slot(date="2099-01-01", time=t) for t in ("10:00", "10:30", "11:00")])


def test_transactional_reservation(db):
    import_calendar(db, calendar(), 60)
    store = PostgresBookings(db, ZoneInfo("UTC"))
    slots = store.available("cut")
    assert store.services() == calendar().services
    assert len(slots) == 3
    barrier = Barrier(2)

    def reserve(i):
        barrier.wait()
        return store.reserve("cut", slots[i], 100+i, False)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(reserve, [0, 1]))
    assert results.count(None) == 1
    booking = next(b for b in results if b)
    assert store.available("cut") == ([slots[2]] if booking.time == "10:00" else [])
    assert store.upcoming(999) == []
    assert store.upcoming(booking.user_id) == [(booking, "Стрижка")]
    assert not store.change_status(booking.id, "cancelled", owner=999)
    assert store.change_status(booking.id, "confirmed")
    assert store.change_status(booking.id, "cancelled", owner=booking.user_id)
    assert not store.change_status(booking.id, "confirmed")
    assert store.available("cut") == slots
    with db.begin() as conn:
        assert conn.execute(text("SELECT new_status FROM booking_history ORDER BY id")).scalars().all() == [
            "pending", "confirmed", "cancelled"]
        assert conn.scalar(text("SELECT count(*) FROM clients")) == 1
        conn.execute(text("UPDATE services SET duration_minutes=30, price_minor=500"))
        assert conn.scalar(text("SELECT ends_at-starts_at FROM bookings")).total_seconds() == 3600
        assert conn.scalar(text("SELECT price_minor FROM bookings")) is None
    assert store.reserve("cut", slots[0], 101, True)
    assert store.reserve("cut", slots[1], 102, True)


def test_import_rollback_and_replay(db):
    data = calendar()
    data.bookings = [Booking(**s.model_dump(), id=str(i), service_id="cut", user_id=1,
                             status="confirmed") for i, s in enumerate(data.schedule[:2])]
    with pytest.raises(IntegrityError):
        import_calendar(db, data, 60)
    data.bookings[1].status = "cancelled"
    import_calendar(db, data, 60)
    with pytest.raises(ValueError):
        import_calendar(db, data, 60)
    assert PostgresBookings(db, ZoneInfo("UTC")).read() == data


def plan(name):
    from services.rota import Plan
    return Plan.model_validate(dict(
        name=name, since="2099-01-01T00:00", services=[dict(service_id="cut", duration_minutes=45, price_minor=900)],
        shifts=[dict(starts_at=f"2099-01-0{i}T10:00", ends_at=f"2099-01-0{i}T13:00")
                for i in range(1, 5)],
        time_off=[
            dict(kind="break", starts_at="2099-01-01T10:45", ends_at="2099-01-01T11:30"),
            dict(kind="day_off", starts_at="2099-01-02T00:00", ends_at="2099-01-03T00:00"),
            dict(kind="vacation", starts_at="2099-01-03T00:00", ends_at="2099-01-05T00:00"),
        ],
    ))


def test_rota_and_protected_update(db):
    from database.schedule import apply_plan
    import_calendar(db, calendar(), 60)
    store = PostgresBookings(db, ZoneInfo("UTC"))
    rota = plan("Иван")
    rota.master_id = 1
    apply_plan(db, rota)
    slots = store.available("cut")
    assert [s.time for s in slots] == ["10:00", "11:30", "12:00"]
    assert store.available("unknown") == []
    assert not store.reserve("cut", calendar().schedule[1], 100, True)
    assert not store.reserve("cut", Slot(date=slots[0].date, time="12:30"), 100, True)
    booking = store.reserve("cut", slots[0], 100, True)
    assert booking.master_id == 1
    with db.connect() as conn:
        assert conn.scalar(text("SELECT price_minor FROM bookings")) == 900
    rota.shifts = []
    with pytest.raises(ValueError):
        apply_plan(db, rota)
    assert store.available("cut") == slots[1:]
    assert store.change_status(booking.id, "cancelled", owner=100)
    assert store.available("cut") == slots


def test_parallel_assignment(db):
    from database.schedule import apply_plan
    import_calendar(db, calendar(), 60)
    store = PostgresBookings(db, ZoneInfo("UTC"))
    second = apply_plan(db, plan("Анна"))
    slot = calendar().schedule[0]
    assert store.available("cut").count(slot) == 1
    assert not store.reserve("cut", calendar().schedule[1], 1, True, master_id=second)
    barrier = Barrier(3)

    def book(uid):
        barrier.wait()
        return store.reserve("cut", slot, uid, False)

    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(book, [1, 2, 3]))
    assert results.count(None) == 1
    assert {b.master_id for b in results if b} == {1, second}
    assert slot not in store.available("cut")


def test_access_and_audit(db):
    from database.schedule import apply_plan
    import_calendar(db, calendar(), 60)
    store = PostgresBookings(db, ZoneInfo("UTC"))
    second = apply_plan(db, plan("Анна"))
    with db.begin() as conn:
        conn.execute(text("INSERT INTO staff VALUES (10,'master',1),(20,'admin',NULL)"))
    slot = calendar().schedule[0]
    own = store.reserve("cut", slot, 123, False, master_id=1)
    other = store.reserve("cut", slot, 124, False, master_id=second)
    assert store.staff_upcoming(123, 99) is None
    assert len(store.staff_upcoming(99, 99)) == 2
    assert len(store.staff_upcoming(20, 99)) == 2
    assert len(store.staff_upcoming(10, 99)) == 1
    assert not store.act(10, 99, other.id, "cancelled")[0]
    assert not store.act(123, 99, own.id, "confirmed")[0]
    assert store.act(10, 99, own.id, "confirmed")[1]
    with db.begin() as conn:
        conn.execute(text("DELETE FROM staff WHERE user_id=10"))
        assert conn.scalar(text("SELECT actor_id FROM audit_log WHERE action='confirmed'")) == 10
    assert not store.act(10, 99, own.id, "cancelled")[0]
    assert store.act(123, 99, own.id, "cancelled")[0]
    assert store.act(20, 99, other.id, "confirmed")[1]


def test_delivery_lifecycle(db):
    import asyncio
    from datetime import datetime, timedelta, timezone
    from unittest.mock import AsyncMock
    from services.reminders import Reminders

    import_calendar(db, calendar(), 60)
    store = PostgresBookings(db, ZoneInfo("Europe/Moscow"))
    booking = store.reserve("cut", calendar().schedule[0], 321, False)
    start = datetime(2099, 1, 1, 7, tzinfo=timezone.utc)
    now = start - timedelta(hours=24)
    jobs = Reminders(db, store.zone)
    bot = AsyncMock()
    assert not jobs.claim(now)
    store.act(99, 99, booking.id, "confirmed")
    assert not jobs.claim(now - timedelta(seconds=1))
    bot.send_message.side_effect = [TimeoutError(), None]
    assert asyncio.run(jobs.deliver(bot, now))
    assert not jobs.claim(now)
    assert asyncio.run(jobs.deliver(bot, now + timedelta(minutes=1)))
    assert bot.send_message.call_count == 2
    assert not Reminders(db, store.zone).claim(now + timedelta(minutes=10))
    second = store.reserve("cut", calendar().schedule[2], 322, True)
    store.act(322, 99, second.id, "cancelled")
    due = start - timedelta(hours=2)
    assert jobs.claim(due)["hours"] == 2
    assert not jobs.claim(due + timedelta(seconds=30))
    retry = jobs.claim(due + timedelta(minutes=3))
    assert retry["attempts"] == 2
    jobs.finish(retry, due + timedelta(minutes=3), True, 0, False)
    assert not jobs.claim(start - timedelta(hours=1))


def test_client_profile_and_master_import(db):
    from services.clients import Master, Profile
    data = calendar()
    data.masters = [Master(id=1, name="Александр"), Master(id=2, name="Анна")]
    import_calendar(db, data, 60)
    store = PostgresBookings(db, ZoneInfo("UTC"))
    assert store.masters("cut") == data.masters
    profile = Profile(name="Мария", phone="8 (900) 000-00-00", note="Без лака")
    store.save_profile(100, profile)
    assert store.profile(100) == profile
    assert store.profile(101) is None
    b = store.reserve("cut", data.schedule[0], 100, True, 2)
    assert b.master_id == 2
    assert data.schedule[0] in store.available("cut", 1)
    assert data.schedule[0] not in store.available("cut", 2)
    store.change_status(b.id, "cancelled", 100)
    store.save_profile(100, None)
    assert store.profile(100) is None
    assert store.history(100)[0][0].master_id == 2
    assert store.history(101) == []
