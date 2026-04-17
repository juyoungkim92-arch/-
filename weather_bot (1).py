import os
import requests
import schedule
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

# ── 환경변수 ──────────────────────────────────────────────
KMA_API_KEY    = os.getenv("KMA_API_KEY")     # 기상청 API 키
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")  # 텔레그램 봇 토큰
CHAT_ID        = os.getenv("CHAT_ID")         # 내 텔레그램 chat_id

# ── 지역 격자 좌표 (기상청 기준) ─────────────────────────
# 서울 기본값. 내 지역 좌표: https://www.kma.go.kr/kma/fltr/grid_info.jsp
NX = 60
NY = 127

SEND_TIME = "07:00"  # 매일 발송 시각 (24시간제)


# ── 기상청 단기예보 조회 ──────────────────────────────────
def get_forecast():
    """기상청 단기예보 API를 호출해 오늘 날씨 데이터를 반환합니다."""
    now = datetime.now()

    # 기상청 발표 시각: 0200/0500/0800/1100/1400/1700/2000/2300
    base_times = ["2300", "2000", "1700", "1400", "1100", "0800", "0500", "0200"]
    current_hhmm = int(now.strftime("%H%M"))

    base_date = now.strftime("%Y%m%d")
    base_time = "0200"
    for bt in base_times:
        if current_hhmm >= int(bt):
            base_time = bt
            break
    else:
        base_date = (now - timedelta(days=1)).strftime("%Y%m%d")
        base_time = "2300"

    url = "http://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst"
    params = {
        "serviceKey": KMA_API_KEY,
        "pageNo":     1,
        "numOfRows":  1000,
        "dataType":   "JSON",
        "base_date":  base_date,
        "base_time":  base_time,
        "nx":         NX,
        "ny":         NY,
    }

    resp = requests.get(url, params=params, timeout=10)
    resp.raise_for_status()
    items = resp.json()["response"]["body"]["items"]["item"]

    today = now.strftime("%Y%m%d")
    today_items = [i for i in items if i["fcstDate"] == today]

    data: dict = {}
    for item in today_items:
        data.setdefault(item["category"], {})[item["fcstTime"]] = item["fcstValue"]

    return data


# ── 날씨 데이터 → 메시지 변환 ─────────────────────────────
SKY_MAP = {"1": "맑음 ☀️", "3": "구름많음 ⛅", "4": "흐림 ☁️"}
PTY_MAP = {"0": "", "1": "비 🌧", "2": "비/눈 🌨", "3": "눈 ❄️", "4": "소나기 🌦"}


def pick(data: dict, category: str, fallback: str = "N/A") -> str:
    d = data.get(category, {})
    for t in ["0900", "1200", "1800", "0600"]:
        if t in d:
            return d[t]
    return next(iter(d.values()), fallback) if d else fallback


def build_message(data: dict) -> str:
    today_str = datetime.now().strftime("%Y년 %m월 %d일 (%a)")

    tmp = pick(data, "TMP")
    tmn = pick(data, "TMN")
    tmx = pick(data, "TMX")
    pop = pick(data, "POP")
    sky = SKY_MAP.get(pick(data, "SKY"), "알수없음")
    pty = PTY_MAP.get(pick(data, "PTY"), "")
    wsd = pick(data, "WSD")
    reh = pick(data, "REH")

    weather_icon = pty if pty else sky

    lines = [
        f"🌤 {today_str} 날씨 알림",
        "─" * 22,
        f"{weather_icon}",
        f"🌡 현재 기온    {tmp}°C",
        f"🔽 최저 / 최고  {tmn}°C / {tmx}°C",
        f"💧 강수확률     {pop}%",
        f"💨 풍속         {wsd} m/s",
        f"☁️ 습도         {reh}%",
        "─" * 22,
        "오늘도 좋은 하루 보내세요! 😊",
    ]
    return "\n".join(lines)


# ── 텔레그램 발송 ─────────────────────────────────────────
def send_telegram(message: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    resp = requests.post(url, json={"chat_id": CHAT_ID, "text": message}, timeout=10)
    resp.raise_for_status()
    print(f"[{datetime.now():%H:%M}] 메시지 발송 완료")


# ── 메인 작업 ─────────────────────────────────────────────
def job():
    try:
        data    = get_forecast()
        message = build_message(data)
        send_telegram(message)
    except Exception as e:
        error_msg = f"⚠️ 날씨 조회 실패: {e}"
        print(error_msg)
        try:
            send_telegram(error_msg)
        except Exception:
            pass


# ── 스케줄 등록 & 실행 ────────────────────────────────────
if __name__ == "__main__":
    print(f"✅ 날씨봇 시작 → 매일 {SEND_TIME} 발송")
    job()  # 시작 즉시 1회 실행 (동작 확인용)

    schedule.every().day.at(SEND_TIME).do(job)

    while True:
        schedule.run_pending()
        time.sleep(30)
