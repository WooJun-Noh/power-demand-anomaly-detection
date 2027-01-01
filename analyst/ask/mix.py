"""여러 자료를 엮는 답: 가게 한 곳에 주민이 몇 명인지, 병원과 노인 인구, 충전기와 인구, 전력수요와 도매가격처럼.

어느 답을 쓸지는 topic.py가 고르고, 여기서는 계산과 문장만 맡는다. 동네와 가게가 좋을지 나쁠지는 판단하지 않는다.
"""

import re

import pandas as pd

from . import spots, sun
from .analyses import workdays
from .live import SIDO as CODES, CENTER
from .money import _bar, _ga, _no, _table
from .town import CREDIT, NO_SHOP, eun, groups, when

PEOPLE = 5000  # 이보다 적게 사는 동은 가게 하나로도 값이 크게 달라져 줄 세우지 않는다
FEW = 5  # 가게가 이보다 적으면 자료에서 빠진 것인지 정말 적은 것인지 가릴 수 없다


def out(text, read, credit, lines=(), charts=(), asks=()):
    return {"됨": True, "답": text, "읽은 뜻": read, "메모": [f"출처: {credit}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks)}


def told(*kinds):
    return ", ".join(CREDIT[k] for k in kinds)


def ratio(town, level, rows, cols, unit=""):
    """곳마다 (이름, 가게 한 곳에 주민 몇 명, 주민, 가게 수). 시도 안에서는 동, 전국에서는 시군구끼리 비교한다."""
    unit = unit or ("시군구" if level == "나라" else "동")
    v = []
    for k, (_, rs) in groups(town, rows, unit).items():
        n, p = town.total(rs, cols), town.total(rs, ["인구"])
        if n and n >= FEW and p >= PEOPLE:
            v.append((k, p / n, p, n))
    return v, unit


def rivals(town, level, rows, kind, q):
    """「카페 경쟁이 덜한 곳」. 주민 수에 비해 가게가 적은 곳부터."""
    _, name, cols, note = kind
    where = town.label(level, rows)
    many = bool(re.search(r"치열|포화|(?:제일|가장|너무)\s*많", q)) and not re.search(r"덜|적은|부족|없는", q)
    v, unit = ratio(town, level, rows, cols, "시군구" if level == "시도" and re.search(r"(?:어느|무슨|어떤)\s*[구시군]|구별", q) else "")
    if len(v) < 3:
        return _no(f"{where}에는 비교할 곳이 모자랍니다. 더 넓은 지역으로 물어보세요.")
    v.sort(key=lambda x: x[1], reverse=not many)
    thing = {"동": "동네", "시군구": "시군구"}[unit]
    mean = town.t["인구"].sum() / town.t[cols].sum().sum()
    text = (f"{where}에서 주민 수에 비해 {_ga(name)} 가장 {'많은' if many else '적은'} {eun(thing)} {v[0][0]}입니다. 주민 {v[0][1]:,.0f}명에 한 곳꼴입니다({v[0][2]:,.0f}명, {v[0][3]:,.0f}곳). "
            f"그다음은 {', '.join(f'{k}({x:,.0f}명에 한 곳)' for k, x, *_ in v[1:4])}입니다. 전국 평균은 {mean:,.0f}명에 한 곳입니다. "
            f"주민이 {PEOPLE:,}명이 넘고 {_ga(name)} {FEW}곳 이상인 {len(v):,}곳을 비교했습니다. ")
    sick = name == "병원과 의원" and not re.search(r"차리|차릴|개업|개원|경쟁|포화|장사|창업", q)  # 진료받을 곳을 찾는 사람에게 장사 이야기를 하지 않는다
    text += "진료 과목과 병원의 크기는 가리지 않고 한 곳씩 센 수입니다. " if sick else "가게 수만 본 것이라 경쟁이 얼마나 심한지의 어림일 뿐이고, 장사가 잘될지는 알 수 없습니다. 다른 동네에서 오는 손님과 매출, 임대료 자료는 없습니다. "
    text += f"{'병원 수는' if sick else '가게는'} {when(town.month['가게'])} 말, 인구는 {when(town.month['인구'])} 말 자료입니다." + (f" {note}" if note else "")
    return out(text, f"{where}에서 {name} 한 곳에 주민 몇 명", told("인구", "가게"), _table([thing, "한 곳에 주민", "주민", name], [(k, f"{x:,.0f}명", f"{p:,.0f}명", f"{n:,.0f}곳") for k, x, p, n in v[:30]]),
               [_bar(f"{name} 한 곳에 주민 수, {'적은' if many else '많은'} 곳부터", "명", [(k.split()[-1], round(x)) for k, x, *_ in v[:10]])])


def spot(town, level, rows, kind, tell=""):
    """「부평역 근처에 카페 차리면 괜찮을까?」 — 그곳의 가게 수와 사는 사람, 일하는 사람."""
    _, name, cols, note = kind
    where = town.label(level, rows)
    n, p, job = (town.total(rows, c) for c in (cols, ["인구"], ["일자리"]))
    if n is None:
        return _no(NO_SHOP + " 구나 시 이름으로 물어보면 답할 수 있습니다.")
    sido = town.t.loc[min(rows), "시도"]
    near = frozenset(town.t.index[town.t["시도"] == sido])
    share = lambda rs: town.total(rs, ["20대", "30대"]) / town.total(rs, ["인구"]) * 100  # noqa: E731
    per = lambda rs: town.total(rs, ["인구"]) / town.total(rs, cols)  # noqa: E731
    text = f"{where}에는 {_ga(name)} {n:,.0f}곳 있고, 주민은 {p:,.0f}명입니다. "
    text += f"주민 {p / n:,.0f}명에 한 곳꼴로, {sido} 평균({per(near):,.0f}명에 한 곳)보다 주민 수에 비해 가게가 {'많은' if p / n < per(near) else '적은'} 편입니다. " if n else ""
    text += f"20~30대는 주민의 {share(rows):.1f}%이고, {sido} 전체는 {share(near):.1f}%입니다. "
    text += f"이곳 직장에서 일하는 국민연금 가입자는 {job:,.0f}명입니다. " if job is not None else ""
    text += "장사가 될지는 이 숫자만으로 알 수 없습니다. 지나다니는 사람 수와 매출, 임대료 자료가 없기 때문입니다. "
    text += f"가게는 {when(town.month['가게'])} 말, 인구는 {when(town.month['인구'])} 말 자료입니다." + (f" {note}" if note else "")
    one = groups(town, rows, "동") if len(rows) > 1 else {}
    lines = _table(["동", name, "주민", "20~30대"], [(k, "-" if (c := town.total(rs, cols)) is None else f"{c:,.0f}곳", f"{town.total(rs, ['인구']):,.0f}명", f"{share(rs):.1f}%") for k, (_, rs) in one.items()]) if one else []
    return out(tell + text, f"{where}의 {name}와 사람".replace("집와", "집과").replace("실와", "실과").replace("점와", "점과"), told("인구", "가게", "일자리"), lines, [])


def suits(town, level, rows, kind, who):
    """「미용실은 40~50대가 많은 곳이 유리할까?」 — 그런 곳에 가게가 이미 더 많은지."""
    _, name, cols, note = kind
    _, group, ages, _ = who
    where = town.label(level, rows)
    v = []
    for k, (_, rs) in groups(town, rows, "시군구" if level == "나라" else "동").items():
        n, p = town.total(rs, cols), town.total(rs, ["인구"])
        if n and p >= PEOPLE:
            v.append((k, town.total(rs, ages) / p * 100, n / p * 1000, p / n))
    d = pd.DataFrame(v, columns=["곳", "비율", "천명당", "한곳당"])
    if len(d) < 20:
        return _no(f"{where}에는 비교할 곳이 모자랍니다. 더 넓은 지역으로 물어보세요.")
    r = d["비율"].rank().corr(d["천명당"].rank())
    half = d["비율"] > d["비율"].median()
    a, b = d.loc[half, "천명당"].median(), d.loc[~half, "천명당"].median()
    real = abs(r) * (len(d) - 1) ** .5 > 2
    head = (f"{group} 비율이 높은 곳이라고 {_ga(name)} 주민 수에 비해 더 많지는 않습니다. " if not real or r <= 0 else f"{group} 비율이 높은 곳에는 {_ga(name)} 주민 수에 비해 이미 더 많은 편입니다. ")
    text = (f"매출 자료가 없어 유리한지는 말할 수 없습니다. {head}{where}의 {'시군구' if level == '나라' else '동네'} {len(d)}곳을 {group} 비율로 반씩 나누면, 주민 1,000명에 {eun(name)} 비율이 높은 쪽 {a:.1f}곳, 낮은 쪽 {b:.1f}곳입니다(중간값). ")
    best = d[half].sort_values("한곳당", ascending=False).head(10)
    text += f"{group} 비율이 높으면서 주민 수에 비해 {_ga(name)} 적은 곳은 " + ", ".join(f"{x['곳']}({group} {x['비율']:.1f}%, 주민 {x['한곳당']:,.0f}명에 한 곳)" for _, x in best.head(3).iterrows()) + "입니다. "
    text += f"가게는 {when(town.month['가게'])} 말, 인구는 {when(town.month['인구'])} 말 자료입니다." + (f" {note}" if note else "")
    return out(text, f"{group} 비율과 {name} 수", told("인구", "가게"), _table(["곳", f"{group} 비율", "한 곳에 주민"], [(x["곳"], f"{x['비율']:.1f}%", f"{x['한곳당']:,.0f}명") for _, x in best.iterrows()]), [])


def retire(town, level, rows, q):
    """은퇴하고 살 곳: 60세 이상 비율이 높으면서 주민 수에 비해 병원과 의원이 많은 곳."""
    where, cols = town.label(level, rows), ["의원", "병원"]
    v = []
    for k, (_, rs) in groups(town, rows, "시군구" if level == "나라" else "동").items():
        n, p = town.total(rs, cols), town.total(rs, ["인구"])
        if n is not None and p >= (50000 if level == "나라" else PEOPLE):
            v.append((k, town.total(rs, ["60대", "70대", "80세이상"]) / p * 100, n / p * 10000, n))
    d = pd.DataFrame(v, columns=["곳", "비율", "만명당", "병원"])
    if len(d) < 5:
        return _no(f"{where}에는 비교할 곳이 모자랍니다. 더 넓은 지역으로 물어보세요.")
    all_ = town.total(rows, ["60대", "70대", "80세이상"]) / town.total(rows, ["인구"]) * 100
    t = d[d["비율"] > all_].sort_values("만명당", ascending=False)
    say = lambda x: f"{x['곳']}(60세 이상 {x['비율']:.1f}%, 주민 1만 명에 병원과 의원 {x['만명당']:.1f}곳)"  # noqa: E731
    lost = [w for w, pat in (("바닷가인지", r"바닷가|바다"), ("산이 가까운지", r"(?<![가-힣])산(?=\s|이|에)"), ("조용한지", r"조용|한적|한가"), ("공기가 맑은지", r"공기"), ("집값이 싼지", r"저렴|싼|싸고|집값"), ("날씨가 따뜻한지", r"따뜻|따듯")) if re.search(pat, q)]
    text = (f"{', '.join(lost)}는 넣지 못했습니다. " if lost else "") + (f"60세 이상 비율이 {where} 전체({all_:.1f}%)보다 높은 곳 가운데 주민 수에 비해 병원과 의원이 가장 많은 곳은 {say(t.iloc[0])}입니다. 그다음은 {', '.join(say(x) for _, x in t.iloc[1:4].iterrows())}입니다. "
            f"주민이 {50000 if level == '나라' else PEOPLE:,}명이 넘는 {len(d)}곳을 비교했습니다. 대중교통은 넣지 않았습니다. 지하철역이 가까운 곳은 따로 물어보시면 답합니다. "
            "큰 도시의 중심가는 다른 동네 사람도 찾아와 병원이 많게 나옵니다. 병원의 크기와 진료 과목도 구분하지 못합니다. "
            f"인구는 {when(town.month['인구'])} 말, 병원은 {when(town.month['가게'])} 말 자료입니다.")
    return out(text, f"{where}에서 60세 이상 비율이 높고 병원이 많은 곳", told("인구", "가게"), _table(["곳", "60세 이상", "1만 명에 병원"], [(x["곳"], f"{x['비율']:.1f}%", f"{x['만명당']:.1f}곳") for _, x in t.head(30).iterrows()]),
               [_bar("주민 1만 명에 병원과 의원 수", "곳", [(x["곳"].split()[-1], round(x["만명당"], 1)) for _, x in t.head(10).iterrows()])], ["병원 많고 카페 적은 동네는?"])


def chargers(town, st, names, side):
    """충전기 한 대에 주민이 몇 명인지, 많은 시군구부터. 충전기 자료의 구는 시까지만 있어 동네 표도 시로 묶는다."""
    t = town.t.assign(시=town.t["시군구"].str.split().str[0].fillna("").replace("", "세종시"))
    people = t.groupby(["시도", "시"])["인구"].sum()
    v = []
    for z, s in st["상태"].items():
        if z not in names or side and z[:2] != side:
            continue
        key = (CODES.get(z[:2], ""), names[z][0])
        if key in people.index and s:
            v.append((f"{key[0]} {key[1]}".replace("세종 세종시", "세종시"), people[key] / len(s), int(people[key]), len(s)))
    if len(v) < 3:
        return _no("비교할 곳이 모자랍니다. 시도 이름이나 전국으로 물어보세요.")
    v.sort(key=lambda x: -x[1])
    where = CODES[side] if side else "전국"
    name = (lambda k: k.split()[-1]) if side else (lambda k: k)
    mean = sum(x[2] for x in v) / sum(x[3] for x in v)
    text = (f"{where}에서 인구에 비해 전기차 충전기가 가장 적은 곳은 {name(v[0][0])}입니다. 충전기 한 대에 주민 {v[0][1]:,.0f}명꼴입니다({v[0][2]:,}명, {v[0][3]:,}대). "
            f"그다음은 {', '.join(f'{name(k)}({x:,.0f}명)' for k, x, *_ in v[1:4])}입니다. {where} 평균은 {mean:,.0f}명에 한 대이고, 가장 넉넉한 곳은 {name(v[-1][0])}({v[-1][1]:,.0f}명)입니다. "
            f"시와 군, 구 {len(v)}곳을 비교했습니다. 누구나 쓸 수 있는 충전기만 셌고 아파트 안과 직원 전용은 뺐습니다. 그래서 아파트가 많은 곳은 실제보다 모자라 보일 수 있습니다.")
    return out(text, f"{where} 충전기 한 대에 주민 수", f"{CENTER}, {CREDIT['인구']}", _table(["곳", "한 대에 주민", "충전기"], [(name(k), f"{x:,.0f}명", f"{n:,}대") for k, x, _, n in v[:30]]),
               [_bar("충전기 한 대에 주민 수, 많은 곳부터", "명", [(k.split()[-1], round(x)) for k, x, *_ in v[:10]])])


HOT = 33  # 기상청 폭염주의보의 첫 기준(체감온도 33°C)과 같은 숫자지만, 여기서는 기온으로 센다


def heat(data, town, today):
    """지난여름 33°C 이상 오른 날이 많은 지점과, 그 시군의 60세 이상 비율."""
    y = today.year if today.month > 8 else today.year - 1
    a, b = pd.Timestamp(y, 6, 1), pd.Timestamp(y, 8, 31)
    t = spots.during(data, a.date(), b.date())
    t = t[(t.index.get_level_values(0) >= a) & (t.index.get_level_values(0) <= b)] if len(t) else t
    if len(t) == 0 or t.index.get_level_values(0).nunique() < 80:
        return _no(f"{y}년 여름의 지역별 기온을 받지 못해 답하지 못합니다. 잠시 뒤에 다시 물어봐 주세요.")
    hot = (t["최고"] >= HOT).groupby(level=1).sum().sort_values(ascending=False)
    old = {}
    for k in hot.index:
        at = [c for c in (town.at.get(k, []) + town.at.get(spots.short(k), []) if town else []) if c[0] in ("시도", "시군구")]
        if at:
            old[k] = town.total(at[0][1], ["60대", "70대", "80세이상"]) / town.total(at[0][1], ["인구"]) * 100
    say = lambda k: f"{spots.short(k)}({hot[k]}일" + (f", 60세 이상 {old[k]:.1f}%" if k in old else "") + ")"  # noqa: E731
    text = (f"{y}년 여름(6~8월)에 낮 기온이 {HOT}°C 이상 오른 날이 가장 많았던 곳은 {say(hot.index[0])}입니다. 그다음은 {', '.join(say(k) for k in hot.index[1:5])} 순입니다. 기상청 지점 {len(hot)}곳을 비교했습니다. ")
    risky = [k for k in hot.index if k in old and hot[k] >= hot.quantile(.75)]
    top = sorted(risky, key=lambda k: -old[k])[:3]
    text += f"더운 날이 많은 축에 들면서 60세 이상 비율도 높은 곳은 {', '.join(say(k) for k in top)}입니다. " if town and top else ""
    text += "온열질환 환자 수와 무더위 쉼터 자료는 없어, 더위와 나이만으로 본 것입니다. 매시 정각의 기온으로 세어 기상청이 발표하는 폭염일수와는 조금 다릅니다."
    return out(text, f"{y}년 여름 {HOT}°C 이상 오른 날", "기상청 종관기상관측(ASOS)" + (f", {CREDIT['인구']}" if town else ""), _table(["곳", f"{HOT}°C 이상인 날", "60세 이상"], [(spots.short(k), f"{hot[k]}일", f"{old[k]:.1f}%" if k in old else "-") for k in hot.index[:30]]),
               [_bar(f"{y}년 여름 {HOT}°C 이상 오른 날", "일", [(spots.short(k), int(hot[k])) for k in hot.index[:10]])], ["내일 서울 추워?" if today.month in (11, 12, 1, 2) else "내일 서울 더워?"])


def peak_season(data, today, summer, record=False):
    """해마다 겨울(여름)에 전기를 가장 많이 쓴 때. 앞날의 최대는 두 주 뒤까지만 예측이 있어 지난 기록으로 답한다."""
    s, name = data.demand.dropna(), "여름" if summer else "겨울"
    rows = []
    for y in range(s.index[0].year, today.year + 1):
        a, b = (pd.Timestamp(y, 6, 1), pd.Timestamp(y, 9, 1)) if summer else (pd.Timestamp(y, 12, 1), pd.Timestamp(y + 1, 3, 1))
        d = s[(s.index >= a) & (s.index < b)]
        if len(d) > .97 * (b - a).days * 24:
            rows.append((f"{y}년" if summer else f"{y}~{y + 1}년", d.idxmax(), d.max()))
    if len(rows) < 2:
        return None
    months = pd.Series([r[1].month for r in rows]).value_counts()
    text = f"{name}마다 전기를 가장 많이 쓴 때는 " + ", ".join(f"{k} {t.month}월 {t.day}일 {t.hour}시" for k, t, _ in rows) + "입니다. "
    lead = f"이번 {name}의 가장 높은 때는 아직 예측하지 못하지만, 지난 {len(rows)}번의 {name} 가운데 {months.iloc[0]}번은 {months.index[0]}월이었습니다. "
    now = s[s.index >= pd.Timestamp(today.year if today.month > 2 or summer else today.year - 1, 6 if summer else 12, 1)]
    if record:  # 「이번 겨울 최대수요 기록 깰까?」
        top, best = s.idxmax(), max(rows, key=lambda r: r[2])
        lead = (f"기록을 깰지는 아직 예측하지 못합니다. {s.index[0].year}년부터의 자료에서 {name} 최고는 {best[0]}의 {best[2]:,.0f}MW입니다. "
                + ("" if best[2] == s[top] else f"철을 가리지 않으면 {top:%Y-%m-%d %H}시의 {s[top]:,.0f}MW가 가장 높습니다. "))
    text = lead + text
    if len(now) and (today.month in (12, 1, 2)) == (not summer):
        text += f"올{name}은 {now.index[0]:%Y-%m-%d}부터 있는 자료에서 {now.idxmax():%Y-%m-%d %H}시의 {now.max():,.0f}MW가 가장 높습니다. "
    text += "추운 날일수록 전기를 많이 쓰므로 한파가 언제 오느냐에 달려 있습니다. " if not summer else "더운 날일수록 전기를 많이 쓰므로 폭염이 언제 오느냐에 달려 있습니다. "
    text += "수요 예측은 두 주 뒤까지만 있습니다."
    return out(text, f"{name}마다 전력수요가 가장 높았던 때", "한국전력거래소", _table([name, "가장 많이 쓴 때", "수요"], [(k, f"{t:%Y-%m-%d %H}시", f"{v:,.0f}MW") for k, t, v in rows]),
               [_bar(f"{name}마다 가장 높았던 전력수요", "MW", [(k, round(v)) for k, _, v in rows])], ["내일 전기 얼마나 쓸까?", "앞으로 일주일 전력수요 예측은?"])


def demand_price(data):
    """수요가 늘면 도매가격도 오르나. 평일 하루 평균을 바로 앞 평일과 비교한다(달마다 연료비가 달라 멀리 떼어 놓고 비교하지 않는다)."""
    d = pd.concat([data.demand.rename("수요"), data.smp["SMP"].rename("값")], axis=1, join="inner").dropna()
    n = d.groupby(d.index.normalize())["값"].size()
    d = d.groupby(d.index.normalize()).mean()[n == 24]
    d = d[workdays(d.index)]
    gap = (d.index.to_series().diff().dt.days <= 4).to_numpy()
    c = d.diff()[gap].dropna()
    if len(c) < 100:
        return None
    up = c[c["수요"] > 0]
    both = (up["값"] > 0).mean() * 100
    r = c["수요"].corr(c["값"])
    year = d[d.index > d.index[-1] - pd.Timedelta(days=365)]
    text = (f"무조건 오르지는 않습니다. 앞 평일보다 전력수요가 늘어난 {len(up):,}일 가운데 도매가격(SMP)도 오른 날은 {both:.0f}%이고, 나머지 {100 - both:.0f}%는 그대로거나 내렸습니다. "
            f"수요가 늘면 더 비싼 발전기까지 돌리게 되어 가격이 오르기 쉽지만, 가스 같은 연료의 값과 멈춰 있는 발전기, 햇빛에 따라서도 달라집니다. "
            f"하루 사이 수요 변화와 가격 변화의 상관계수는 {r:.2f}입니다. {d.index[0]:%Y-%m-%d}~{d.index[-1]:%Y-%m-%d}의 평일 자료로 계산했습니다.")
    k = year
    chart = {"꼴": "점", "제목": "최근 1년 평일의 하루 평균 수요(가로)와 도매가격(세로)", "단위": "원/kWh", "x단위": "MW", "x": [round(x) for x in k["수요"]], "값": [{"이름": "하루", "y": [round(x, 1) for x in k["값"]]}], "이름표": [f"{t:%Y-%m-%d}" for t in k.index]}
    return out(text, "전력수요 변화와 도매가격 변화", "한국전력거래소", [], [chart] if len(k) > 20 else [], ["내일 도매가격 예측은?"])


def price_jump(data, fell=False):
    """최근 1년 사이 도매가격의 달 평균이 가장 많이 오른(내린) 달."""
    s = data.smp["SMP"].dropna()
    g = s.groupby(s.index.to_period("M"))
    m, whole = g.mean(), g.size() >= pd.Series({p: p.days_in_month * 24 * .8 for p in g.size().index})
    m = m[whole].iloc[-13:]
    if len(m) < 6 or (m.index[-1] - m.index[0]).n != len(m) - 1:
        return None
    d = m.diff().dropna()
    at = d.idxmin() if fell else d.idxmax()
    ym = lambda p: f"{p.year}년 {p.month}월"  # noqa: E731
    word = "내린" if fell else "오른"
    gap = "자료가 며칠 빠진 달은 있는 날만 평균했습니다. " if any(g.size()[p] < p.days_in_month * 24 for p in m.index) else ""
    text = (f"최근 1년 사이 도매가격(SMP)이 가장 많이 {word} 달은 {ym(at)}입니다. 한 달 평균이 앞 달의 {m[at - 1]:.1f}원/kWh에서 {m[at]:.1f}원/kWh로 {abs(d[at]):.1f}원 {'내렸' if fell else '올랐'}습니다. "
            f"{ym(m.index[0])}~{ym(m.index[-1])}의 달 평균끼리 비교한 결과이고, 이 가운데 가장 비쌌던 달은 {ym(m.idxmax())}({m.max():.1f}원/kWh)입니다. {gap}집에서 내는 전기요금이 아니라 발전소가 전기를 팔 때 받는 값입니다.")
    return out(text, f"달마다의 도매가격, 가장 많이 {word} 때", "한국전력거래소", _table(["달", "평균(원/kWh)", "앞 달보다"], [(ym(p), f"{v:.1f}", "-" if p not in d.index else f"{d[p]:+.1f}") for p, v in m.items()]),
               [{"꼴": "선", "제목": "도매가격 달 평균", "단위": "원/kWh", "x": [f"{p}-01" for p in m.index], "값": [{"이름": "SMP", "y": [round(float(v), 1) for v in m]}]}], ["내일 도매가격 예측은?"])


def solar_price(data):
    """태양광이 많은 날 낮 도매가격이 낮은가. 같은 달의 평일끼리 비교한다(연료비와 계절이 섞이지 않게)."""
    s = data.smp["SMP"].dropna()
    noon = s[(s.index.hour >= 10) & (s.index.hour < 16)]
    noon = noon.groupby(noon.index.normalize()).mean().rename("값")
    noon = noon[workdays(noon.index)]

    def link(x, need):
        t = pd.concat([noon, x.rename("x")], axis=1, join="inner").dropna()
        k = t.index.to_period("M")
        t = t[t.groupby(k)["x"].transform("size") >= 8]
        if len(t) < need:
            return None
        k = t.index.to_period("M")
        dev = t - t.groupby(k).transform("mean")
        many = t["x"] > t.groupby(k)["x"].transform("median")
        return t, dev["x"].corr(dev["값"]), dev.loc[many, "값"].mean() - dev.loc[~many, "값"].mean()

    sun = link(data.weather["일조"].dropna(), 100) if "일조" in data.weather else None
    g = data.gen["태양광"].dropna() if "태양광" in data.gen else pd.Series(dtype=float)
    g = g.groupby(g.index.normalize()).agg(["mean", "size"]) if len(g) else None
    gen = link(g.loc[g["size"] == 24, "mean"], 15) if g is not None else None
    if not sun and not gen:
        return None
    main = sun or gen
    t, r, gap = main
    yes = r < -.2
    what = "햇빛이 많은 날" if sun else "태양광 발전이 많은 날"
    text = (f"{'네, 그런 경향이 있습니다' if yes else '이 자료에서는 뚜렷하지 않습니다'}. 같은 달의 평일끼리 비교하면 {what}의 낮(10~16시) 도매가격(SMP)이 {what.replace('많은', '적은')}보다 평균 {abs(gap):.1f}원/kWh {'낮았' if gap < 0 else '높았'}습니다. "
            f"{t.index[0]:%Y-%m-%d}~{t.index[-1]:%Y-%m-%d} 가운데 {len(t)}일을 봤고, 상관계수는 {r:.2f}입니다. ")
    if sun and not gen:
        text += "태양광 발전량은 모아 둔 날이 짧아 햇빛이 비친 시간으로 대신 봤습니다. "
    if sun and gen:
        t2, r2, gap2 = gen
        text += f"태양광 발전량 자료는 {t2.index[0]:%Y-%m-%d}부터만 있어 햇빛이 비친 시간으로 대신 봤습니다. 발전량이 있는 {len(t2)}일만 보면 태양광이 많은 날 낮 가격이 {abs(gap2):.1f}원/kWh {'낮았' if gap2 < 0 else '높았'}습니다(상관계수 {r2:.2f}). "
    text += "태양광은 연료비가 들지 않아 많이 나오면 비싼 발전기를 덜 돌리게 됩니다. 다만 가격은 전력수요와 연료의 값에 따라서도 달라집니다."
    dev = t - t.groupby(t.index.to_period("M")).transform("mean")
    return out(text, f"{'일조시간' if sun else '태양광 발전량'}과 낮 도매가격", "한국전력거래소, 기상청", [], [{"꼴": "점", "제목": f"그달 평균보다 {'햇빛이 더 비친 시간' if sun else '태양광이 더 나온 만큼'}(가로)과 낮 가격 차이(세로)", "단위": "원/kWh", "x단위": "시간" if sun else "MW",
               "x": [round(float(x), 1) for x in dev["x"]], "값": [{"이름": "하루", "y": [round(float(x), 1) for x in dev["값"]]}], "이름표": [f"{x:%Y-%m-%d}" for x in dev.index]}], ["어제 태양광 비중은?", "내일 도매가격 예측은?"])


def wet_power(data, snow):
    """비(눈)가 오는 날 전기를 더 쓰나. 앞뒤 4주 안에서 기온이 비슷했던(±2°C) 맑거나 흐린 평일과 비교한다. 그냥 평균끼리 비교하면 계절이 섞인다."""
    if not {"기온", "비온곳", "곳"} <= set(data.weather):
        return None
    s = data.demand.dropna()
    day = s.groupby(s.index.normalize()).agg(["mean", "size"])
    t = pd.concat([day.loc[day["size"] == 24, "mean"].rename("수요"), data.weather[["기온", "비온곳", "곳"]]], axis=1, join="inner").dropna()
    t = t[workdays(t.index)]
    wide = t["비온곳"] / t["곳"]
    wet, dry = t[wide >= .5], t[wide <= .1]

    def gaps(d):
        out_ = {}
        for x, v in d.iterrows():
            near = dry[(abs((dry.index - x).days) <= 28) & (abs(dry["기온"] - v["기온"]) <= 2)]["수요"]
            if len(near) >= 3:
                out_[x] = (v["수요"], near.mean())
        return pd.DataFrame(out_, index=["그날", "견준 날"]).T

    g = gaps(wet)
    if len(g) < 20:
        return None
    pct = (g["그날"] / g["견준 날"] - 1) * 100
    m, more = pct.mean(), (pct > 0).mean() * 100
    word = "거의 같습니다" if abs(m) < .5 else f"평균 {abs(m):.1f}% {'더' if m > 0 else '덜'} 씁니다"
    text = (f"비나 눈이 널리 온 평일에는 기온이 비슷한 다른 평일{'과 전기 사용량이 ' if abs(m) < .5 else '보다 전기를 '}{word}. "
            f"{g.index[0]:%Y-%m-%d}~{g.index[-1]:%Y-%m-%d}에 전국 지점의 절반이 넘는 곳에 비나 눈이 온 평일 {len(g)}일을 봤고, 그 가운데 {more:.0f}%가 비교한 날보다 많이 썼습니다. "
            "비교한 날은 앞뒤 4주 안에서 평균기온 차이가 2°C를 넘지 않고 비가 거의 오지 않은 평일입니다. ")
    if snow:
        c = gaps(wet[wet["기온"] <= 2])
        front = "눈만 따로 잰 자료가 없어 비와 눈을 합쳐 답합니다. "
        text = front + text + (f"평균기온이 2°C 이하라 눈이었을 만한 날은 {len(c)}일뿐이라 눈 온 날만의 차이는 말하기 어렵습니다. " if len(c) < 15 else
                               f"평균기온이 2°C 이하라 눈이었을 만한 {len(c)}일만 보면 차이는 {((c['그날'] / c['견준 날'] - 1) * 100).mean():+.1f}%입니다. ")
    text += "흐린 날에는 지붕에 단 태양광이 전기를 덜 만들어 그만큼 전력망에서 더 받아 쓰는 까닭도 있을 수 있지만, 이 자료로 확인한 것은 아닙니다."
    by = pct.groupby(pct.index.quarter).agg(["mean", "size"])
    by = by[by["size"] >= 5]
    chart = [_bar("비나 눈이 온 평일에 더 쓴 전기", "%", [(f"{3 * q - 2}~{3 * q}월", round(float(v), 1)) for q, v in by["mean"].items()])] if len(by) > 1 else []
    return out(text, "비나 눈이 온 평일과 오지 않은 평일의 전력수요", "한국전력거래소, 기상청", [], chart, ["추운 날 전기를 더 써?", "내일 비 와?"])


def per_degree(data, colder, n=1):
    """기온이 1도 바뀔 때 전기를 얼마나 더 쓰나. 겨울(12~2월)과 여름(6~8월)의 평일을 해마다 따로 모아, 그해 평균과의 차이끼리 잇는다. 해가 섞이면 수요가 늘어난 것이 기온 탓으로 보인다."""
    s = data.demand.dropna()
    s = s.groupby(s.index.normalize()).agg(["mean", "count"])
    t = s[s["count"] == 24]["mean"].rename("수요").to_frame().join(data.weather["기온"].dropna(), how="inner")
    t = t[workdays(t.index)]

    def slope(months):
        d = t[t.index.month.isin(months)]
        year = d.index.year + (d.index.month == 12)
        dev = d - d.groupby(year).transform("mean")
        if len(d) < 60 or not (dev["기온"] ** 2).sum():
            return None
        b = float((dev["기온"] * dev["수요"]).sum() / (dev["기온"] ** 2).sum())
        return b, b / d["수요"].mean() * 100, len(d), d
    cold, hot = slope((12, 1, 2)), slope((6, 7, 8))
    if not cold or not hot or cold[0] >= 0 or hot[0] <= 0:
        return None
    much = f"{n}°C"
    winter = f"겨울에는 기온이 {much} 내려가면 평일에 전기를 평균 {-cold[1] * n:.1f}%({-cold[0] * n:,.0f}MW) 더 씁니다. "
    summer = f"여름에는 기온이 {much} 올라가면 평일에 전기를 평균 {hot[1] * n:.1f}%({hot[0] * n:,.0f}MW) 더 씁니다. "
    text = (winter + summer if colder else summer + winter) + (
        f"{t.index[0]:%Y-%m-%d}~{t.index[-1]:%Y-%m-%d}에서 공휴일을 뺀 겨울(12~2월) 평일 {cold[2]}일과 여름(6~8월) 평일 {hot[2]}일의 하루 평균기온과 수요로 계산했습니다. "
        "그 철의 평균적인 기울기라, 아주 춥거나 더운 날에는 다를 수 있습니다. 봄과 가을에는 냉난방을 덜 써서 이 값을 쓸 수 없습니다.")
    d = cold[3] if colder else hot[3]
    chart = {"꼴": "점", "제목": f"{'겨울' if colder else '여름'} 평일의 평균기온과 전력수요", "단위": "MW", "x단위": "°C", "x": [round(float(v), 1) for v in d["기온"]],
             "값": [{"이름": "하루", "y": [round(float(v)) for v in d["수요"]]}], "이름표": [f"{x:%Y-%m-%d}" for x in d.index]}
    return out(text, f"기온이 {much} 바뀔 때의 전력수요", "한국전력거래소, 기상청", [], [chart], ["추운 날 전기를 더 써?", "작년에 전기 제일 많이 쓴 날은?"])


def clear_power(data, dull):
    """맑은 날 전기를 덜 쓰나. 앞뒤 4주 안에서 기온이 비슷했던(±2°C) 흐린 평일과 비교한다. 맑고 흐림은 낮의 길이 가운데 햇빛이 난 몫으로 가른다."""
    if not {"기온", "일조"} <= set(data.weather):
        return None
    s = data.demand.dropna()
    day = s.groupby(s.index.normalize()).agg(["mean", "size"])
    noon = s[(s.index.hour >= 10) & (s.index.hour < 16)]
    t = pd.concat([day.loc[day["size"] == 24, "mean"].rename("하루"), noon.groupby(noon.index.normalize()).mean().rename("낮"), data.weather[["기온", "일조"]]], axis=1, join="inner").dropna()
    t = t[workdays(t.index)]
    long = pd.Series({d: (lambda x: (x[1] - x[0]) / 60)(sun.times(d, 36.5, 127.8)) for d in t.index}, dtype=float)
    share = t["일조"] / long
    bright, dark = t[share >= .7], t[share <= .3]
    this, that, a, b = (dark, bright, "흐린", "맑은") if dull else (bright, dark, "맑은", "흐린")  # 물은 쪽을 앞에 둔다
    rows = {}
    for x, v in this.iterrows():
        near = that[(abs((that.index - x).days) <= 28) & (abs(that["기온"] - v["기온"]) <= 2)]
        if len(near) >= 2:
            rows[x] = [(v[k] / near[k].mean() - 1) * 100 for k in ("하루", "낮")]
    if len(rows) < 20:
        return None
    g = pd.DataFrame(rows, index=["하루", "낮"]).T
    m, n = g.mean()
    say = lambda v: "거의 비슷했습니다" if abs(v) < .5 else f"평균 {abs(v):.1f}% {'더' if v > 0 else '덜'} 썼습니다"  # noqa: E731
    text = (f"{a} 평일에는 기온이 비슷한 {b} 평일{'과 전기 사용량이' if abs(m) < .5 else '보다 전기를'} {say(m)}. 낮(10~16시)만 보면 {say(n)}. "
            f"{g.index[0]:%Y-%m-%d}~{g.index[-1]:%Y-%m-%d}의 {a} 평일 {len(g)}일을 봤고, 그 가운데 {((g['하루'] > 0) if dull else (g['하루'] < 0)).mean() * 100:.0f}%가 비교한 날보다 {'많이' if dull else '적게'} 썼습니다. "
            "맑은 날은 해가 떠 있는 시간의 70% 넘게 햇빛이 난 날, 흐린 날은 30%가 안 된 날입니다. 앞뒤 4주 안에서 평균기온 차이가 2°C를 넘지 않는 날끼리만 비교했습니다. "
            "맑은 날에는 지붕에 단 태양광이 전기를 만들어 전력망에서 덜 받아 쓰는 까닭도 있을 수 있지만, 이 자료로 확인한 것은 아닙니다.")
    by = g["낮"].groupby(g.index.quarter).agg(["mean", "size"])
    by = by[by["size"] >= 5]
    chart = [_bar(f"{a} 평일 낮에 더 쓴 전기", "%", [(f"{3 * q - 2}~{3 * q}월", round(float(v), 1)) for q, v in by["mean"].items()])] if len(by) > 1 else []
    return out(text, "맑은 평일과 흐린 평일의 전력수요", "한국전력거래소, 기상청", [], chart, ["비 오는 날 전기 더 써?", "추운 날 전기를 더 써?"])


def solar_sky(data, kind):
    """비 · 눈 오는 날, 흐린 날, 맑은 날에 태양광이 얼마나 덜(더) 나오나. 앞뒤 2주 안의 날끼리만 비교한다. 한 해를 통째로 평균하면 계절과 늘어난 설비가 섞인다."""
    if "태양광" not in data.gen or not {"기온", "일조", "비온곳", "곳"} <= set(data.weather):
        return None
    g = data.gen["태양광"].dropna()
    day = g.groupby(g.index.normalize()).agg(["mean", "size"])
    t = pd.concat([day.loc[day["size"] == 24, "mean"].rename("태양광"), data.weather[["기온", "일조", "비온곳", "곳"]]], axis=1, join="inner")
    wet = kind in "비눈"
    t = t.dropna(subset=["태양광", "비온곳", "곳"] if wet else ["태양광", "일조"])
    if t.empty:
        return None
    if wet:
        wide = t["비온곳"] / t["곳"]
        this, that = t[wide >= .5], t[wide <= .1]
    else:
        long = pd.Series({d: (lambda x: (x[1] - x[0]) / 60)(sun.times(d, 36.5, 127.8)) for d in t.index}, dtype=float)
        share = t["일조"] / long
        this, that = (t[share <= .3], t[share >= .7]) if kind == "흐린" else (t[share >= .7], t[share <= .3])
    rows = {}
    for x, v in this.iterrows():
        near = that[abs((that.index - x).days) <= 14]["태양광"]
        if len(near) >= 2 and near.mean() > 0:
            rows[x] = (v["태양광"], near.mean())
    if len(rows) < 20:
        return None
    r = pd.DataFrame(rows, index=["그날", "견준 날"]).T
    pct = lambda d: (d["그날"].sum() / d["견준 날"].sum() - 1) * 100  # noqa: E731
    m = pct(r)
    name, other = {"비": ("비나 눈이 널리 온 날", "비가 거의 오지 않은 날"), "눈": ("비나 눈이 널리 온 날", "비가 거의 오지 않은 날"), "흐린": ("흐린 날", "맑은 날"), "맑은": ("맑은 날", "흐린 날")}[kind]
    text = "눈만 따로 가른 자료가 없어 비와 눈을 합쳐 답합니다. " if kind == "눈" else ""
    text += ((f"{name}에는 {other}의 {1 + m / 100:.1f}배쯤 되는 태양광 전기가 나옵니다. " if m >= 100 else f"{name}에는 {other}보다 태양광 발전이 평균 {abs(m):.0f}% {'적습니다' if m < 0 else '많습니다'}. ") + f"하루 평균으로 {r['그날'].mean():,.0f}MW와 {r['견준 날'].mean():,.0f}MW입니다. "
             f"{r.index[0]:%Y-%m-%d}~{r.index[-1]:%Y-%m-%d}의 {name} {len(r)}일을 저마다 앞뒤 2주 안의 {other}과 비교했습니다. ")
    if kind == "눈":
        cold = r[t.loc[r.index, "기온"] <= 2]
        text += f"평균기온이 2°C 이하라 눈이었을 만한 {len(cold)}일만 보면 {abs(pct(cold)):.0f}% {'적습니다' if pct(cold) < 0 else '많습니다'}. " if len(cold) >= 8 else f"평균기온이 2°C 이하라 눈이었을 만한 날은 {len(cold)}일뿐이라 눈 온 날만의 차이는 말하기 어렵습니다. "
    text += "전국 지점의 절반이 넘는 곳에 온 날만 골랐습니다. " if wet else "맑은 날은 해가 떠 있는 시간의 70% 넘게 햇빛이 난 날, 흐린 날은 30%가 안 된 날이고, 전국 지점의 평균으로 갈랐습니다. "
    text += "집이나 공장에서 바로 쓰는 태양광은 이 자료에 들어 있지 않습니다."
    return out(text, f"{name}과 {other}의 태양광 발전", "한국전력거래소, 기상청", [], [_bar("태양광 발전, 하루 평균", "MW", [(name, round(float(r["그날"].mean()))), (other, round(float(r["견준 날"].mean())))])], ["내일 태양광 많이 나올까?", "흐린 날 전기 더 써?"])


def two_markets(market):
    """코스피와 코스닥이 어떻게 다른가."""
    x, y = (market["지수"][k] for k in ("코스피", "코스닥"))
    move = lambda v: pd.Series(v["달마다"]).pct_change().abs().median() * 100  # noqa: E731
    text = ("코스피는 큰 회사가 많은 시장의 지수이고, 코스닥은 중소기업과 기술 기업이 많은 시장의 지수입니다. 회사는 두 시장 가운데 한 곳에 주식을 올리는데, 코스피가 속한 유가증권시장이 더 크고 오래됐고 심사 기준도 높습니다. "
            "지수는 그 시장에 오른 회사들의 주가를 하나로 묶은 숫자라, 올랐다고 모든 종목이 오른 것은 아닙니다. "
            f"{x['처음'][:4] if '처음' in x else next(iter(x['달마다']))[:4]}년부터 한 달에 움직인 폭의 중간값은 코스피 {move(x):.1f}%, 코스닥 {move(y):.1f}%입니다. "
            f"{x['날']} 종가는 코스피 {x['종가']:,.2f}, 코스닥 {y['종가']:,.2f}입니다. 어디에 투자할지는 답하지 않습니다.")
    return out(text, "코스피와 코스닥의 차이", "금융위원회 지수시세정보(한국거래소), 공공데이터포털", [], [{"꼴": "선", "제목": "두 지수의 흐름(자료 첫 달 = 100)", "단위": "", "x": [f"{m}-01" for m in x["달마다"]],
               "값": [{"이름": k, "y": [round(v["달마다"][m] / next(iter(v["달마다"].values())) * 100, 1) if m in v["달마다"] else None for m in x["달마다"]]} for k, v in (("코스피", x), ("코스닥", y))]}], ["코스피 코스닥 비교", "코스피 요즘 어때?"])
