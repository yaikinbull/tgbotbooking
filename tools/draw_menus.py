"""Generate original Telegram cards. Requires CairoSVG, Pillow and Open Sans ExtraBold Italic."""
import io

import random
from pathlib import Path

import cairosvg
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "bot" / "assets"
FONT = "/usr/share/fonts/truetype/open-sans/OpenSans-ExtraBoldItalic.ttf"
HEAD = '''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="600">
<defs>
<radialGradient id="bg" cx=".76" cy=".49" r=".7">
<stop stop-color="#1067c4"/><stop offset=".27" stop-color="#093576"/>
<stop offset=".68" stop-color="#081938"/><stop offset="1" stop-color="#050f22"/></radialGradient>
<linearGradient id="ice" x2=".28" y2="1"><stop stop-color="white"/>
<stop offset=".48" stop-color="#cbf6ff"/><stop offset="1" stop-color="#6bbaff"/></linearGradient>
<linearGradient id="blue" x2=".7" y2="1"><stop stop-color="#74f6ff"/>
<stop offset=".46" stop-color="#128bff"/><stop offset="1" stop-color="#253fd3"/></linearGradient>
<linearGradient id="deep" x2="1" y2="1"><stop stop-color="#124da1"/>
<stop offset="1" stop-color="#07184e"/></linearGradient>
</defs><rect width="1280" height="600" fill="url(#bg)"/>'''


def line(path, w=19, c="#e1fbff"):
    return f'<path d="{path}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'


def block(x,y,w,h,r=20,c="blue"):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="url(#{c})" stroke="#adfaff" stroke-width="3"/>'


def dot(x,y,r,c="ice"):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#{c})"/>'


def spark(x,y,r):
    return f'<path transform="translate({x} {y}) scale({r/20})" fill="#d9ffff" d="M0 -20Q2 -2 17 0Q2 2 0 20Q-2 2 -17 0Q-2 -2 0 -20"/>'


def scene(seed):
    rng = random.Random(seed)
    svg = HEAD
    for i in range(110):
        x,y = rng.randrange(1280),rng.randrange(600)
        if x>700 or y<105 or y>475:
            svg += f'<circle cx="{x}" cy="{y}" r="{rng.uniform(.5,2.4)}" opacity=".45" fill="#86dfff"/>'
    for i in range(24):
        svg += line(f'M-20 {530+i*6} C480 {650+i*4} 805 {450+i*11} 1300 {40+i*6}',1.1,'#0e4789')
    for radius in (220,254,330):
        svg += f'<circle cx="966" cy="300" r="{radius}" opacity=".28" fill="none" stroke="#5ac6ff" stroke-width="2"/>'
    for a in range(0,360,6):
        svg += f'<g transform="rotate({a} 966 300)">'+line('M966 41v'+str(12 if a%30==0 else 4),2,'#439cdc')+'</g>'
    for x,y,r in [(761,135,22),(1160,429,32),(1183,163,10),(791,487,14),(1091,64,10)]:
        svg += spark(x,y,r)
    for i in range(3):
        svg += f'<path d="M{87+i*21} 68h14l-13 30H{74+i*21}Z" fill="url(#blue)"/>'
    return svg


check = line('M-65 0l44 46 95 -98',28)
cross = line('M-50 -50L50 50M-50 50L50 -50',26)
clock = dot(0,0,131)+dot(0,0,114,'deep')
for a in range(0,360,30):
    clock += f'<g transform="rotate({a})">'+line("M0 -96v9",7)+'</g>'
clock += line('M0 -57V0L44 25',16)+dot(0,0,14,'blue')
cal = block(-132,-111,264,238,39)+block(-120,-51,240,166,26,'deep')+line('M-70 -133v46M70 -133v46',20)
paper = block(-110,-138,220,276,32,'ice')+block(-50,-150,100,40,16,'blue')
list_icon = ''.join(dot(-67,y,10,'blue')+line(f'M-31 {y}h95',12,'#0759bd') for y in (-55,0,55))
icons = {
    "masters": dot(-57,-37,52)+block(-143,30,172,78,38)+dot(49,-63,64)+block(-54,20,211,104,50),
    "name": paper+list_icon+line("M20 110L128 -6",32,"#075fc7")+line("M26 104L125 -5",16),
    "phone": block(-89,-148,178,296,36)+block(-75,-130,150,260,28,"deep")+line("M-23 -111h46",9)+dot(0,105,10)+line("M-40 -35Q-38 27 35 48",24)+line("M-27 -44l-16 7M33 44l9 -15",23),
    "note": block(-136,-115,272,210,48)+line("M-63 87v49l60 -49",17)+dot(-63,-10,14)+dot(0,-10,14)+dot(63,-10,14),
    "consent": paper+check.replace("#e1fbff","#0971cc"),
    "history": clock+line("M-145 -55l13 57 42 -37",17),

    "home": cal+line('M-56 34l36 35 73 -81',23),
    "service": ''.join(block(-128,y,256,66,21)+dot(-92,y+33,14)+line(f'M-53 {y+33}h133',10) for y in (-120,-33,54)),
    "day": cal+''.join(block(x,y,39,39,9,'blue' if x==-30 and y==48 else 'ice') for y in (-19,48) for x in (-79,-20,39)),
    "time": clock,
    "review": paper+line('M-64 -58H60M-64 -18H20',12,'#105ab4')+line('M-40 54l30 28 62 -66',17,'#007bdc'),
    "mine": block(-143,-100,200,234,24)+paper+list_icon,
    "pending": line('M-104 -124H104M-104 124H104',24)+line('M-81 -107Q-80 -25 0 0Q80 25 81 107M81 -107Q80 -25 0 0Q-80 25 -81 107',16)+line('M-38 -65H38L0 -29Z',9,'#73f8ff')+line('M-46 91H46L0 55Z',12),
    "success": dot(0,0,132,'ice')+dot(0,0,117,'blue')+check,
    "cancel": cal+line('M-33 -5l70 70M37 -5l-70 70',18),
    "cancelled": dot(0,0,130)+dot(0,0,115,'deep')+cross,
    "empty": block(-117,-98,234,216,34)+line('M-69 11H69',22),
    "profile": dot(0,-62,68)+block(-119,23,238,102,50),
    "error": dot(0,0,127,'blue')+line("M0 -62V16",26)+dot(0,66,14),
}
titles = dict(masters="ВЫБЕРИТЕ МАСТЕРА", name="ВАШЕ ИМЯ", phone="ВАШ ТЕЛЕФОН",
              note="ВАШИ ПОЖЕЛАНИЯ", consent="ПРОВЕРЬТЕ АНКЕТУ", history="ИСТОРИЯ ЗАПИСЕЙ", home="ОНЛАЙН ЗАПИСЬ", service="ВЫБЕРИТЕ УСЛУГУ", day="ВЫБЕРИТЕ ДАТУ",
              time="ВЫБЕРИТЕ ВРЕМЯ", review="ПРОВЕРЬТЕ ЗАПИСЬ", mine="МОИ ЗАПИСИ",
              pending="ЗАЯВКА ОТПРАВЛЕНА", success="ЗАПИСЬ ПОДТВЕРЖДЕНА",
              cancel="ОТМЕНИТЬ ЗАПИСЬ?", cancelled="ЗАПИСЬ ОТМЕНЕНА", empty="НЕТ МЕСТ",
              profile="МОЙ ПРОФИЛЬ", error="ПОВТОРИТЕ ПОЗЖЕ")


def draw(key, seed):
    svg = scene(seed)
    for n in range(24,0,-3):
        svg += f'<g transform="translate({966+n*.55} {300+n}) rotate(-11)" opacity=".16">{icons[key]}</g>'
    svg += f'<g transform="translate(966 300) rotate(-11)">{icons[key]}</g></svg>'
    raw = cairosvg.svg2png(bytestring=svg.encode(), scale=2)
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    d = ImageDraw.Draw(image)
    d.text((316,123),"З А П И С Ь   /   О Н Л А Й Н",font=ImageFont.truetype(FONT,41),fill="#8ecfff")
    for i,word in enumerate(titles[key].split()):
        font = ImageFont.truetype(FONT, 305)
        mask = Image.new("L",(3600,500))
        ImageDraw.Draw(mask).text((40,0),word,font=font,fill=255)
        mask = mask.crop(mask.getbbox())
        h = min(234, int(1330*mask.height/mask.width/0.8))
        w = min(1290,int(mask.width*h/mask.height*.82))
        mask = mask.resize((w,h),Image.Resampling.LANCZOS)
        ink = Image.new("RGB",(w,h),"white")
        if i:
            pen = ImageDraw.Draw(ink)
            for y in range(h):
                pen.line((0,y,w,y),fill=(int(81-72*y/h),int(215-90*y/h),255))
        image.paste(ink,(144,586-h if not i else 630),mask)
    for i in range(5):
        active = ["service","masters","day","time","review"]
        if key in active:
            d.rounded_rectangle((155+i*119,1000,251+i*119,1012),6,
                                fill="#5edcff" if i<=active.index(key) else "#244878")
    image.resize((1280,600),Image.Resampling.LANCZOS).save(OUT/f"{key}.jpg",quality=94,subsampling=0)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for i,key in enumerate(titles):
        draw(key,i)
