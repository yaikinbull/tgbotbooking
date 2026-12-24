"""Generate owner dashboard banners using the client illustration system."""
from draw_menus import block, dot, draw, icons, line, list_icon, paper, titles

icons.update({
    "admin": block(-136,-124,116,110,24)+block(4,-124,125,110,24,"ice")
             +block(-136,10,116,110,24,"ice")+block(4,10,125,110,24),
    "appointments": icons["day"],
    "clients": icons["masters"],
    "client_card": block(-146,-94,292,188,28)+dot(-77,-16,30)
                   +block(-122,20,90,44,21,"ice")+line("M0 -34H98 M0 20H66",13),
    "catalog": icons["service"],
    "team": icons["profile"]+dot(97,-90,45,"blue")+line("M97 -111V-69 M76 -90H118",12),
    "schedule": icons["time"],
    "stats": block(-124,19,61,101,16)+block(-29,-66,61,186,16,"ice")
             +block(66,-126,61,246,16)+line("M-128 -40L-51 -122 M-117 -122H-51V-62",14),
    "settings": paper+list_icon,
    "admin_edit": icons["name"],
})
labels = {
    "admin":"ПАНЕЛЬ УПРАВЛЕНИЯ", "appointments":"ВСЕ ЗАПИСИ", "clients":"БАЗА КЛИЕНТОВ",
    "client_card":"КАРТОЧКА КЛИЕНТА", "catalog":"МОИ УСЛУГИ", "team":"МОЯ КОМАНДА",
    "schedule":"РАБОЧИЕ ЧАСЫ", "stats":"ОБЗОР ЗАПИСЕЙ", "settings":"НАСТРОЙКИ БОТА",
    "admin_edit":"ВВОД ДАННЫХ",
}
titles.update(labels)
for i, key in enumerate(labels):
    draw(key, i+30)
