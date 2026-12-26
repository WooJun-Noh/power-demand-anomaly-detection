"""인허가 자료에서 카페를 골라 연 날 · 닫은 날 · 행정동을 붙인다."""

import json
import re
from pathlib import Path

import pandas as pd

from licenses import tables
from places import link

REGIONS = json.loads((Path(__file__).parents[1] / "licenses/regions.json").read_text(encoding="utf-8"))
# 카페로 볼 업태. 휴게음식점에는 편의점 · 패스트푸드 · 푸드트럭이, 일반음식점에는 식당 · 술집이 섞여 있어 업태로 고른다.
# 다방은 요즘 새로 여는 카페와 장사가 달라 뺀다. 업태를 「기타」로 적은 카페는 빠진다.
CAFE = {"cafe": {"커피숍", "전통찻집", "떡카페", "키즈카페"}, "restaurant": {"까페", "커피숍", "전통찻집"}}
LOT = re.compile(r"(\S*[^\d\s]\S*(?:동|가|리))\s+(산\s*)?(\d{1,4})(?:\s*-\s*(\d{1,4}))?(?![\d,]*\s*(?:동|층|호)\b)")


def jibun(address):
    """지번주소에서 (읍면동 · 리 이름, 번지). 못 읽으면 빈 값."""
    words = str(address or "").split()
    m = LOT.search(" ".join(words))
    if not m:
        return "", ""
    head = " ".join(words)[:m.start()].split()
    town = [head[-1]] if head and re.search(r"[읍면]$", head[-1]) and m[1].endswith("리") else []
    return " ".join(town + [m[1]]), ("산 " if m[2] else "") + str(int(m[3])) + (f"-{int(m[4])}" if m[4] else "")


def lonlat(x, y):
    """인허가 자료의 좌표(EPSG:5174)를 경위도로."""
    from pyproj import Transformer
    lon, lat = Transformer.from_crs(5174, 4326, always_xy=True).transform(pd.to_numeric(x, errors="coerce"), pd.to_numeric(y, errors="coerce"))
    ok = (pd.Series(lon).between(124, 132) & pd.Series(lat).between(33, 39)).to_numpy()
    return pd.Series(lon, index=x.index).where(ok), pd.Series(lat, index=x.index).where(ok)


def read(root, sido):
    """그 시도에서 이미 받은 카페. (표, 받은 시군구 이름, 아직 못 받은 업종 · 시군구)"""
    parts, have, miss = [], set(), []
    for kind, kinds in CAFE.items():
        for code, name in REGIONS.items():
            if not name.startswith(sido):
                continue
            path = Path(root) / kind / f"{code}.csv.gz"
            if not path.exists():
                miss.append(f"{kind} {name}")
                continue
            have.add(name)
            t = pd.read_csv(path, dtype=str, keep_default_na=False)
            t = t[t["BZSTAT_SE_NM"].str.strip().isin(kinds)]
            parts.append(t.assign(kind=kind, sigungu=name.split(" ", 1)[1]))
    return (pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()), sorted(have), miss


def prepare(t, shares, lots):
    """가게마다 opened · closed · gone · 법정동 · 행정동 · 이은 방법. 닫았는데 날을 모르는 곳은 gone만 참이다."""
    d = tables.dates(t)
    src = t.loc[d.index]
    names = pd.DataFrame([jibun(a) for a in src["LOTNO_ADDR"]], index=d.index, columns=["bjd_name", "jibun"])
    d = pd.concat([d[["opened", "closed", "gone"]], names, src[["sigungu", "kind", "BPLC_NM", "BZSTAT_SE_NM"]]], axis=1)
    code = shares.drop_duplicates("bjd").set_index(["sigungu", "bjd_name"])["bjd"]
    code = code[~code.index.duplicated()]
    d["bjd"] = pd.Series([code.get(k, "") for k in zip(d["sigungu"], d["bjd_name"])], index=d.index, dtype="str")
    d["lon"], d["lat"] = lonlat(src["CRD_INFO_X"], src["CRD_INFO_Y"])
    return link.attach(d, lots)
