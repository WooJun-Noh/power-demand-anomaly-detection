"""질문 화면이 읽을 작은 표를 낸다: 미세먼지 · 범죄 · 면적 · 응급실 · 전기차 등록 대수 · 환율. .github/workflows/facts.yml이 부른다.

    python -m facts.build --old old.json --out facts.json

모두 포털에서 로그인이나 활용신청 없이 받는 파일이다. 포털의 파일 이름(판)이 지난번과 같으면 다시 받지 않는다.
한 자료를 못 받으면 지난번 것을 그대로 두고 나머지를 이어서 한다. 어느 하나라도 못 받았으면 1로 끝난다.
포털에 아예 닿지 않는 기계에서는 아무것도 쓰지 않고 바로 끝낸다.
"""

import argparse
import json
import re
import sys
import tempfile
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd

from analyst.ask.facts import SIDO, place
from places import portal

AIR_YEARS = 6
BAD25, BAD10 = 35, 80  # ㎍/㎥. 하루 평균이 이보다 높으면 「나쁨」(환경부 예보 등급)


def table(path, **kw):
    """한글 파일. 앞머리가 utf-8로 읽히면 utf-8, 아니면 cp949."""
    with open(path, "rb") as f:
        head = f.read(4096)
    try:
        head[:head.rfind(b"\n")].decode("utf-8-sig")
        enc = "utf-8-sig"
    except UnicodeDecodeError:
        enc = "cp949"
    return pd.read_csv(path, encoding=enc, encoding_errors="replace", **kw)


# ── 미세먼지 ──

def air_days(path):
    """측정소마다 하루 평균. 하루에 18시간 넘게 잰 날만 쓴다."""
    out = []
    for d in table(path, dtype=str, chunksize=1_000_000, usecols=["시도", "도시", "군구", "측정소코드", "측정일시", "미세먼지", "초미세먼지"]):
        d["날"] = d["측정일시"].str.replace(r"\D", "", regex=True).str[:8]
        for c in ("미세먼지", "초미세먼지"):
            d[c] = pd.to_numeric(d[c], errors="coerce").where(lambda x: x >= 0)  # 못 잰 시각은 -999
        g = d.groupby(["시도", "도시", "군구", "측정소코드", "날"])[["미세먼지", "초미세먼지"]].agg(["sum", "count"])
        g.columns = ["a", "an", "b", "bn"]
        out.append(g)
    return pd.concat(out).groupby(level=[0, 1, 2, 3, 4]).sum().reset_index()


def air(days):
    """곳마다 해마다 [초미세먼지 나쁨 일수, 미세먼지 나쁨 일수, 초미세먼지 평균, 미세먼지 평균, 잰 날].
    2023년부터 길가 등의 측정소가 자료에서 빠져, 모든 해에 있는 측정소만 써야 해끼리 비교할 수 있다."""
    d = days.assign(해=days["날"].str[:4])
    years = sorted(y for y, n in d.groupby("해")["날"].nunique().items() if n >= 360)[-AIR_YEARS:]
    d = d[d["해"].isin(years)]
    d["b"], d["a"] = (d["b"] / d["bn"]).where(d["bn"] >= 18), (d["a"] / d["an"]).where(d["an"] >= 18)
    have = d.dropna(subset=["b"]).groupby(["측정소코드", "해"]).size().unstack(fill_value=0)
    keep = have.index[(have.reindex(columns=years, fill_value=0) >= 270).all(axis=1)]
    d = d[d["측정소코드"].isin(keep)].drop_duplicates(["측정소코드", "날"])
    last = d.sort_values("날").drop_duplicates("측정소코드", keep="last").set_index("측정소코드")
    side = last["시도"].map(lambda s: SIDO.get(s, s[:2]))
    town = pd.Series([place(f"{r.시도} {r.군구 if r.군구.split()[0][-1] in '시군구' else r.도시}") for r in last.itertuples()], index=last.index)
    out = {}
    for name in (side, town):
        g = d.assign(곳=d["측정소코드"].map(name)).query("곳 != ''")
        n = g.groupby("곳")["측정소코드"].nunique()
        day = g.groupby(["곳", "해", "날"])[["a", "b"]].mean().dropna(subset=["b"])
        for (k, y), v in day.groupby(level=[0, 1]):
            if len(v) >= 330:  # 한 달 넘게 빈 해는 일수를 비교할 수 없다
                out.setdefault(k, {"측정소": int(n[k]), "해": {}})["해"][y] = [int((v["b"] > BAD25).sum()), int((v["a"] > BAD10).sum()), round(float(v["b"].mean()), 1), round(float(v["a"].mean()), 1), len(v)]
    out = {k: v for k, v in out.items() if len(v["해"]) == len(years)}
    if len([k for k in out if " " not in k]) < 12:
        raise ValueError("시도가 덜 나옴")
    return {"해": years, "곳": out, "달": air_months(d.assign(곳=d["측정소코드"].map(side)), years)}


def air_months(d, years):
    """시도마다 해마다 열두 달의 [초미세먼지 나쁨 일수, 초미세먼지 평균]. 스무 날이 안 되는 달은 비운다."""
    day = d.groupby(["곳", "날"])["b"].mean().dropna().reset_index()
    g = day.assign(나쁨=day["b"] > BAD25).groupby(["곳", day["날"].str[:4], day["날"].str[4:6]]).agg(n=("b", "size"), 나쁨=("나쁨", "sum"), 평균=("b", "mean"))
    got = {k: [int(r.나쁨), round(float(r.평균), 1)] for k, r in zip(g.index, g.itertuples()) if r.n >= 20}
    return {k: {y: [got.get((k, y, f"{m:02d}")) for m in range(1, 13)] for y in years} for k in sorted(day["곳"].unique())}


# ── 나머지 ──

GROUPS = ["강력범죄", "절도범죄", "폭력범죄", "지능범죄", "교통범죄"]


def crime(path):
    """곳마다 [모두, 강력, 절도, 폭력, 지능, 교통]."""
    d = table(path)
    d = d.rename(columns={c: re.sub(r"^(서울|부산|대구|인천|광주|대전|울산)(?=\S)", r"\1 ", c) for c in d})  # 2023년 것은 「서울종로구」
    kind, out = d.iloc[:, 0].str.strip(), {}
    for c in d.columns[2:]:
        k = place(c)
        if not k or c.startswith(("외국", "기타", "미상", "도시")):
            continue
        v = pd.to_numeric(d[c], errors="coerce").fillna(0)
        row = [int(v.sum())] + [int(v[kind == g].sum()) for g in GROUPS]
        out[k] = [a + b for a, b in zip(out.get(k, [0] * len(row)), row)]
    if len(out) < 200:
        raise ValueError(f"시군구가 {len(out)}곳뿐")
    return {"칸": ["모두"] + GROUPS, "곳": out}


def area(path):
    d = table(path)
    s = pd.to_numeric(d["면적"], errors="coerce").groupby(d["행정구역"].map(place)).sum() / 1e6
    out = {k: round(float(v), 2) for k, v in s.items() if k}
    if not 90_000 < sum(out.values()) < 110_000:
        raise ValueError("우리나라 넓이와 다름")
    return {"곳": out}


def plain(name):
    return re.sub(r"의료법인|\(의\)|의\)|\S*의료재단|\s", "", name)


def hospitals(path, listed):
    """인천의 응급의료기관 [이름, 등급, 구, 경도, 위도]. 목록은 인천시 것이고, 자리는 심평원 병원 목록(listed)에서 전화번호나 이름으로 찾는다.
    심평원 목록의 「응급실 야간 운영」 칸은 길병원 같은 큰 곳이 비어 있어 쓰지 않는다. 그래서 전국은 아직 답하지 못한다."""
    with zipfile.ZipFile(listed) as z:
        name = next(i for i in z.infolist() if "1.병원정보서비스" in (i.filename if i.flag_bits & 0x800 else i.filename.encode("cp437").decode("cp949")))
        with z.open(name) as f:
            d = pd.read_csv(f, encoding="cp949", dtype=str)
    d = d[(d["시도코드명"] == "인천") & d["종별코드명"].isin(["상급종합", "종합병원", "병원"])].dropna(subset=["좌표(X)"])
    tel = d["전화번호"].fillna("").str.replace(r"\D", "", regex=True).str[-8:]
    short, out, lost = d["요양기관명"].map(plain), [], []
    for _, r in table(path, dtype=str).iterrows():
        name = r["병원명"].strip()
        hit = d[(tel == re.sub(r"\D", "", r["전화번호"])[-8:]) | short.map(lambda s: s == plain(name) or s[-5:] == plain(name)[-5:])]
        if len(hit) == 0:
            lost.append(name)
            continue
        hit = hit.iloc[0]
        out.append([re.sub(r"^(?:의료법인\s*)?\S*의료재단\s*", "", name), r.iloc[1].strip(), r["위치"].strip(), round(float(hit["좌표(X)"]), 4), round(float(hit["좌표(Y)"]), 4)])
    if lost:  # 한 곳만 빠져도 그 둘레가 응급실이 먼 동네로 나온다
        raise ValueError(f"자리를 못 찾음: {lost}")
    return {"곳": out}


def centers(path):
    """동마다 가게들의 한가운데 [경도, 위도]. 동에서 사람이 모여 사는 자리로 본다. 산이나 바다가 넓은 동은 지도의 한가운데와 많이 다르다."""
    parts = []
    with zipfile.ZipFile(path) as z:
        for i in z.infolist():
            if i.filename.lower().endswith(".csv"):
                with z.open(i) as f:
                    d = pd.read_csv(f, encoding="utf-8", dtype=str, usecols=["시도명", "시군구명", "행정동명", "경도", "위도"])
                d[["경도", "위도"]] = d[["경도", "위도"]].astype(float)
                parts.append(d.groupby(["시도명", "시군구명", "행정동명"])[["경도", "위도"]].median())
    d = pd.concat(parts).round(4)
    return {"곳": {"|".join(k): [r["경도"], r["위도"]] for k, r in d.iterrows()}}


def cars(path):
    """자가용 전기차만. 빌려주는 차는 회사가 등록한 구에 몰려 있다."""
    d = table(path)
    d = d[(d["용도별"] == "비사업용") & (d["연료별"] == "전기")]
    s = d.groupby(d["시군구별"].map(place))["계"].sum()
    if len(s) < 200:
        raise ValueError(f"시군구가 {len(s)}곳뿐")
    return {"곳": {k: int(v) for k, v in s.items() if k}}


def won(*paths):
    """달마다 마지막 날의 원/달러. 해마다 파일이 하나씩이다."""
    d = pd.concat(table(p, dtype=str) for p in paths)
    d = d[d["통화코드"].str.strip() == "USD"]
    s = pd.Series(pd.to_numeric(d["시장평균환율"].str.replace(",", "")).to_numpy(), pd.to_datetime(d["계산일자"].str.strip())).sort_index()
    m = s.groupby(s.index.to_period("M")).last()
    if not (m.between(700, 2500)).all():
        raise ValueError("환율이 이상함")
    return {"달": {str(k): round(float(v), 1) for k, v in m.items()}, "마지막": str(s.index[-1].date())}


PLAN = {  # 이름: (포털 번호, 만드는 함수, 파일 이름에 있어야 하는 말, 최근 것부터 받을 수)
    "범죄": ("3074462", crime, "", 1), "면적": ("15063997", area, "", 1), "응급실": ("15081393", hospitals, "", 1), "동": ("15083033", centers, "상가(상권)정보", 1),
    "전기차": ("15142951", cars, "", 1), "환율": ("15064316", won, "", 7)}
HOSPITALS = "15051059"  # 심평원 병원 목록. 응급실의 자리를 찾을 때만 쓴다
AIR = "15070898"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    old = json.loads(a.old.read_text(encoding="utf-8")) if a.old and a.old.exists() else {}
    today = date.today()
    if not portal.reachable():  # 워크플로가 곧 다른 기계에서 다시 한다. 두 주 넘게 이어지면 실패로 알린다
        late = (today - date.fromisoformat(old["닿은 날"])).days if old.get("닿은 날") else 0
        print(f"::warning::이 기계에서는 포털에 닿지 않음(마지막으로 닿은 지 {late}일)")
        return int(late > 14)
    out, failed = dict(old) | {"닿은 날": today.isoformat()}, 0
    save = lambda: a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")  # noqa: E731 — 시간이 모자라 멈춰도 받은 데까지는 남게 자료마다 쓴다
    with tempfile.TemporaryDirectory() as tmp:
        for name, (pk, make, word, many) in PLAN.items():
            try:
                vs = [x for x in portal.versions(pk) if word in x[0]][:many]
                if old.get(name, {}).get("판") == vs[0][0]:
                    print(name, "그대로", vs[0][0])
                    continue
                asks = [(pk, u) for _, u in vs] + ([(HOSPITALS, portal.versions(HOSPITALS)[0][1])] if name == "응급실" else [])
                files = [Path(portal.download(k, u, Path(tmp) / f"{name}{n}")) for n, (k, u) in enumerate(asks)]
                out[name] = {"판": vs[0][0]} | make(*files)
                save()
                for f in files:
                    f.unlink()
                print(name, "새로", vs[0][0], flush=True)
            except Exception as err:  # noqa: BLE001 — 하나가 실패해도 나머지는 낸다
                failed = 1
                print(f"::warning::{name}: {type(err).__name__} {err}"[:300], flush=True)
        try:
            vs = [x for x in portal.versions(AIR) if re.search(r"_20\d{6}$", x[0])]
            if old.get("미세먼지", {}).get("판") != vs[0][0] or "달" not in old["미세먼지"]:
                days = []
                for v, u in vs[:AIR_YEARS + 1]:  # 2020년은 반년씩 두 파일이다
                    file = Path(portal.download(AIR, u, Path(tmp) / "air"))
                    days.append(air_days(file))
                    file.unlink()
                    print("미세먼지", v, len(days[-1]), flush=True)
                out["미세먼지"] = {"판": vs[0][0]} | air(pd.concat(days))
        except Exception as err:  # noqa: BLE001
            failed = 1
            print(f"::warning::미세먼지: {type(err).__name__} {err}"[:300], flush=True)
    save()
    print({k: len(json.dumps(v, ensure_ascii=False)) for k, v in out.items()})
    return failed


if __name__ == "__main__":
    sys.exit(main())
