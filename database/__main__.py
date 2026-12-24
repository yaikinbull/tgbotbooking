import argparse
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from services.rota import Plan
from database.schedule import apply_plan
from database.connection import connect, migrate
from database.postgres import import_calendar
from services.booking import Calendar


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    database_url: SecretStr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["upgrade", "import-json", "apply-plan"])
    parser.add_argument("--file", type=Path, default=Path("data/calendar.json"))
    parser.add_argument("--minutes", type=int, default=60)
    args = parser.parse_args()
    engine = connect(DatabaseSettings().database_url.get_secret_value())
    if args.command == "upgrade":
        migrate(engine)
    elif args.command == "apply-plan":
        plan = Plan.model_validate_json(args.file.read_bytes())
        print("master_id =", apply_plan(engine, plan))
    else:
        calendar = Calendar.model_validate_json(args.file.read_bytes())
        import_calendar(engine, calendar, args.minutes)
        print(f"Услуг {len(calendar.services)}, записей {len(calendar.bookings)}")


if __name__ == "__main__":
    main()
