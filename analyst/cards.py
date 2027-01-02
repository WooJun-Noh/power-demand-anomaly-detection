"""첫 화면 탭에 거는 카드 가운데, 물을 때 받는 파일(ask/*.json 등)에서 나오는 것들의 값을 추린다. today.py가 today.json에 함께 싣는다.

질문의 답과 카드의 숫자가 다르지 않도록 계산은 analyst/ask의 것을 그대로 쓰고, 여기서는 화면에 보일 만큼만 고른다.
새 자료로 답을 더하면 여기에도 하나 더해 index.html의 카드로 보인다. 공개하지 않기로 한 것(가게 폐업 예측 등)은 넣지 않는다.
"""

import json
import re
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from . import marks, store
from .ask import air, apply as ask_apply, around as ask_around, basket as ask_basket, bill, births, births_town, budget, college, company, data as ask_data, doors as ask_doors, etf as ask_etf, facts, figures, firm_ahead, firm_news, flu as ask_flu, gold as ask_gold, homes_ahead, jobs_town as ask_jobs_town, land as ask_land, living, loan, long_ago as ask_long_ago, moves as ask_moves, oil, ozone, past, pay, people as ask_people, policy, prices, prices_towns, rates, solar_ahead, spots, sun, wind as ask_wind, visit as ask_visit, trip as ask_trip, town_stats as ask_town_stats, unsold as ask_unsold

FUELS = [("원자력", ["원자력"]), ("석탄", ["유연탄", "국내탄"]), ("가스", ["가스"]), ("태양광", ["태양광"]), ("그 밖의 신재생", ["신재생"]), ("수력", ["수력"]), ("유류", ["유류"])]
SMALL_ROOM = ("오피스텔 작은", "빌라 작은")  # 전용 40㎡ 이하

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


def spare(m):
    """전력 여유: 마지막 값과 날마다 가장 낮았던 예비율."""
    t, able, used = m["지금"]
    days = [[d, r[0], r[1], r[2]] for d, r in sorted(m["날"].items())][-14:]
    return {"때": t, "공급": able, "수요": used, "율": round((able - used) / used * 100, 1), "날": days}


def room(rent):
    """작은 오피스텔과 빌라의 월세(만 원) [이름, 오피스텔, 빌라]. 시도끼리와, 시도마다의 구. 계약이 모자라 값이 없는 곳은 None."""
    row = lambda k, v: [k, *((v.get(c) or [0, None])[1] for c in SMALL_ROOM)]  # noqa: E731
    whole = [row(k, x["모두"]) for k, x in rent["시도"].items()]
    return {"날": max(x["날"] for x in rent["시도"].values()), "시도": sorted((r for r in whole if r[1]), key=lambda r: -r[1]),
            "구": {k: sorted((r for r in (row(g, v) for g, v in rent["시도"][k]["구"].items()) if r[1]), key=lambda r: r[1]) for k in rent["시도"]},
            "변화": drift(rent)}


def drift(rent):
    """원룸 크기 오피스텔과 빌라의 월세와 전세가 한 해 사이 몇 % 바뀌었는지 [이름, 월세, 전세]. 값은 질문의 답(ask/rooms.py)과 같은 표에서 온다."""
    got = {k: x["변화"] for k, x in rent["시도"].items() if x.get("변화")}
    if not got:
        return None
    row = lambda k, v: [k, *((v.get("모두 작은") or [None] * 6)[i] for i in (0, 3))]  # noqa: E731
    line = lambda rows: sorted((r for r in rows if r[1] is not None), key=lambda r: -r[1])  # noqa: E731
    return {"까지": max(x["까지"] for x in got.values()), "시도": line(row(k, x["모두"]) for k, x in got.items()), "구": {k: line(row(g, v) for g, v in x["구"].items()) for k, x in got.items()}}


def homes(s):
    """석 달 뒤 아파트값의 예상. 구마다의 순위는 매기지 않으므로 자료에 있는 차례대로 둔다."""
    past = [[homes_ahead._span(r["기준"]), {k: v for k, v in r.items() if k != "기준"}] for r in s["지난 예측"][::-1]]
    return {"앞": homes_ahead.months(s["기준"]), "뒤": homes_ahead.months(s["끝"]), "폭": s["폭"], "해": round(s["잰 달"] / 12), "시도": s["시도"],
            "구": {k: [[g, *v] for g, v in x.items()] for k, x in s["구"].items()}, "지난": past, "기준": s["기준"], "석 달마다": s.get("석 달마다") or quarters(s)}


def quarters(s):
    """시도마다 석 달씩의 실제 변화(%). 오래된 것부터, 마지막은 기준 달까지의 석 달. 지난 예측의 채점에서 기준 달과 석 달 간격으로 이어지는 것만 잇는다."""
    at, end = {r["기준"]: r for r in s["지난 예측"]}, pd.Period(s["기준"], "M")
    out = {k: [v[1]] for k, v in s["시도"].items()}
    for k, v in out.items():
        n = 2
        while (r := at.get(str(end - 3 * n))) and k in r:
            v.insert(0, r[k][1])
            n += 1
    return out


def stocks(d):
    """시가총액이 큰 열 종목의 [이름, 종가, 한 달, 한 해 변화(%)]와, 큰 백 종목 가운데 한 해 사이 오른 곳의 수와 가장 많이 오르내린 다섯씩."""
    rows = [[k, x[1], x[3], x[5]] for k, x in d["종목"].items()]
    big = sorted((r for r in rows[:100] if r[3] is not None), key=lambda r: -r[3])
    return {"날": d["날"], "종목": rows[:10], "백": {"수": len(big), "오른": sum(r[3] > 0 for r in big), "위": big[:5], "아래": big[-5:]}}


def etfs(d):
    """순자산이 큰 열 ETF의 [이름, 종가, 순자산(억 원), 한 달, 한 해, 분배금까지 넣은 한 해(%)]와, 순자산 1,000억 원이 넘는 ETF 가운데 한 해 사이 가장 많이 오르내린 다섯씩. 하루 변화의 몇 배나 반대로 움직이는 것은 뺀다."""
    at = {k: n for n, k in enumerate(d["칸"])}
    rows = [[k, *(x[at[c]] for c in ("종가", "순자산", "1달", "1년", "분배 1년"))] for k, x in d["종목"].items() if not re.search(ask_etf.TWICE, k)]
    big = sorted((r for r in rows if (r[2] or 0) >= ask_etf.FROM_BIG and r[4] is not None), key=lambda r: -r[4])
    return {"날": d["날"], "모두": len(d["종목"]), "종목": rows[:10], "큰": {"수": len(big), "오른": sum(r[4] > 0 for r in big), "위": big[:5], "아래": big[-5:]}}


def america(d):
    """미국 지수마다의 지금 값과 변화. 날은 미국 날짜다. 「ETF」는 같은 지수를 환율까지 넣어 따라가는 것과 환율의 영향을 없앤 것의 한 해."""
    keep = ("날", "앞날", "종가", "하루(%)", "1달(%)", "3달(%)", "1년(%)", "1년 최고", "최고에서(%)")
    return {k: {c: x.get(c) for c in keep} | {"ETF": x.get("ETF")} for k, x in d["지수"].items()}


def fuel_price(s, town):
    """기름값: 전국 평균과 한 주 전, 시도 평균, 시도마다 휘발유가 가장 싼 주유소."""
    days = [d for d in s["나라"] if d >= oil.solid(s)]
    last = days[-1]
    week = s["나라"].get(str(pd.Timestamp(last).date() - timedelta(days=7)))
    side = list(s["시도"].values())[-1] if s.get("시도") else {}
    cheap, all_ = {}, oil.shops(s, town, ("전국", "나라", frozenset()), "휘발유")
    for x in all_:
        if not oil.on_highway(x[1], x[2]):
            cheap.setdefault(x[4].split()[0], [x[4], x[1], x[0], x[5]])  # 싼 차례로 오므로 처음 것이 가장 싸다
    return {"날": last, "전국": [round(v) for v in s["나라"][last][:2]], "한 주 전": week and [round(v) for v in week[:2]], "흐름": [round(s["나라"][d][0], 1) for d in days],
            "시도": sorted(([k, round(v[0]), round(v[1])] for k, v in side.items() if v[0] and v[1]), key=lambda r: r[1]), "싼 곳": sorted(cheap.values(), key=lambda r: r[2]), "가장 싼 값": all_[0][0] if all_ else None}


def money(coin, more):
    """환율: 돈마다 [이름, 단위, 지금, 바로 앞 날, 지난해 마지막 날, 달마다 흐름(두 해)]. 「흐름」은 달러의 것."""
    days = sorted(coin["날"])
    now, before = days[-1], days[-2] if len(days) > 1 else None
    out = []
    for name, unit in (("달러", 1), ("엔", 100), ("유로", 1), ("위안", 1)):
        s = facts.won_months(coin, name, more if name == "달러" else None)
        old = [k for k in s.index if k.year == int(now[:4]) - 1 and k.month == 12]
        out.append([name, unit, coin["날"][now][name], coin["날"][before][name] if before else None, float(s[old[0]]) if old else None, [float(v) for v in s[-24:]]])
    return {"날": now, "앞날": before, "돈": out, "흐름": out[0][5]}


def born(d, what="출생아"):
    """올해 들어 태어난 아기(또는 혼인)를 지난해 같은 달까지와 비교. 달마다의 값은 광주와 전남이 묶여 있다."""
    s = d["달"][what]
    last = max(s["전국"])
    y, n = last[:4], int(last[4:])
    total = lambda x, year: sum(x[f"{year}{m:02d}"] for m in range(1, n + 1))  # noqa: E731
    both = {k: (total(x, y), total(x, int(y) - 1)) for k, x in s.items()}
    rate = d["해"]["합계출산율"]["전국"]
    side = sorted(([k, a, round((a / b - 1) * 100, 1)] for k, (a, b) in both.items() if k != "전국"), key=lambda r: -r[1])
    a, b = both["전국"]
    return {"해": int(y), "달": n, "전국": [a, round((a / b - 1) * 100, 1)], "시도": side, "출산율": [int(max(rate)), rate[max(rate)]]}


def rate(d):
    """합계출산율: 1970년부터 해마다의 값과, 마지막 해의 시도."""
    s = d["해"]["합계출산율"]
    years = sorted(s["전국"])
    return {"첫": int(years[0]), "값": [s["전국"][y] for y in years], "시도": sorted(([k, v[years[-1]]] for k, v in s.items() if k != "전국" and v.get(years[-1])), key=lambda r: -r[1])}


def coming(s):
    """앞으로 열두 달 동안 태어날 아기 수의 예상."""
    y, m = map(int, s["기준"].split("-"))
    say = lambda t: births.month(t.replace("-", ""))  # noqa: E731
    last = s["지난 예측"][-1]
    return {"첫": f"{y + m // 12}년 {m % 12 + 1}월", "끝": say(s["끝"]), "폭": s["폭"]["전국"], "해": round(s["잰 달"] / 12), "지난": last[1:],
            "곳": [[k, round(v["앞으로 열두 달"], -2), v["예상(%)"]] for k, v in s["곳"].items()],
            "지난 예측": [[say(f"{int(t[:4]) + 1}{t[4:]}"), a, b] for t, a, b in s["지난 예측"]]}  # 예상을 낸 달이 아니라 예상한 열두 달이 끝난 달


def firms_ahead(s, stocks, price=None):
    """시가총액이 큰 열 회사마다 [이름, 한 달 사이 아래(%), 위(%), 다음 분기 영업이익이 늘 가능성(%)]과, 「주가」에 한 주 · 한 달 · 석 달 뒤의 예상 주가. 차례는 시가총액이고, 예상으로 줄 세우지 않는다."""
    top = [n for n in sorted(stocks["종목"], key=lambda n: -stocks["종목"][n][2]) if n in s["회사"]][:10]
    return {"날": s["날"], "분기": s["분기"] and firm_ahead.profit(s), "곳": [[n, *s["회사"][n]] for n in top], "채점": s["점수"].get("폭", []),
            **({"주가": {"날": price["날"], "끝": price["끝"], "값": {n: [v["지금"], v["앞"]] for n in top if (v := price["회사"].get(n))}, "되짚음": price["되짚음"], "안": price.get("안"), "맞힌 기록": price["점수"][-30:]}} if price else {})}


PRICED = re.compile(r"목표\s*(?:가|주가)|특징주|증시|급등|급락|상한가|하한가|매수|매도|장\s*(?:초반|중|마감)")  # 주가를 두고 하는 말은 뺀다. 기사가 주가의 까닭처럼 읽힌다


def headlines(s, stocks, n=6):
    """시가총액이 큰 차례로 회사마다 이레 안의 가장 새 기사 하나 [회사, 날, 언론사, 제목, 주소]. 제목이 그 회사 이름으로 시작하는 것만 골라, 다른 회사 이야기에 이름만 나온 기사를 피한다."""
    out, seen, since = [], set(), str(pd.Timestamp(s["만든 때"][:10]) - pd.Timedelta(days=7))[:10]
    for name in sorted(stocks["종목"], key=lambda n: -stocks["종목"][n][2]):
        got = next((r for r in s["기사"].get(name, []) if r[0] >= since and r[2].startswith(name) and not PRICED.search(r[2]) and r[2] not in seen), None)
        if got:
            seen.add(got[2])
            out.append([name, *got])
        if len(out) == n:
            break
    return {"때": s["만든 때"][:16], "곳": out} if out else None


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


def coming_dust(d, today):
    """우리 모델이 낸 오늘부터 엿새 뒤까지의 하루 평균 초미세먼지. 날마다 {시도: [값, 아래, 위, 「나쁨」일 가능성(%)]}. 지난 것뿐이면 None."""
    days = {k: v for k, v in sorted(d["날"].items()) if k >= str(today)}
    return {"날": days, "빗나감": d["빗나감"]} if days and d["만든 날"] >= str(today - timedelta(days=1)) else None


def coming_ozone(d, today):
    """우리 모델이 낸 오늘부터 엿새 뒤까지의 하루 최고 오존(ppb). 날마다 {시도: [값, 아래, 위, 주의보 기준에 이를 가능성(%)]}. 지난 것뿐이면 None. 달마다는 시도를 평균한 지난 세 해의 값."""
    days = {k: v for k, v in sorted(d["날"].items()) if k >= str(today)}
    months = [round(sum(v[i] for v in d["달마다"].values()) / len(d["달마다"])) for i in range(12)]
    return {"날": days, "빗나감": d["빗나감"], "달마다": months} if days and d["만든 날"] >= str(today - timedelta(days=1)) else None


def wind(s, today):
    """내일부터의 체감온도와 바람, 습도. 날마다 [날, 체감의 이름, 센 바람(9m/s 이상)이 불 지점 수, [가장 센 곳, m/s], {도시: [체감, 바람, 습도]}]. 멈춘 예상은 None."""
    if s["만든 날"] < str(today - timedelta(days=1)):
        return None
    at, out = {n: i for i, n in enumerate(s["지점"])}, []
    for k, d in enumerate(s["날"]):
        feel = "최저 체감" if int(d[5:7]) in (10, 11, 12, 1, 2, 3, 4) else "최고 체감"
        rows = [s["예상"][key][k] for key in (feel, "최대 바람", "습도")]
        city = {c: [r[at[c]] for r in rows] for c in spots.CITIES if c in at}
        blow = [(v, n) for n, v in zip(s["지점"], rows[1]) if v is not None]
        if d >= str(today) and blow and city and all(v is not None for r in city.values() for v in r):
            out.append([d, feel, sum(v >= 9 for v, _ in blow), [spots.short(max(blow)[1]), max(blow)[0]], city])
    return {"날": out, "곳": len(at), "빗나감": {k: v[1] for k, v in s["빗나감"].items()}} if out else None


def cars(town, e):
    """전기차 등록 대수: 시도마다 [이름, 대수]와, 주민 100명에 몇 대인지가 높은 시군구 여덟. 다른 곳에서 타는 차가 몰려 등록된 곳은 뒤의 것에서 뺀다(답 facts.cars와 같은 기준)."""
    n = pd.Series(e["곳"], dtype=float)
    share = (n / town.t.groupby(facts.keys(town))["인구"].sum() * 100).dropna()
    whole = n.sum() / town.t["인구"].sum() * 100
    y, m, odd = *facts.year(e["판"]), facts.borrowed(share, whole)
    return {"해": y, "달": m, "전국": int(n.sum()), "몫": round(float(whole), 1), "시도": [[k, int(v)] for k, v in n.groupby(lambda k: k.split()[0]).sum().sort_values(ascending=False).items()],
            "뺀 곳": len(odd), "많은 곳": [[facts.show(k), round(float(v), 1), int(n[k])] for k, v in share.drop(odd).nlargest(8).items()]}


def record(root):
    """직접 만든 모델이 얼마나 맞았는지. 하루가 시작되기 전에 낸 예측만 센다.
    전력: 날마다 [날, 모델, 지난주 같은 시각 그대로, 전력거래소 예측의 평균 오차(MW), 모델 오차율(%)]. 가격: [날, 예측 평균, 실제 평균, 모델 오차, 지난주 같은 시각의 오차(원)]. 날씨: 기온과 비(part4_forecast/spots_score.py의 sheet)."""
    def rows(name, cols):
        path = Path(root) / name
        if not path.exists():
            return []
        d = pd.read_csv(path)
        d = d[d["만든 시각"].astype(str) < d["날짜"].astype(str) + " 01"].tail(14)
        return [[r["날짜"], *(None if pd.isna(r[c]) else round(float(r[c]), 2) for c in cols)] for _, r in d.iterrows()]
    sky = Path(root) / "ask" / "spots_score.json"
    return {"전력": rows("forecast/scores.csv", ["모델", "지난주 같은 시각", "전력거래소 예측", "모델 오차율(%)"]),
            "가격": rows("price_forecast/scores.csv", ["예측 평균 가격", "실제 평균 가격", "모델", "지난주 같은 시각"])} | ({"나머지": rest} if (rest := marks.sheet(root)) else {}) | ({"날씨": json.loads(sky.read_text(encoding="utf-8"))} if sky.exists() else {})


def solar(s, today):
    """내일(없으면 오늘) 태양광 발전량의 예상. 날마다 밤 10시 뒤에 나온다. 전날 밤에 낸 것만 「이레」가 있고, 그 뒤의 며칠은 「며칠」에 [날, 하루, 아래, 위]로 싣는다."""
    days = [k for k in sorted(s["날"]) if k >= str(today)]
    near = [k for k in days if "이레" in s["날"][k]]
    return {"날": {k: {x: s["날"][k][x] for x in ("예상", "하루", "이레", "아래", "위")} for k in near[-2:]}, "며칠": [[k, *(s["날"][k][x] for x in ("하루", "아래", "위"))] for k in days],
            "잰 것": s["잰 것"], "채점": s["채점"]} if near else None


def year(root):
    """전국 평균으로 본 올해: 가장 추운 날과 더운 날(하루 평균기온), 지금까지의 평균과 지난해 같은 때."""
    t = past.load(root)["기온"].groupby(level=0).mean()
    t = pd.concat([t, (new := store.load_weather(root)["기온"].dropna())[~new.index.isin(t.index)]]).sort_index()
    last = t.index[-1]
    now, old = t[t.index.year == last.year], t[(t.index.year == last.year - 1) & (t.index <= last - pd.DateOffset(years=1))]
    one = lambda d: [f"{d:%Y-%m-%d}", round(float(t[d]), 1)]  # noqa: E731
    months = [[int(m), round(float(v), 1), round(float(o), 1) if (o := old.groupby(old.index.month).mean().get(m)) is not None else None] for m, v in now.groupby(now.index.month).mean().items()]
    return {"해": last.year, "날": f"{last:%Y-%m-%d}", "추운": one(now.idxmin()), "더운": one(now.idxmax()), "평균": round(float(now.mean()), 1), "작년": round(float(old.mean()), 1) if len(old) >= len(now) - 3 else None, "달": months}


def daylight(today):
    """서울의 낮: 오늘의 길이, 한 달 뒤, 그리고 앞으로 한 해 가운데 가장 긴 날과 짧은 날 [날, 길이]."""
    long = lambda d: (lambda a, b: b - a)(*sun.times(d, *sun.AT["서울"]))  # noqa: E731
    days = [today + timedelta(days=n) for n in range(365)]
    one = lambda d: [str(d), sun.span(long(d))]  # noqa: E731
    return {"오늘": one(today), "한 달": round(long(days[30]) - long(today)), "긴": one(max(days, key=long)), "짧은": one(min(days, key=long)),
            "분": [round(long(date(today.year, m, 15))) for m in range(1, 13)],
            "달": [[f"{m}월", *(sun.clock(t) for t in sun.times(date(today.year, m, 15), *sun.AT["서울"])), sun.span(long(date(today.year, m, 15)))] for m in range(1, 13)]}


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


def nation(d):
    """실업률 · 물가 · 월급 · 살림 · 1인 가구 · 미분양 · 용도별 전기 · 교통사고. 값은 질문의 답(ask/figures.py)과 같은 표에서 온다. 없는 것은 None."""
    def one(key, keep=120):
        x = d.get(key)
        if not x:
            return None
        s, side = x["전국"], x.get("시도", {})
        t = max(s)
        old = figures.back(t, 1)
        return {"때": figures.when(t, x["때"]), "값": s[t], "작년": s.get(old), "흐름": [s[k] for k in sorted(s)[-keep:]], "첫": figures.when(sorted(s)[-keep:][0], x["때"]),
                "시도": sorted(([k, v[max(v)]] for k, v in side.items()), key=lambda r: -r[1])}

    def price():
        s, near = d["소비자물가"]["전국"], d["생활물가"]["전국"]
        rise = lambda s, t, n=1: round((s[t] / s[figures.back(t, n)] - 1) * 100, 1)  # noqa: E731
        t = max(s)
        months = sorted(k for k in s if figures.back(k, 1) in s)[-120:]
        return {"때": figures.when(t, "월"), "값": rise(s, t), "다섯 해": rise(s, t, 5), "열 해": rise(s, t, 10), "생활": rise(near, t), "흐름": [rise(s, k) for k in months], "첫": figures.when(months[0], "월"),
                "달": [[figures.when(k, "월"), rise(s, k), rise(near, k)] for k in months[-1:-14:-1]]}

    def pay():
        a, b, c = (d[k]["전국"] for k in ("월급", "정규직 월급", "비정규직 월급"))
        s = figures.same_month(a)
        return one("월급") | {"흐름": list(s.values()), "첫": figures.when(min(s), "월"), "정규직": b[max(a)], "비정규직": c[max(a)], "표": [[figures.when(t, "월"), a[t], b.get(t), c.get(t)] for t in sorted(s, reverse=True)[:12]]}

    def use():
        whole, y = d["전력판매"]["전국"], max(d["전력판매"]["전국"])
        return {"해": int(y), "전체": whole[y], "값": sorted(([n, d[k]["전국"][y], round(d[k]["전국"][y] / whole[y] * 100, 1)] for n, k in figures.FAMILY[-1][1].items() if k in d), key=lambda r: -r[1])}

    def safe(f):
        try:
            return f()
        except (KeyError, ValueError, TypeError):
            return None
    def land():
        s = d["땅값"]["전국"]
        rise = lambda t, n=1: round((s[t] / s[figures.back(t, n)] - 1) * 100, 1)  # noqa: E731
        t, months = max(s), sorted(k for k in s if figures.back(k, 1) in s)[-120:]
        years = [(y, v) for y in sorted({k[:4] for k in s}, reverse=True) if (v := figures.yearly(s, y, "땅값")) is not None][:12]
        return {"때": figures.when(t, "월"), "값": rise(t), "다섯 해": rise(t, 5), "열 해": rise(t, 10), "흐름": [rise(k) for k in months], "첫": figures.when(months[0], "월"), "해": [[int(y), round(v, 1)] for y, v in years]}

    return {"땅값": safe(land), "전세가율": one("전세가율"), "화재": one("화재"), "화재 사망": one("화재 사망자"), "지진": one("지진"), "큰 지진": one("규모 3 이상 지진"),
            "물가": safe(price), "실업률": one("실업률"), "청년": one("청년 실업률"), "월급": safe(pay), "소득": one("가구 소득"), "소비": one("가구 소비"), "혼자": one("1인가구 비율"), "혼자 수": one("1인가구"),
            "미분양": one("미분양"), "용도": safe(use), "사고": one("교통사고 사망자"), "사고 수": one("교통사고")}


def loans(d):
    """은행의 대출과 예금 금리, 한국은행 기준금리, 시장 금리. 값은 질문의 답(ask/rates.py)과 같은 표에서 온다."""
    def row(k):
        s = rates.monthly(d, k)
        t = max(s)
        return [k, s[t], s.get(rates.back(t, 1)), s.get(rates.back(t, 12))]
    flow = lambda k: (lambda s: {"흐름": [s[t] for t in sorted(s)[-121:]], "첫": rates.month(sorted(s)[-121:][0])})(rates.monthly(d, k))  # noqa: E731
    steps, home = d["기준금리"], d["달"]["주택담보대출"]
    r = home[max(home)] / 1200
    day = max(d["시장"]["국고채 3년"]["날"])
    return {"때": rates.month(max(home)), "대출": [row(k) for k in ("가계대출", "주택담보대출", "고정형 주택담보대출", "변동형 주택담보대출", "전세자금대출", "신용대출", "중소기업대출", "대기업대출")], "대출 선": flow("가계대출"),
            "예금": [row(k) for k in ("정기예금", "적금")], "예금 선": flow("정기예금"), "기준": [[a, v, None if not n else round(v - steps[n - 1][1], 2)] for n, (a, v) in enumerate(steps)][-12:][::-1], "기준 선": flow("기준금리"),
            "시장 날": day, "시장": [[k, x["날"][max(x["날"])], row(k)[3]] for k, x in d["시장"].items()], "시장 선": flow("국고채 3년"),
            "이자": [[m, round(m * 1e8 * r), round(m * 1e8 * r / (1 - (1 + r) ** -360))] for m in (1, 2, 3, 4, 5)],
            "다른 곳": [[k, *row(k)[1:]] for k in ("저축은행 정기예금", "신협 정기예탁금", "새마을금고 정기예탁금", "상호금융 정기예탁금", "저축은행 가계대출", "신협 대출", "새마을금고 대출", "상호금융 가계대출") if k in d["달"]]}


def nations(d):
    """나라마다의 정책금리. 값은 질문의 답(ask/policy.py)과 같은 표에서 온다. 미국은 범위라 글로 적는다."""
    at = policy.lands(d)
    us, home = at["미국"], at["한국"]
    rows = [[x.name, x.said(x.now), x.said(o, policy.back(x.end, 12)) if (o := x.at(policy.back(x.end, 12))) is not None else None] for x in sorted((at[k] for k in ("한국", "미국", "일본", "중국", "유로 지역", "영국", "캐나다", "호주", "스위스", "튀르키예", "브라질", "인도") if k in at), key=lambda x: -x.now)]
    s, h = us.months(), home.months()
    keep = sorted(set(s) & set(h))[-121:]
    old = [x for x in at.values() if not x.day]
    return {"미국": us.said(us.now), "미국 때": us.day or f"{policy.month(us.end)} 말", "한국": home.now, "차이": round(us.now - home.now, 2), "흐름": [round(s[t] - h[t], 2) for t in keep], "첫": policy.month(f"{keep[0][:4]}-{keep[0][4:]}"),
            "표": rows, "다른 나라 때": policy.month(max(x.end for x in old)) if old else None, "이어 받은 곳": [x.name for x in at.values() if x.day and x.name != "한국"]}


def goods(d):
    """자주 사는 것과 요금이 1년, 10년 사이 얼마나 올랐는지(%)와 많이 오른 먹거리. 값은 질문의 답(ask/prices.py)과 같은 표에서 온다."""
    s = prices.Sheet(d)
    last = max(s.months)
    pct = lambda k, n: round((g[0] / g[1] - 1) * 100, 1) if (g := prices.span(s, k, n)) and not g[3] else None  # noqa: E731
    names = ["라면", "쌀", "달걀", "우유", "빵", "국산돼지고기", "닭고기", "사과", "배추", "김밥", "자장면", "치킨", "커피(외식)", "외식", "전기료", "도시가스", "상수도료", "시내버스료", "택시료", "휴대전화료"]
    food = sorted(([prices.nice(k), v] for k, (c, *_) in s.at.items() if len(c) > 3 and c.startswith(prices.FOOD) and (v := pct(k, 1)) is not None), key=lambda r: -r[1])
    m = s.m("라면")
    return {"때": prices.month(last), "값": [[prices.nice(k), pct(k, 1), pct(k, 10)] for k in names if k in s.at], "흐름": [m[t] for t in sorted(m)], "첫": prices.month(min(m)), "먹거리": food[:10], "내린": food[:-6:-1], "수": len(food)}


def regions(d):
    """시도마다의 물가가 1년 · 10년 사이 얼마나 올랐는지(%). 값은 질문의 답(ask/prices_towns.py)과 같은 표에서 온다."""
    one, _, ten = d["값"]["총지수"]
    eat = d["값"]["외식"][0]
    return {"때": prices.month(d["달"][-1]), "시도": sorted(([w, a, e, b] for w, a, e, b in zip(d["시도"], one, eat, ten) if a is not None), key=lambda r: -r[1])}


def cradles(d):
    """태어난 아기가 많은 시군구와 합계출산율이 높은 시군구. 값은 질문의 답(ask/births_town.py)과 같은 표에서 온다."""
    at = {k: v for k, v in d["값"].items() if k.count(" ") == 1 and v[0][-1] is not None}
    whole = [[k, v[0][-1], v[1][-1], v[0][-2]] for k, v in at.items()]
    return {"해": int(d["해"][-1]), "수": len(at), "많은": sorted(whole, key=lambda r: -r[1])[:12], "높은": sorted((r for r in whole if r[2] is not None), key=lambda r: -r[2])[:12], "낮은": sorted((r for r in whole if r[2] is not None), key=lambda r: r[2])[:5], "전국": d["값"]["전국"][1][-1]}


def movers(d):
    """가장 최근 한 해에 이사로 사람이 많이 늘고 준 시군구와, 최근 열두 달에 옮긴 사람. 값은 질문의 답(ask/moves.py)과 같은 표에서 온다."""
    at = [(k, v["해"][0][-1], v["해"][1][-1], v.get("인구")) for k, v in d["값"].items() if " " in k and v.get("해")]
    rows = sorted(([k, a - b, round((a - b) / n * 100, 1) if n else None] for k, a, b, n in at if a is not None and b is not None), key=lambda r: -r[1])
    all_ = d["값"]["전국"]
    return {"해": int(d["해"][-1]), "달": [ask_moves.when(d["달"], 11), ask_moves.when(d["달"])], "전국": [all_["열두 달"][0], all_["그 앞"][0]], "흐름": [v for v in all_["해"][0] if v is not None],
            "수": len(rows), "늘어난": rows[:12], "줄어든": rows[:-13:-1], "비율": max((r for r in rows if r[2] is not None), key=lambda r: r[2])}


def decade(d):
    """열 해 사이 인구가 많이 늘고 준 시군구. 값은 질문의 답(ask/long_ago.py)과 같은 표에서 온다. 표를 아직 못 받았으면 None."""
    d = d["값"].get("인구")
    if not d:
        return None
    ys, at = [int(y) for y in d["해"]], {k: v[0] for k, v in d["값"].items()}
    rows = sorted(([k, b - a, round((b / a - 1) * 100, 1)] for k, a, b in ask_long_ago.changes(at, ys, ys[-11], "")), key=lambda r: -r[1])
    return {"부터": ys[-11], "까지": ys[-1], "수": len(rows), "줄어든 곳": sum(r[1] < 0 for r in rows), "늘어난": rows[:12], "줄어든": rows[:-13:-1], "비율": [max(rows, key=lambda r: r[2]), min(rows, key=lambda r: r[2])]}


def employed(d):
    """고용률이 높은 시군구와 낮은 시군구. 값은 질문의 답(ask/jobs_town.py)과 같은 표에서 온다."""
    rows = sorted(([k, v[0][-1], v[0][-2]] for k, v in d["값"].items() if v[0][-1] is not None), key=lambda r: -r[1])
    return {"때": f"{d['해'][-1]}년 {d['반']}", "수": len(rows), "높은": rows[:12], "낮은": rows[:-6:-1]}


def unsold(d):
    """미분양이 많은 시군구와 한 해 사이 크게 늘고 준 곳. 값은 질문의 답(ask/unsold.py)과 같은 표에서 온다."""
    at, done, ms = d["값"], d["다 지은 것"], d["달"]
    rows = sorted(([k, v[-1], (done.get(k) or [None])[-1], v[-13]] for k, v in at.items() if " " in k and v[-1] is not None), key=lambda r: -r[1])
    gap = sorted(([r[0], r[1] - r[3], r[3], r[1]] for r in rows if r[3] is not None), key=lambda r: -r[1])
    built = sorted(([k, v[-1]] for k, v in done.items() if " " in k and v[-1]), key=lambda r: -r[1])
    return {"때": ask_unsold.when(ms[-1]), "전": ask_unsold.when(ms[-13]), "수": len(rows), "없는": sum(r[1] == 0 for r in rows), "많은": rows[:12], "늘어난": [r for r in gap[:12] if r[1] > 0], "줄어든": [r for r in gap[:-13:-1] if r[1] < 0],
            "다 지은": {"전국": done["전국"][-1], "작년": done["전국"][-13], "많은": built[:12], "흐름": done["전국"]}}


def weddings(d):
    """혼인율과 이혼율이 높은 시군구. 값은 질문의 답(ask/town_stats.py)과 같은 표에서 온다."""
    def one(k):
        y, at = d["값"][k]["해"][-1], d["값"][k]["값"]
        rows = sorted(([t, v[1][-1], v[0][-1]] for t, v in at.items() if t.count(" ") == 1 and v[1][-1] is not None), key=lambda r: -r[1])
        return {"해": int(y), "높은": rows[:12], "낮은": rows[:-6:-1], "전국": at["전국"][1][-1]}
    return {k: one(k) for k in ("혼인", "이혼")}


def land_towns(d):
    """한 해와 열 해 사이 땅값이 많이 오른 시군구와 내린 곳. 값은 질문의 답(ask/land.py)과 같은 표에서 온다."""
    at, ts = d["값"], d["때"]
    back = lambda n: ts.index(f"{int(ts[-1][:4]) - n}{ts[-1][4:]}")  # noqa: E731
    one, ten = back(1), back(10)
    rows = [[k, ask_land.rise(v, one, -1), ask_land.rise(v, ten, -1)] for k, v in at.items() if k.count(" ") == 1]
    year, far = (sorted((r for r in rows if r[n] is not None), key=lambda r: -r[n]) for n in (1, 2))
    return {"때": ask_land.when(ts[-1]), "부터": ask_land.when(ts[ten]), "수": len(year), "내린": sum(r[1] <= -.05 for r in year), "많이": year[:12], "적게": year[:-9:-1], "열 해": far[:12], "열 해 적게": far[:-6:-1], "전국": [ask_land.rise(at["전국"], one, -1), ask_land.rise(at["전국"], ten, -1)]}


def risks(d):
    """주민 수에 견주어 교통사고와 화재가 많은 시군구. 값은 질문의 답(ask/town_stats.py)과 같은 표에서 온다."""
    def one(k):
        y, at = d["값"][k]["해"][-1], d["값"][k]["값"]
        rows = sorted(([t, round(v[1][-1], 1), v[0][-1]] for t, v in at.items() if t.count(" ") == 1 and v[1][-1] is not None), key=lambda r: -r[1])
        return {"해": int(y), "많은": rows[:12], "적은": rows[:-6:-1], "건수": sorted(rows, key=lambda r: -r[2])[:5], "전국": round(at["전국"][1][-1], 1)}
    return {k: one(k) for k in ("교통사고", "화재")}


def wage(today):
    """최저임금. 올해 것과, 정해졌으면 내년 것. 값은 질문의 답(ask/figures.py)과 같은 표에서 온다."""
    w, y = figures.WAGES, today.year if today.year in figures.WAGES else max(figures.WAGES)
    row = lambda k: [k, w[k], round((w[k] / w[k - 1] - 1) * 100, 1)]  # noqa: E731
    return {"올해": row(y), "내년": row(y + 1) if y + 1 in w else None, "표": [row(k) for k in sorted(w, reverse=True) if k - 1 in w][:12], "흐름": [w[k] for k in sorted(w) if k <= y]}


def takehome():
    """연봉마다 세금과 보험료를 떼고 한 달에 받는 돈(만 원). 값은 질문의 답(ask/pay.py)과 같은 셈이다."""
    row = lambda y: [y, round(y / 12, 1), round((c := pay.cut(y * 1e4 / 12))["실수령"] / 1e4, 1), round((c["소득세"] + c["지방소득세"]) / 1e4, 1)]  # noqa: E731
    return {"해": pay.YEAR, "표": [row(y) for y in (3000, 3500, 4000, 4500, 5000, 6000, 7000, 8000, 9000, 10000)]}


def purse(d):
    """시도와 시군구의 예산(억 원)과 재정자립도(%), 시 · 군 · 구가 어디에 쓰는지(%), 행사와 축제에 쓰는 돈. 값은 질문의 답(ask/budget.py)과 같은 표에서 온다."""
    s = budget.Sheet(d)
    kinds = {k: [n for n in s.at if budget.kind(n) == k] for k in ("시도", "시", "군", "구")}
    local = [n for k in ("시", "군", "구") for n in kinds[k]]
    own = sorted(local, key=lambda n: -s.at[n][1][-1])
    y = str(s.years[-1])
    use = lambda ns, f: round(sum(s.part(n, f, y) for n in ns) / sum(s.total(n) for n in ns) * 100, 1)  # noqa: E731
    fields = sorted((f for f in d["칸"] if f not in ("기타", "예비비")), key=lambda f: -use(local, f))[:8]
    fest = sorted(local, key=lambda n: -s.at[n][3][-1])
    return {"해": s.years[-1], "첫": s.years[0], "시도": [[budget.show(n), round(s.total(n) / 100), s.at[n][1][-1], round(s.total(n, 0) / 100)] for n in sorted(kinds["시도"], key=lambda n: -s.total(n))],
            "시군구": [[n, round(s.total(n) / 100)] for n in sorted(local, key=lambda n: -s.total(n))[:10]], "자립": [[n, s.at[n][1][-1]] for n in own[:8]], "못 자립": [[n, s.at[n][1][-1]] for n in own[:-9:-1]],
            "평균": round(sum(s.at[n][1][-1] for n in local) / len(local), 1), "수": len(local), "쓰는 곳": [[budget.PLAIN[f], *(use(kinds[k], f) for k in ("구", "시", "군"))] for f in fields], "축제": [[n, round(s.at[n][3][-1] / 100)] for n in fest[:10]]}


def firms(d, prices):
    """시가총액이 큰 열두 회사의 배당과 영업이익. 순위를 매겨 사라는 것으로 읽히지 않게 배당수익률 순으로 줄 세우지 않는다."""
    f = company.Firms(d, prices)
    top = [n for n in f.price if n in f.at][:12]
    pay = [[n, p[2][0], p[2][1], None if (r := f.rate(n)) is None else round(r, 1)] for n in top if (p := f.pay(n))]
    done = [p[0] for _, _, _, p in f.at.values() if p]
    part = max(set(done), key=done.count) if done else None
    rows = sorted(([n, *v[3][2]] for n, v in f.at.items() if v[3] and v[3][0] == part and v[3][2][0] is not None), key=lambda r: -r[1])
    return {"날": prices["날"], "배당 해": d["해"], "배당": pay, "올해": d["올해"], "때": company.SPAN.get(part), "이익": rows[:12], "곳": len(rows), "손실": sum(r[1] < 0 for r in rows)}


def bills(today):
    """이번 달에 전기를 얼마나 쓰면 요금이 얼마인지(주택용 저압). 값은 질문의 답(ask/bill.py)과 같은 계산이다. 히터는 1,500W를 하루 세 시간씩 서른 날."""
    month, summer, winter = bill.season("", today)
    pay = lambda k, kind=bill.LOW: bill.cost(k, summer, winter, kind)  # noqa: E731
    more = 1500 * 3 * 30 // 1000
    return {"달": month, "값": [[k, pay(k)["청구"], pay(k, bill.HIGH)["청구"], pay(k)["단계"]] for k in (100, 200, 300, 400, 500, 600, 800)], "구간": list(bill.STEP[summer]), "단계": bill.tiers(bill.LOW, summer),
            "히터": [more, pay(300 + more)["청구"] - pay(300)["청구"]], "여름 구간": list(bill.STEP[True]), "지남": bool(bill.stale(today))}


def mortgage(d, nation):
    """시도마다 84㎡ 안팎 아파트를 사며 값의 절반을 서른 해 동안 갚을 때와, 빌린 돈마다 한 달에 갚는 돈(원). 값은 질문의 답(ask/loan.py)과 같은 계산이다."""
    r, _ = loan.rate("", d)
    pay = lambda v, y=30, up=0: round(loan.each_month(v, r + up, y * 12))  # noqa: E731
    rows = [[k, v[0] * 10_000, pay(v[0] * 5_000)] for k in nation if isinstance(nation[k], dict) and nation[k].get("구") and (v := living.price(nation, (k, None, None), "시도"))]
    return {"때": rates.month(max(d["달"]["주택담보대출"])), "금리": r, "시도": sorted(rows, key=lambda x: -x[1]), "빌린 돈": [[n, pay(n * 1e8, 20), pay(n * 1e8), pay(n * 1e8, 40)] for n in (1, 2, 3, 4, 5)], "1%p": pay(3e8, up=1) - pay(3e8)}


def near(town, sheet):
    """지하철역 · 초등학교 · 소아과 가까이에 사는 사람의 비율(%)과 공원 수를 시도마다. 값은 질문의 답(ask/around.py)과 같다. {이름: [전국 수, 전국 값, [[시도, 수, 값]]]}."""
    if not ask_around.attach(SimpleNamespace(town=town, live=SimpleNamespace(get=lambda _: sheet))):
        return None
    t, out = town.t, {}
    sides = [(k, x.index) for k, x in t.groupby("시도")]
    for name, far, km in (("지하철역", ask_around.RAIL, 1.0), ("초등학교", ask_around.GRADE, .5), ("소아과", ask_around.KID, 1.0)):
        rows = [[k, int(t.loc[i, name].sum()), round(float(v), 1)] for k, i in sides if (v := ask_around.close(town, i, far, km)) is not None]
        out[name] = [int(t[name].sum()), round(float(ask_around.close(town, t.index, far, km)), 1), sorted(rows, key=lambda r: (-r[2], -r[1]))]
    d = t[t["공원"].notna()]  # 자료를 낸 시군구만
    each = lambda x: round(float(x["공원"].sum() / x["인구"].sum() * 1e4), 1)  # noqa: E731
    out["공원"] = [int(d["공원"].sum()), each(d), sorted(([k, int(x["공원"].sum()), each(x)] for k, x in d.groupby("시도") if x["인구"].sum()), key=lambda r: -r[2])]
    return out


def groceries(d):
    """장바구니 열한 가지의 값과 한 해 전, 한 달 사이 많이 오르내린 채소와 과일, 고기와 달걀. 값은 질문의 답(ask/basket.py)과 같다."""
    bag = ask_basket.bag(d)
    moved = lambda kind, k: [[n, ask_basket.unit_of(r["단위"]), r["지금"], r[k], round(g, 1)] for g, n, r in ask_basket.ranked(d, kind, k)]  # noqa: E731
    out = {"날": max(r[4] for r in bag), "합": [sum(r[2] for r in bag), sum(r[3] for r in bag)], "값": [[n, u, a, b] for n, u, a, b, *_ in bag]}
    for kind in ("채소", "과일"):
        s = moved(kind, "달")
        out[kind] = {"오른": [r for r in s[::-1] if r[4] > 0][:6], "내린": [r for r in s if r[4] < 0][:6]}
    all_ = ask_basket.rows(d)
    eggs = [[n, ask_basket.unit_of(r["단위"]), r["지금"], r["달"], r["해"]] for n, item, kind in (("달걀", "계란", ""), ("우유", "우유", ""), ("닭고기", "닭", ""), ("삼겹살", "돼지", "삼겹살"), ("돼지 목살", "돼지", "목심"), ("한우 등심(1등급)", "소", "등심"), ("한우 양지(1등급)", "소", "양지")) if (r := (ask_basket.pick(all_, item, kind) or [None])[0])]
    egg = (ask_basket.pick(all_, "계란") or [None])[0]
    return out | {"고기": eggs, "달걀": sorted(([k, v] for k, v in zip(ask_basket.SIDES, egg["시도"]) if v), key=lambda r: r[1]) if egg else []}


def nugget(d):
    """금 한 돈의 값(원)과 하루, 한 달, 한 해 전. 선은 달마다 마지막 날의 값."""
    days, g = d["날"], ask_gold.DON
    last = max(days)
    ago = lambda n: (x := ask_gold.at(days, date.fromisoformat(last) - timedelta(days=n))) and round(x[1] * g)  # noqa: E731
    month = sorted((d["달"] | {last[:7]: days[last]}).items())
    return {"날": last, "값": round(days[last] * g), "전": [["일주일 전", ago(7)], ["한 달 전", ago(30)], ["1년 전", ago(365)]], "최고": [d["최고"][0], round(d["최고"][1] * g)], "첫": f"{month[0][0][:4]}년 {int(month[0][0][5:])}월", "흐름": [round(v * g / 1e4, 1) for _, v in month],
            "날마다": [[k, round(v * g / 1e4, 1)] for k, v in sorted(days.items())[-250:]]}


def homes_open(d, today):
    """접수하고 있거나 곧 접수할 청약 [이름, 곳, 갈래, 시작, 끝, 집 수, 면적, 분양가(만 원)]와 시도마다의 수."""
    t = today.isoformat()
    rows = sorted((h for h in d["공고"] if h["접수"][1] >= t), key=lambda h: (max(h["접수"][0], t), h["접수"][1], -h["집"]))
    kind = lambda h: ask_apply.KIND.get(h["갈래"], h["갈래"])  # noqa: E731
    one = lambda h: [h["이름"], ask_apply.spot(h), kind(h), *h["접수"], h["집"], *((ask_apply.wide(m), m[3]) if (m := ask_apply.main_type(h)) and not h["임대"] else (None, None))]  # noqa: E731
    sides = pd.Series([h["시도"] for h in rows]).value_counts()
    return {"수": len(rows), "지금": sum(h["접수"][0] <= t for h in rows), "집": sum(h["집"] for h in rows), "값": [one(h) for h in rows[:20]], "시도": [[k, int(v), int(sum(h["집"] for h in rows if h["시도"] == k))] for k, v in sides.items()]} if rows else None


def after_hours(root, town):
    """시도마다 일요일 · 공휴일 · 밤 10시에 여는 약국 수와, 달빛어린이병원. 시군구 파일(ask/doors/)을 모두 센다."""
    got = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((Path(root) / "ask/doors").glob("*.json"))}
    if len(got) < 200:
        return None
    side, moon, day = {}, [], max(d["날"] for d in got.values())
    for name, d in got.items():
        n = side.setdefault(name.split()[0], [0, 0, 0, 0, 0])
        for r in d["약국"]:
            w = d["시간"][r[5]]
            for i, on in enumerate((True, w[6], w[7], ask_doors.is_open(w, 2, 2200, 1))):
                n[i] += bool(on)
        for r in d["병원"]:
            n[4] += bool(d["시간"][r[5]][6]) and "소아청소년과" in r[7]
            if r[8] is not None:
                w = d["시간"][r[8]]
                moon.append([name, r[0], ask_doors.hours(w[2]), ask_doors.hours(w[7]), r[1] or "-"])
    people = town.t.groupby("시도")["인구"].sum()
    rows = sorted(([k, *v, round(v[1] / people[k] * 1e5, 1)] for k, v in side.items() if k in people.index), key=lambda r: -r[-1])
    return {"날": day, "합": [sum(r[i] for r in rows) for i in range(1, 6)], "시도": rows, "달빛": moon}


def outings(d, today):
    """이번 주말과 앞으로 두 달의 축제, 다가오는 장날에 장이 서는 곳."""
    sat = today + timedelta(days=5 - today.weekday()) if today.weekday() < 6 else today - timedelta(days=1)
    on = lambda a, b: sorted((r for r in d["축제"] if r[1] <= str(b) and r[2] >= str(a)), key=lambda r: (r[2], r[1]))  # noqa: E731
    one = lambda r: [r[0], ask_visit.short(r[1], r[2]), r[3]]  # noqa: E731
    fair = [r for r in d["시장"] if r[3]]
    day = next(today + timedelta(days=n) for n in range(3) if (today + timedelta(days=n)).day != 31)
    open_ = sorted((r for r in fair if str(day.day % 10) in r[3]), key=lambda r: -r[4])
    later = sorted((r for r in d["축제"] if str(today) < r[1] <= str(today + timedelta(days=60))), key=lambda r: r[1])
    return {"날": d["날"], "주말": {"날": ask_visit.short(str(sat), str(sat + timedelta(days=1))), "값": [one(r) for r in on(sat, sat + timedelta(days=1))[:30]], "수": len(on(sat, sat + timedelta(days=1)))},
            "앞": [one(r) for r in later[:30]], "앞 수": len(later), "장날": {"날": day.isoformat(), "수": len(open_), "끝자리": ask_visit.ends("".join(sorted({str(day.day % 10), str((day.day + 5) % 10)}))), "값": [[r[0], r[1], r[4]] for r in open_[:30]], "모두": len(fair)}}


def sights(d):
    """시도마다 지자체가 올린 관광지 몇 곳. 시군구를 돌아가며 하나씩 고른다. 올린 정도가 고르지 않아 몇 곳인지는 견주지 않는다."""
    by = {}
    for r in d["관광지"]:
        by.setdefault(r[1].split()[0], []).append(r)
    one = lambda rs: ask_trip.turns(sorted(rs, key=lambda r: (not re.search(ask_trip.FINE, r[0]), not r[3])))[:3]  # noqa: E731
    return {"수": len(d["관광지"]), "값": [[k, ", ".join(f"{r[0]}({r[1].split()[1]})" if " " in r[1] else r[0] for r in one(rs))] for k, rs in sorted(by.items())]}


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
    return {"발전원": None if gen.empty else safe("발전원", lambda: fuel(gen)), "여유": safe("여유", spare, store.load_margin(root)), "해": safe("해", sunrise, now.date()), "낮": safe("낮", daylight, now.date()),
            "전기차": safe("전기차", cars, town, sheet.get("전기차")), "기록": safe("기록", record, root), "태양광": safe("태양광", lambda s: solar(s, now.date()), read(solar_ahead.SHEET)),
            "올해 날씨": safe("올해 날씨", year, root) if list((Path(root) / "history").glob("asos_*")) else None,
            "월세": safe("월세", room, read("ask/rent.json")), "집값 예상": safe("집값 예상", homes, read(homes_ahead.SHEET)), "종목": safe("종목", stocks, read(facts.STOCKS)), "ETF": safe("ETF", etfs, read(ask_etf.ETFS)), "미국": safe("미국", america, read(ask_etf.US)),
            "회사 예상": safe("회사 예상", lambda s, t: firms_ahead(s, t, read(firm_ahead.PRICE)), read(firm_ahead.SHEET), read(facts.STOCKS)), "회사": safe("회사", firms, read(company.SHEET), read(facts.STOCKS)), "회사 기사": safe("회사 기사", headlines, read(firm_news.SHEET), read(facts.STOCKS)), "예산": safe("예산", purse, budget.load()),
            "먼지": safe("먼지", dust, sheet.get("미세먼지")), "바람": safe("바람", lambda s: wind(s, now.date()), read(ask_wind.SHEET)), "오존 예상": safe("오존 예상", lambda s: coming_ozone(s, now.date()), read(ozone.SHEET)), "먼지 예상": safe("먼지 예상", lambda s: coming_dust(s, now.date()), read(air.OURS)), "통계": safe("통계", nation, (read(figures.SHEET) or {}).get("지표")), "최저임금": wage(now.date()), "실수령": takehome(), "전기요금": bills(now.date()), "대출": safe("대출", mortgage, read(rates.SHEET), read("dashboard/nation.json")), "둘레": safe("둘레", near, town, read(ask_around.SHEET)),
            "이사": safe("이사", movers, read(ask_moves.SHEET)), "인구 10년": safe("인구 10년", decade, read(ask_town_stats.SHEET)), "고용률": safe("고용률", employed, read(ask_jobs_town.SHEET)),
            "시군구 미분양": safe("시군구 미분양", unsold, read(ask_unsold.SHEET)), "혼인": safe("혼인", weddings, read(ask_town_stats.SHEET)), "독감": safe("독감", ask_flu.card, read(ask_flu.SHEET)),
            "시군구 땅값": safe("시군구 땅값", land_towns, read(ask_land.SHEET)), "시군구 사고와 불": safe("시군구 사고와 불", risks, read(ask_town_stats.SHEET)),
            "장바구니": safe("장바구니", groceries, read(ask_basket.SHEET)), "금": safe("금", nugget, read(ask_gold.SHEET)), "청약": safe("청약", lambda d: homes_open(d, now.date()), read(ask_apply.SHEET)), "밤과 휴일": safe("밤과 휴일", lambda t: after_hours(root, t), town), "축제와 장날": safe("축제와 장날", lambda d: outings(d, now.date()), read(ask_visit.SHEET)), "관광지": safe("관광지", sights, read(ask_visit.CULTURE) if "관광지" in (read(ask_visit.CULTURE) or {}) else None), "금리": safe("금리", loans, read(rates.SHEET)), "나라 금리": safe("나라 금리", nations, read(rates.SHEET)), "시도 물가": safe("시도 물가", regions, read(prices_towns.SHEET)), "품목": safe("품목", goods, read(prices.SHEET)), "시군구 출생": safe("시군구 출생", cradles, read(births_town.SHEET)), "밀도": safe("밀도", lambda t, _: crowded(t, sheet), town, sheet.get("면적")),
            "맞춘 동네": safe("맞춘 동네", lambda t: ask_people.card(t, SimpleNamespace(get=read), read("dashboard/nation.json") or {}), town),
            "생활": {"기름값": safe("기름값", fuel_price, read(oil.SHEET), town), "환율": safe("환율", lambda c: money(c, more), opened.get("환율")),
                   "출생": safe("출생", born, people), "혼인": safe("혼인", lambda d: born(d, "혼인"), people), "출산율": safe("출산율", rate, people), "출생 예상": safe("출생 예상", coming, read(births.AHEAD)),
                   "응급실": safe("응급실", lambda t, o, _: rooms_er(t, sheet, o), town, opened.get("응급실"), sheet.get("동")),
                   "범죄": safe("범죄", lambda t, *_: crimes(t, sheet), town, sheet.get("범죄"), sheet.get("면적")), "대학": safe("대학", jobs, opened.get("대학"))}}
