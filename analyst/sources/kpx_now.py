"""한국전력거래소 현재전력수급현황(5분 단위 현재값) — 매시간 받아 직접 쌓는다.

날짜를 골라 과거 전국 수요를 받는 API가 없어서, 이 프로그램이 스스로 시계열을 만든다.
요청 주소는 공공데이터포털 페이지(15158704)에 그림으로만 있어, 활용신청 뒤 마이페이지에서 확인했다.
주소가 바뀌면 저장소 변수 KPX_NOW_URL 로 덮어쓴다.
"""

import os

from .base import fetch_all_pages, http_get_json, now_kst, save_raw

NAME = "kpx_now"
SCHEDULE = "hourly"  # collect.py가 이 값으로 hourly/daily에 넣는다
URL_ENV = "KPX_NOW_URL"
URL = "https://apis.data.go.kr/B552115/sukub5mMaxDatetime2/getSukub5mMaxDatetime2"


def collect(root, key, get=http_get_json):
    url = os.environ.get(URL_ENV, "").strip() or URL
    t = now_kst()
    pages = fetch_all_pages(url, {"serviceKey": key, "dataType": "json"}, rows=100, get=get)
    rec = {"fetched_at": t.isoformat(timespec="seconds"), "pages": pages}
    path = save_raw(root, NAME, t.strftime("%Y-%m-%d"), rec)
    return f"{NAME}: 저장 {path}"
