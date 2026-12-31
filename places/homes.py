"""아파트 실거래가를 행정동마다 묶는다. 집값(법정동)을 인구 · 가게 · 일자리(행정동)와 한 표에 놓으려고.

거래마다의 번지를 link.py로 행정동에 붙인다. 붙이지 못한 거래(주로 새로 지어 가게가 아직 없는 단지)는 빼고 그 몫을 밝힌다.
거래 원자료는 이 저장소의 릴리스 realty-data에 이미 공개된 것이다.
"""

import json
from pathlib import Path

import pandas as pd

from part5_money import realty
from part5_money.realty_fetch import complete
from part5_money.regions import REGIONS, store_name

from . import link

COLS = ["거래", "㎡당(만원)", "84㎡(만원)", "전세 84㎡(만원)", "1년(%)", "전세 1년(%)", "전세가율(%)", "작은 월세(만원)"]
WHOLE = {"거래", "㎡당(만원)", "84㎡(만원)", "전세 84㎡(만원)", "작은 월세(만원)"}  # 정수로 적는 칸
MIN_DEALS = 20    # 한 해 매매가 이보다 적으면 매매 값을 내지 않는다(part5_money의 동과 같음)
MIN_LINKED = .9   # 최근 한 해 거래가 이만큼도 이어지지 않는 시도는 내지 않는다


def attach(sale, rent, shares, lots):
    """단지마다 행정동(8자리). 못 이은 단지는 빈 값."""
    unit = pd.concat([sale["unit"], rent["unit"]]).drop_duplicates()
    d = unit.str.split("|", expand=True)[[0, 1, 2]].set_axis(["code", "bjd_name", "jibun"], axis=1).assign(unit=unit)
    bjd = shares.assign(code=shares["bjd"].str[:5]).drop_duplicates("bjd")[["code", "bjd_name", "bjd"]]
    return link.attach(d.merge(bjd, on=["code", "bjd_name"], how="left"), lots).set_index("unit")["dong"]


def table(store, region, shares, lots, now=lambda c: c):
    """(행정동마다 COLS 한 줄, 최근 한 해 매매 가운데 이어진 몫, 마지막 거래일). now는 지난 동 코드를 지금 코드로 바꾼다."""
    sale, rent = realty.load(store, REGIONS[region])
    rent = rent[rent["contract"] != "갱신"]  # 갱신 계약은 올림폭이 묶여 시세보다 싸다
    small = realty.small_rent(store, REGIONS[region])  # 월세(전용 40㎡ 이하)
    dong = attach(sale, pd.concat([rent[["unit"]], small[["unit"]]]), shares, lots)
    sale, rent, small = (d.assign(at=d["unit"].map(dong).map(lambda c: now(c) if c else "")) for d in (sale, rent, small))
    end = sale["month"].max()
    since = end - 11
    linked = float((sale.loc[sale["month"] >= since, "at"] != "").mean())
    out, rents = {}, dict(tuple(rent.groupby("at")))
    month = {at: realty.rent_middle(d, since) for at, d in small.groupby("at")}
    for at, s in sale.groupby("at"):
        n, r = s[s["month"] >= since], rents.get(at, rent.iloc[:0])
        if not at:
            continue
        lease = [realty.middle(r, since), realty.change(r, 12, end, 6, 8)]
        if len(n) >= MIN_DEALS:
            out[at] = [len(n), round(float((n["won"] / n["m2"]).median())), realty.middle(s, since), lease[0], realty.change(s, 12, end, 6, 8), lease[1], realty.jeonse_ratio(s, r, 12)[0], month.get(at)]
        elif lease[0] or month.get(at):
            out[at] = [len(n), None, None, lease[0], None, lease[1], None, month.get(at)]
    return pd.DataFrame.from_dict(out, orient="index", columns=COLS), linked, str(sale["day"].max().date())


def stores(root, today):
    """<root>/<묶음 이름>/ 가운데 거래를 다 받은 시도 {이름: 폴더}. 덜 받은 시도로는 값을 내지 않는다."""
    out = {}
    for name, codes in REGIONS.items():
        folder = Path(root) / store_name(name)
        if (folder / "months.json").exists() and complete(folder, codes, today):
            out[name] = folder
    return out


def read_link(tables, code):
    """이음표 두 개(법정동×행정동, 번지마다의 행정동). 아직 없으면 None."""
    shares, lots = Path(tables) / "link/shares.csv.gz", Path(tables) / f"link/lots/{code}.csv.gz"
    if not shares.exists() or not lots.exists():
        return None
    s = pd.read_csv(shares, dtype=str)
    return s[s["bjd"].str[:2] == code], pd.read_csv(lots, dtype={"lot": str, "bjd": str, "dong": str})


def build(tables, homes, today, now, row_of):
    """places.json의 「집값」. row_of는 지금 동 코드 → 줄 번호(값을 내지 않을 동은 빠져 있다)."""
    out = {"시도": {}, "칸": COLS, "동": []}
    for name, folder in stores(homes, today).items():
        got = read_link(tables, store_name(name)[:2])  # 이음표는 광주와 전남이 한 파일이다
        if got is None:
            continue
        t, linked, last = table(folder, name, *got, now)
        print(f"집값 {name}: 이어진 거래 {linked:.1%} · 동 {len(t)} · {last}까지", flush=True)
        if linked < MIN_LINKED:
            continue
        out["시도"][name] = {"이어짐(%)": round(linked * 100, 1), "마지막 거래": last}
        for code, r in t.iterrows():
            if code in row_of:
                out["동"].append([row_of[code], *(None if pd.isna(v) else int(v) if c in WHOLE else float(v) for c, v in r.items())])
    out["동"].sort()
    return json.loads(json.dumps(out)) if out["시도"] else None
