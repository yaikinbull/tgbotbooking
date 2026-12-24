"""Client details and validation shared between storage backends."""
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import BaseModel, Field, field_validator


class Master(BaseModel):
    id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=60)
    services: list[str] | None = None


def clean_name(value: str) -> str:
    value = " ".join(value.split())
    if not (2 <= len(value) <= 60 and any(c.isalpha() for c in value)
            and all(c.isalpha() or c in " -'’" for c in value)):
        raise ValueError("Введите имя буквами, от 2 до 60 символов.")
    return value


def clean_phone(value: str) -> str:
    phone = re.sub(r"[\s().-]", "", value)
    if re.fullmatch(r"8[0-9]{10}", phone):
        phone = "+7" + phone[1:]
    if re.fullmatch(r"7[0-9]{10}", phone):
        phone = "+" + phone
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
        raise ValueError("Укажите телефон с кодом страны, например +7 900 000 00 00.")
    return phone


class Profile(BaseModel):
    name: str
    phone: str
    note: str = Field(default="", max_length=180)

    _name = field_validator("name")(clean_name)
    _phone = field_validator("phone")(clean_phone)

    def card(self, private=False):
        phone = "••• " + self.phone[-4:] if private else self.phone
        return f"{self.name}\nТелефон: {phone}" + (f"\nПожелания: {self.note}" if self.note else "")


class LocalProfiles:
    def __init__(self, path: Path):
        self.path = path

    def get(self, user_id: int) -> Profile | None:
        file = self.path / f"{user_id}.json"
        return Profile.model_validate_json(file.read_bytes()) if file.exists() else None

    def save(self, user_id: int, profile: Profile | None):
        self.path.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = self.path / f"{user_id}.json"
        if profile is None:
            target.unlink(missing_ok=True)
            return
        with NamedTemporaryFile(dir=self.path, delete=False) as tmp:
            tmp.write(profile.model_dump_json().encode())
        Path(tmp.name).replace(target)
