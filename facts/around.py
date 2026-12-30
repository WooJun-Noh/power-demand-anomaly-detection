"""동네마다 지하철역 · 버스 정류장 · 학교 · 공원 · 소아과 · 약국이 몇 곳인지, 가장 가까운 역이 얼마나 먼지를 ask/around.json으로 낸다. .github/workflows/around.yml이 부른다.

    python -m facts.around --old old.json --out around.json

시설의 자리(좌표)에서 가장 가까운 가게를 찾아 그 가게의 행정동에 넣는다. 2026-12-30에 주소의 법정동과 맞춰 보니 초등학교 96.4%, 공원 90.9%, 병원 99.2%가 같았다.
거리는 동에 있는 가게들의 한가운데(facts.build.centers와 같은 자리)에서 곧게 잰 것이다.
모두 포털에서 로그인이나 활용신청 없이 받는 자료이고, 역의 자리만 places/stations.csv에 적어 두었다(만든 법은 places/README.md).
"""

import argparse
import json
import re
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from facts.build import table
from places import portal

STATIONS = Path(__file__).resolve().parents[1] / "places" / "stations.csv"
SHOPS, STOPS, CLINICS, SCHOOLS, PARKS = "15083033", "15067528", "15051059", "15021148", "15012890"
COLUMNS = ["역", "역 거리", "역 수", "정류장", "초등학교", "초등학교 거리", "중학교", "고등학교", "공원", "소아과", "소아과 거리", "약국"]
NEAR = 1.0  # km. 걸어서 15분쯤
FEWEST = {"정류장": 15, "공원": .7}  # 시군구의 동 하나에 이만큼도 없으면 그 시군구 것이 자료에서 빠진 것으로 본다(강릉의 정류장 14곳, 아산의 공원 1곳)
AT = ["경도", "위도"]
SHAPE = 1  # 담는 모양을 바꾸면 하나 올린다. 판이 그대로여도 다시 만든다


def standard(pk):
    """전국 표준데이터를 표로. 화면의 「CSV 내려받기」가 부르는 두 주소를 그대로 쓴다."""
    head = {"User-Agent": "Mozilla/5.0", "Referer": f"{portal.SITE}/data/{pk}/standard.do", "X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}

    def get(url):
        for n in range(portal.TRIES):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=60) as r:
                    return json.loads(r.read())
            except (OSError, ValueError) as err:
                last = err
                time.sleep(min(3 * 2 ** n, 40))
        raise RuntimeError(f"{pk}: 표준데이터를 받지 못함 ({type(last).__name__})")

    h = get(f"{portal.SITE}/download/columList.json?pk={pk}&ext=CSV")
    all_ = int(h["totalCount"])
    ask = [("publicDataPk", pk), *(("colNmList", c) for c in h["tableVO"]["colNmList"]), ("totalCount", all_), ("svcTableNm", h["tableVO"]["svcTableNm"]), ("perPage", 10000)]
    rows = [r for p in range(1, -(-all_ // 10000) + 1) for r in get(f"{portal.SITE}/download/standard.json?{urllib.parse.urlencode([*ask, ('page', p)])}")]
    if len(rows) < all_ * .99:
        raise RuntimeError(f"{pk}: {all_}줄 가운데 {len(rows)}줄만 받음")
    return pd.DataFrame(rows).rename(columns={"LONGITUDE": "경도", "LATITUDE": "위도"})


def edited(pk):
    """표준데이터를 마지막으로 고친 날. 화면 글에서 읽는다."""
    m = re.search(r"수정일[^\d]{0,40}(\d{4}-\d\d-\d\d)", portal._text(f"{portal.SITE}/data/{pk}/standard.do?format=md"))
    return m[1] if m else ""


def placed(d):
    """우리나라 안의 좌표가 있는 줄만."""
    d = d.assign(**{c: pd.to_numeric(d[c], errors="coerce") for c in AT})
    return d[d["경도"].between(124, 132) & d["위도"].between(33, 39)]


def sphere(d):
    """좌표를 지구 위의 점(km)으로. 가까운 점끼리는 점 사이의 거리가 땅 위의 거리와 같다."""
    a, b = np.radians(d["경도"].to_numpy(float)), np.radians(d["위도"].to_numpy(float))
    return 6371 * np.column_stack([np.cos(b) * np.cos(a), np.cos(b) * np.sin(a), np.sin(b)])


# ── 자료마다 읽기 ──

def shops(path):
    """가게마다 (시도|시군구|행정동, 경도, 위도)."""
    out = []
    with zipfile.ZipFile(path) as z:
        for i in z.infolist():
            if i.filename.lower().endswith(".csv"):
                with z.open(i) as f:
                    d = pd.read_csv(f, encoding="utf-8", dtype=str, usecols=["시도명", "시군구명", "행정동명", *AT])
                out.append(placed(d.assign(동=d["시도명"] + "|" + d["시군구명"] + "|" + d["행정동명"]))[["동", *AT]].dropna())
    return pd.concat(out, ignore_index=True)


def stops(d):
    """버스 정류장. 옆 도시의 버스도 서는 곳은 도시마다 따로 실려 있어, 안내판 번호가 같고 200m 안이면 하나로 센다."""
    d = placed(d.dropna(subset=["정류장명"])).copy()
    no = pd.to_numeric(d["모바일단축번호"], errors="coerce").fillna(0).astype("int64")
    d["번호"] = np.where(no > 0, no.astype(str), d["정류장명"].str.replace(r"\s", "", regex=True) + d["위도"].round(4).astype(str) + d["경도"].round(4).astype(str))
    d = d.sort_values(["번호", "위도", "경도"], kind="stable").reset_index(drop=True)
    at, name = sphere(d), d["번호"].to_numpy()
    keep = np.ones(len(d), bool)
    for back in range(1, 4):  # 같은 번호를 위도 순으로 놓았으므로 바로 앞의 몇 줄만 보면 된다
        same = (name[back:] == name[:-back]) & (np.sqrt(((at[back:] - at[:-back]) ** 2).sum(1)) < .2)
        keep[back:] &= ~same
    return d[keep]


def clinics(path):
    """(소아과, 약국). 소아과는 소아청소년과 전문의가 있는 병원과 의원만. 진료 과목에 적어만 둔 곳이 네 배쯤 많다."""
    with zipfile.ZipFile(path) as z:
        def read(word, cols):
            name = next(i for i in z.infolist() if word in (i.filename if i.flag_bits & 0x800 else i.filename.encode("cp437", "replace").decode("cp949", "replace")))
            with z.open(name) as f:
                return pd.read_csv(f, encoding="cp949", encoding_errors="replace", dtype=str, usecols=cols)
        where = ["암호화요양기호", "종별코드명", "좌표(X)", "좌표(Y)"]
        them = {"좌표(X)": "경도", "좌표(Y)": "위도"}
        all_ = read("병원정보서비스", where).rename(columns=them)
        part = read("진료과목", ["암호화요양기호", "진료과목코드명", "과목별 전문의수"])
        kids = part[part["진료과목코드명"].str.strip().eq("소아청소년과") & (pd.to_numeric(part["과목별 전문의수"], errors="coerce") > 0)]
        return placed(all_[all_["암호화요양기호"].isin(kids["암호화요양기호"])]), placed(read("약국정보서비스", where).rename(columns=them))


def stations():
    """역. 노선이 달라도 이름이 같고 1.5km 안이면 한 역이다. 노선 이름은 모은다."""
    d = pd.read_csv(STATIONS)
    out = []
    for name, g in d.groupby("역", sort=True):
        at = sphere(g)
        left = list(range(len(g)))
        while left:
            near = [i for i in left if np.sqrt(((at[i] - at[left[0]]) ** 2).sum()) < 1.5]
            out.append((name, list(dict.fromkeys(g["노선"].iloc[near])), g[AT].iloc[near].to_numpy().tolist()))
            left = [i for i in left if i not in near]
    return out


# ── 동마다 세기 ──

def build(shop, stop, kids, drug, school, park):
    from scipy.spatial import cKDTree
    tree, at = cKDTree(sphere(shop)), shop["동"].to_numpy()
    mid = shop.groupby("동")[AT].median()
    home = sphere(mid)
    count = lambda d: pd.Series(at[tree.query(sphere(d))[1]]).value_counts().reindex(mid.index).fillna(0).astype(int)  # noqa: E731
    far = lambda d: np.round(cKDTree(sphere(d)).query(home)[0], 2)  # noqa: E731
    school, park = placed(school[(school["OPER_STTUS"] == "운영") & (school["BNHH_SE"] == "본교")]), placed(park).drop_duplicates(["PARK_NM", *AT])
    level = {k: school[school["SCHOOL_SE"] == k] for k in ("초등학교", "중학교", "고등학교")}
    st = stations()
    spots = pd.DataFrame([(i, *p) for i, (_, _, ps) in enumerate(st) for p in ps], columns=["번호", *AT])
    rail, no = cKDTree(sphere(spots)), spots["번호"].to_numpy()
    gap, who = rail.query(home)
    out = pd.DataFrame({"역": no[who], "역 거리": np.round(gap, 2), "역 수": [len(set(no[i])) for i in rail.query_ball_point(home, NEAR)],
                        "정류장": count(stop).to_numpy(), "초등학교": count(level["초등학교"]).to_numpy(), "초등학교 거리": far(level["초등학교"]),
                        "중학교": count(level["중학교"]).to_numpy(), "고등학교": count(level["고등학교"]).to_numpy(), "공원": count(park).to_numpy(),
                        "소아과": count(kids).to_numpy(), "소아과 거리": far(kids), "약국": count(drug).to_numpy()}, index=mid.index)[COLUMNS].astype(object)
    gu = pd.Series(mid.index.str.rsplit("|", n=1).str[0], index=mid.index)
    empty = {}
    for col, least in FEWEST.items():
        mean = out[col].astype(float).groupby(gu).mean()
        empty[col] = sorted(mean.index[mean < least])
        out.loc[gu.isin(empty[col]).to_numpy(), col] = None
    sums = {c: int(pd.to_numeric(out[c]).sum()) for c in ("정류장", "초등학교", "중학교", "고등학교", "공원", "소아과", "약국")}
    for name, least in {"정류장": 150_000, "초등학교": 5_500, "중학교": 2_800, "고등학교": 2_100, "공원": 14_000, "소아과": 2_300, "약국": 20_000}.items():
        if sums[name] < least:
            raise ValueError(f"{name}이 {sums[name]}곳뿐")
    home_of = at[tree.query(sphere(pd.DataFrame([ps[0] for _, _, ps in st], columns=AT)))[1]]
    return {"칸": COLUMNS, "역": [[n, lines, k] for (n, lines, _), k in zip(st, home_of)], "빔": empty, "합": sums, "곳": {k: [None if pd.isna(x) else x for x in r] for k, r in zip(out.index, out.to_numpy().tolist())}}


def month(name):
    """파일 이름의 날짜에서 「2026-09」."""
    m = re.search(r"(20\d\d)\D{0,2}(\d{1,2})", name)
    return f"{m[1]}-{int(m[2]):02d}" if m else ""


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    old = json.loads(a.old.read_text(encoding="utf-8")) if a.old and a.old.exists() else {}
    if not portal.reachable():
        late = (date.today() - date.fromisoformat(old["닿은 날"])).days if old.get("닿은 날") else 0
        print(f"::warning::이 기계에서는 포털에 닿지 않음(마지막으로 닿은 지 {late}일)")
        return int(late > 14)
    now = {k: next(v for v in portal.versions(pk) if word in v[0]) for k, pk, word in (("가게", SHOPS, "상가(상권)정보"), ("정류장", STOPS, ""), ("병원", CLINICS, ""))}
    seen = {k: v[0] for k, v in now.items()} | {"학교": edited(SCHOOLS), "공원": edited(PARKS), "역": str(STATIONS.stat().st_size), "모양": SHAPE}
    if old.get("판") == seen:
        print("그대로", seen)
        a.out.write_text(json.dumps(old | {"닿은 날": date.today().isoformat()}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        return 0
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(2) as pool:  # 포털은 한꺼번에 많이 청하면 끊는다
        files = {k: pool.submit(portal.download, pk, now[k][1], Path(tmp) / pk) for k, pk in (("가게", SHOPS), ("정류장", STOPS), ("병원", CLINICS))}
        school, park = standard(SCHOOLS), standard(PARKS)
        stop = table(files["정류장"].result(), dtype=str)
        out = build(shops(files["가게"].result()), stops(stop), *clinics(files["병원"].result()), school, park)
    when = {"가게": month(now["가게"][0]), "병원": month(now["병원"][0]), "정류장": str(stop["정보수집일"].dropna().max())[:7], "학교": str(school["REFERENCE_DATE"].max())[:7], "공원": str(park["REFERENCE_DATE"].max())[:7]}
    out = {"닿은 날": date.today().isoformat(), "판": seen, "달": when} | out
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(when, out["합"], "동", len(out["곳"]), {k: len(v) for k, v in out["빔"].items()}, a.out.stat().st_size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
