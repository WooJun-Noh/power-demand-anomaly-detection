"""첫 화면 탭에 거는 카드 가운데, 물을 때 받는 파일(ask/*.json 등)에서 나오는 것들의 값을 추린다. today.py가 today.json에 함께 싣는다.

질문의 답과 카드의 숫자가 다르지 않도록 계산은 analyst/ask의 것을 그대로 쓰고, 여기서는 화면에 보일 만큼만 고른다.
새 자료로 답을 더하면 여기에도 하나 더해 index.html의 카드로 보인다. 공개하지 않기로 한 것(가게 폐업 예측 등)은 넣지 않는다.
"""

import json
import re
from datetime import timedelta
from pathlib import Path

import pandas as pd

from . import store
from .ask import births, college, data as ask_data, facts, homes_ahead, oil, sun

FUELS = [("원자력", ["원자력"]), ("석탄", ["유연탄", "국내탄"]), ("가스", ["가스"]), ("태양광", ["태양광"]), ("그 밖의 신재생", ["신재생"]), ("수력", ["수력"]), ("유류", ["유류"])]
SMALL_ROOM = ("오피스텔 작은", "빌라 작은")  # 전용 40㎡ 이하

# 고속도로를 달리는 사람만 들를 수 있는 주유소. 주소에 안 적힌 곳도 있어, 「이천(하남)주유소」처럼 가는 쪽을 적은 이름으로도 가린다
HIGHWAY = re.compile(r"\((?!주\)|유\)|합\))[가-힣]+\)\s*주유소|방향\)")


def fuel(gen):
    """24시간이 거의 다 찬 가장 최근 날의 발전원 비중과, 그날까지 4주의 비중. 양수는 물을 끌어올릴 때 전기를 써서 뺀 값이라 줄에 넣지 않는다."""
    g = gen.dropna(how="all")
    n = g.groupby(g.index.normalize()).size()
    n = n[n >= 23]
    if n.empty:
        return None
    day = n.index[-1]
    one, four = g[g.index.normalize() == day], g[(g.index >= day - pd.Timedelta(days=27)) & (g.index < day + pd.Timedelta(days=1))]
    share = lambda x, names: round(float(x.mean().fillna(0)[names].sum() / x.mean().fillna(0).sum() * 100), 1)  # noqa: E731
    rows = [[k, share(one, names), share(four, names)] for k, names in FUELS]
    return {"날": f"{day:%Y-%m-%d}", "비중": sorted(rows, key=lambda r: -r[1])}


def room(rent):
    """작은 오피스텔과 빌라의 월세(만 원) [이름, 오피스텔, 빌라]. 시도끼리와, 시도마다의 구. 계약이 모자라 값이 없는 곳은 None."""
    row = lambda k, v: [k, *((v.get(c) or [0, None])[1] for c in SMALL_ROOM)]  # noqa: E731
    whole = [row(k, x["모두"]) for k, x in rent["시도"].items()]
    return {"날": max(x["날"] for x in rent["시도"].values()), "시도": sorted((r for r in whole if r[1]), key=lambda r: -r[1]),
            "구": {k: sorted((r for r in (row(g, v) for g, v in rent["시도"][k]["구"].items()) if r[1]), key=lambda r: r[1]) for k in ("인천", "서울", "경기") if k in rent["시도"]}}


def homes(s):
    """석 달 뒤 아파트값의 예상. 구마다의 순위는 매기지 않으므로 자료에 있는 차례대로 둔다."""
    past = [[homes_ahead._span(r["기준"]), {k: v for k, v in r.items() if k != "기준"}] for r in s["지난 예측"][::-1]]
    return {"앞": homes_ahead.months(s["기준"]), "뒤": homes_ahead.months(s["끝"]), "폭": s["폭"], "해": round(s["잰 달"] / 12), "시도": s["시도"],
            "구": {k: [[g, *v] for g, v in x.items()] for k, x in s["구"].items()}, "지난": past}


def stocks(d):
    """시가총액이 큰 열 종목의 [이름, 종가, 한 달, 한 해 변화(%)]."""
    return {"날": d["날"], "종목": [[k, x[1], x[3], x[5]] for k, x in list(d["종목"].items())[:10]]}


def fuel_price(s, town):
    """기름값: 전국 평균과 한 주 전, 시도 평균, 시도마다 휘발유가 가장 싼 주유소."""
    days = [d for d in s["나라"] if d >= oil.solid(s)]
    last = days[-1]
    week = s["나라"].get(str(pd.Timestamp(last).date() - timedelta(days=7)))
    side = list(s["시도"].values())[-1] if s.get("시도") else {}
    cheap, all_ = {}, oil.shops(s, town, ("전국", "나라", frozenset()), "휘발유")
    for x in all_:
        if "고속도로" not in x[2] and not HIGHWAY.search(x[1]):
            cheap.setdefault(x[4].split()[0], [x[4], x[1], x[0], x[5]])  # 싼 차례로 오므로 처음 것이 가장 싸다
    return {"날": last, "전국": [round(v) for v in s["나라"][last][:2]], "한 주 전": week and [round(v) for v in week[:2]], "흐름": [round(s["나라"][d][0], 1) for d in days],
            "시도": sorted(([k, round(v[0]), round(v[1])] for k, v in side.items() if v[0] and v[1]), key=lambda r: r[1]), "싼 곳": sorted(cheap.values(), key=lambda r: r[2]), "가장 싼 값": all_[0][0] if all_ else None}


def money(coin, more):
    """환율: 돈마다 [이름, 단위, 지금, 바로 앞 날, 지난해 마지막 날]과 달러의 달마다 흐름(두 해)."""
    days = sorted(coin["날"])
    now, before = days[-1], days[-2] if len(days) > 1 else None
    out = []
    for name, unit in (("달러", 1), ("엔", 100), ("유로", 1), ("위안", 1)):
        s = facts.won_months(coin, name, more if name == "달러" else None)
        old = [k for k in s.index if k.year == int(now[:4]) - 1 and k.month == 12]
        out.append([name, unit, coin["날"][now][name], coin["날"][before][name] if before else None, float(s[old[0]]) if old else None])
        if name == "달러":
            trend = [float(v) for v in s[-24:]]
    return {"날": now, "앞날": before, "돈": out, "흐름": trend}


def born(d):
    """올해 들어 태어난 아기를 지난해 같은 달까지와 비교. 달마다의 값은 광주와 전남이 묶여 있다."""
    s = d["달"]["출생아"]
    last = max(s["전국"])
    y, n = last[:4], int(last[4:])
    total = lambda x, year: sum(x[f"{year}{m:02d}"] for m in range(1, n + 1))  # noqa: E731
    both = {k: (total(x, y), total(x, int(y) - 1)) for k, x in s.items()}
    rate = d["해"]["합계출산율"]["전국"]
    side = sorted(([k, a, round((a / b - 1) * 100, 1)] for k, (a, b) in both.items() if k != "전국"), key=lambda r: -r[1])
    a, b = both["전국"]
    return {"해": int(y), "달": n, "전국": [a, round((a / b - 1) * 100, 1)], "시도": side, "출산율": [int(max(rate)), rate[max(rate)]]}


def coming(s):
    """앞으로 열두 달 동안 태어날 아기 수의 예상."""
    y, m = map(int, s["기준"].split("-"))
    say = lambda t: births.month(t.replace("-", ""))  # noqa: E731
    last = s["지난 예측"][-1]
    return {"첫": f"{y + m // 12}년 {m % 12 + 1}월", "끝": say(s["끝"]), "폭": s["폭"]["전국"], "해": round(s["잰 달"] / 12), "지난": last[1:],
            "곳": [[k, round(v["앞으로 열두 달"], -2), v["예상(%)"]] for k, v in s["곳"].items()]}


def rooms_er(town, sheet, opened):
    """시도마다 [이름, 응급실 수, 가장 가까운 응급실이 10km 넘게 떨어진 동네에 사는 사람]. 섬으로 된 군은 거리에서 뺀다."""
    main = [h for h in opened["곳"] if h[1] != facts.SMALL]
    d = facts.nearest(town, town.t.index, sheet["동"]["곳"], main)
    far = d[~d["시군구"].isin(facts.ISLE) & (d["거리"] >= facts.FAR)].groupby("시도")["인구"].sum()
    n = pd.Series([h[2].split()[0] for h in main]).value_counts()
    return {"날": opened["날"], "수": len(main), "먼 사람": int(far.sum()), "시도": [[k, int(v), int(far.get(k, 0))] for k, v in n.items()]}


def crimes(town, sheet):
    """전국에서 한 해에 일어난 범죄를 갈래마다 [이름, 건수, 주민 1,000명당]. 어느 동네가 위험한지는 말하지 않으므로 곳은 넣지 않는다."""
    d = facts.ground(town, sheet)
    people = d["인구"].sum()
    rate = lambda c: [int(d[c].sum()), round(float(d[c].sum() / people * 1000), 1)]  # noqa: E731
    kinds = [["지능 범죄(사기, 횡령 등)", "지능범죄"], ["교통 범죄", "교통범죄"], ["폭력 범죄", "폭력범죄"], ["절도", "절도범죄"], ["강력 범죄(살인, 강도, 성범죄 등)", "강력범죄"]]
    return {"해": facts.year(sheet["범죄"]["판"])[0], "모두": rate("모두"), "갈래": sorted(([n, *rate(c)] for n, c in kinds), key=lambda r: -r[1])}


def crowded(town, sheet):
    """1㎢에 사는 사람이 많은 시군구 여덟."""
    d = town.t.groupby(facts.keys(town))["인구"].sum().to_frame().assign(넓이=pd.Series(sheet["면적"]["곳"])).dropna()
    return [[facts.show(k), round(v)] for k, v in (d["인구"] / d["넓이"]).nlargest(8).items()]


def dust(d):
    """시도마다 초미세먼지가 「나쁨」이던 날 [이름, 마지막 해, 첫 세 해 평균, 마지막 세 해 평균]."""
    ys, at = d["해"], {k: v["해"] for k, v in d["곳"].items() if " " not in k}
    mean = lambda v, years: round(sum(v[y][0] for y in years) / len(years))  # noqa: E731
    return {"해": ys, "시도": sorted(([k, v[ys[-1]][0], mean(v, ys[:3]), mean(v, ys[-3:])] for k, v in at.items()), key=lambda r: -r[1])}


def jobs(d):
    """4년제 대학의 취업률: 지역마다 [이름, %, 학교 수]. 아직 다 못 받았으면 None."""
    if len(d["값"].get("취업률") or {}) < len(d["학교"]) * .9:
        return None
    t = college.sheet(d, "취업률")
    t = t[t["갈래"] == "대학교"]
    return {"해": d["해"], "전국": round(college.whole(t, "취업률"), 1), "지역": sorted(([k, round(college.whole(x, "취업률"), 1), len(x)] for k, x in t.groupby("지역") if len(x) >= 2), key=lambda r: -r[1])}


def sunrise(today):
    """오늘부터 사흘, 여덟 도시에서 해가 뜨고 지는 때와 낮의 길이. 화면이 보는 때의 내일을 고른다."""
    out = {}
    for n in range(3):
        day = today + timedelta(days=n)
        got = {c: sun.times(day, *sun.AT[c]) for c in sun.CITIES}
        out[str(day)] = [[c, sun.clock(a), sun.clock(b), sun.span(b - a), round(a)] for c, (a, b) in got.items()]
    return out


def build(root, now):
    """{이름: 값}. 파일이 없거나 하나가 깨져도 나머지는 낸다. 없는 것은 None이고, 화면은 그 카드를 빼고 보인다."""
    def read(name):
        path = Path(root) / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def safe(name, f, *need):
        if any(not x for x in need):
            return None
        try:
            return f(*need)
        except Exception as err:  # noqa: BLE001
            print(f"::warning::첫 화면 카드를 만들지 못함: {name} ({type(err).__name__}: {err})")
            return None
    town, sheet, opened = ask_data.load_town(root), read("ask/facts.json") or {}, read("ask/open.json") or {}
    people = opened.get("인구동향")
    more = (sheet.get("환율") or {}).get("달")
    gen = store.load_gen(root)
    return {"발전원": None if gen.empty else safe("발전원", lambda: fuel(gen)), "해": safe("해", sunrise, now.date()),
            "월세": safe("월세", room, read("ask/rent.json")), "집값 예상": safe("집값 예상", homes, read(homes_ahead.SHEET)), "종목": safe("종목", stocks, read(facts.STOCKS)),
            "먼지": safe("먼지", dust, sheet.get("미세먼지")), "밀도": safe("밀도", lambda t, _: crowded(t, sheet), town, sheet.get("면적")),
            "생활": {"기름값": safe("기름값", fuel_price, read(oil.SHEET), town), "환율": safe("환율", lambda c: money(c, more), opened.get("환율")),
                   "출생": safe("출생", born, people), "출생 예상": safe("출생 예상", coming, read(births.AHEAD)),
                   "응급실": safe("응급실", lambda t, o, _: rooms_er(t, sheet, o), town, opened.get("응급실"), sheet.get("동")),
                   "범죄": safe("범죄", lambda t, *_: crimes(t, sheet), town, sheet.get("범죄"), sheet.get("면적")), "대학": safe("대학", jobs, opened.get("대학"))}}
