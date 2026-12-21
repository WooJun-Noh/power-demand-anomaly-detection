"""한국전력거래소 발전원별 발전량(계통기준)(공공데이터포털 15113384) — 5분 단위, 날짜(baseDate)로 받는다.

발전원 9가지: fuelPwr1 수력 · 2 유류 · 3 유연탄 · 4 원자력 · 5 양수 · 6 가스 · 7 국내탄 · 8 신재생 · 9 태양광(포털 명세).
요청 주소의 상세기능 이름(getPwrAmountByGen)은 다른 KPX API 꼴로 정했다[추론]. 다르면 저장소 Variables에
GEN_URL · GEN_DATE_PARAM을 넣어 바꾼다. 응답은 해석하지 않고 그대로 저장하고, store.load_gen이 읽는다.
"""

import os

from .base import fetch_all_pages, find_key, http_get_json, now_kst, save_raw, saved_rows

NAME = "kpx_gen"
SCHEDULE = "daily"  # collect.py가 이 값으로 hourly/daily에 넣는다
URL = "https://apis.data.go.kr/B552115/PwrAmountByGen/getPwrAmountByGen"
DATE_PARAM = "baseDate"
FUELS = {"fuelPwr1": "수력", "fuelPwr2": "유류", "fuelPwr3": "유연탄", "fuelPwr4": "원자력", "fuelPwr5": "양수",
         "fuelPwr6": "가스", "fuelPwr7": "국내탄", "fuelPwr8": "신재생", "fuelPwr9": "태양광"}


def done(root, day):
    """행이 든 응답을 받았으면 끝. 0건으로 온 날은 뒤 회차가 다시 받는다."""
    return saved_rows(root, NAME, day.isoformat())


def fetch_day(root, key, d, get=http_get_json, keep_empty=True):
    """d 하루를 받아 저장하고 경로를 돌려준다. keep_empty가 False면 0건일 때 저장하지 않고 None."""
    url = os.environ.get("GEN_URL") or URL
    param = os.environ.get("GEN_DATE_PARAM") or DATE_PARAM
    ymd = d.strftime("%Y%m%d")
    pages = fetch_all_pages(url, {"serviceKey": key, "dataType": "json", param: ymd}, rows=300, get=get)
    try:
        total = int(find_key(pages, "totalCount") or 0)
    except ValueError:
        total = 0
    if not keep_empty and total == 0:
        return None
    rec = {"fetched_at": now_kst().isoformat(timespec="seconds"), "date": ymd, "pages": pages}
    return save_raw(root, NAME, d.isoformat(), rec)


def collect(root, key, day, get=http_get_json):
    return f"{NAME}: 저장 {fetch_day(root, key, day, get=get)}"
