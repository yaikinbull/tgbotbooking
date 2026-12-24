from zoneinfo import ZoneInfo

from config import Settings
from services.booking import BookingService
from services.sheets import Sheets


def booking_service(settings: Settings) -> BookingService:
    if settings.database_url:
        from database.connection import connect
        from database.postgres import PostgresBookings

        return PostgresBookings(connect(settings.database_url.get_secret_value()), ZoneInfo(settings.timezone))
    return Sheets.from_settings(settings)
