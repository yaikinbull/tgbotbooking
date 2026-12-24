from asyncio import to_thread

from bot.cards import HOME, MINE
from services.clients import Profile, clean_name, clean_phone

PROFILE = ("Мой профиль", "profile")
EDIT = ("Изменить анкету", "form")


async def questionnaire(action, event, data, sheets, show):
    uid = event.from_user.id
    draft = data.get("draft", {})
    visit = data.get("visit")
    error = ""
    if action == "profile":
        profile = await to_thread(sheets.profile, uid)
        active = await to_thread(sheets.upcoming, uid)
        details = profile.card(private=True) if profile else "Анкета пока не заполнена."
        details += f"\nTelegram ID — {uid}\nПредстоящих записей: {len(active)}"
        if active:
            first, service = active[0]
            details += f"\nБлижайшая: {service} · {first.date} в {first.time}"
        rows = [[EDIT if profile else ("Заполнить анкету", "form")],
                [MINE, ("История", "history")]]
        if profile:
            rows.append([("Удалить анкету", "erase")])
        return await show("profile", details, rows + [[HOME]])
    if action == "erase":
        return await show("profile", "Удалить имя, телефон и пожелания? Записи сохранятся.",
                          [[("Удалить данные", "erase_yes")], [PROFILE]])
    if action == "erase_yes":
        await to_thread(sheets.save_profile, uid, None)
        return await show("profile", "Анкета удалена. Записи сохранены.", [[PROFILE], [HOME]])
    if action == "form":
        profile = await to_thread(sheets.profile, uid)
        draft = profile.model_dump() if profile else {}
        action = "name"
    if action == "input" or action in ("telegram_name", "skip_note"):
        step = data["screen"]
        try:
            if step == "name":
                draft["name"] = clean_name(event.from_user.full_name if action == "telegram_name" else event.text or "")
                action = "phone"
            elif step == "phone":
                if event.contact and event.contact.user_id != uid:
                    raise ValueError("Отправьте свой контакт или введите номер вручную.")
                draft["phone"] = clean_phone(event.contact.phone_number if event.contact else event.text or "")
                action = "note"
            else:
                value = "" if action == "skip_note" else " ".join((event.text or "").split())
                if len(value) > 180:
                    raise ValueError("Сократите текст до 180 символов.")
                draft["note"] = value
                action = "consent"
        except ValueError as exc:
            error, action = f"{exc}\n\n", step

    async def prompt(step, caption, rows):
        await show(step, error + caption, rows + [[HOME]], draft=draft, visit=visit)

    if action == "name":
        rows = [[("Взять имя из Telegram", "telegram_name")]]
        if draft.get("name"):
            rows.insert(0, [(f"Оставить: {draft['name']}", "phone")])
        await prompt("name", "Как к вам обращаться? Напишите имя сообщением.\n"
                     "Имя и телефон нужны для связи по записи. Анкету увидят сотрудники, обслуживающие запись.", rows)
    elif action == "phone":
        rows = [[("‹ Имя", "name")]]
        if draft.get("phone"):
            rows.insert(0, [(f"Оставить ••• {draft['phone'][-4:]}", "note")])
        await prompt("phone", "Введите номер с кодом страны или отправьте свой контакт через скрепку.", rows)
    elif action == "note":
        rows = [[("Без пожеланий", "skip_note")], [("‹ Телефон", "phone")]]
        if draft.get("note"):
            rows.insert(0, [("Оставить пожелания", "consent")])
        await prompt("note", "Что стоит учесть мастеру? До 180 символов. Пожелания сохранятся для следующих визитов.", rows)
    elif action == "consent":
        await prompt("consent", Profile(**draft).card() + "\n\nСохранить данные для связи по записям? "
                     "Удалить анкету можно в профиле.",
                     [[("Согласен, сохранить", "save_profile")], [("‹ Изменить", "name")]])
