"""기상청 지상(종관, ASOS) 시간자료(공공데이터포털 15057210) — 전일(D-1)까지 제공.

1편은 97개 지점 단순 평균을 썼다. 지점 목록은 1편 ASOS 파일에서 그대로 가져온다.
"""

import csv
from pathlib import Path

from .base import fetch_all_pages, http_get_json, now_kst, save_raw

NAME = "kma_asos"
URL = "https://apis.data.go.kr/1360000/AsosHourlyInfoService/getWthrDataList"
STATIONS_FILE = Path(__file__).with_name("asos_stations.csv")


def stations():
    with STATIONS_FILE.open(encoding="utf-8") as f:
        return [row["stnId"] for row in csv.DictReader(f)]


def collect(root, key, day, get=http_get_json):
    """day 하루(00~23시)를 지점마다 받는다."""
    ymd = day.strftime("%Y%m%d")
    out = []
    for stn in stations():
        params = {
            "serviceKey": key, "dataType": "JSON",
            "dataCd": "ASOS", "dateCd": "HR",
            "startDt": ymd, "startHh": "00", "endDt": ymd, "endHh": "23",
            "stnIds": stn,
        }
        pages = fetch_all_pages(URL, params, rows=24, get=get)
        out.append({"stnId": stn, "pages": pages})
    rec = {"fetched_at": now_kst().isoformat(timespec="seconds"), "date": ymd, "stations": out}
    path = save_raw(root, NAME, day.isoformat(), rec)
    return f"{NAME}: 저장 {path} ({len(out)}개 지점)"
