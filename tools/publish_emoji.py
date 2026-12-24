"""Publish the static icon pack once. Run as python -m tools.publish_emoji OWNER_ID."""
import argparse
import json

import requests

from bot.icons import ASSETS, MAPPING, SYMBOLS
from config import Settings


def publish(owner):
    base = "https://api.telegram.org/bot" + Settings().bot_token.get_secret_value() + "/"

    def api(method, **kwargs):
        try:
            return requests.post(base + method, timeout=60, **kwargs).json()
        except (ValueError, requests.RequestException) as exc:
            raise SystemExit(type(exc).__name__) from None

    me = api("getMe")["result"]
    name = "IceBooking_by_" + me["username"]
    lookup = dict(name=name)
    pack = api("getStickerSet", json=lookup)
    if not pack["ok"] and "STICKERSET_INVALID" in pack["description"]:
        stickers = []
        files = {}
        for icon, emoji in SYMBOLS.items():
            filename = icon + ".png"
            files[icon] = (filename, (ASSETS / filename).read_bytes(), "image/png")
            stickers.append(dict(sticker="attach://" + icon, format="static", emoji_list=[emoji]))
        result = api("createNewStickerSet", data=dict(
            user_id=owner, name=name, title="Ice Booking • Онлайн-запись",
            sticker_type="custom_emoji", stickers=json.dumps(stickers, ensure_ascii=False)), files=files)
        if not result["ok"]:
            raise SystemExit(result["description"])
        pack = api("getStickerSet", json=lookup)
    if not pack["ok"]:
        raise SystemExit(pack["description"])
    stickers = pack["result"]["stickers"]
    ids = {icon: sticker["custom_emoji_id"] for icon, sticker in zip(SYMBOLS, stickers, strict=True)}
    if len(set(ids.values())) != len(SYMBOLS):
        raise SystemExit("Unexpected duplicate IDs")
    MAPPING.write_text(json.dumps(ids, indent=2) + "\n")
    print(f"https://t.me/addemoji/{name}", len(ids))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("owner", type=int)
    publish(parser.parse_args().owner)
