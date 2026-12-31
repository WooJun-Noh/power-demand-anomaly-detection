"""「만약에」 화면(site/whatif.html)이 읽는 자료. 곳마다 집값 · 전세 · 월세와 사는 사람, 가까운 역과 학교를 한 줄로 모은다.

    python -m analyst.whatif --collected store --out store/ask/whatif.json

값은 새로 만들지 않는다. 따로 물었을 때와 같은 표에서 같은 셈으로 가져온다: 집값은 nation.json, 월세는 ask/rent.json, 금리는 ask/rates.json, 나머지는 living.Place가 쓰는 것들.
다달이 내는 돈은 화면이 그 기기 안에서 셈한다(site/whatif.js). 식은 loan.each_month와 같고, 같은지는 tests/test_whatif.py가 확인한다.
구나 시처럼 넓은 곳의 거리는 주민을 가까운 순서로 줄 세웠을 때 한가운데 사람의 값이다. 평균을 쓰면 섬이나 산골 하나가 값을 끌어올린다.
"""

import argparse
import json
import re
from pathlib import Path
from types import SimpleNamespace

from .ask import around, facts, living, rates, rooms
from .ask.living import AGE, FEW, SHOPS
from .ask.money import NICK, nicknamed
from .ask.town import GWANGJU, Town

SHEET = "ask/whatif.json"
HOMES = ["매매 84", "전세 84", "매매 59", "전세 59", "월세 작은", "보증금 작은", "월세 큰", "보증금 큰"]  # 만 원
FAR = ["지하철역", "초등학교", "소아과", "응급실"]  # 가장 가까운 곳까지의 곧은 거리(km)
COLUMNS = [*HOMES, "인구", *AGE, *SHOPS, *FAR, "공원", "미세먼지"]
LOANS = ["주택담보대출", "전세자금대출", "정기예금"]
PEOPLE = 500  # 이보다 사람이 적은 동은 고르는 목록에 넣지 않는다


def prices(nation, at, level):
    """아파트의 [매매 84, 전세 84, 매매 59, 전세 59](만 원). living.price와 같은 까닭으로, 거래가 적거나 전세가 매매보다 비싸게 나온 것은 비운다."""
    side, gu, dong = at
    r = (nation or {}).get(side)
    x = r and (r if level == "시도" else next((g for g in [*r["구"], *(r.get("시") or [])] if g["구"] == gu), None) if level == "시군구" else next((d for d in r["동"] if d["구"] == gu and d["동"] == dong), None))
    out = []
    for size in ("84㎡(만원)", "59㎡(만원)"):
        buy, lease = (x or {}).get(size), (x or {}).get(f"전세 {size}")
        ok = buy and x.get("거래", FEW) >= FEW and (lease or 0) < buy
        out += [buy, lease] if ok else [None, None]
    return out


def monthly(sheet, at, level):
    """오피스텔 · 빌라의 [작은 집 월세, 보증금, 큰 집 월세, 보증금](만 원). 구가 나뉜 도시는 구마다 달라 비운다."""
    x = ((sheet or {}).get("시도") or {}).get(at[0])
    v = {}
    if x and (level != "동" or at[2]):
        v = x["모두"] if level == "시도" else x["구"].get(at[1], {}) if level == "시군구" else x["동"].get(at[1], {}).get(at[2], {})
    return [n for k in ("모두 작은", "모두 큰") for n in (v[k][1:3] if v.get(k) and v[k][1] else [None, None])]


def middle(d, col):
    """주민의 한가운데 사람까지의 거리."""
    d = d[d[col].notna() & (d["인구"] > 0)].sort_values(col)
    if d.empty:
        return None
    return float(d[col].iloc[int((d["인구"].cumsum() < d["인구"].sum() / 2).sum())])


def dusty(sheet, at):
    """지난 한 해 초미세먼지가 「나쁨」이던 날 수. 동은 그 구의 값이고, 구에 재는 곳이 없으면 시도의 값이다."""
    d = (sheet or {}).get("미세먼지")
    if not d:
        return None
    side, gu, _ = at
    long = re.sub(r"^(\S{2,3}) (?=\S+구$)", r"\1시 ", gu)
    for k in ([f"{s} {g}" for s in (side, "전남광주") for g in dict.fromkeys((gu, long, long.split()[0]))] if gu else []) + [side, "전남광주" if side in ("광주", "전남") else side]:
        v = (d["곳"].get(k) or {}).get("해", {}).get(str(d["해"][-1])) or (d["곳"].get(k) or {}).get("해", {}).get(d["해"][-1])
        if v:
            return v[0]
    return None


def spots(town):
    """고를 수 있는 곳 [(이름, 갈래, 줄 번호들)]. 「송도1~5동」은 「송도동」 하나로 묶는다. 거래 자료가 그 이름으로 되어 있다."""
    t, out = town.t, []
    for name in dict.fromkeys(t["시도"]):
        for n in ("광주", "전남") if name == "전남광주" else (name,):
            rows = next((c[1] for c in town.at.get(n, []) if c[0] == "시도"), None)
            if rows:
                out.append((n, "시도", rows))
    for (side, gu), g in t.groupby(["시도", t["시군구"].fillna("")]):
        side = side if side != "전남광주" else "광주" if gu in GWANGJU else "전남"
        if gu:
            out.append((f"{side} {gu}", "시군구", frozenset(g.index)))
        stem = g["동"].str.replace(r"(?:\d[\d·]*가?)*(?:\d[\d·]*)?(?=[동읍면]$)", "", regex=True)
        for dong, d in g[g["동"] != ""].groupby(stem):
            if d["인구"].sum() >= PEOPLE:
                out.append((" ".join(x for x in (side, gu, dong) if x), "동", frozenset(d.index)))
    for (side, city), g in t[t["시군구"].fillna("").str.contains(" ")].groupby(["시도", t["시군구"].fillna("").str.split().str[0]]):
        out.append((f"{side} {city}", "시군구", frozenset(g.index)))
    order = {"시도": 0, "시군구": 1, "동": 2}
    return sorted(out, key=lambda s: (order[s[1]], s[0]))


def far(town, sheet, opened):
    """동마다 네 곳까지의 거리."""
    d = town.t[["인구"]].copy()
    for name, col in (("지하철역", around.RAIL), ("초등학교", around.GRADE), ("소아과", around.KID)):
        d[name] = town.t[col] if col in town.t else None
    er = living.hospital(town, town.t.index, sheet, opened)
    d["응급실"] = None if er is None else er["거리"].reindex(d.index)
    return d.apply(lambda s: s.astype(float))


def line(town, near, level, rows, live, nation):
    """한 곳의 값들. 차례는 COLUMNS와 같다."""
    at = living.spot(town, level, rows)
    home = prices(nation, at, level)
    if home[0] is None and home[2] is None and level == "동" and at[2]:  # 「광교동」은 거래 자료에 「이의동」으로 있다(living.Place와 같게)
        to = nicknamed(at[2][:-1], nation)[0]
        if to != at[2][:-1]:
            home = prices(nation, (at[0], at[1], to.split()[-1]), level)
    people = town.total(rows, ["인구"])
    d = near.loc[sorted(rows)]
    share = [round(town.total(rows, cols) / people * 100, 1) for cols in AGE.values()]
    shops = [None if (n := town.total(rows, cols)) is None else round(n / people * 1000, 1) for cols in SHOPS.values()]
    dist = [None if (v := middle(d, k)) is None else round(v, 2) for k in FAR]
    park = around.per(town, rows, ["공원"]) if around.ready(town) else None
    return [*home, *monthly(live.get(rooms.SHEET), at, level), int(people), *share, *shops, *dist, None if park is None else round(park, 1), dusty(live.get(facts.SHEET), at)]


def nicks(names, nation):
    """신도시나 역 둘레를 부르는 이름 → 목록의 이름."""
    out = {}
    for n in NICK:
        to = nicknamed(n, nation)[0]
        gu, _, dong = to.rpartition(" ")
        hit = next((x for x in names if x.endswith(f" {dong}") and gu.split()[-1] in x), None) if to != n else None
        if hit:
            out[n] = hit
    return out


def build(root):
    root = Path(root)

    def read(name):
        try:
            return json.loads((root / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    raw = read("ask/places.json")
    rate = read(rates.SHEET)
    if not raw or not rate:
        return None
    town, nation = Town(raw), read("dashboard/nation.json") or {}
    live = {k: read(k) for k in (rooms.SHEET, facts.SHEET, facts.OPEN, around.SHEET)}
    around.attach(SimpleNamespace(town=town, live=live))
    near = far(town, live[facts.SHEET], live[facts.OPEN])
    rows = [[name, level[0] if level != "시도" else "도", *line(town, near, level, r, live, nation)] for name, level, r in spots(town)]
    s = rate["달"]["주택담보대출"]
    last = max(s)
    ten = {k: v for k, v in s.items() if int(k[:4]) >= int(last[:4]) - 10}
    low, high = min(ten, key=ten.get), max(ten, key=ten.get)
    dust = (live[facts.SHEET] or {}).get("미세먼지") or {}
    return {"때": {"인구": town.month["인구"], "가게": town.month["가게"], "금리": rates.month(last), "집값": max((r.get("마지막 거래") or "" for r in nation.values()), default=""), "미세먼지": dust.get("해", [None])[-1]},
            "금리": {k: rate["달"][k][max(rate["달"][k])] for k in LOANS}, "낮던 때": [rates.month(low), ten[low]], "높던 때": [rates.month(high), ten[high]],
            "시도": sorted(nation), "별명": nicks([r[0] for r in rows], nation), "칸": COLUMNS, "곳": rows}


def main(argv=None):
    p = argparse.ArgumentParser(description="「만약에」 화면의 자료")
    p.add_argument("--collected", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    got = build(a.collected)
    if not got:
        print("::warning::「만약에」 자료를 만들지 못함: 동네나 금리 자료가 없음")
        return
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(got, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"저장: {a.out}, {len(got['곳']):,}곳, {a.out.stat().st_size / 1024:.0f}KB")


if __name__ == "__main__":
    main()
