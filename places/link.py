"""법정동(주소 · 집값 · 인허가)과 행정동(인구 · 가게 · 일자리)을 잇는다.

상가 목록에는 가게마다 두 동의 코드와 번지가 함께 있다. 그래서 이름을 맞추지 않고 번지로 잇는다.
2026년 9월 인천: 가게 136,379곳의 짝이 국가데이터처의 공식 대응표와 한 곳만 빼고 모두 같았고,
번지 43,153개 중 두 행정동에 걸친 것은 2개뿐이었다.
공식 대응표(포털 15136368)는 「변경금지」 조건이라 저장하지 않고 견주는 데만 썼다. 상가 목록은 제한이 없다.
"""

import numpy as np
import pandas as pd

COLS = {"시도코드": "sido", "시군구명": "sigungu", "법정동코드": "bjd", "행정동코드": "dong", "행정동명": "dong_name",
        "지번코드": "lot", "지번주소": "addr", "경도": "lon", "위도": "lat"}
NEAR = 300  # m. 이보다 먼 가게로는 행정동을 짐작하지 않는다


def lots(shops):
    """번지마다 한 줄. 두 행정동에 걸치면 가게가 많은 쪽. shops는 COLS의 이름을 쓴다."""
    d = shops.dropna(subset=["lot", "bjd", "dong"])
    d = d[d["lot"].str.len() == 19]  # 본번이 빠진 코드가 드물게 있다
    d = d.assign(dong=d["dong"].str[:8], lon=pd.to_numeric(d["lon"], errors="coerce"), lat=pd.to_numeric(d["lat"], errors="coerce"))
    n = d.groupby(["lot", "dong"]).size().rename("n").reset_index().sort_values(["lot", "n", "dong"], ascending=[True, False, True])
    pick = n.drop_duplicates("lot").set_index("lot")["dong"]
    out = d.groupby("lot").agg(bjd=("bjd", "first"), lon=("lon", "median"), lat=("lat", "median"), shops=("dong", "size"))
    out.insert(1, "dong", pick)
    return out.reset_index()


def bjd_name(d):
    """지번주소에서 시군구와 번지를 뗀 법정동 이름. 읍 · 면은 리까지(「삼산면 매음리」). 상가 목록의 법정동명 칸은 면까지만 적는다."""
    words = d["addr"].str.replace(r"\s+(산\s*)?\d+(-\d+)?\s*$", "", regex=True).str.split()
    skip = 1 + d["sigungu"].str.split().str.len()  # 시도 + 시군구(「수원시 장안구」는 두 낱말)
    return pd.Series([" ".join(w[n:]) for w, n in zip(words, skip)], index=d.index)


def shares(shops):
    """법정동 × 행정동의 가게 수와, 그 법정동 가게 가운데 몫. 번지를 모르는 값을 나눌 때 쓴다."""
    d = shops.dropna(subset=["bjd", "dong", "addr", "sigungu"]).assign(dong=lambda t: t["dong"].str[:8])
    d["bjd_name"] = bjd_name(d)
    t = d.groupby(["bjd", "dong"]).agg(sigungu=("sigungu", "first"), bjd_name=("bjd_name", "first"), dong_name=("dong_name", "first"),
                                       shops=("bjd", "size")).reset_index()
    t["share"] = (t["shops"] / t.groupby("bjd")["shops"].transform("sum")).round(4)
    return t


def lot_code(bjd, jibun):
    """법정동 코드 10자리와 「12-3」 · 「산 12-3」 꼴의 번지를 19자리 번지 코드로. 읽을 수 없으면 빈 값."""
    j = jibun.fillna("").str.strip().str.extract(r"^(산)?\s*(\d{1,4})(?:-(\d{1,4}))?(?!\d)")
    code = bjd.fillna("") + j[0].notna().map({True: "2", False: "1"}) + j[1].str.zfill(4) + j[2].fillna("0").str.zfill(4)
    return code.where(j[1].notna() & (bjd.str.len() == 10), "")


def meters(lon, lat, at):
    """가까운 거리만 재므로 평면으로 본다."""
    return np.column_stack([np.asarray(lon, float) * 111_320 * np.cos(np.radians(at)), np.asarray(lat, float) * 110_950])


def nearest(points, known):
    """같은 법정동 안에서 가장 가까운 번지의 행정동. 둘 다 bjd · lon · lat을 갖는다. (행정동, 거리 m)"""
    dong, far = pd.Series("", index=points.index), pd.Series(np.inf, index=points.index)
    known = known.dropna(subset=["lon", "lat"])
    groups = dict(tuple(known.groupby("bjd")))
    for bjd, p in points.dropna(subset=["lon", "lat"]).groupby("bjd"):
        k = groups.get(bjd)
        if k is None:
            continue
        at = k["lat"].mean()
        a, b = meters(p["lon"], p["lat"], at), meters(k["lon"], k["lat"], at)
        for start in range(0, len(a), 500):  # 한꺼번에 하면 큰 동에서 메모리가 커진다
            part = a[start:start + 500]
            gap = ((part[:, None, :] - b[None, :, :]) ** 2).sum(axis=2)
            best = gap.argmin(axis=1)
            idx = p.index[start:start + 500]
            dong[idx], far[idx] = k["dong"].to_numpy()[best], np.sqrt(gap[np.arange(len(part)), best])
    return dong, far


def attach(d, known):
    """d(bjd · jibun, 있으면 lon · lat)에 행정동과 이은 방법(how)을 붙인다.

    번지 → 같은 번지의 가게. 본번 → 부번만 다른 가게가 모두 한 행정동. 한 동 → 그 법정동의 가게가 모두 한 행정동.
    가까움 → NEAR 안의 가장 가까운 가게. 모름 → 잇지 못함(버리지 않고 how로 드러낸다).
    """
    out = d.copy()
    lot = lot_code(d["bjd"], d["jibun"])
    out["dong"], out["how"] = "", "모름"

    def fill(value, name):
        hit = (out["dong"] == "") & value.fillna("").ne("")
        out.loc[hit, "dong"], out.loc[hit, "how"] = value[hit], name

    def only(keys):  # 그 열쇠의 가게가 모두 한 행정동일 때만
        g = known.groupby(keys)["dong"].agg(["nunique", "first"])
        return g.loc[g["nunique"] == 1, "first"]

    fill(lot.map(known.set_index("lot")["dong"]), "번지")
    fill(lot.str[:15].where(lot != "").map(only(known["lot"].str[:15])), "본번")
    fill(d["bjd"].map(only("bjd")), "한 동")
    if {"lon", "lat"} <= set(d.columns):
        left = out[out["dong"] == ""]
        dong, far = nearest(left, known)
        fill(dong.where(far <= NEAR).reindex(out.index), "가까움")
    return out
