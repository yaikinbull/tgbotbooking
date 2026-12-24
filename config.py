import os
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import PositiveInt, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def secrets_directory() -> Path | None:
    if override := os.getenv("BOT_SECRETS_DIR"):
        return Path(override)
    for path in (Path("/workspace/secrets/tgboyzapisi"), Path("secrets")):
        if path.is_dir():
            return path
    return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", env_ignore_empty=True,
        extra="ignore", hide_input_in_errors=True, secrets_dir=secrets_directory(),
    )

    database_url: SecretStr | None = None
    redis_url: SecretStr | None = None
    reminders_enabled: bool = False
    auto_delete_input: bool = True
    rate_limit: PositiveInt = 15
    bot_token: SecretStr
    panel_owner_id: PositiveInt | None = None
    admin_chat_id: PositiveInt | None = None
    use_mock_sheets: bool = True
    spreadsheet_id: str = ""
    credentials_path: Path = Path("credentials.json")
    timezone: str = "Europe/Moscow"

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError:
            raise ValueError("Неизвестный часовой пояс TIMEZONE") from None
        return value

    @model_validator(mode="after")
    def check_google(self):
        if not self.database_url and not self.use_mock_sheets:
            directory = self.model_config.get("secrets_dir")
            if directory and self.credentials_path == Path("credentials.json") and not self.credentials_path.is_file():
                self.credentials_path = Path(directory) / "credentials.json"
            if not self.spreadsheet_id or not self.credentials_path.is_file():
                raise ValueError("Проверьте SPREADSHEET_ID и файл CREDENTIALS_PATH")
        return self
