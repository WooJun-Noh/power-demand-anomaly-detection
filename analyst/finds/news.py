"""하루 소식. 날마다 나오는 값 가운데 어제 평소보다 크게 움직인 것을 고른다. 기록을 따지는 발견은 며칠씩 없는 날이 많아, 그사이에도 새로 볼 것이 있게 한다.

발견과 섞지 않는다. 기록이라고 말하지 않고, 얼마나 움직였는지와 그것이 앞선 석 달에 보통 얼마나 움직였는지만 적는다. 까닭은 모르므로 적지 않는다.
- 요일을 타는 전기 사용량, 도매가격, 발전원의 몫은 지난주 같은 요일과, 나머지는 바로 앞 값과 견준다. 쉬는 날이 낀 날은 견주지 않는다
- 평소 움직이던 폭은 앞선 90번 움직임의 가운데 값이다. 그 1.5배가 넘어야 말한다
- 회사 하나하나의 주가는 넣지 않는다(종목을 권하는 것으로 읽힐 수 있다)
"""

from dataclasses import dataclass, field, replace  # noqa: F401 — replace는 check.py가 쓴다
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from .. import store
from ..ask import data as ask_data, past, rates
from . import words
from .lines import OFF, Line, day_full, dust, fuel, oil, price

STATIONS = Path(__file__).resolve().parents[1] / "sources" / "asos_stations.csv"

BIG, PAST, LEAST = 1.5, 90, 15
ROOM = {"전기": 1, "날씨": 1, "경제": 2}  # 하루에 갈래마다 고르는 수
REST = 2     # 같은 것을 다시 고르기까지 쉬는 날수
SHOW = 3
LONG = 45    # 그래프에 그리는 값의 수


@dataclass
class Move:
    key: str
    tab: str
    name: str            # 「금값」
    x: pd.Series         # 날 → 값
    unit: str
    source: str
    ask: str
    what: str            # 그래프의 이름 「1g의 값」
    digits: int = 0
    week: bool = False   # 지난주 같은 요일과 견줄지
    rate: bool = True    # 몇 %인지로 말할지. 아니면 그 단위 그대로의 차이
    say: str = "오르"    # 오르 · 늘 · 높아지
    gap: int = 1         # 앞 값과 벌어져도 되는 날수. 주말에 쉬는 시장은 5
    weight: float = 1.0
    floor: float = 0.0   # 평소 움직이던 폭이 이보다 작으면 이만큼으로 본다. 한동안 멈춰 있던 값이 조금 움직인 것을 크다고 하지 않게
    more: dict = field(default_factory=dict)

    @property
    def step(self):
        """날 → 견준 변화. 견줄 수 없는 날은 뺀다."""
        x = self.x.dropna()
        if self.week:
            old = pd.Series(x.reindex(x.index - pd.Timedelta(days=7)).to_numpy(), x.index)
            odd = lambda t: any(t + pd.Timedelta(days=k) in OFF for k in (-1, 0, 1))  # noqa: E731
            old[[odd(t) or odd(t - pd.Timedelta(days=7)) for t in x.index]] = np.nan
        else:
            old = x.shift(1)
            old[np.r_[True, np.diff(x.index) > np.timedelta64(self.gap, "D")]] = np.nan
        return ((x / old - 1) * 100 if self.rate else x - old).dropna()


def usual(d, i):
    """i째 앞에서 평소 움직이던 폭. 앞선 값이 모자라면 None."""
    old = np.abs(d.to_numpy()[max(0, i - PAST):i])
    return float(np.median(old)) if len(old) >= LEAST else None


def times(m, d, i):
    """i째 변화가 평소 움직이던 폭의 몇 배인지."""
    u = usual(d, i)
    return 0.0 if u is None or max(u, m.floor) <= 0 else abs(float(d.iloc[i])) / max(u, m.floor)


UP = {"오르": "내리", "늘": "줄", "높아지": "낮아지"}


def make(m, i, today):
    """i째 변화를 화면에 줄 모양으로. 발견(run.make)과 같은 칸을 쓴다."""
    d = m.step
    t, v = d.index[i], float(d.iloc[i])
    back = t - pd.Timedelta(days=7) if m.week else m.x.dropna().index[m.x.dropna().index.get_loc(t) - 1]
    did, _, _ = words.SAY[k := m.say if v > 0 else UP[m.say]]
    one, tail = 1 if m.rate else m.digits, "%" if m.rate else {"%": "%포인트"}.get(m.unit, m.unit)
    size = words.num(abs(v) if m.rate else abs(round(float(m.x[t]), one) - round(float(m.x[back]), one)), one) + tail  # 적어 둔 두 값의 차이와 맞게
    before = words.num(usual(d, i), one) + tail
    now, was = (words.num(float(m.x[a]), m.digits) + ("" if m.unit in ("", "%", "원", "°C", "µg/m³") else " ") + m.unit for a in (t, back))
    far = "지난주 같은 요일보다" if m.week else "하루 사이"
    extra = m.more.get("덧붙임")
    x = m.x.dropna()[:t].iloc[-LONG:]
    return {"열쇠": f"소식|{m.key}|{t:%Y-%m-%d}", "갈래": m.tab, "날": str(today), "때": words.when(t, today), "제목": f"{words.josa(m.name, '이가')} {far} {size} {did}",
            "짧게": f"{m.name} {'지난주보다' if m.week else '하루 새'} {size} {words.CUT[k]}",
            "글": f"{words.when(back, today)}에는 {was}, {words.when(t, today)}에는 {now}입니다. {'앞선 석 달에는' if i >= 60 else '요즘에는'} {'한 주 사이' if m.week else '하루에'} 보통 {before}쯤 움직였습니다." + (f" {e}" if (e := extra and extra(t)) else ""),
            "지역": None, "그래프": {"단위": m.unit, "자리": m.digits, "이름": m.what, "때": [f"{a:%Y-%m-%d}" for a in x.index], "값": [round(float(a), m.digits) for a in x], "짚은": len(x) - 1, "그때": None, "앞": x.index.get_loc(back)},
            "물음": m.ask.replace("어제", f"{t.month}월 {t.day}일"), "출처": m.source, "소식": True}


def days(s):
    """{「2026-12-30」: 값} → 날마다의 줄."""
    return pd.Series({pd.Timestamp(k): v for k, v in s.items() if v is not None}, dtype=float).sort_index()


def electric(r):
    s = store.with_history(store.load_demand(r.root), store.load_history(ask_data.HISTORY.glob("kpx_20??.csv")))
    g, ok = day_full(s)
    kpx = dict(source="한국전력거래소")
    out = [Move("전기|사용", "전기/사용량", "전기 사용", g.mean()[ok] / 10, "만 kW", ask="어제 전기 얼마나 썼어?", what="한 시간 평균", week=True, say="늘", **kpx)]
    out.append(Move("전기|가격", "전기/도매가격", "전기 도매가격", next(iter(price(r))).x, "원", ask="어제 전기 도매가격 얼마였어?", what="1kWh의 하루 평균", digits=1, week=True, **kpx))
    return out + [Move(x.key, x.tab, x.name, x.x, "%", ask=x.ask, what=x.what, digits=1, rate=False, say="높아지", week="태양광" not in x.key, weight=.8, floor=.3, **kpx) for x in fuel(r)]


def sky(r):
    t = past.join(r.root, store.load_spots(r.root))[0]["기온"].unstack()
    t = t.rename(columns=pd.read_csv(STATIONS, dtype=str).set_index("stnId")["stnNm"].to_dict())
    whole, step = t.mean(axis=1)[t.count(axis=1) >= 85], t.diff().where(t.index.to_series().diff() == pd.Timedelta(days=1), np.nan, axis=0)

    def far(day):
        """전국이 움직인 쪽으로 가장 크게 달라진 곳."""
        d = step.loc[day].dropna()
        v = d.min() if whole.diff()[day] < 0 else d.max()
        return f"가장 많이 {'내린' if v == d.min() else '오른'} 곳은 {d.idxmin() if v == d.min() else d.idxmax()}({words.num(float(abs(v)), 1)}°C)입니다."
    dust_days = next(iter(dust(r))).x
    return [Move("날씨|기온", "날씨/지난 날씨", "전국 평균기온", whole, "°C", "기상청", "어제 날씨 어땠어?", "관측소 97곳의 평균", digits=1, rate=False, more={"덧붙임": far}),
            Move("날씨|먼지", "날씨/미세먼지", "서울의 초미세먼지", dust_days, "µg/m³", "서울특별시", "어제 서울 미세먼지 어땠어?", "스물다섯 구의 하루 평균", rate=False, say="늘")]


def market(r):
    out = []
    coin = r.read("ask/open.json")["환율"]["날"]
    for k, unit, digits in (("달러", "1달러", 1), ("엔", "100엔", 1), ("유로", "1유로", 1), ("위안", "1위안", 1)):
        out.append(Move(f"환율|{k}", "경제/환율", f"{k} 환율", days({d: v.get(k) for d, v in coin.items()}), "원", "한국수출입은행", f"{k} 환율 얼마야?", f"{unit}의 값", digits=digits, rate=False, gap=5, weight=1 if k == "달러" else .8))
    out.append(Move("금", "경제/금", "금값", days(r.read("ask/gold.json")["날"]), "원", "금융위원회(한국거래소)", "금값 얼마야?", "금 1g의 값", gap=5))
    for k in ("국고채 3년", "국고채 10년"):
        out.append(Move(f"시장금리|{k}", "경제/금리", f"{k}물 금리", days(r.read(rates.SHEET)["시장"][k]["날"]), "%", "한국은행", "국고채 금리 얼마야?", "하루의 금리", digits=2, rate=False, gap=5, weight=.8))
    for k, x in r.read("dashboard/market.json")["지수"].items():
        if k in ("코스피", "코스닥") and x.get("날마다"):
            out.append(Move(f"지수|{k}", "경제/주가지수", k, days(x["날마다"]), "", "금융위원회(한국거래소)", f"{k} 어때?", "하루의 마지막 지수", digits=2, gap=5))
    out += [Move(x.key, x.tab, x.name, x.x, "원", x.source, x.ask, x.what, digits=1, rate=False, floor=1.5) for x in oil(r) if "휘발유" in x.key]
    return out


def america(r):
    """미국 지수. 날은 미국 날짜다."""
    return [Move(f"지수|{k}", "경제/미국 증시", k, days(x["날마다"]), "", "금융위원회(한국거래소)", f"{k} 어때?", "하루의 마지막 지수(미국 날짜)", digits=2, gap=5, weight=w)
            for k, w in (("나스닥 100", .9), ("S&P 500", .8)) for x in (r.read("dashboard/us.json")["지수"][k],)]


def moves(r):
    """줄 만들기. 하나가 없거나 깨져도 나머지로 고른다."""
    out = []
    for f in (electric, sky, market, america):
        try:
            out += [m for m in f(r) if len(m.step) > LEAST]
        except Exception as err:  # noqa: BLE001
            print(f"::warning::하루 소식: {f.__name__} 줄을 만들지 못함 ({type(err).__name__}: {err})")
    return out


def lines(ms):
    """처음 온 값인지, 지난 값이 바뀌었는지를 run.watch가 볼 수 있는 모양으로."""
    return [Line(f"소식|{m.key}", m.tab, m.name, m.x.dropna()) for m in ms]


def pick(ms, log, today):
    """오늘 새로 말할 것. ms는 지금 써도 되는 줄, log는 지난 며칠의 소식."""
    mine = [x for x in log if x["날"] == str(today)]
    full = {k: n - sum(x["갈래"].split("/")[0] == k for x in mine) for k, n in ROOM.items()}
    tired = {x["열쇠"].rsplit("|", 1)[0] for x in log if (today - date.fromisoformat(x["날"])).days <= REST}
    said, tabs, cand = {x["열쇠"] for x in log}, {x["갈래"] for x in mine}, []
    for m in ms:
        d = m.step
        if len(d) and not 0 <= (today - d.index[-1].date()).days <= (3 if m.gap > 1 else 2):  # 도매가격은 내일 값이 먼저 나온다. 날마다 나오는 값이 이틀 넘게 묵었으면 어제의 일이 아니다. 주말에 쉬는 시장은 하루 더 본다
            continue
        if len(d) and d.index[-1] == m.x.dropna().index[-1] and (n := times(m, d, len(d) - 1)) >= BIG and f"소식|{m.key}" not in tired:
            cand.append((n * m.weight, m, len(d) - 1))
    out = []
    for _, m, i in sorted(cand, key=lambda c: -c[0]):
        big, x = m.tab.split("/")[0], None
        if full[big] > 0 and m.tab not in tabs and (x := make(m, i, today))["열쇠"] not in said:
            out.append(x)
            full[big] -= 1
            tabs.add(m.tab)
    return out


def again(x, ms):
    """이미 말한 소식을 지금 자료로 다시 쓴다. 자료가 고쳐져 평소만큼만 움직인 것이 되었으면 None."""
    _, *key, day = x["열쇠"].split("|")
    m = next((m for m in ms if m.key == "|".join(key)), None)
    if m is None:
        return x
    d = m.step
    i = d.index.get_indexer([pd.Timestamp(day)])[0]
    return make(m, i, date.fromisoformat(x["날"])) if i >= 0 and times(m, d, i) >= BIG * .8 else None


def run(ms, good, log, today):
    """(화면에 줄 것, 남길 기록). 오늘 것이 셋이 안 되면 어제 말한 것으로 채운다. 날은 저마다 적혀 있다."""
    log = [y for x in log if (today - date.fromisoformat(x["날"])).days <= 7 and (y := again(x, ms))]
    log += pick([m for m in ms if m.key in good], log, today)
    now, old = ([x for x in log if (today - date.fromisoformat(x["날"])).days == k] for k in (0, 1))
    keys = {x["열쇠"].rsplit("|", 1)[0] for x in now}
    return (now + [x for x in old if x["열쇠"].rsplit("|", 1)[0] not in keys])[:SHOW + 1 if len(now) > SHOW else SHOW], log
