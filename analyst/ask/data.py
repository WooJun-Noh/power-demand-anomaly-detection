"""질문에 쓸 자료 — 연간 파일(2021~2026)과 data 브랜치에 쌓인 자료를 한 시간축으로 잇는다."""

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .. import store
from ..sources.kpx_gen import FUELS
from ..analyses import anomaly
from . import money, town

HISTORY = Path(__file__).resolve().parents[1] / "history"


@dataclass
class Data:
    demand: pd.Series   # 시각 → MW
    weather: pd.DataFrame  # 날짜 → 일조(시간) · 기온(°C), 97개 지점 평균
    smp: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=["SMP", "예측수요"], dtype=float))
    gen: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=list(FUELS.values()), dtype=float))
    gen_full: bool = field(default=False, kw_only=True)  # 2023년부터의 발전원 자료를 이어 붙였는지(fuel.attach)
    model: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))  # 매일 자정에 낸 우리 모델의 예측(MW)
    price_model: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))  # 전날 오전에 낸 SMP 예측(원/kWh)
    fixed: pd.DataFrame = field(default_factory=pd.DataFrame)  # 오늘 남은 시간을 지금까지의 실제 값으로 고친 예측(예측 · 범위 아래 · 범위 위)
    week: pd.DataFrame = field(default_factory=pd.DataFrame)  # 내일부터 두 주 뒤까지의 수요 예측(예측 · 오차율(%) · 최대 폭(%))
    outlook: pd.DataFrame = field(default_factory=pd.DataFrame)  # 오늘부터 엿새 뒤까지 전국 평균기온 예상(기온 · 폭)
    spots_ahead: pd.DataFrame = field(default_factory=pd.DataFrame)  # 날짜 × 지점 이름 → 오늘부터 엿새 뒤까지 하루 평균기온 예상
    spots_width: pd.DataFrame = field(default_factory=pd.DataFrame)  # 같은 모양의 폭(열에 아홉이 들어온 차이)
    sky: pd.DataFrame = field(default_factory=pd.DataFrame)  # (날짜, 지점 이름) → 오늘부터 엿새 뒤까지 최저 · 최고기온과 비 확률(part4_forecast/spots_sky.py의 COLUMNS)
    spots: pd.DataFrame = field(default_factory=pd.DataFrame)  # (날짜, 지점 이름) → 그 지점의 하루 날씨(store.SPOT)
    spot_years: list = field(default_factory=list)  # 화면이 물을 때 받을 수 있는 지난 해들(ask/spots_<해>.json). 비어 있으면 spots가 가진 것의 전부
    money: dict = field(default_factory=dict)  # 집값 · 주가지수 요약(dashboard/nation.json · market.json)
    town: object = None  # 동네마다 인구 · 가게 · 일자리(ask/places.json)
    marks: dict = field(default_factory=dict, kw_only=True)  # 기온과 비 예상이 맞은 정도(part4_forecast/spots_score.py)
    price_range: pd.DataFrame = field(default_factory=pd.DataFrame, kw_only=True)  # price_model에 열에 아홉이 들어올 범위(범위 아래 · 범위 위)
    margin: dict = field(default_factory=dict)  # 전력 여유(store.load_margin): 마지막 공급능력 · 수요와 날마다 예비율이 가장 낮았던 때
    live: object = None  # 지금 붐비는 정도 · 충전기 상태(now 브랜치, live.Files). 물을 때 받는다

    def ranges(self, s):
        """값이 있는 날짜 구간 목록 [(시작, 끝), …] — 하루라도 비면 끊는다."""
        s = s.dropna()
        if s.empty:
            return []
        days = pd.Series(s.index.normalize().unique())
        gap = days.diff() != pd.Timedelta(days=1)
        return [(g.iloc[0].date(), g.iloc[-1].date()) for _, g in days.groupby(gap.cumsum())]

    def coverage_text(self):
        def fmt(rs):
            return ", ".join(f"{a}~{b}" for a, b in rs) or "없음"
        return (f"- 전국 시간별 전력수요(MW): {fmt(self.ranges(self.demand))}\n"
                f"- 전국 날씨(하루 일조시간 합 · 평균기온, 기상청 ASOS 97개 지점 평균): "
                f"{fmt(self.ranges(self.weather['기온']))}\n"
                f"- SMP(육지, 원/kWh) · 하루 전 예측수요(MW): {fmt(self.ranges(self.smp['SMP']))}\n"
                f"- 발전원별 발전량(원자력 · 석탄 · 가스 · 태양광 등 9가지): {fmt(self.ranges(self.gen.sum(axis=1, min_count=1)))}. 2023-03-28부터의 지난 자료는 물을 때 붙임\n"
                f"- 우리 모델이 자정에 낸 그날 수요 예측(MW): {fmt(self.ranges(self.model))}\n"
                f"- 우리 모델이 전날 오전에 낸 SMP 예측(원/kWh): {fmt(self.ranges(self.price_model))}"
                + (f"\n- 내일부터의 수요 예측(MW): {fmt(self.ranges(self.week['예측']))}" if len(self.week) else "")
                + (f"\n- 전국 평균기온 예상(°C): {fmt(self.ranges(self.outlook['기온']))}" if len(self.outlook) else "")
                + (f"\n- 지점 97곳의 하루 평균기온 예상(°C): {fmt(self.ranges(self.spots_ahead.mean(axis=1)))}" if len(self.spots_ahead) else "")
                + (f"\n- 지점 97곳의 최저 · 최고기온과 비 확률 예상: {fmt(self.ranges(self.sky['비'].groupby(level=0).mean()))}" if len(self.sky) else "")
                + (f"\n- 지점 97곳의 하루 날씨: {fmt(self.ranges(self.spots['기온'].groupby(level=0).mean()))}" if len(self.spots) else "")
                + (("\n" + money.coverage(self.money)) if self.money else "") + (("\n" + town.coverage(self.town)) if self.town else ""))


def load_model(root, folder="forecast"):
    """data 브랜치 forecast/<날짜>.csv(part4_forecast/live.py) 또는 price_forecast/(price_live.py)를 이어 붙인다."""
    files = sorted((Path(root) / folder).glob("20*.csv"))
    if not files:
        return pd.Series(dtype=float)
    return pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True)["모델"].astype(float) for f in files])


def load_price_range(root):
    """가격 예측 파일에 있는 범위. 2026-12-31까지의 파일에는 없다."""
    got = [pd.read_csv(f, index_col="시각", parse_dates=True) for f in sorted((Path(root) / "price_forecast").glob("20*.csv"))]
    got = [t[["범위 아래", "범위 위"]].astype(float) for t in got if "범위 아래" in t]
    return pd.concat(got) if got else pd.DataFrame()


def load_smp_history():
    """연간 가격 파일(날짜 × 00~23시) → 시각별 SMP."""
    t = pd.concat([pd.read_csv(f, index_col="날짜", parse_dates=True) for f in sorted(HISTORY.glob("smp_20??.csv"))])
    s = t.stack()
    s.index = s.index.get_level_values(0) + pd.to_timedelta(s.index.get_level_values(1).astype(int), unit="h")
    return pd.DataFrame({"SMP": s.astype(float), "예측수요": float("nan")})


def load_collected(root):
    """data 브랜치에 쌓인 것만(연간 파일 빼고)."""
    from .. import today  # 수집 실행에서만 쓴다. 질문 화면은 이 함수를 부르지 않아 today.py와 past.py를 받지 않는다
    from . import past
    from part4_forecast import outlook, spots_ahead, spots_sky, week_top
    demand, (spots, weather) = store.load_demand(root), past.join(root, store.load_spots(root))
    return Data(demand, weather, store.load_smp(root), store.load_gen(root), load_model(root),
                load_model(root, "price_forecast"), today.updated(root, demand), week_top.latest(root, far=True), outlook.latest(root), *spots_ahead.latest(root), spots_sky.latest(root), named(spots), money=load_money(root), town=load_town(root), margin=store.load_margin(root), price_range=load_price_range(root), marks=load_marks(root))


def named(spots):
    """지점 번호를 이름으로. 수집할 때만 쓴다(화면은 이름이 든 pack.json을 받는다)."""
    names = pd.read_csv(Path(store.__file__).parent / "sources" / "asos_stations.csv", dtype=str).set_index("stnId")["stnNm"]
    return spots.rename(index=names, level=1)


def load_money(root):
    """part5_money가 낸 집값 · 주가지수 요약. 없으면 빈 dict."""
    files = {k: Path(root) / "dashboard" / f"{k}.json" for k in ("nation", "market")}
    return {k: json.loads(f.read_text(encoding="utf-8")) for k, f in files.items() if f.exists()}


def load_marks(root):
    f = Path(root) / "ask" / "spots_score.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def load_town(root):
    """places/open.py가 낸 동네 표. 없으면 None."""
    f = Path(root) / "ask" / "places.json"
    return town.Town(json.loads(f.read_text(encoding="utf-8"))) if f.exists() else None


# ---------- 질문 화면용 작은 파일 ----------
# 쌓인 원본은 수 MB이고 날마다 늘어, 휴대폰이 통째로 받지 않게 시간별 값만 추려 둔다.

FREQ = {"demand": "h", "weather": "D", "smp": "h", "gen": "h", "model": "h", "price_model": "h", "price_range": "h", "fixed": "h", "week": "h", "outlook": "D", "spots_ahead": "D", "spots_width": "D"}


SPOT_DAYS = 45  # 지점 97곳의 하루가 2KB쯤이라 최근 것만 화면에 보낸다


def pack_spots(s, days=SPOT_DAYS):
    s = s if days is None else s[s.index.get_level_values(0).isin(s.index.get_level_values(0).unique().sort_values()[-days:])]
    wide = {c: s[c].unstack() for c in s}
    first = wide[s.columns[0]]
    return {"날": [f"{t:%Y-%m-%d}" for t in first.index], "지점": list(first.columns),
            "칸": {c: [[None if pd.isna(v) else int(v) if v == int(v) else round(float(v), 1) for v in row] for row in t.to_numpy()] for c, t in wide.items()}}


def unpack_spots(d):
    at = pd.MultiIndex.from_product([pd.to_datetime(d["날"]), d["지점"]])
    t = pd.DataFrame({c: [v for row in rows for v in row] for c, rows in d["칸"].items()}, index=at, dtype=float)
    return t.dropna(how="all")


def pack(data):
    out = {name: pack_spots(getattr(data, name)) for name in ("spots", "sky") if len(getattr(data, name))}
    for name, freq in FREQ.items():
        t = getattr(data, name)
        t = t.to_frame("값") if isinstance(t, pd.Series) else t
        if t.empty:
            continue
        t = t.reindex(pd.date_range(t.index.min(), t.index.max(), freq=freq))
        out[name] = {"시작": t.index[0].isoformat(),
                     "칸": {c: [None if pd.isna(v) else round(float(v), 2) for v in t[c]] for c in t}}
    if "spots" in out:
        out["지난 지점"] = sorted({int(y) for y in data.spots.index.get_level_values(0).year})
    if data.margin:
        out["여유"] = data.margin
    if data.marks:
        out["성적"] = data.marks
    return out


def unpack(d):
    got = {}
    for name, freq in FREQ.items():
        if name in d:
            cols = d[name]["칸"]
            t = pd.DataFrame(cols, dtype=float, index=pd.date_range(d[name]["시작"], periods=len(next(iter(cols.values()))), freq=freq))
            got[name] = t["값"] if list(cols) == ["값"] else t
    for name in ("spots", "sky"):
        if name in d:
            got[name] = unpack_spots(d[name])
    got["margin"], got["marks"] = d.get("여유", {}), d.get("성적", {})
    got["spot_years"] = d.get("지난 지점", [])
    got.setdefault("demand", pd.Series(dtype=float))
    got.setdefault("weather", pd.DataFrame(columns=["일조", "기온"], dtype=float))
    return Data(**got)


def load(collected=None):
    hist = pd.concat([anomaly.load_year_csv(f) for f in sorted(HISTORY.glob("kpx_20??.csv"))])
    w = pd.read_csv(HISTORY / "weather_2025.csv", index_col=0, parse_dates=True)
    p = load_smp_history()
    if collected is None:
        return Data(hist, w, p)
    if isinstance(collected, dict):  # pack.py가 줄여 둔 것(질문 화면)
        new = unpack(collected)
    elif Path(collected).exists():
        new = load_collected(collected)
    else:
        return Data(hist, w, p)
    if not new.weather.empty:
        w = new.weather.combine_first(w)  # 지난 해의 일조시간은 연간 파일에만 있다
    return Data(store.with_history(new.demand, hist), w,
                pd.concat([p[~p.index.isin(new.smp.index)], new.smp]).sort_index(), new.gen, new.model, new.price_model, new.fixed, new.week, new.outlook, new.spots_ahead, new.spots_width, new.sky, new.spots, new.spot_years, new.money, new.town, new.margin, price_range=new.price_range, marks=new.marks)
