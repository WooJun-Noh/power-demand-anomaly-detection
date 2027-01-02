"""첫 화면의 그래프와 지도(site/view.js)가 쓰는 값을 dashboard/stage.json에 모은다. 휴대폰도 받으므로(압축하면 40KB쯤) 크기를 늘릴 때 살핀다.

    python -m analyst.stage --collected store --out store/dashboard

지도의 경계는 site/map.json(site/map.py가 만듦)에 있고, 시군구의 차례가 여기의 「시군구」와 같아야 한다. land.json(동마다의 자리)은 2026-12-30까지의 화면이 쓰던 것이다.
값은 모두 이미 공개한 자료에서 온다. 새 그림을 더할 때도 공개하지 않기로 한 것은 넣지 않는다.
"""

import argparse
import json
import re
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import holidays
import pandas as pd

from part4_forecast import spots_sky, week_top

from . import store
from .ask import around, births as ask_births, births_town, budget, company, data as ask_data, facts, figures, flu, homes_ahead, jobs_town, land, moves, oil, past, rates, sun, town_stats, unsold, visit
from .cards import FUELS
from .sources.base import now_kst
from part5_money.regions import REGIONS, coming

OFF = holidays.country_holidays("KR")

# 기상청 지점의 자리. 여기 없는 지점은 이름이 같은 시군구의 한가운데로 본다
AT = {"서울": "서울 종로구", "인천": "인천 제물포구", "대전": "대전 유성구", "대구": "대구 동구", "광주": "전남광주 북구", "울산": "울산 중구", "부산": "부산 중구", "세종": "세종",
      "제주": "제주 제주시 건입동", "고산": "제주 제주시 한경면", "성산": "제주 서귀포시 성산읍", "대관령": "강원 평창군 대관령면", "추풍령": "충북 영동군 추풍령면", "백령도": "인천 옹진군 백령면",
      "흑산도": "전남광주 신안군 흑산면", "울릉도": "경북 울릉군", "북춘천": "강원 춘천시 신북읍", "북강릉": "강원 강릉시 사천면", "서청주": "충북 청주시 흥덕구", "창원": "경남 창원시 마산합포구",
      "북창원": "경남 창원시 의창구", "북부산": "부산 강서구"}


CITY = {k: k for k in ("서울", "인천", "대전", "대구", "울산", "부산", "제주")} | {"광주": "전남광주"}  # 지도에 이름을 적는 도시. 광주는 전남과 합쳐졌으므로 구만 센다


def city(names, f):
    """이름을 적는 도시마다 f(그 도시에 든 시군구의 번호들). 구 하나의 값을 도시의 값처럼 적지 않게 한다."""
    got = {c: f([i for i, n in enumerate(names) if n.split()[0] == side and (c != "광주" or n.endswith("구"))]) for c, side in CITY.items()}
    return {c: None if v is None or pd.isna(v) else round(float(v), 2) for c, v in got.items()}


def ground(root, sheet):
    """동마다 [경도, 위도, 시군구 번호, 인구]와 시군구 이름."""
    town = ask_data.load_town(root)
    d = facts.dongs(town, town.t.index, sheet["동"]["곳"])
    d["곳"] = (d["시도"] + " " + d["시군구"].fillna("")).str.strip()
    names = list(dict.fromkeys(d["곳"]))
    return town, d, names


def spots(d, names):
    """지점 이름 → [경도, 위도]. 사람이 많은 동에 무게를 둔 한가운데."""
    mid = lambda x: [round(float((x[c] * x["인구"]).sum() / x["인구"].sum()), 3) for c in ("경도", "위도")]  # noqa: E731
    bare = {re.sub(r"[시군]$", "", k.split()[1]): k for k in names if " " in k and re.search(r"[시군]$", k)}
    out = {}
    for s in names_of_spots():
        k = AT.get(s) or bare.get(re.sub(r"[시군]$", "", s))
        x = d[(d["곳"] == k) | (d["곳"] + " " + d["동"] == k)] if k else d[d["시군구"].fillna("").str.startswith(f"{s}시 ")]  # 수원 · 청주처럼 구가 있는 시
        if len(x):
            out[s] = mid(x)
    return out


def names_of_spots():
    return list(pd.read_csv(spots_sky.TEMPS, usecols=["지점"])["지점"].unique())


def weather(root, at, today):
    """오늘부터의 장면. 하루를 둘로 나눠 아침에는 아침 최저기온(3~9시, 없으면 하루 최저기온)과 새벽 · 오전의 비 확률, 낮에는 최고기온과 오후 · 밤의 비 확률을 보인다."""
    sky = spots_sky.latest(root)
    got, use = [], [s for s in sky.index.unique(level=1) if s in at]
    for day, r in sky.groupby(level=0):
        if day.date() < today:
            continue
        r = r.droplevel(0).reindex(use)
        for when, temp, parts in (("아침", "아침" if "아침" in r and r["아침"].notna().all() else "최저", ["새벽", "오전"]), ("낮", "최고", ["오후", "밤"])):
            got.append([f"{day:%Y-%m-%d}", when, [round(float(v), 1) for v in r[temp]], [int(round(v)) for v in r[parts].max(axis=1)]])
    return {"지점": [[s, *at[s]] for s in use], "장면": got} if got else None


def homes(root, names, today):
    """시군구마다 해마다 팔린 84㎡ 아파트의 중간값(만 원)과, 아직 거래를 다 모으지 못한 시도.
    달마다의 지수로 한 해의 오르내림을 내면 카드의 값(두 때에 모두 팔린 같은 집끼리)과 크게 달라져 쓰지 않는다(2026-12-29 양천구 -4.7% 대 +12.6%)."""
    nation = json.loads((Path(root) / "dashboard" / "nation.json").read_text(encoding="utf-8"))
    at = {re.sub(r"시 (?=\S+구$)", " ", n): i for i, n in enumerate(names)}
    find = lambda k, gu: next((at[n] for n in (f"{k} {gu}", f"전남광주 {gu}" if k in ("광주", "전남") else k) if n in at), None)  # noqa: E731 — 세종은 시군구가 하나다
    rows = {i: g["해마다 84㎡(만원)"] for k, r in nation.items() for g in r["구"] if g.get("해마다 84㎡(만원)") and (i := find(k, g["구"])) is not None}
    years = sorted({y for v in rows.values() for y in v})
    return {"해": years, "값": {str(i): [v.get(y) for y in years] for i, v in rows.items()}, "마지막 거래": max(r["마지막 거래"] for r in nation.values()),
            "모으는 곳": [k for k in REGIONS if k not in nation], "다 모을 날": coming(today)}


def flats(root, names):
    """시군구마다 아파트 월세가 한 해 사이 오르내린 폭(%)."""
    nation = json.loads((Path(root) / "dashboard" / "nation.json").read_text(encoding="utf-8"))
    at = {re.sub(r"시 (?=\S+구$)", " ", n): i for i, n in enumerate(names)}
    find = lambda k, gu: next((at[n] for n in (f"{k} {gu}", f"전남광주 {gu}" if k in ("광주", "전남") else k) if n in at), None)  # noqa: E731
    v = [None] * len(names)
    for k, r in nation.items():
        for g in r["구"]:
            if (x := (g.get("월세 변화") or {}).get("모두")) and (i := find(k, g["구"])) is not None:
                v[i] = x[0]
    last = max((r["월세 변화"]["까지"] for r in nation.values() if r.get("월세 변화")), default="")
    return {"때": f"{last[:4]}년 {int(last[4:])}월", "값": v} if last else None


def old(n):
    """2026년 7월에 광주와 전남이 합쳐지기 전의 이름. 한 해에 한두 번 나오는 통계는 아직 이 이름을 쓴다."""
    return re.sub(r"^전남광주 (?=\S+구$)", "광주 ", n) if n.endswith("구") else re.sub(r"^전남광주 ", "전남 ", n)


def babies(names, d):
    """시군구마다 지난해 태어난 아기 수와 합계출산율. 2026년 7월에 나뉜 인천과 화성의 구는 아직 값이 없다(None)."""
    last = lambda k: None if k not in d["값"] or d["값"][k][0][-1] is None else [d["값"][k][0][-1], d["값"][k][1][-1]]  # noqa: E731
    return {"해": int(d["해"][-1]), "전국": last("전국")[1], "값": [last(old(n)) for n in names]}


def town_of(at, n):
    """시군구의 값. 구마다의 값이 없는 시(「수원시 영통구」)는 시의 값."""
    n = old(n)
    return at.get(n) or at.get(re.sub(r"(\S+시) \S+구$", r"\1", n))


def movers(names, d):
    """시군구마다 가장 최근 한 해에 이사로 사람이 주민의 몇 %나 늘거나 줄었는지."""
    def one(v):
        a, b = (s[-1] for s in v["해"]) if v and v.get("해") else (None, None)
        return None if a is None or b is None or not v.get("인구") else round((a - b) / v["인구"] * 100, 2)
    return {"해": int(d["해"][-1]), "값": [one(town_of(d["값"], n)) for n in names]}


def decade(names, d):
    """시군구마다 열 해 사이 주민등록 인구가 몇 %나 늘거나 줄었는지. 해마다 12월 말의 값이고, 그사이 생긴 곳은 값이 없다(None)."""
    if not d:
        return None
    at = {k: v[0] for k, v in d["값"].items()}
    one = lambda v: None if not v or not v[-11] or not v[-1] else round((v[-1] / v[-11] - 1) * 100, 1)  # noqa: E731
    return {"부터": int(d["해"][-11]), "까지": int(d["해"][-1]), "값": [one(town_of(at, n)) for n in names]}


def workers(names, d):
    """시군구마다 가장 최근 반기의 고용률(%)."""
    return {"때": f"{d['해'][-1]}년 {d['반']}", "값": [(town_of(d["값"], n) or [[None]])[0][-1] for n in names]}


def unsold_homes(town, names, d):
    """시군구마다 가장 최근 달의 미분양이 주민 1,000명에 몇 호인지. 시에 딸린 구는 시의 값으로 나온다."""
    def one(n):
        v, k = town_of(d["값"], n), " ".join(n.split()[:2])
        who = at.get(k)
        return None if not v or v[-1] is None or not who else round(v[-1] / who * 1000, 2)
    gu = town.t["시군구"].fillna("").str.split().str[0].fillna("")
    at = town.t.groupby((town.t["시도"] + " " + gu).str.strip())["인구"].sum().to_dict()
    return {"때": unsold.when(d["달"][-1]), "값": [one(n) for n in names]}


def land_prices(names, d):
    """시군구마다 마지막 달까지 한 해 동안 땅값이 몇 % 바뀌었는지. 나뉜 지 한 해가 안 된 구는 시의 값이고, 그것도 없으면 None."""
    a = d["때"].index(f"{int(d['때'][-1][:4]) - 1}{d['때'][-1][4:]}")

    def one(n):
        for k in (n, old(n), re.sub(r"(\S+시) \S+구$", r"\1", n)):
            if k in d["값"] and (v := land.rise(d["값"][k], a, -1)) is not None:
                return v
        return None
    return {"때": land.when(d["때"][-1]), "값": [one(n) for n in names]}


def per_head(names, d, kind):
    """시군구마다의 지표 하나: 주민 수로 나눈 교통사고(1,000명에) · 화재(1만 명에) · 의사(1,000명에), 비율(%)인 65세 이상 · 혼자 사는 집 · 빈집. 시에 딸린 구는 시의 값."""
    at = d["값"][kind]
    return {"해": int(at["해"][-1]), "값": [(lambda v: None if not v or v[1][-1] is None else round(v[1][-1], 1))(town_of(at["값"], n)) for n in names]}


def heads(town, names):
    """시군구마다 주민등록 인구."""
    n = town.t.groupby((town.t["시도"] + " " + town.t["시군구"].fillna("")).str.strip())["인구"].sum()
    return [int(n[k]) for k in names]


def people(town, names):
    """시군구마다 한 해 사이 사람이 몇 % 늘거나 줄었는지. 동이 나뉘거나 합쳐져 비교할 수 없는 곳은 None."""
    t = town.t.assign(이름=(town.t["시도"] + " " + town.t["시군구"].fillna("")).str.strip())
    out = {}
    for k, x in t.groupby("이름"):
        v, n = town.grew(frozenset(x.index)), int(x["인구"].sum())
        out[k] = None if v is None else round(v / (n - v) * 100, 2)
    return [out[n] for n in names]


def fuel(names, s):
    """시군구마다의 휘발유값(원). 오피넷은 시까지만 알려 줘 「수원시 영통구」도 수원시 값이다."""
    whole = lambda n: re.sub(r"(\S+시) \S+구$", r"\1", n)  # noqa: E731
    at = {k: v for k, v in s["시군구"].items()}
    get = lambda n: (at.get(n) or at.get(whole(n)) or at.get(n + " 세종시") or {}).get("값", [None])[0]  # noqa: E731
    vals = [get(n) for n in names]
    side = list(s["시도"].values())[-1] if s.get("시도") else {}  # 시도의 평균. 광주는 전남과 묶여 있어 구 다섯의 평균을 적는다
    mean = lambda ids: (lambda x: round(sum(x) / len(x)) if x else None)([vals[i] for i in ids if vals[i] is not None])  # noqa: E731
    return {"날": max(v["날"] for v in at.values()), "값": [None if v is None else round(v) for v in vals], "도시": city(names, mean) | {k: round(v[0]) for k, v in side.items() if k in CITY and v[0]}}


def power(root):
    """어제 0시부터의 시간마다 발전원별 출력(만 kW)."""
    g = store.load_gen(root).dropna(how="all")
    g = g[g.index >= g.index[-1].normalize() - pd.Timedelta(days=1)]
    small = [n for k, cols in FUELS if k not in ("원자력", "석탄", "가스", "태양광") for n in cols]
    rows = [(k, cols) for k, cols in FUELS if k in ("원자력", "석탄", "가스", "태양광")] + [("그 밖", small)]
    g = g.resample("h").mean()
    return {"시작": f"{g.index[0]:%Y-%m-%dT%H}", "값": {k: [None if pd.isna(v) else round(float(v)) for v in g[cols].sum(axis=1, min_count=1)] for k, cols in rows}}


def stocks(root):
    """코스피와 코스닥의 달마다 마지막 값."""
    index = json.loads((Path(root) / "dashboard" / "market.json").read_text(encoding="utf-8"))["지수"]
    months = sorted(set(index["코스피"]["달마다"]) & set(index["코스닥"]["달마다"]))[-61:]
    return {"달": months, "날": index["코스피"]["날"], **{k: [index[k]["달마다"][m] for m in months] for k in ("코스피", "코스닥")}}


def america(root):
    """미국 지수의 달마다 마지막 값. 지수마다 처음 있는 달이 달라 함께 있는 달만 낸다."""
    d = json.loads((Path(root) / "dashboard" / "us.json").read_text(encoding="utf-8"))
    months = sorted(set.intersection(*(set(x["달마다"]) for x in d["지수"].values())))[-61:]
    return {"달": months, "날": d["날"], "값": {k: [x["달마다"][m] for m in months] for k, x in d["지수"].items()}}


def grid(series, div):
    """24시간이 다 찬 최근 네 주를 하루 한 줄로 [첫 날, 값들]. 값은 div로 나눠 담는다."""
    d = series.dropna()
    day = d.groupby(d.index.normalize())
    full = day.size()[lambda n: n == 24].index[-28:]
    return None if full.empty else {"날": [f"{x:%Y-%m-%d}" for x in full], "쉬는날": [f"{x:%Y-%m-%d}" for x in full if x in OFF], "값": [[round(float(v) / div, 1 if div == 1 else 0) for v in day.get_group(x)] for x in full]}


def used(root):
    """시간마다의 전력 사용. 수집이 빠진 시간은 연간 파일로 메운다. 쌓인 자료가 없으면 옛 값만 보이지 않게 비운다."""
    s = store.load_demand(root)
    return store.with_history(s, store.load_history(ask_data.HISTORY.glob("kpx_20??.csv"))) if len(s) else s


def guess(root):
    """전력수요: 하루가 시작되기 전에 낸 예측 · 범위와 실제(최근 일주일까지), 그리고 앞으로 일주일의 예측. 시간마다 MW."""
    folder, real = Path(root) / "forecast", store.load_demand(root)
    rows = []
    for f in sorted(folder.glob("20*.csv"))[-7:]:
        d = pd.read_csv(f, index_col="시각", parse_dates=True)
        if str(d["만든 시각"].iloc[0]) < f"{f.stem} 01":
            rows.append(d.reindex(columns=["모델", "범위 아래", "범위 위"]))
    old = pd.concat(rows).asfreq("h")
    week = week_top.latest(root)
    ahead = week["예측"] if len(week) else old["모델"][:0]
    ahead = ahead[ahead.index > old.index[-1]]
    n = lambda x: [None if pd.isna(v) else round(float(v)) for v in x]  # noqa: E731
    return {"시작": f"{old.index[0]:%Y-%m-%dT%H}", "예측": n(old["모델"]), "아래": n(old["범위 아래"]), "위": n(old["범위 위"]), "실제": n(real.reindex(old.index)),
            "앞": {"시작": f"{ahead.index[0]:%Y-%m-%dT%H}", "값": n(ahead)} if len(ahead) else None}


def heat(root):
    """전국 평균기온: 올해와 지난해의 날마다."""
    t = past.load(root)["기온"].groupby(level=0).mean()
    new = store.load_weather(root)["기온"].dropna()
    t = pd.concat([t, new[~new.index.isin(t.index)]]).sort_index()
    y = t.index[-1].year
    row = lambda k: [None if pd.isna(v) else round(float(v), 1) for v in t[t.index.year == k].groupby(lambda d: min(d.dayofyear - (d.is_leap_year and d.month > 2), 365)).mean().reindex(range(1, 366))]  # noqa: E731
    return {"해": y, "날": f"{t.index[-1]:%Y-%m-%d}", "올해": row(y), "작년": row(y - 1)}


def dust(names, d):
    """시군구마다 해마다 초미세먼지가 「나쁨」이던 날 수. 시까지만 있는 곳은 구에도 그 시의 값을 쓴다. 내내 잰 측정소가 없는 시군구(「대신」)에는 시도의 값을 쓴다."""
    at = {k: v["해"] for k, v in d["곳"].items()}
    out, side = {}, []
    for i, n in enumerate(names):
        v = at.get(n) or at.get(re.sub(r"(\S+시) \S+구$", r"\1", n))
        if not v:
            side.append(i)
            v = at.get(n.split()[0]) or {}
        out[str(i)] = [(v.get(y) or [None])[0] for y in d["해"]]
    own = [i for i in range(len(names)) if i not in side]
    whole = lambda y, ids: (lambda v: round(sum(v) / len(v)) if v else None)([x for i in ids if (x := out[str(i)][y]) is not None])  # noqa: E731
    return {"해": d["해"], "값": out, "대신": side, "도시": [city(names, lambda ids, y=y: whole(y, [i for i in ids if i in own] or ids)) for y in range(len(d["해"]))]}


def rent(names, d):
    """시군구마다 원룸 크기 오피스텔과 빌라의 월세 중간값(만 원)."""
    got = {f"{k} {g}": v for k, x in d["시도"].items() for g, v in x["구"].items()} | {k: d["시도"][k]["모두"] for k in ("세종",) if k in d["시도"]}
    other = lambda n: re.sub(r"^전남광주 (?=\S+구$)", "광주 ", n) if n.endswith("구") else re.sub(r"^전남광주 ", "전남 ", n)  # noqa: E731
    tight = lambda n: re.sub(r"(\S+)시 (\S+구)$", r"\1 \2", n)  # noqa: E731
    find = lambda n: next((got[k] for k in (n, other(n), tight(n)) if k in got), {})  # noqa: E731
    pick = lambda v, c: (v.get(c) or [0, None])[1]  # noqa: E731
    went = {f"{k} {g}": v for k, x in d["시도"].items() for g, v in (x.get("변화") or {"구": {}})["구"].items()}
    shift = lambda n: next(((went[k].get("모두 작은") or [None])[0] for k in (n, other(n), tight(n), f"{n} {n}시") if k in went), None)  # noqa: E731
    last = max((x["변화"]["까지"] for x in d["시도"].values() if x.get("변화")), default="")
    return {"날": max(x["날"] for x in d["시도"].values()), "변화": {"때": f"{last[:4]}년 {int(last[4:])}월", "값": [shift(n) for n in names]} if last else None,
            "값": {c: [pick(find(n), f"{c} 작은") for n in names] for c in ("오피스텔", "빌라")},
            "도시": {c: {k: pick(d["시도"][k]["모두"], f"{c} 작은") for k in CITY if k in d["시도"]} for c in ("오피스텔", "빌라")}}


def cars(town, names, e):
    """시군구마다 주민 100명에 전기차 몇 대. 다른 곳에서 타는 차가 몰려 등록된 것으로 보이는 곳은 뺀다(facts.borrowed)."""
    n = pd.Series(e["곳"], dtype=float)
    share = (n / town.t.groupby(facts.keys(town))["인구"].sum() * 100).dropna()
    whole = n.sum() / town.t["인구"].sum() * 100
    y, m = facts.year(e["판"])
    odd = set(facts.borrowed(share, whole))
    keys = town.t.assign(이름=(town.t["시도"] + " " + town.t["시군구"].fillna("")).str.strip(), 열쇠=facts.keys(town)).groupby("이름")["열쇠"].first()
    v = [share.get(keys[k]) for k in names]
    people = town.t.groupby(facts.keys(town))["인구"].sum()

    def per(ids):
        k = list({keys[names[i]] for i in ids} & set(n.index))
        x = n[k].sum() / people[k].sum() * 100
        return None if set(k) & odd and x > whole * 2 else x
    return {"도시": city(names, per), "때": [y, m], "평균": round(float(whole), 2), "값": [None if x is None or pd.isna(x) or keys[k] in odd else round(float(x), 2) for k, x in zip(names, v)]}


def places(town, names):
    """시군구마다 주민 1,000명에 가게 몇 곳, 일하는 사람 몇 명인지."""
    g = town.t.assign(이름=(town.t["시도"] + " " + town.t["시군구"].fillna("")).str.strip()).groupby("이름")[["인구", "가게", "일자리"]].sum()
    return {"도시": {k: city(names, lambda ids, k=k: round(g.loc[[names[i] for i in ids], k].sum() / g.loc[[names[i] for i in ids], "인구"].sum() * 1000)) for k in ("가게", "일자리")},
            "달": [town.month["가게"], town.month["일자리"]], **{k: [None if not g.at[n, "인구"] else round(float(g.at[n, k] / g.at[n, "인구"] * 1000)) for n in names] for k in ("가게", "일자리")}}


def rooms(town, names, spots_, opened):
    """시군구마다 가장 가까운 응급실까지의 거리(km). 동마다의 거리를 사는 사람 수로 평균했다. 섬으로 된 군은 뺀다."""
    main = [h for h in opened["곳"] if h[1] != facts.SMALL]
    d = facts.nearest(town, town.t.index, spots_, main)
    d = d[~d["시군구"].isin(facts.ISLE)].assign(이름=lambda x: (x["시도"] + " " + x["시군구"].fillna("")).str.strip())
    far = d.groupby("이름")[["거리", "인구"]].apply(lambda x: float((x["거리"] * x["인구"]).sum() / x["인구"].sum()))
    return {"날": opened["날"], "수": len(main), "값": [None if n not in far.index else round(far[n], 1) for n in names], "자리": [[h[0], round(h[4], 3), round(h[5], 3)] for h in main]}


def near(town, names, sheet):
    """시군구마다 지하철역에서 1km, 초등학교에서 500m, 소아과에서 1km 안에 있는 동네에 사는 사람의 비율(%)."""
    if not around.attach(SimpleNamespace(town=town, live=SimpleNamespace(get=lambda _: sheet))):
        return None
    rows = town.t.assign(이름=(town.t["시도"] + " " + town.t["시군구"].fillna("")).str.strip()).groupby("이름").groups
    share = lambda n, far, km: None if n not in rows or (v := around.close(town, rows[n], far, km)) is None else round(float(v))  # noqa: E731
    return {k: [share(n, far, km) for n in names] for k, far, km in (("지하철역", around.RAIL, 1.0), ("초등학교", around.GRADE, .5), ("소아과", around.KID, 1.0))}


def sundays(root, town, names):
    """시군구마다 주민 10만 명에 일요일에 여는 약국 수. 파일은 시와 구마다 하나(ask/doors/)라, 구가 있는 시는 시 전체의 값이다."""
    people = town.t.groupby(facts.keys(town))["인구"].sum()

    def one(n):
        k = facts.place(n)
        path = root / "ask/doors" / f"{k}.json"
        if not path.exists() or not people.get(k):
            return None
        d = json.loads(path.read_text(encoding="utf-8"))
        return round(sum(bool(d["시간"][r[5]][6]) for r in d["약국"]) / float(people[k]) * 1e5, 1)
    got = [one(n) for n in names]
    if sum(x is not None for x in got) < 200:
        raise ValueError("여는 시간 자료가 모자람")
    return got


def fairs(names, sheet, today):
    """시군구마다 지난 한 해 동안 열린 축제 수. 구가 있는 시는 축제가 시까지만 적은 때가 많아 시 전체의 값이다."""
    n = {}
    for r in sheet["축제"]:
        if str(today - timedelta(days=365)) < r[1] <= str(today):
            k = " ".join(r[3].split()[:2])
            n[k] = n.get(k, 0) + 1
    if sum(n.values()) < 300:
        raise ValueError("지난 한 해의 축제가 모자람")
    return [n.get(" ".join(x.split()[:2]), 0) for x in names]


def births(d, s):
    """태어난 아기: 1981년부터 달마다 지난 열두 달을 더한 수(백 명)와, 앞으로 열두 달의 예상. 지난 예측은 [끝난 달, 예상(%), 실제(%)]."""
    v = pd.Series(d["출생아"]["전국"]).sort_index()
    year = v.rolling(12).sum().dropna()
    a = s["곳"]["전국"]
    return {"시작": year.index[0], "값": [round(x / 100) for x in year], "예상": [round(a["앞으로 열두 달"] / 100), s["폭"]["전국"], a["예상(%)"]], "기준": s["기준"], "끝": s["끝"],
            "지난": [[f"{int(t[:4]) + 1}{t[4:]}", a, b] for t, a, b in s["지난 예측"]]}


def nation(d):
    """물가가 한 해 전보다 오른 만큼(%), 실업률(%), 월급(만 원)의 긴 흐름. [이름, 값들]과 그 때."""
    def lines(keys, make=lambda s: s):
        got = {n: make(d[k]["전국"]) for n, k in keys.items()}
        times = sorted(set.intersection(*(set(s) for s in got.values())))
        return {"때": times, "값": [[n, [round(s[t], 1) for t in times]] for n, s in got.items()]}
    rise = lambda s: {t: (v / s[figures.back(t, 1)] - 1) * 100 for t, v in s.items() if figures.back(t, 1) in s}  # noqa: E731
    return {"물가": lines({"소비자물가": "소비자물가", "생활물가": "생활물가"}, rise), "실업률": lines({"모두": "실업률", "청년": "청년 실업률"}), "월급": lines({"정규직": "정규직 월급", "비정규직": "비정규직 월급"}, figures.same_month)}


def loans(d):
    """주택담보대출과 정기예금, 기준금리가 달마다 어떻게 움직였는지(%). 정기예금(1년)은 2012년부터라 그 앞은 비운다."""
    s = {n: rates.monthly(d, k) for n, k in (("주택담보대출", "주택담보대출"), ("정기예금(1년)", "정기예금"), ("기준금리", "기준금리"))}
    months = sorted(set(s["주택담보대출"]) & set(s["기준금리"]))
    return {"때": months, "값": [[n, [v.get(t) for t in months]] for n, v in s.items()]}


def purse(names, d):
    """시군구마다 재정자립도(%), 예산에서 복지의 몫(%), 주민 한 사람의 예산(만 원). 구가 있는 시는 시의 값을 쓰고, 도시 이름 밑에는 시청의 값을 적는다.
    2026년 7월에 새로 생긴 인천의 구는 옛 구의 값이고, 제물포구는 옛 중구와 동구의 평균이다."""
    s = budget.Sheet(d)
    pick = {"자립": lambda k: s.at[k][1][-1], "복지": lambda k: round(s.part(k, "사회복지", s.years[-1]) / s.total(k) * 100, 1), "한 사람": lambda k: round(s.at[k][8] / 10)}

    def find(n):
        side, *gu = n.split()
        if side == "제주":  # 제주시와 서귀포시는 예산을 따로 짜지 않는다
            return ["제주"]
        if side == "전남광주":
            side = "광주" if gu[0].endswith("구") else "전남"
        return [k for k in (budget.SPLIT.get(gu[0]) if side == "인천" and gu and gu[0] in budget.SPLIT else [" ".join([side, *gu[:1]])]) if k in s.at]
    at = [find(n) for n in names]
    return {"해": s.years[-1], "값": {w: [round(sum(map(f, ks)) / len(ks), 1) if ks else None for ks in at] for w, f in pick.items()}, "도시": {w: {c: f(c) for c in CITY if c in s.at} for w, f in pick.items()}}


def firms(d, prices):
    """시가총액이 큰 열두 회사의 올해 영업이익과 한 해 전 같은 때(조 원), 지난해 배당을 지금 주가로 나눈 값(%)."""
    f = company.Firms(d, prices)
    top = [n for n in f.price if n in f.at]
    gain = [[n, *(round(x / 1e4, 1) for x in p[2]), company.SPAN.get(p[0])] for n in top if (p := f.at[n][3]) and None not in p[2]]
    return {"올해": d["올해"], "이익": gain[:12], "배당 해": d["해"], "배당": [[n, round(r, 2), f.pay(n)[2][0]] for n in top if (r := f.rate(n))][:12], "날": prices["날"]}


def money(d):
    """돈마다 달 끝의 값(원). 마지막은 이번 달의 지금."""
    got = {k: facts.won_months(d, k) for k in ("달러", "엔", "유로", "위안")}
    months = sorted(set.intersection(*(set(s.index) for s in got.values())))[-61:]
    return {"달": [str(m) for m in months], "날": max(d["날"]), **{k: [round(float(s[m]), 2) for m in months] for k, s in got.items()}}


def big(d):
    """시가총액이 큰 열두 종목의 한 해 변화(%)."""
    return {"날": d["날"], "종목": [[k, x[1], x[5], x[3]] for k, x in d["종목"].items() if x[5] is not None][:12]}


def homes_ahead_past(s):
    """석 달 뒤 집값의 지난 예상과 실제, 그리고 이번 예상. 시도까지만 담는다(구끼리의 순위는 매기지 않는다)."""
    return {"폭": s["폭"]["시도"], "지난": [[r["기준"], {k: v for k, v in r.items() if k != "기준"}] for r in s["지난 예측"]], "기준": s["기준"], "끝": s["끝"], "이번": {k: v[0] for k, v in s["시도"].items()}}


def sunny(today):
    """서울에서 한 해 동안 해가 뜨고 지는 때(자정부터 몇 분). 닷새마다."""
    days = [date(today.year, 1, 1) + timedelta(days=n) for n in range(0, 366, 5)]
    return {"해": today.year, "값": [[round(t) for t in sun.times(x, *sun.AT["서울"])] for x in days]}


def build(root, now):
    root = Path(root)

    def safe(name, f):
        try:
            return f()
        except Exception as err:  # noqa: BLE001 — 하나가 없거나 깨져도 나머지 그림은 낸다
            print(f"::warning::컴퓨터 화면의 그림 자료를 만들지 못함: {name} ({type(err).__name__}: {err})")
            return None

    def read(name):
        return json.loads((root / name).read_text(encoding="utf-8"))
    out = {"전기": safe("전기", lambda: power(root)), "주가": safe("주가", lambda: stocks(root)), "미국": safe("미국", lambda: america(root)), "수요": safe("수요", lambda: grid(used(root), 10)), "가격": safe("가격", lambda: grid(store.load_smp(root)["SMP"], 1)),
           "예측": safe("예측", lambda: guess(root)), "독감": safe("독감", lambda: flu.lines(read(flu.SHEET))), "기온": safe("기온", lambda: heat(root)), "출생": safe("출생", lambda: births(read("facts/births_long.json"), read(ask_births.AHEAD))),
           "환율": safe("환율", lambda: money(read("ask/open.json")["환율"])), "종목": safe("종목", lambda: big(read(facts.STOCKS))), "해": sunny(now.date()),
           "회사": safe("회사", lambda: firms(read(company.SHEET), read(facts.STOCKS))), "통계": safe("통계", lambda: nation(read(figures.SHEET)["지표"])), "금리": safe("금리", lambda: loans(read(rates.SHEET))), "예상": safe("예상", lambda: homes_ahead_past(read(homes_ahead.SHEET)))}
    sheet = safe("땅", lambda: read("ask/facts.json"))
    got = sheet and safe("땅", lambda: ground(root, sheet))
    if not got:
        return out
    town, d, names = got
    at = {n: i for i, n in enumerate(names)}
    return out | {"시군구": names, "땅": {"시군구": names, "동": [v for _, r in d.iterrows() for v in (round(r["경도"] * 1000), round(r["위도"] * 1000), at[r["곳"]], int(r["인구"]))]},
                  "날씨": safe("날씨", lambda: weather(root, spots(d, names), now.date())), "집값": safe("집값", lambda: homes(root, names, now.date())),
                  "동네": safe("동네", lambda: {"달": town.month["인구"], "값": people(town, names), "사람": heads(town, names)}),
                  "아기": safe("아기", lambda: babies(names, read(births_town.SHEET))),
                  "이사": safe("이사", lambda: movers(names, read(moves.SHEET))), "인구 10년": safe("인구 10년", lambda: decade(names, read(town_stats.SHEET)["값"].get("인구"))), "고용률": safe("고용률", lambda: workers(names, read(jobs_town.SHEET))), "미분양": safe("미분양", lambda: unsold_homes(town, names, read(unsold.SHEET))),
                  "땅값": safe("땅값", lambda: land_prices(names, read(land.SHEET))), "교통사고": safe("교통사고", lambda: per_head(names, read(town_stats.SHEET), "교통사고")), "화재": safe("화재", lambda: per_head(names, read(town_stats.SHEET), "화재")),
                  "아파트 월세": safe("아파트 월세", lambda: flats(root, names)),
                  "사는 모습": safe("사는 모습", lambda: {k: per_head(names, read(town_stats.SHEET), k) for k in ("고령인구", "혼자 사는 집", "의사", "빈집")}),
                  "생활": safe("생활", lambda: fuel(names, read(oil.SHEET))),
                  "예산": safe("예산", lambda: purse(names, budget.load())), "먼지": safe("먼지", lambda: dust(names, sheet["미세먼지"])), "월세": safe("월세", lambda: rent(names, read("ask/rent.json"))), "전기차": safe("전기차", lambda: cars(town, names, sheet["전기차"])),
                  "가게": safe("가게", lambda: places(town, names)), "둘레": safe("둘레", lambda: near(town, names, read(around.SHEET))), "일요일 약국": safe("일요일 약국", lambda: sundays(root, town, names)), "축제": safe("축제", lambda: fairs(names, read(visit.SHEET), now.date())), "응급실": safe("응급실", lambda: rooms(town, names, sheet["동"]["곳"], read("ask/open.json")["응급실"]))}


def main(argv=None):
    p = argparse.ArgumentParser(description="컴퓨터 화면 그림의 자료")
    p.add_argument("--collected", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    got = build(a.collected, now_kst())
    for name, x in (("land", got.pop("땅", None)), ("stage", got)):  # 땅은 한 달에 한 번쯤만 바뀌어 따로 둔다. 만들지 못한 때에는 앞의 것을 남긴다
        if x:
            (a.out / f"{name}.json").write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
            print(f"저장: {a.out / name}.json")


if __name__ == "__main__":
    main()
