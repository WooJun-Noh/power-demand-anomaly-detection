"""기상청 지상(종관, ASOS) 시간자료(공공데이터포털 15057210) — 전일(D-1)까지 제공.

1편은 97개 지점 단순 평균을 썼다. 지점 목록은 1편 ASOS 파일에서 그대로 가져온다.
"""

import csv
import json
import time
from datetime import timedelta
from pathlib import Path

from .base import fetch_all_pages, find_key, http_get_json, now_kst, save_raw

NAME = "kma_asos"
SCHEDULE = "daily"  # collect.py가 이 값으로 hourly/daily에 넣는다
URL = "https://apis.data.go.kr/1360000/AsosHourlyInfoService/getWthrDataList"
STATIONS_FILE = Path(__file__).with_name("asos_stations.csv")
# 저장하는 칸: 시각 · 기온 · 강수 · 풍속 · 습도 · 일조 · 일사 · 적설 · 시정(10m) · 전운량(0~10). 응답 전체(지점당 60여 칸)는 하루 1.3MB가 넘어
# data 브랜치가 1년에 0.5GB 가까이 커지므로 분석에 쓸 만한 칸만 남긴다.
KEEP = ("tm", "ta", "rn", "ws", "hm", "ss", "icsr", "dsnw", "vs", "dc10Tca")
MAX_STREAK = 5  # 이만큼 잇달아 실패하면 멈춤
PAUSE = 0.5  # 지점 사이 쉬는 초 — 서버가 연결을 끊지 않게


def stations():
    with STATIONS_FILE.open(encoding="utf-8") as f:
        return [row["stnId"] for row in csv.DictReader(f)]


def slim(pages):
    """응답 쪽들 → KEEP 칸만 남긴 시간별 줄 목록."""
    rows = []
    for page in pages:
        item = find_key(page, "item") or []
        for it in item if isinstance(item, list) else [item]:
            rows.append({k: it.get(k) for k in KEEP})
    return rows


def _last_hour(path):
    """그날 파일에 든 가장 늦은 시(없으면 -1). 예전 꼴(pages)은 하루치가 다 든 것뿐이라 23으로 본다."""
    top = -1
    for line in path.read_text(encoding="utf-8").splitlines():
        for st in json.loads(line).get("stations", []):
            top = max([top, 23 if "pages" in st else -1] + [int(i["tm"][11:13]) for i in st.get("items", [])])
    return top


def done(root, day):
    """새벽에 받으면 09시까지만 온다(12/17~25에 여드레가 그랬다). 23시 값까지 있어야 다 받은 것으로 본다."""
    path = Path(root) / "raw" / NAME / f"{day.isoformat()}.jsonl"
    return path.exists() and (_last_hour(path) == 23 or not path.read_text(encoding="utf-8").count('"items"'))


def unfinished(root, day, back=14, most=1):
    """day보다 앞선 두 주 가운데 받다 만 날. 하루치에 5분 넘게 걸려, 실행 제한 시간(45분) 안에 끝나게 한 번에 most일만 받는다."""
    past = [day - timedelta(days=n) for n in range(1, back + 1)]
    return [d for d in past if (Path(root) / "raw" / NAME / f"{d.isoformat()}.jsonl").exists() and not done(root, d)][:most]


def collect(root, key, day, get=http_get_json):
    """day 하루(00~23시)를 지점마다 받는다."""
    ymd = day.strftime("%Y%m%d")
    out, failed, streak = [], [], 0
    for stn in stations():
        if streak >= MAX_STREAK:  # 서버가 막힌 것으로 보고 나머지 지점은 건너뜀
            failed.append(stn)
            continue
        params = {
            "serviceKey": key, "dataType": "JSON",
            "dataCd": "ASOS", "dateCd": "HR",
            "startDt": ymd, "startHh": "00", "endDt": ymd, "endHh": "23",
            "stnIds": stn,
        }
        if out or failed:
            time.sleep(PAUSE)
        try:
            pages = fetch_all_pages(URL, params, rows=24, get=get)
        except RuntimeError:  # 한 지점이 실패해도 나머지 지점은 받는다
            failed.append(stn)
            streak += 1
            continue
        streak = 0
        out.append({"stnId": stn, "items": slim(pages)})
    if not out:
        raise RuntimeError(f"{NAME}: 모든 지점 실패 ({len(failed)}개)")
    rec = {"fetched_at": now_kst().isoformat(timespec="seconds"), "date": ymd,
           "stations": out, "failed": failed}
    path = save_raw(root, NAME, day.isoformat(), rec)
    note = f", 실패 {len(failed)}개: {' '.join(failed[:10])}" if failed else ""
    return f"{NAME}: 저장 {path} ({len(out)}개 지점{note})"
