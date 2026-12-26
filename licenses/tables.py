"""받은 행을 쌓을 표로 고르고, 언제 열고 언제 닫았는지를 센다."""

import re

import pandas as pd

DROP = {"TELNO", "HPG"}  # 연락처는 쌓지 않는다
# 통신판매업은 사는 집을 주소로 낸 사람이 많아 상호 · 자세한 주소 · 좌표를 쌓지 않고 동까지만 남긴다
HOME = {"online"}
KEYS = ["OPN_ATMY_GRP_CD", "MNG_NO"]


def dong(address):
    """지번주소에서 읍 · 면 · 동까지."""
    words = str(address or "").split()
    for i, w in enumerate(words):
        if i and re.fullmatch(r"\S*[^\d\s]\S*(동|읍|면|가)", w):
            return " ".join(words[:i + 1])
    return ""


def table(kind, rows):
    t = pd.DataFrame(rows).drop(columns=DROP, errors="ignore").fillna("").astype(str)
    t["DONG"] = t["LOTNO_ADDR"].map(dong) if len(t) else ""
    if kind in HOME:
        t = t.drop(columns=["BPLC_NM", "ROAD_NM_ADDR", "ROAD_NM_ZIP", "LCTN_ZIP", "LOTNO_ADDR", "CRD_INFO_X", "CRD_INFO_Y"], errors="ignore")
    return t.sort_values("MNG_NO").reset_index(drop=True)


def merge(old, new):
    """바뀐 행으로 갈아 끼운다."""
    t = pd.concat([old, new], ignore_index=True).fillna("")
    return t.drop_duplicates(KEYS, keep="last").sort_values("MNG_NO").reset_index(drop=True)


def dates(t):
    """행마다 연 날과 닫은 날. 다른 지역으로 옮겨 가며 지운 줄은 그곳에 다시 있어 뺀다.

    닫았다는데 날짜가 없거나 연 날보다 앞서면 gone은 참이고 closed는 비어 있다.
    """
    t = t[t["SALS_STTS_CD"] != "05"]
    d = pd.DataFrame({"region": t["OPN_ATMY_GRP_CD"], "dong": t["DONG"]})
    d["opened"] = pd.to_datetime(t["LCPMT_YMD"], errors="coerce")
    closed = pd.to_datetime(t["CLSBIZ_YMD"], errors="coerce")
    if "LCPMT_RTRCN_YMD" in t:
        closed = closed.fillna(pd.to_datetime(t["LCPMT_RTRCN_YMD"], errors="coerce"))
    d["gone"] = t["SALS_STTS_CD"].isin(["03", "04"]) & ~t["DTL_SALS_STTS_NM"].str.contains("정지|중지")
    d["closed"] = closed.where(d["gone"] & (closed >= d["opened"]))
    return d.dropna(subset=["opened"])


def flow(d):
    """시군구 · 동 · 연도마다 연 곳과 닫은 곳의 수."""
    a = d.groupby(["region", "dong", d["opened"].dt.year]).size().rename("opened")
    c = d.dropna(subset=["closed"])
    b = c.groupby(["region", "dong", c["closed"].dt.year]).size().rename("closed")
    t = pd.concat([a.rename_axis(["region", "dong", "year"]), b.rename_axis(["region", "dong", "year"])], axis=1)
    return t.fillna(0).astype(int).reset_index()


def survival(d, asof, years=(1, 2, 3, 5)):
    """연 해마다, 연 뒤 N년까지 남은 비율. 그해에 연 곳 모두가 N년을 채운 해만 낸다. 닫은 날을 모르는 곳은 셈에서 빼고 수를 적는다."""
    out = []
    for (region, year), g in d.groupby(["region", d["opened"].dt.year]):
        known = g[~(g["gone"] & g["closed"].isna())]
        row = {"region": region, "year": year, "opened": len(g), "no_close_date": len(g) - len(known)}
        for n in years:
            full = pd.Timestamp(year + n, 12, 31) <= pd.Timestamp(asof)
            if full and len(known):
                end = known["opened"] + pd.DateOffset(years=n)
                row[f"alive_{n}y"] = round(float((known["closed"].isna() | (known["closed"] > end)).mean()), 4)
        out.append(row)
    return pd.DataFrame(out)
