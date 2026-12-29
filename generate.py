"""Open-Meteo の予報から Kindle Voyage 用 (1072x1448, 8bit グレースケール) の PNG を作る。"""
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

LAT, LON, PLACE = 35.68, 139.69, "東京"
W, H = 1072, 1448
MARGIN = 80  # 余白 (px)
JST = timezone(timedelta(hours=9))
FONT_DIR = "/usr/share/fonts/opentype/noto/"


def fetch():
    params = {
        "latitude": LAT, "longitude": LON, "timezone": "Asia/Tokyo", "forecast_days": 5,
        "current": "temperature_2m,weather_code,is_day",
        "hourly": "temperature_2m,precipitation_probability,weather_code,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
    }
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=30) as res:
        return json.load(res)


def font(size, bold=False):
    name = "NotoSansCJK-Bold.ttc" if bold else "NotoSansCJK-Regular.ttc"
    return ImageFont.truetype(FONT_DIR + name, size)


def label(code):
    if code == 0: return "快晴"
    if code == 1: return "晴れ"
    if code == 2: return "晴れ時々曇り"
    if code == 3: return "曇り"
    if code in (45, 48): return "霧"
    if code in (51, 53, 55, 56, 57): return "霧雨"
    if code in (71, 73, 75, 77, 85, 86): return "雪"
    if code >= 95: return "雷雨"
    return "雨"


# ---- アイコン (100x100 の座標で描いて拡大縮小する) ----
def icon(img, code, is_day, x, y, size):
    s = 4 * size / 100  # 4倍で描いて縮小し、輪郭をなめらかにする
    tile = Image.new("L", (size * 4, size * 4), 255)
    d = ImageDraw.Draw(tile)

    def circle(cx, cy, r, fill):
        d.ellipse([(cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s], fill=fill)

    def line(x1, y1, x2, y2, width=5, fill=0):
        d.line([x1 * s, y1 * s, x2 * s, y2 * s], fill=fill, width=max(1, int(width * s)))

    def sun(cx, cy, r):
        import math
        for i in range(8):
            a = math.pi * i / 4
            line(cx + math.cos(a) * r * 1.4, cy + math.sin(a) * r * 1.4,
                 cx + math.cos(a) * r * 1.95, cy + math.sin(a) * r * 1.95)
        circle(cx, cy, r, 0)
        circle(cx, cy, r - 5, 255)

    def moon(cx, cy, r):
        circle(cx, cy, r, 0)
        circle(cx + r * 0.5, cy - r * 0.35, r * 0.85, 255)

    def cloud(dy):
        for grow, fill in ((5, 0), (0, 210)):  # 外形を黒で描き、内側を薄い灰色で塗る
            circle(32, 56 + dy, 16 + grow, fill)
            circle(52, 44 + dy, 22 + grow, fill)
            circle(72, 57 + dy, 15 + grow, fill)
            d.rectangle([32 * s, (56 + dy) * s, 72 * s, (72 + grow + dy) * s], fill=fill)

    orb = sun if is_day else moon
    if code in (0, 1):
        orb(50, 50, 24)
    elif code == 2:
        orb(66, 34, 17)
        cloud(8)
    elif code == 3:
        cloud(0)
    elif code in (45, 48):
        for yy in (30, 45, 60, 75):
            line(15, yy, 85, yy, 7)
    else:
        cloud(-14)
        kind = label(code)
        if kind == "雪":
            for cx, cy in ((30, 76), (50, 87), (70, 76)):
                for dx, dy in ((8, 0), (4, 7), (-4, 7)):
                    line(cx - dx, cy - dy, cx + dx, cy + dy, 3)
        elif kind == "雷雨":
            d.polygon([(p * s, q * s) for p, q in
                       ((52, 62), (38, 82), (49, 82), (43, 99), (66, 74), (53, 74), (61, 62))], fill=0)
        else:
            end = 80 if kind == "霧雨" else 94
            for cx in (34, 52, 70):
                line(cx, 70, cx - 8, end)

    img.paste(tile.resize((size, size), Image.LANCZOS), (x, y))


def render(data, now):
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)

    def text(x, y, s, size, bold=False, anchor="ma", fill=0):
        d.text((x, y), s, font=font(size, bold), fill=fill, anchor=anchor)

    def rule(y):
        d.line([40, y, W - 40, y], fill=0, width=3)

    def pct(v):
        return "--%" if v is None else f"{v}%"

    week = "月火水木金土日"
    cur, hourly, daily = data["current"], data["hourly"], data["daily"]

    # 現在
    text(48, 36, f"{PLACE}  {now.month}月{now.day}日({week[now.weekday()]})", 52, True, "la")
    icon(img, cur["weather_code"], cur["is_day"], 110, 140, 300)
    text(740, 140, f"{round(cur['temperature_2m'])}°", 210, True)
    text(740, 390, label(cur["weather_code"]), 56)
    text(W // 2, 490, f"今日の最高 {round(daily['temperature_2m_max'][0])}°  "
                      f"最低 {round(daily['temperature_2m_min'][0])}°  "
                      f"降水確率 {pct(daily['precipitation_probability_max'][0])}", 42)
    rule(580)

    # 3時間ごと (現在より後の6コマ)
    times = [datetime.fromisoformat(t).replace(tzinfo=JST) for t in hourly["time"]]
    start = next(i for i, t in enumerate(times) if t > now)
    col = (W - 80) // 6
    for n, i in enumerate(range(start, start + 18, 3)):
        cx = 40 + col * n + col // 2
        text(cx, 605, f"{times[i].hour}時", 38)
        icon(img, hourly["weather_code"][i], hourly["is_day"][i], cx - 62, 660, 124)
        text(cx, 795, f"{round(hourly['temperature_2m'][i])}°", 56, True)
        text(cx, 875, pct(hourly["precipitation_probability"][i]), 36)
    rule(945)

    # 明日から4日分
    for n, i in enumerate(range(1, 5)):
        day = datetime.fromisoformat(daily["time"][i])
        y = 960 + n * 108
        mid = y + 52
        text(60, mid, f"{day.month}/{day.day}({week[day.weekday()]})", 46, anchor="lm")
        icon(img, daily["weather_code"][i], 1, 340, y, 104)
        text(625, mid, f"{round(daily['temperature_2m_max'][i])}°", 56, True, "rm")
        text(660, mid, "/", 46, anchor="mm")
        text(695, mid, f"{round(daily['temperature_2m_min'][i])}°", 56, anchor="lm")
        text(W - 60, mid, pct(daily["precipitation_probability_max"][i]), 46, anchor="rm")

    text(48, H - 20, "Weather data: Open-Meteo.com", 28, anchor="ld")
    text(W - 48, H - 20, f"取得 {now:%m/%d %H:%M}", 32, True, "rd")
    return img

def add_margin(img):
    scale = min((W - 2 * MARGIN) / W, (H - 2 * MARGIN) / H)
    small = img.resize((round(W * scale), round(H * scale)), Image.LANCZOS)
    canvas = Image.new("L", (W, H), 255)
    canvas.paste(small, ((W - small.width) // 2, (H - small.height) // 2))
    return canvas

if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "public/weather.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    add_margin(render(fetch(), datetime.now(JST))).save(out)
    print("saved", out)
