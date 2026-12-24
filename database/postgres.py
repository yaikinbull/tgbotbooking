"""One local wall-clock calendar, with atomic writes and interval exclusion."""
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from database.staff import access, audit
from database.schedule import candidates
from services.clients import Master, Profile
from services.booking import Booking, Calendar, Service, Slot


def slot_of(start: datetime) -> Slot:
    return Slot(date=start.date().isoformat(), time=start.strftime("%H:%M"))


def booking_of(row) -> Booking:
    return Booking(master_id=row.master_id, **slot_of(row.starts_at).model_dump(), id=row.id,
                   service_id=row.service_id, user_id=row.user_id, status=row.status)


def start_of(slot: Slot) -> datetime:
    return datetime.fromisoformat(f"{slot.date}T{slot.time}")


class PostgresBookings:
    def __init__(self, engine: Engine, zone: ZoneInfo):
        self.engine = engine
        self.zone = zone

    def now(self) -> datetime:
        return datetime.now(self.zone).replace(tzinfo=None)

    def masters(self, service_id=None):
        with self.engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT id,name FROM masters WHERE CAST(:service AS text) IS NULL OR EXISTS (
                    SELECT FROM master_offers o WHERE o.master_id=masters.id AND o.service_id=:service
                ) ORDER BY id
            """), dict(service=service_id))
            return [Master(id=row.id, name=row.name) for row in rows]

    def profile(self, user_id):
        with self.engine.connect() as conn:
            row = conn.execute(text("SELECT name,phone,note FROM profiles WHERE user_id=:uid"),
                               dict(uid=user_id)).mappings().first()
            return Profile(**row) if row else None

    def save_profile(self, user_id, profile):
        with self.engine.begin() as conn:
            if profile is None:
                conn.execute(text("DELETE FROM profiles WHERE user_id=:uid"), dict(uid=user_id))
                return
            conn.execute(text("INSERT INTO clients(user_id) VALUES (:uid) ON CONFLICT DO NOTHING"),
                         dict(uid=user_id))
            conn.execute(text("""
                INSERT INTO profiles(user_id,name,phone,note) VALUES (:uid,:name,:phone,:note)
                ON CONFLICT(user_id) DO UPDATE SET name=excluded.name,phone=excluded.phone,
                    note=excluded.note,saved_at=now()
            """), dict(uid=user_id, **profile.model_dump()))

    def history(self, user_id):
        with self.engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT * FROM bookings WHERE user_id=:uid AND (status='cancelled' OR starts_at < :now)
                ORDER BY starts_at DESC
            """), dict(uid=user_id, now=self.now().replace(second=0, microsecond=0)))
            return [(booking_of(r), r.service_name) for r in rows]

    def services(self) -> list[Service]:
        with self.engine.connect() as conn:
            rows = conn.execute(text("SELECT DISTINCT service_id AS id,name FROM master_offers ORDER BY id"))
            return [Service(id=r.id, name=r.name) for r in rows]

    def upcoming(self, owner: int | None) -> list[tuple[Booking, str]]:
        with self.engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT * FROM bookings WHERE status <> 'cancelled'
                AND starts_at >= :now AND (CAST(:owner AS bigint) IS NULL OR user_id=:owner)
                ORDER BY starts_at
            """), dict(now=self.now().replace(second=0, microsecond=0), owner=owner))
            return [(booking_of(r), r.service_name) for r in rows]

    def read(self) -> Calendar:
        with self.engine.connect() as conn:
            services = conn.execute(text("SELECT id,name FROM services WHERE active ORDER BY id"))
            slots = conn.execute(text("SELECT starts_at FROM schedule ORDER BY starts_at"))
            rows = conn.execute(text("SELECT * FROM bookings ORDER BY starts_at"))
            return Calendar(services=[Service(id=r.id, name=r.name) for r in services],
                            schedule=[slot_of(s) for s in slots.scalars()],
                            bookings=[booking_of(r) for r in rows])

    def available(self, service_id: str | None = None, master_id: int | None = None) -> list[Slot]:
        with self.engine.connect() as conn:
            rows = candidates(conn, self.now(), service_id, master_id)
            return [slot_of(start) for start in dict.fromkeys(r.starts_at for r in rows)]

    def reserve(self, service_id: str, slot: Slot, user_id: int, auto_confirm: bool,
                master_id: int | None = None) -> Booking | None:
        start = start_of(slot)
        try:
            with self.engine.begin() as conn:
                # Lock eligible masters in a stable order. Under READ COMMITTED the
                # following query sees newly occupied slots and can pick another master.
                conn.execute(text("""
                    SELECT m.id FROM masters m JOIN master_services ms ON m.id=ms.master_id
                    WHERE ms.service_id=:service AND m.active
                      AND (CAST(:master AS bigint) IS NULL OR m.id=:master)
                    ORDER BY m.id FOR UPDATE OF m
                """), dict(service=service_id, master=master_id)).all()
                offer = candidates(conn, self.now(), service_id, master_id, start).first()
                if not offer:
                    return None
                conn.execute(text("INSERT INTO clients(user_id) VALUES (:uid) ON CONFLICT DO NOTHING"),
                             dict(uid=user_id))
                row = conn.execute(text("""
                    INSERT INTO bookings(id, service_id, user_id, starts_at, ends_at,
                                         service_name, price_minor, status, master_id)
                    VALUES (:id,:service,:uid,:start,:end,:name,:price,:status,:master) RETURNING *
                """), dict(id=uuid4().hex, service=service_id, uid=user_id, start=start,
                           end=offer.ends_at, name=offer.name, price=offer.price_minor,
                           master=offer.master_id, status="confirmed" if auto_confirm else "pending")).one()
                return booking_of(row)
        except IntegrityError as exc:
            if exc.orig.diag.constraint_name == "no_overlap":
                return None
            raise

    def staff_upcoming(self, actor: int, owner: int | None):
        with self.engine.begin() as conn:
            scope = access(conn, actor, owner)
            if scope.role == "client":
                return None
            rows = conn.execute(text("""
                SELECT * FROM bookings WHERE status <> 'cancelled' AND starts_at >= :now
                AND (CAST(:master AS bigint) IS NULL OR master_id=:master) ORDER BY starts_at
            """), dict(now=self.now().replace(second=0, microsecond=0), master=scope.master_id))
            audit(conn, actor, scope.role, "view", "upcoming")
            return [(booking_of(r), r.service_name) for r in rows]

    def act(self, actor: int, owner: int | None, booking_id: str, status: str):
        """Check staff membership and authorization again at the time of the callback."""
        with self.engine.begin() as conn:
            scope = access(conn, actor, owner)
            if status not in ("confirmed", "cancelled"):
                return None, False
            row = conn.execute(text("SELECT * FROM bookings WHERE id=:id FOR UPDATE"),
                               dict(id=booking_id)).first()
            staff = scope.role in ("admin", "owner") or (
                scope.role == "master" and row is not None and row.master_id == scope.master_id)
            if not row or (not staff and (row.user_id != actor or status != "cancelled")):
                return None, False
            result = self._update(conn, booking_id, status)
            if result and staff:
                audit(conn, actor, scope.role, status, booking_id)
            return result, staff

    @staticmethod
    def _update(conn, booking_id, status, owner=None):
        row = conn.execute(text("""
            UPDATE bookings SET status=:status WHERE id=:id
            AND status <> 'cancelled' AND status <> :status
            AND (CAST(:owner AS bigint) IS NULL OR user_id=:owner)
            RETURNING *
        """), dict(id=booking_id, status=status, owner=owner)).first()
        return booking_of(row) if row else None

    def change_status(self, booking_id: str, status: str, owner: int | None = None) -> Booking | None:
        if status not in ("confirmed", "cancelled") or (owner is not None and status != "cancelled"):
            return None
        with self.engine.begin() as conn:
            return self._update(conn, booking_id, status, owner)


def import_calendar(engine: Engine, calendar: Calendar, minutes: int):
    """Import a legacy calendar once. Any conflict rolls back the entire import."""
    with engine.begin() as conn:
        conn.execute(text("LOCK TABLE services,schedule,clients,bookings IN EXCLUSIVE MODE"))
        for table in ("services", "schedule", "clients", "bookings"):
            if conn.execute(text(f"SELECT EXISTS(SELECT FROM {table})")).scalar_one():
                raise ValueError("Импорт разрешён только в пустую базу")
        names = {s.id: s.name for s in calendar.services}
        for service in calendar.services:
            conn.execute(text("INSERT INTO services(id,name,duration_minutes) VALUES (:id,:name,:minutes)"),
                         dict(id=service.id, name=service.name, minutes=minutes))
        for master in calendar.masters or [Master(id=1, name="Основной мастер")]:
            if master.id == 1:
                conn.execute(text("UPDATE masters SET name=:name WHERE id=1"), dict(name=master.name))
            else:
                conn.execute(text("""
                    INSERT INTO masters(id,name,legacy_slots) OVERRIDING SYSTEM VALUE
                    VALUES (:id,:name,true)
                """), dict(id=master.id, name=master.name))
            for sid in names if master.services is None else master.services:
                conn.execute(text("INSERT INTO master_services(master_id,service_id) VALUES (:mid,:sid)"),
                             dict(mid=master.id, sid=sid))
        conn.execute(text("SELECT setval(pg_get_serial_sequence('masters','id'),max(id)) FROM masters"))
        for start in sorted({start_of(slot) for slot in calendar.schedule}):
            conn.execute(text("INSERT INTO schedule VALUES (:start)"), dict(start=start))
        for b in calendar.bookings:
            conn.execute(text("INSERT INTO clients(user_id) VALUES (:uid) ON CONFLICT DO NOTHING"),
                         dict(uid=b.user_id))
            conn.execute(text("""
                INSERT INTO bookings(id,service_id,user_id,starts_at,ends_at,service_name,status,master_id)
                VALUES (:id,:service,:uid,:start,:start + make_interval(mins => :minutes),:name,:status,:master)
            """), dict(id=b.id, service=b.service_id, uid=b.user_id, start=start_of(b),
                       minutes=minutes, name=names[b.service_id], status=b.status, master=b.master_id))
