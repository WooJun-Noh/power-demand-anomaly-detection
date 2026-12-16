"""한국전력거래소 오늘전력수급현황(공공데이터포털 15158703) — 오늘 0시부터 지금까지의 5분 값.

매시간 받아 그날 파일을 통째로 덮어쓴다. 한두 회차가 빠져도 다음 회차가 그날 앞부분을 다시 담는다.
자정 직전 회차(23:57 KST)가 그날 마지막 값을 담는다.
"""

import json
from pathlib import Path

from .base import fetch_all_pages, http_get_json, now_kst

NAME = "kpx_today"
SCHEDULE = "hourly"  # collect.py가 이 값으로 hourly/daily에 넣는다
URL = "https://apis.data.go.kr/B552115/Sukub5mToday/getSukub5mToday"


def collect(root, key, get=http_get_json):
    t = now_kst()
    pages = fetch_all_pages(URL, {"serviceKey": key, "dataType": "json"}, rows=1000, get=get)
    rec = {"fetched_at": t.isoformat(timespec="seconds"), "pages": pages}
    path = Path(root) / "raw" / NAME / f"{t:%Y-%m-%d}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return f"{NAME}: 저장 {path}"
