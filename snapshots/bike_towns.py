"""공영자전거 대여소가 있는 법정동을 구해 bike_towns.csv에 적는다. 대여소가 많이 늘었을 때 손으로 다시 돌린다.

    python -m snapshots.bike_towns --live <business-data의 live> --tables <business-data의 tables> --now <now 브랜치>

자료에는 좌표만 있고 동 이름이 없다. 가장 가까운 가게(places/link.py의 번지 표)의 법정동을 붙인다.
새로 생긴 대여소는 표에 없으므로 spare.py가 가장 가까운 대여소의 동을 붙인다.
"""

import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from . import store
from .now import load
from .spare import region

OUT = Path(__file__).parent / "bike_towns.csv"
FAR = 700  # m. 이보다 먼 가게뿐이면 동을 비운다


def flat(lat, lng):
    lat, lng = np.asarray(lat, float), np.asarray(lng, float)
    return np.column_stack([lat * 110_950, lng * 111_320 * np.cos(np.radians(lat))])


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--live", required=True)
    p.add_argument("--tables", required=True)
    p.add_argument("--now", required=True)
    a = p.parse_args(argv)
    names = load(Path(a.now) / "ev" / "places.json")
    last = sorted((Path(a.live) / "live" / "bike").glob("*/*.jsonl.gz"))[-1]
    d = pd.DataFrame([r for _, r in store.read(last)])
    lots = pd.concat([pd.read_csv(f, dtype={"bjd": str}, usecols=["bjd", "lon", "lat"]) for f in sorted((Path(a.tables) / "link" / "lots").glob("*.csv.gz"))]).dropna()
    towns = pd.read_csv(Path(a.tables) / "link" / "shares.csv.gz", dtype=str).drop_duplicates("bjd").set_index("bjd")
    far, i = cKDTree(flat(lots["lat"], lots["lon"])).query(flat(d["lat"], d["lot"]))
    d["bjd"] = lots["bjd"].to_numpy()[i]
    d = d[far <= FAR]
    rows = []
    for r in d.itertuples():
        t = towns.loc[r.bjd]
        at = region(f"{r.lcgvmnInstNm.split()[0]} {t.sigungu}", names)
        if at:
            said = re.match(r"(\S+동)[_ ]", r.rntstnNm)  # 대전 · 세종은 대여소 이름이 동으로 시작한다. 좌표로 구한 것과 90%가 같다(2026-12-27)
            rows.append([f"{r.lcgvmnInstCd}/{r.rntstnId}", at[0], at[1], said[1] if said and said[1] in names[at[0]][1] else t.bjd_name.split()[0]])
    pd.DataFrame(sorted(rows), columns=["대여소", "시군구", "구", "동"]).to_csv(OUT, index=False, lineterminator="\n")
    print(f"대여소 {len(d):,}곳 가운데 {len(rows):,}곳에 동을 붙임")


if __name__ == "__main__":
    main()
