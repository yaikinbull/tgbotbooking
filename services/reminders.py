"""Persistent delivery leases. All bot API calls happen outside DB transactions."""
import asyncio
import logging
from datetime import datetime, timezone

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from sqlalchemy import text


class Reminders:
    def __init__(self, engine, zone):
        self.engine = engine
        self.zone = zone

    def claim(self, now):
        with self.engine.begin() as conn:
            return conn.execute(text("""
                WITH due AS (
                    SELECT b.*, h.hours FROM bookings b CROSS JOIN (VALUES (24),(2)) h(hours)
                    LEFT JOIN reminders r ON r.booking_id=b.id AND r.starts_at=b.starts_at
                        AND r.hours=h.hours
                    WHERE b.status='confirmed'
                      AND b.starts_at > timezone(:zone,:now)
                      AND b.starts_at <= timezone(:zone,:now) + interval '25 hours'
                      AND (b.starts_at AT TIME ZONE :zone) - make_interval(hours=>h.hours)
                          BETWEEN :now - interval '1 hour' AND :now
                      AND b.created_at <= (b.starts_at AT TIME ZONE :zone) - make_interval(hours=>h.hours)
                      AND r.sent_at IS NULL AND (r.retry_at IS NULL OR r.retry_at <= :now)
                      AND coalesce(r.attempts,0) < 5
                    ORDER BY b.starts_at,b.id LIMIT 1 FOR UPDATE OF b SKIP LOCKED
                ), lease AS (
                    INSERT INTO reminders(booking_id, starts_at, hours, attempts, retry_at)
                    SELECT id, starts_at, hours, 1, :now + interval '2 minutes' FROM due
                    ON CONFLICT (booking_id,starts_at,hours) DO UPDATE SET
                        attempts=reminders.attempts+1, retry_at=excluded.retry_at
                    WHERE reminders.sent_at IS NULL AND reminders.retry_at <= :now
                        AND reminders.attempts < 5
                    RETURNING *
                )
                SELECT lease.*, due.user_id, due.service_name FROM lease JOIN due ON due.id=lease.booking_id
            """), dict(now=now, zone=self.zone.key)).mappings().first()

    def finish(self, job, now, success, delay, permanent):
        with self.engine.begin() as conn:
            conn.execute(text("""
                UPDATE reminders SET sent_at=CASE WHEN :success THEN CAST(:now AS timestamptz) END,
                    retry_at=:now + make_interval(secs=>:delay),
                    attempts=CASE WHEN :permanent THEN 5 ELSE attempts END
                WHERE booking_id=:booking_id AND starts_at=:starts_at AND hours=:hours
                    AND attempts=:attempts
            """), dict(**job, now=now, success=success, delay=delay, permanent=permanent))

    async def deliver(self, bot, now=None):
        now = now or datetime.now(timezone.utc)
        job = await asyncio.to_thread(self.claim, now)
        if not job:
            return False
        success = permanent = False
        delay = 30 * 2 ** (job["attempts"] - 1)
        try:
            await asyncio.wait_for(bot.send_message(
                job["user_id"], f"Напоминание о записи · {job['service_name']}\n"
                f"{job['starts_at']:%Y-%m-%d в %H:%M} ({self.zone.key})\n/my"
            ), timeout=30)
            success = True
        except (TelegramForbiddenError, TelegramBadRequest):
            permanent = True
        except TelegramRetryAfter as exc:
            delay = max(delay, exc.retry_after)
        except Exception as exc:
            logging.warning("Ошибка доставки: %s", type(exc).__name__)
        await asyncio.to_thread(self.finish, job, now, success, delay, permanent)
        return True

    async def run(self, bot):
        while True:
            try:
                busy = await self.deliver(bot)
            except Exception as exc:
                logging.error("Планировщик: %s", type(exc).__name__)
                busy = False
            await asyncio.sleep(0.1 if busy else 15)
