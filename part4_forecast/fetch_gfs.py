"""전날 발표된 날씨 예보를 날짜별로 모은다(미국 해양대기청 GFS, AWS 공개 보관소, 키 필요 없음).

「내일」을 예측할 때 손에 있던 예보만 쓰려고, 전날 15시(KST, 06 UTC)에 시작한 예보만 받는다.
전날 저녁이면 받을 수 있는 예보라 자정에 예측한다는 전제와 맞는다. 나중에 나온 예보나 실측은 쓰지 않는다.
예보 파일은 하나에 수백 MB라 목차(.idx)를 보고 기온 · 일사 부분만 잘라 받는다.

    pip install eccodes
    python part4_forecast/fetch_gfs.py 2025-01-01 2025-12-31 analyst/history/gfs_2025.csv

이미 받은 날은 건너뛰므로 끊기면 다시 돌리면 된다.
칸: 기온_00 ~ 기온_21(3시간마다, ℃), 일사_03_09 · 일사_09_15 · 일사_15_21(그 시간대 평균, W/m²)
"""

import http.client
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import eccodes
import pandas as pd

URL = "https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{d:%Y%m%d}/06/atmos/gfs.t06z.pgrb2.0p50.f{h:03d}"
# 전국 평균을 낼 도시(위도, 경도). 격자가 0.5도(약 50km)라 가장 가까운 점을 쓴다
CITIES = {"서울": (37.57, 126.97), "인천": (37.48, 126.62), "수원": (37.26, 126.98), "춘천": (37.90, 127.74),
          "강릉": (37.75, 128.89), "청주": (36.64, 127.44), "대전": (36.37, 127.37), "전주": (35.84, 127.12),
          "광주": (35.17, 126.89), "대구": (35.88, 128.65), "부산": (35.10, 129.03), "창원": (35.17, 128.57)}
# 06 UTC에서 9시간 뒤가 다음 날 0시(KST)
TEMPS = {9 + h: f"기온_{h:02d}" for h in range(0, 24, 3)}
SUNS = {18: "일사_03_09", 24: "일사_09_15", 30: "일사_15_21"}
COLUMNS = list(TEMPS.values()) + list(SUNS.values())


def get(url, start=None, end=None):
    headers = {} if start is None else {"Range": f"bytes={start}-{end}"}
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
        except (OSError, http.client.HTTPException):  # 중간에 끊긴 것도 다시 받는다
            pass
        time.sleep(2 ** i)
    raise OSError(f"받지 못함: {url}")


def city_mean(message: bytes) -> float:
    g = eccodes.codes_new_from_message(message)
    try:
        near = [eccodes.codes_grib_find_nearest(g, lat, lon)[0]["value"] for lat, lon in CITIES.values()]
    finally:
        eccodes.codes_release(g)
    return sum(near) / len(near)


def fields(run, hour, more=0) -> dict:
    """예보 파일 하나에서 필요한 부분만 잘라 도시 평균을 낸다. more를 주면 그만큼(시간) 더 뒤의 같은 시각을 본다."""
    want = {}
    if hour in TEMPS:
        want[":TMP:2 m above ground:"] = TEMPS[hour]
    if hour in SUNS:
        want[":DSWRF:surface:"] = SUNS[hour]
    url = URL.format(d=run, h=hour + more)
    lines = get(url + ".idx").decode().splitlines()
    out = {}
    for i, line in enumerate(lines):
        for key, name in want.items():
            if key in line:
                start = int(line.split(":")[1])
                end = int(lines[i + 1].split(":")[1]) - 1 if i + 1 < len(lines) else ""
                value = city_mean(get(url, start, end))
                out[name] = round(value - 273.15 if name.startswith("기온") else value, 2)
    return out


def one_day(day) -> dict:
    run = day - pd.Timedelta(days=1)
    row = {"날짜": f"{day:%Y-%m-%d}"}
    try:
        for hour in sorted(set(TEMPS) | set(SUNS)):
            row.update(fields(run, hour))
    except (OSError, eccodes.CodesInternalError) as e:
        print(f"{day:%Y-%m-%d} 건너뜀: {e}", file=sys.stderr)
        return {}
    return row


def later(run, days=range(2, 8)) -> dict:
    """run일 15시에 시작한 예보로 본 며칠 뒤의 날씨. {며칠 뒤: 칸별 값}. 하나라도 못 받으면 멈춘다."""
    jobs = [(a, h) for a in days for h in sorted(set(TEMPS) | set(SUNS))]
    with ThreadPoolExecutor(16) as ex:
        got = list(ex.map(lambda j: fields(run, j[1], 24 * (j[0] - 1)), jobs))
    out = {a: {} for a in days}
    for (a, _), row in zip(jobs, got):
        out[a].update(row)
    return out


def main(first, last, path, one=None, columns=None):
    one, columns = one or one_day, columns or COLUMNS
    path = Path(path)
    old = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["날짜"] + columns)
    days = [d for d in pd.date_range(first, last) if f"{d:%Y-%m-%d}" not in set(old["날짜"])]
    for k in range(0, len(days), 32):  # 32일마다 저장
        with ThreadPoolExecutor(16) as ex:
            rows = [r for r in ex.map(one, days[k:k + 32]) if r]
        if rows:
            new = pd.DataFrame(rows)
            old = (new if old.empty else pd.concat([old, new])).sort_values("날짜")[["날짜"] + columns]
            old.to_csv(path, index=False)
        print(f"{min(k + 32, len(days))}/{len(days)}일", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
