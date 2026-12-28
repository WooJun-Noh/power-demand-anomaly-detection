"""오피스텔과 빌라(연립 · 다세대)의 월세와 전세를 행정동마다 묶는다. 「월세 싸고 20대 많은 동네」에 답하려고.

homes.py가 아파트에 하는 일을 작은 방(전용 40㎡ 이하)에 한다. 계약마다의 번지를 link.py로 행정동에 붙이고, 붙이지 못한 계약은 빼고 그 몫을 밝힌다.
계약 원자료는 이 저장소의 릴리스 rent-data에 이미 공개된 것이고, 고르는 기준(갱신 · 공공임대 · 보증금)은 part5_money/small.py와 같다.
"""

from pathlib import Path

import pandas as pd

from part5_money import small
from part5_money.regions import REGIONS, store_name

from . import homes, link

COLS = ["월세(만원)", "보증금(만원)", "전세(만원)"]


def table(store, region, shares, lots, today, now=lambda c: c):
    """(행정동마다 COLS 한 줄, 이어진 계약의 몫). now는 지난 동 코드를 지금 코드로 바꾼다."""
    since = (pd.Period(today.strftime("%Y%m"), "M") - 12).strftime("%Y%m")
    d = pd.concat([small.load(store, kind, REGIONS[region], since) for kind in small.URL], ignore_index=True)
    lo, hi = small.SIZES["작은"]
    d = d[(d["m2"] > lo) & (d["m2"] <= hi)]
    lots_of = d["unit"].str.split("|", expand=True)[[0, 1, 2]].set_axis(["code", "bjd_name", "jibun"], axis=1).assign(at=d.index)
    lots_of["bjd_name"] = lots_of["bjd_name"].str.strip()
    bjd = shares.assign(code=shares["bjd"].str[:5]).drop_duplicates("bjd")[["code", "bjd_name", "bjd"]]
    spot = lots_of.drop_duplicates(["code", "bjd_name", "jibun"]).merge(bjd, on=["code", "bjd_name"], how="left")
    spot = link.attach(spot, lots)
    dong = lots_of.merge(spot[["code", "bjd_name", "jibun", "dong"]], on=["code", "bjd_name", "jibun"], how="left").set_index("at")["dong"]
    d = d.assign(dong_code=dong.fillna("").map(lambda c: now(c) if c else ""))
    out = {}
    for at, g in d[d["dong_code"] != ""].groupby("dong_code"):
        s = small.stats(g)
        if s[1] or s[4]:
            out[at] = [s[1], s[2], s[4]]
    return pd.DataFrame.from_dict(out, orient="index", columns=COLS), float((d["dong_code"] != "").mean()) if len(d) else 0.0


def build(tables, rooms, today, now, row_of):
    """places.json의 「방」. rooms는 릴리스 rent-data의 묶음을 <이름>/마다 푼 폴더."""
    out = {"시도": {}, "칸": COLS, "동": []}
    for name, codes in REGIONS.items():
        folder = Path(rooms) / store_name(name)
        if not (folder / "months.json").exists() or not small.complete(folder, codes, today):
            continue
        got = homes.read_link(tables, store_name(name)[:2])
        if got is None:
            continue
        t, linked = table(folder, name, *got, today, now)
        print(f"방 {name}: 이어진 계약 {linked:.1%} · 동 {len(t)}", flush=True)
        if linked < homes.MIN_LINKED:
            continue
        out["시도"][name] = {"이어짐(%)": round(linked * 100, 1)}
        out["동"] += [[row_of[c], *(None if pd.isna(v) else int(v) for v in r)] for c, r in t.iterrows() if c in row_of]
    out["동"].sort()
    return out if out["시도"] else None
