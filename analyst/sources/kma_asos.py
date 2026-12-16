"""기상청 지상(종관, ASOS) 시간자료(공공데이터포털 15057210) — 전일(D-1)까지 제공.

1편은 97개 지점 단순 평균을 썼다. 지점 목록은 1편 ASOS 파일에서 그대로 가져온다.
"""

import csv
import time
from pathlib import Path

from .base import fetch_all_pages, http_get_json, now_kst, save_raw

NAME = "kma_asos"
URL = "https://apis.data.go.kr/1360000/AsosHourlyInfoService/getWthrDataList"
STATIONS_FILE = Path(__file__).with_name("asos_stations.csv")
MAX_STREAK = 5  # 이만큼 잇달아 실패하면 멈춤
PAUSE = 0.5  # 지점 사이 쉬는 초 — 서버가 연결을 끊지 않게


def stations():
    with STATIONS_FILE.open(encoding="utf-8") as f:
        return [row["stnId"] for row in csv.DictReader(f)]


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
        out.append({"stnId": stn, "pages": pages})
    if not out:
        raise RuntimeError(f"{NAME}: 모든 지점 실패 ({len(failed)}개)")
    rec = {"fetched_at": now_kst().isoformat(timespec="seconds"), "date": ymd,
           "stations": out, "failed": failed}
    path = save_raw(root, NAME, day.isoformat(), rec)
    note = f", 실패 {len(failed)}개: {' '.join(failed[:10])}" if failed else ""
    return f"{NAME}: 저장 {path} ({len(out)}개 지점{note})"
