"""한국전력거래소 시간별 계통한계가격(SMP) 및 수요예측(공공데이터포털 15131225).

상세기능 getSmpWithForecastDemand(우준 2026-12-16). 하루 1번 23시경에 다음 날 값이 올라오므로,
매일 09:40 회차에서 어제(day)와 오늘(day+1) 두 날을 받는다 — 오늘 값은 하루 전 예측, 어제 값은 실제와 견줄 짝.
요청 주소의 서비스 이름과 날짜 변수 이름은 포털 명세가 그림뿐이라 다른 KPX API의 꼴(B552115/<서비스>/<기능>)로
정했다[추론]. 다르면 저장소 Variables에 SMP_URL · SMP_DATE_PARAM을 넣어 바꾼다.
"""

import os
from datetime import timedelta

from .base import fetch_all_pages, find_key, http_get_json, now_kst, save_raw, saved_rows

NAME = "kpx_smp"
SCHEDULE = "daily"  # collect.py가 이 값으로 hourly/daily에 넣는다
URL = "https://apis.data.go.kr/B552115/SmpWithForecastDemand/getSmpWithForecastDemand"
DATE_PARAM = "date"


def done(root, day):
    """어제와 오늘(day+1) 둘 다 행이 든 응답을 받았으면 끝. 0건으로 온 날은 뒤 회차가 다시 받는다."""
    return all(saved_rows(root, NAME, d.isoformat()) for d in (day, day + timedelta(days=1)))


def fetch_day(root, key, d, get=http_get_json, keep_empty=True):
    """d 하루를 받아 저장하고 경로를 돌려준다. keep_empty가 False면 0건일 때 저장하지 않고 None."""
    url = os.environ.get("SMP_URL") or URL
    param = os.environ.get("SMP_DATE_PARAM") or DATE_PARAM
    ymd = d.strftime("%Y%m%d")
    pages = fetch_all_pages(url, {"serviceKey": key, "dataType": "json", param: ymd}, rows=100, get=get)
    try:
        total = int(find_key(pages, "totalCount") or 0)
    except ValueError:
        total = 0
    if not keep_empty and total == 0:
        return None
    rec = {"fetched_at": now_kst().isoformat(timespec="seconds"), "date": ymd, "pages": pages}
    return save_raw(root, NAME, d.isoformat(), rec)


def collect(root, key, day, get=http_get_json):
    out = []
    for d in (day, day + timedelta(days=1)):
        if not saved_rows(root, NAME, d.isoformat()):
            out.append(str(fetch_day(root, key, d, get=get)))
    return f"{NAME}: 저장 {', '.join(out)}"
