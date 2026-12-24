"""Original 100px transparent line symbols for Telegram custom emoji."""
from pathlib import Path
import cairosvg

OUT = Path(__file__).resolve().parents[1] / "bot" / "assets" / "emoji"
paths = {
    "book": "M78 40V29Q78 18 67 18H21Q10 18 10 29V75Q10 84 21 84H41 M10 39H78 M27 10V26 M60 10V26 M68 49V89 M48 69H88",
    "mine": "M28 18H21Q13 18 13 27V80Q13 89 22 89H76Q85 89 85 80V27Q85 18 76 18H70 M33 10H65V27H33Z M28 46L34 52 43 41 M57 47H71 M28 68L34 74 43 63 M57 69H71",
    "profile": "M50 10a17 17 0 1 1 0 34a17 17 0 1 1 0 -34 M13 87Q13 56 50 56T87 87Z",
    "home": "M8 46L50 10 92 46 M18 39V86H39V59H61V86H82V39",
    "cancel": "M50 10a40 40 0 1 1 0 80a40 40 0 1 1 0 -80 M35 35L65 65 M35 65L65 35",
    "confirm": "M88 46A39 39 0 1 1 67 15 M30 46L46 63 89 18",
    "master": "M50 10a16 16 0 1 1 0 32a16 16 0 1 1 0 -32 M13 88Q13 63 33 55L50 73 67 55Q87 63 87 88 M50 73V88",
    "team": "M38 14a15 15 0 1 1 0 30a15 15 0 1 1 0 -30 M9 84Q10 56 38 56T67 84 M66 15C87 16 87 42 69 44 M73 57Q91 62 91 82",
    "service": "M13 18H32V37H13Z M49 27H88 M13 63H32V82H13Z M49 72H88",
    "cut": "M24 61a13 13 0 1 1 0 26a13 13 0 1 1 0 -26 M76 61a13 13 0 1 1 0 26a13 13 0 1 1 0 -26 M32 63L82 11 M68 63L18 11",
    "style": "M39 10H69L75 41 65 54H32L24 40Z M47 54L39 84Q49 95 56 84L58 54 M43 15L40 32 M57 15L58 32",
    "day": "M12 30Q12 20 22 20H78Q88 20 88 30V78Q88 88 78 88H22Q12 88 12 78Z M12 41H88 M32 10V28 M68 10V28 M30 57h1 M50 57h1 M70 57h1 M30 73h1 M50 73h1",
    "time": "M50 10a40 40 0 1 1 0 80a40 40 0 1 1 0 -80 M50 26V50L69 62",
    "edit": "M11 89L17 64 69 12Q73 8 77 12L88 23Q92 27 88 31L36 83Z M57 25L75 43 M17 64L36 83",
    "history": "M10 15V40H34 M11 40A39 39 0 1 1 16 70 M51 27V51L68 62",
    "delete": "M12 22H88 M35 20V10H65V20 M22 23L27 87H73L78 23 M42 41V68 M58 41V68",
    "repeat": "M12 47V40Q12 24 28 24H85 M69 8L86 24 69 40 M88 53V60Q88 76 72 76H15 M31 60L14 76 31 92",
    "back": "M79 50H18 M46 19L15 50 46 81",
    "next": "M21 50H82 M54 19L85 50 54 81",
    "phone": "M12 18L32 10 43 35 31 45Q39 60 55 69L65 57 90 68 82 88Q29 88 12 18Z",
    "note": "M10 20H90V72H48L25 90V72H10Z M28 39H72 M28 54H55",
    "send": "M9 43L90 10 74 87 42 62 34 79 30 55Z M30 55L68 32 42 62",
    "skip": "M18 18L65 50 18 82Z M81 18V82",
    "save": "M13 13H68L87 32V87H13Z M32 13V38H64V13 M31 87V57H69V87",
}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, path in paths.items():
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">
        <defs><linearGradient id="ice" x1="0" x2="0" y1="0" y2="100" gradientUnits="userSpaceOnUse">
        <stop stop-color="#fff"/><stop offset=".54" stop-color="#ecfcff"/>
        <stop offset="1" stop-color="#58d8ff"/></linearGradient></defs>
        <g fill="none" stroke-linejoin="round" stroke-linecap="round">
        <path d="{path}" stroke="#07295d" stroke-width="13" opacity=".65" transform="translate(0 1)"/>
        <path d="{path}" stroke="#108fff" stroke-width="10" transform="translate(0 1)"/>
        <path d="{path}" stroke="url(#ice)" stroke-width="7.5"/></g></svg>'''
        cairosvg.svg2png(bytestring=svg.encode(), write_to=str(OUT / f"{name}.png"))
