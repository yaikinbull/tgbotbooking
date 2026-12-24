"""Shared availability rules for listing and final reservation."""
from sqlalchemy import text

CANDIDATES = text("""
    WITH starts AS (
        SELECT o.*, s.starts_at FROM master_offers o CROSS JOIN schedule s
        WHERE o.legacy_slots AND s.starts_at > :now
        UNION ALL
        SELECT o.*, g.starts_at
        FROM master_offers o JOIN shifts sh USING (master_id)
        CROSS JOIN LATERAL generate_series(
            sh.starts_at, sh.ends_at - make_interval(mins => o.minutes),
            make_interval(mins => sh.step_minutes)
        ) AS g(starts_at)
        WHERE NOT o.legacy_slots AND sh.ends_at > :now AND g.starts_at > :now
    ), candidates AS (
        SELECT *, starts_at + make_interval(mins => minutes) AS ends_at
        FROM starts
        WHERE (CAST(:service AS text) IS NULL OR service_id=:service)
          AND (CAST(:master AS bigint) IS NULL OR master_id=:master)
          AND (CAST(:start AS timestamp) IS NULL OR starts_at=:start)
    )
    SELECT * FROM candidates c
    WHERE NOT EXISTS (
        SELECT FROM time_off t WHERE t.master_id=c.master_id
        AND t.starts_at < c.ends_at AND t.ends_at > c.starts_at
    ) AND NOT EXISTS (
        SELECT FROM bookings b WHERE b.status <> 'cancelled'
        AND int8range(b.master_id,b.master_id,'[]') && int8range(c.master_id,c.master_id,'[]')
        AND tsrange(b.starts_at,b.ends_at,'[)') && tsrange(c.starts_at,c.ends_at,'[)')
    )
    ORDER BY starts_at, master_id
""")


def candidates(conn, now, service=None, master=None, start=None):
    return conn.execute(CANDIDATES, dict(now=now, service=service, master=master, start=start))


def apply_plan(engine, plan):
    """Replace one master's future rota inside a single transaction."""
    with engine.begin() as conn:
        if plan.master_id is None:
            master = conn.scalar(text("INSERT INTO masters(name) VALUES (:name) RETURNING id"),
                                 dict(name=plan.name))
        else:
            master = plan.master_id
            conn.execute(text("SELECT id FROM masters WHERE id=:id FOR UPDATE"), dict(id=master)).one()
            conn.execute(text("UPDATE masters SET name=:name, legacy_slots=false WHERE id=:id"),
                         dict(name=plan.name, id=master))
        conn.execute(text("DELETE FROM master_services WHERE master_id=:id"), dict(id=master))
        for offer in plan.services:
            conn.execute(text("""
                INSERT INTO master_services(master_id, service_id, duration_minutes, price_minor)
                VALUES (:master,:service_id,:duration_minutes,:price_minor)
            """), dict(master=master, **offer.model_dump()))
        for table in ("shifts", "time_off"):
            conn.execute(text(f"DELETE FROM {table} WHERE master_id=:id AND starts_at >= :since"),
                         dict(id=master, since=plan.since))
        for shift in plan.shifts:
            conn.execute(text("""
                INSERT INTO shifts(master_id,starts_at,ends_at,step_minutes)
                VALUES (:master,:starts_at,:ends_at,:step_minutes)
            """), dict(master=master, **shift.model_dump()))
        for block in plan.time_off:
            conn.execute(text("""
                INSERT INTO time_off(master_id,starts_at,ends_at,kind)
                VALUES (:master,:starts_at,:ends_at,:kind)
            """), dict(master=master, **block.model_dump()))
        conflict = conn.scalar(text("""
            SELECT EXISTS (
                SELECT FROM bookings b WHERE b.master_id=:id AND b.status <> 'cancelled'
                AND b.ends_at > :since AND (
                    NOT EXISTS (SELECT FROM shifts s WHERE s.master_id=b.master_id
                        AND s.starts_at <= b.starts_at AND s.ends_at >= b.ends_at)
                    OR EXISTS (SELECT FROM time_off t WHERE t.master_id=b.master_id
                        AND t.starts_at < b.ends_at AND t.ends_at > b.starts_at)
                )
            )
        """), dict(id=master, since=plan.since))
        if conflict:
            raise ValueError("График конфликтует с действующей записью. Изменения отменены.")
        return master
