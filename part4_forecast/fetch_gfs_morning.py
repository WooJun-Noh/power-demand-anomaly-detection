"""가격 예측용 날씨 예보: 전날 새벽 3시(KST, 이틀 전 18 UTC)에 시작한 GFS 예보를 날짜별로 모은다.

내일 전력가격은 오늘 낮이나 저녁에 정해져 발표되므로, 수요 예측(fetch_gfs.py)이 쓰는 15시 시작 예보는 너무 늦다.
03시 예보는 오전 9시쯤이면 받을 수 있다. 받는 방법과 칸 이름은 fetch_gfs.py와 같다.

    pip install eccodes
    python part4_forecast/fetch_gfs_morning.py 2025-01-01 2025-12-31 analyst/history/gfs_morning_2025.csv
"""

import sys

import pandas as pd

import fetch_gfs

# 이틀 전 18 UTC에서 21시간 뒤가 예측할 날 0시(KST)
TEMPS = {21 + h: f"기온_{h:02d}" for h in range(0, 24, 3)}
SUNS = {30: "일사_03_09", 36: "일사_09_15", 42: "일사_15_21"}
URL = "https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{d:%Y%m%d}/18/atmos/gfs.t18z.pgrb2.0p50.f{h:03d}"


def main(first, last, path):
    fetch_gfs.URL, fetch_gfs.TEMPS, fetch_gfs.SUNS = URL, TEMPS, SUNS
    plain = fetch_gfs.fields
    # fetch_gfs는 하루 전 예보를 찾으므로 하루를 더 뺀다
    fetch_gfs.fields = lambda run, hour: plain(run - pd.Timedelta(days=1), hour)
    fetch_gfs.main(first, last, path)


if __name__ == "__main__":
    main(*sys.argv[1:4])
