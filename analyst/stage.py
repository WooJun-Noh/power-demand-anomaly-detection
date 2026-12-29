"""컴퓨터 화면의 오른쪽 그림(site/stage.js)이 쓰는 자료를 dashboard/stage.json(값)과 land.json(땅)에 모은다. 넓은 화면에서만 받으므로 휴대폰은 이 파일들을 내려받지 않는다.

    python -m analyst.stage --collected store --out store/dashboard

지도는 경계선 자료 없이 동마다의 자리(가게들이 모인 한가운데, 소상공인시장진흥공단)로 그린다. 화면은 땅을 작은 점으로 나누고, 점마다 가장 가까운 동의 값을 칠한다.
값은 모두 이미 공개한 자료에서 온다. 새 그림을 더할 때도 공개하지 않기로 한 것은 넣지 않는다.
"""

import argparse
import json
import re
from pathlib import Path

import pandas as pd

from part4_forecast import spots_sky

from . import store
from .ask import data as ask_data, facts, oil
from .cards import FUELS
from .sources.base import now_kst

# 기상청 지점의 자리. 여기 없는 지점은 이름이 같은 시군구의 한가운데로 본다
AT = {"서울": "서울 종로구", "인천": "인천 제물포구", "대전": "대전 유성구", "대구": "대구 동구", "광주": "전남광주 북구", "울산": "울산 중구", "부산": "부산 중구", "세종": "세종",
      "제주": "제주 제주시 건입동", "고산": "제주 제주시 한경면", "성산": "제주 서귀포시 성산읍", "대관령": "강원 평창군 대관령면", "추풍령": "충북 영동군 추풍령면", "백령도": "인천 옹진군 백령면",
      "흑산도": "전남광주 신안군 흑산면", "울릉도": "경북 울릉군", "북춘천": "강원 춘천시 신북읍", "북강릉": "강원 강릉시 사천면", "서청주": "충북 청주시 흥덕구", "창원": "경남 창원시 마산합포구",
      "북창원": "경남 창원시 의창구", "북부산": "부산 강서구"}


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
    """오늘부터의 장면. 하루를 둘로 나눠 아침에는 최저기온과 새벽 · 오전의 비 확률, 낮에는 최고기온과 오후 · 밤의 비 확률을 보인다."""
    sky = spots_sky.latest(root)
    got, use = [], [s for s in sky.index.unique(level=1) if s in at]
    for day, r in sky.groupby(level=0):
        if day.date() < today:
            continue
        r = r.droplevel(0).reindex(use)
        for when, temp, parts in (("아침", "최저", ["새벽", "오전"]), ("낮", "최고", ["오후", "밤"])):
            got.append([f"{day:%Y-%m-%d}", when, [round(float(v), 1) for v in r[temp]], [int(round(v)) for v in r[parts].max(axis=1)]])
    return {"지점": [[s, *at[s]] for s in use], "장면": got} if got else None


def homes(root, names):
    """서울 · 인천 · 경기 시군구에서 해마다 팔린 84㎡ 아파트의 중간값(만 원)과, 시도마다 같은 집끼리 비교한 다섯 해의 변화(%).
    달마다의 지수로 한 해의 오르내림을 내면 카드의 값(두 때에 모두 팔린 같은 집끼리)과 크게 달라져 쓰지 않는다(2026-12-29 양천구 -4.7% 대 +12.6%)."""
    nation = json.loads((Path(root) / "dashboard" / "nation.json").read_text(encoding="utf-8"))
    at, side = {re.sub(r"시 (?=\S+구$)", " ", n): i for i, n in enumerate(names)}, [k for k in ("서울", "인천", "경기") if k in nation]
    rows = {at[f"{k} {g['구']}"]: g["해마다 84㎡(만원)"] for k in side for g in nation[k]["구"] if g.get("해마다 84㎡(만원)") and f"{k} {g['구']}" in at}
    years = sorted({y for v in rows.values() for y in v})
    return {"해": years, "값": {str(i): [v.get(y) for y in years] for i, v in rows.items()}, "같은 집 5년(%)": {k: nation[k].get("5년(%)") for k in side},
            "마지막 거래": max(nation[k]["마지막 거래"] for k in side)}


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
    return {"날": max(v["날"] for v in at.values()), "값": [None if v is None else round(v) for v in vals]}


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


def build(root, now):
    root = Path(root)

    def safe(name, f):
        try:
            return f()
        except Exception as err:  # noqa: BLE001 — 하나가 없거나 깨져도 나머지 그림은 낸다
            print(f"::warning::컴퓨터 화면의 그림 자료를 만들지 못함: {name} ({type(err).__name__}: {err})")
            return None
    out = {"전기": safe("전기", lambda: power(root)), "주가": safe("주가", lambda: stocks(root))}
    got = safe("땅", lambda: ground(root, json.loads((root / "ask" / "facts.json").read_text(encoding="utf-8"))))
    if not got:
        return out
    town, d, names = got
    at = {n: i for i, n in enumerate(names)}
    return out | {"시군구": names, "땅": {"시군구": names, "동": [v for _, r in d.iterrows() for v in (round(r["경도"] * 1000), round(r["위도"] * 1000), at[r["곳"]], int(r["인구"]))]},
                  "날씨": safe("날씨", lambda: weather(root, spots(d, names), now.date())), "집값": safe("집값", lambda: homes(root, names)),
                  "동네": safe("동네", lambda: {"달": town.month["인구"], "값": people(town, names)}),
                  "생활": safe("생활", lambda: fuel(names, json.loads((root / oil.SHEET).read_text(encoding="utf-8"))))}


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
