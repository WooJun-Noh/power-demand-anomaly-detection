"""서로 겨루는 예측 방법들. 어느 것을 쓸지는 learn.py가 날마다의 점수로 정한다.

live.py · price_live.py · spots_ahead.py는 지금 쓰는 방법으로 예측을 낸다. 그 뒤에 이 파일을 돌리면, 같은 자료로 나머지 방법의
예측도 만들어 data 브랜치 learn/<분야>/<날짜>.csv에 함께 남긴다. 모두 그날보다 앞선 자료만 쓴다.

    python part4_forecast/learn_ways.py --store store --what 수요 [--date 2026-12-28]    # 모든 방법을 학습, 약 5분
    python part4_forecast/learn_ways.py --store store --what 가격 [--date 2026-12-29]
"""

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

FROZEN = pd.Timestamp("2026-12-28")  # 「새로 배우지 않기」가 배우는 마지막 날의 다음 날
LAST = "최근 오차만큼 고치기"
NET = "신경망만"
NET_LAST = "신경망만 쓰고 최근 오차만큼 고치기"
NET_MIX = "신경망 둘을 섞고 최근 오차만큼 고치기"  # 하나는 난방 · 냉방이 필요한 온도를 힌트로 더 받는다
STALE = "새로 배우지 않기"
SUN = "햇빛과 습도까지 배우기"  # NET_MIX의 두 신경망에 sun_hints.py의 힌트를 더 준다
SUN_LAST = "햇빛과 습도까지 배우고 최근 오차만큼 고치기"
SUN_NETS = ["신경망(햇빛)", "신경망(햇빛, 추위 · 더위)"]
WIDE = "전국의 햇빛까지 배우기"  # SUN의 두 신경망에 전국 108곳의 햇빛(sun_hints.WIDE)을 더 준다
WIDE_LAST = "전국의 햇빛까지 배우고 최근 오차만큼 고치기"
WIDE_NETS = ["신경망(전국 햇빛)", "신경망(전국 햇빛, 추위 · 더위)"]
ALIKE = "닮은 날도 찾아 배우기"  # WIDE의 신경망과 닮은 날을 찾는 모델(alike.py)을 반씩. 고쳐도 나아지지 않아 그대로 쓴다(README)
HOURLY = "닮은 날을 시각마다 다르게 섞기"  # ALIKE와 같은 두 모델을, 지난 넉 달에 시각마다 누가 덜 틀렸는지로 몫을 정해 섞는다
AI_SUN = "AI 날씨 모델의 햇빛까지 배우기"  # HOURLY의 두 모델이 보는 전국 햇빛을 AI 날씨 모델까지 섞은 것(sun_hints.SMART)으로 바꾼다. 몫은 HOURLY의 것을 쓴다
AI_NETS = ["신경망(AI 햇빛)", "신경망(AI 햇빛, 추위 · 더위)"]
AI_NEAR = "닮은 날(AI 햇빛)"
TURNS = 4  # 매일 예측에서는 SUN_NETS와 WIDE_NETS를 시작 값만 바꿔 네 번씩 배워 평균한다(신경망 마흔). 까닭은 README의 「어젯밤 수요」


# ---------- 최근 오차만큼 고치기 ----------

def recent_error(folder: Path, base: str, day, actual: pd.Series, days: int = 60) -> pd.DataFrame:
    """남겨 둔 base 방법의 하루 평균이 실제보다 얼마나 낮았나(실제 ÷ 예측 - 1, 날짜마다 하나). day보다 앞선 날만 본다."""
    rows = {}
    for path in sorted(folder.glob("20*.csv"))[-days:]:
        if pd.Timestamp(path.stem) < pd.Timestamp(day):
            p = pd.read_csv(path, index_col=0, parse_dates=True)
            if base not in p:  # 그 방법을 쓸 수 없던 날
                continue
            p = p[base]
            real = actual.reindex(p.index).dropna()
            if len(real) >= 20 and p[real.index].sum() > 0:
                rows[pd.Timestamp(path.stem)] = real.sum() / p[real.index].sum() - 1
    return pd.Series(rows, dtype=float).to_frame("하루")


def shift(errors: pd.DataFrame, half: float, keep: float, least: int = 7) -> pd.Series | float:
    """지난 오차(날짜 × 칸)를 최근일수록 무겁게 평균해, 다음 예측에 더할 몫을 낸다. half일 전 오차는 절반만 친다.
    keep은 그 가운데 고치는 데 쓰는 비율. 잰 날이 least일이 안 되면 고치지 않는다."""
    errors = errors.dropna(how="all")
    if len(errors) < least:
        return 0.0
    age = (errors.index[-1] - errors.index).days.to_numpy()
    w = errors.notna().mul(0.5 ** (age / half), axis=0)
    return ((errors.fillna(0) * w).sum() / w.sum()).fillna(0) * keep


def level(errors: pd.DataFrame) -> float:
    """하루 전체가 요즘 얼마나 낮거나 높게 나왔나(비율)."""
    got = shift(errors, 5, .5)
    return got if isinstance(got, float) else float(got["하루"])


# ---------- 섞는 몫을 스스로 정하기 ----------

def hour_share(net: pd.Series, near: pd.Series, real: pd.Series, days: int = 120, least: int = 30) -> pd.Series:
    """시각마다 near의 몫(0~1). 지난 days일의 오차가 가장 작아지는 몫(최소제곱)과 반의 가운데. 견줄 날이 least일이 안 되는 시각은 반."""
    t = pd.DataFrame({"가": net - real, "나": near - real}).dropna()
    t = t[t.index >= t.index.max().normalize() - pd.Timedelta(days=days - 1)] if len(t) else t
    gap = t["가"] - t["나"]
    by = pd.DataFrame({"위": t["가"] * gap, "아래": gap ** 2}).groupby(t.index.hour)
    best = (by["위"].sum() / by["아래"].sum()).clip(0, 1).where(by["위"].count() >= least)
    return (best.reindex(range(24)).fillna(.5) + .5) / 2


def mix_by_hour(net: pd.Series, near: pd.Series, share: pd.Series) -> pd.Series:
    s = share.reindex(net.index.hour).to_numpy()
    return near * s + net * (1 - s)


def walk_by_hour(net: pd.Series, near: pd.Series, real: pd.Series) -> pd.Series:
    """날마다 그 전날까지의 오차로 몫을 정해 섞은 것. 지난날을 되짚을 때 쓴다."""
    out = []
    for d, a in net.groupby(net.index.normalize()):
        seen = slice(d - pd.Timedelta(days=130), d - pd.Timedelta(hours=1))
        out.append(mix_by_hour(a, near[a.index], hour_share(net[seen], near[seen], real[seen])))
    return pd.concat(out)


def past_share(folder: Path, day, actual: pd.Series) -> pd.Series:
    """남겨 둔 WIDE와 ALIKE의 지난 예측으로 정한 day의 몫. ALIKE는 둘을 반씩 섞은 것이라 거꾸로 닮은 날 모델만의 값을 구한다."""
    paths = [p for p in sorted(folder.glob("20*.csv")) if pd.Timestamp(p.stem) < pd.Timestamp(day)][-130:]
    old = [t[[WIDE, ALIKE]] for t in (pd.read_csv(p, index_col=0, parse_dates=True) for p in paths) if {WIDE, ALIKE} <= set(t)]
    if not old:
        return pd.Series(.5, range(24))
    old = pd.concat(old)
    return hour_share(old[WIDE], 2 * old[ALIKE] - old[WIDE], actual.reindex(old.index))


# ---------- 수요 ----------

DEMAND = ["두 모델 평균", NET, STALE, SUN, SUN_LAST, WIDE, ALIKE, HOURLY, AI_SUN]
DEMAND_OUT = ["최근 1년 반만 배우기", LAST, NET_LAST, NET_MIX, WIDE_LAST]  # 2026-12-31(WIDE_LAST는 2027-01-03)부터 겨루지 않는 방법(NET_MIX는 햇빛 예보를 못 받은 날에만 쓴다). 뒤처졌고, 방법이 많을수록 우연에 속기 쉽다(README)
FIXED = {LAST: "두 모델 평균", NET_LAST: NET, NET_MIX: NET, SUN_LAST: SUN, WIDE_LAST: WIDE}  # 고치는 방법 → 무엇의 지난 오차로 고치나
DEMAND_FIRST = AI_SUN  # 2027-01-03부터. 1월 1 · 2일은 HOURLY, 12-31은 ALIKE, 12-30은 SUN_LAST. 처음에 쓰는 방법. 고른 까닭은 README의 「예측이 스스로 배우기」


def _demand_part(job) -> pd.Series:
    import holiday_hints
    import neural
    import sun_hints
    from threadpoolctl import threadpool_limits
    kind, past, today = job
    kind, _, turn = kind.partition("#")
    # 방법마다 제 힌트만 보고, 나머지는 모르는 채로 겨룬다
    use = sun_hints.HINTS + sun_hints.WIDE if kind in [*WIDE_NETS, ALIKE, *AI_NETS, AI_NEAR] else sun_hints.HINTS if kind in SUN_NETS else []
    past, today = (t.drop(columns=[c for c in sun_hints.HINTS + sun_hints.WIDE if c in t and c not in use]) for t in (past, today))
    if kind in (*AI_NETS, AI_NEAR):  # 전국 햇빛의 칸에 AI 날씨 모델까지 섞은 값을 넣는다
        past, today = (t.assign(**{c[3:]: t[c] for c in sun_hints.SMART}) for t in (past, today))
    past, today = (t.drop(columns=[c for c in sun_hints.SMART if c in t]) for t in (past, today))
    past = past.dropna(subset=use)
    with threadpool_limits(1):  # 여러 방법을 나란히 학습시키므로 하나는 한 갈래만 쓴다
        if kind == "나무":
            return holiday_hints.fit_predict(past, today)
        if kind in (ALIKE, AI_NEAR):
            import alike
            return alike.fit_predict(past, today)
        return neural.fit_predict(past, today, degrees="추위" in kind, turn=int(turn or 0))


def demand_errors(folder: Path, day, actual: pd.Series) -> dict:
    """고치는 방법마다 쓸 지난 오차."""
    return {way: recent_error(folder, base, day, actual) for way, base in FIXED.items()} | {HOURLY: past_share(folder, day, actual)}


def demand(past: pd.DataFrame, today: pd.DataFrame, ways: list, errors: dict) -> pd.DataFrame:
    """past로 배워 today의 24시간을 방법마다 예측한다. errors는 demand_errors()의 결과."""
    day = today.index[0]
    rows = {"모두": past, "최근": past[past.index >= day - pd.DateOffset(months=18)], "처음": past[past.index < FROZEN]}
    need = {("모두", "신경망")} if set(ways) & {NET, NET_LAST, NET_MIX, "두 모델 평균", LAST} else set()
    for nets, two in ((SUN_NETS, {SUN, SUN_LAST}), (WIDE_NETS, {WIDE, WIDE_LAST, ALIKE, HOURLY}), (AI_NETS, {AI_SUN})):
        if set(ways) & two:
            need |= {("모두", f"{k}#{i}") for k in nets for i in range(TURNS)}
    if set(ways) & {"두 모델 평균", LAST}:
        need.add(("모두", "나무"))
    if {ALIKE, HOURLY} & set(ways):
        need.add(("모두", ALIKE))
    if AI_SUN in ways:
        need.add(("모두", AI_NEAR))
    if NET_MIX in ways:
        need.add(("모두", "신경망(추위 · 더위)"))
    for way, part in (("최근 1년 반만 배우기", "최근"), (STALE, "처음")):
        if way in ways:
            need |= {(part, "나무"), (part, "신경망")}
    need = sorted(need)
    with ProcessPoolExecutor(min(len(need), os.cpu_count())) as pool:
        got = dict(zip(need, pool.map(_demand_part, [(k, rows[r], today) for r, k in need])))
    mean = lambda nets: sum(got["모두", f"{k}#{i}"] for k in nets for i in range(TURNS)) / (len(nets) * TURNS)  # noqa: E731
    both = lambda r: (got[r, "나무"] + got[r, "신경망"]) / 2  # noqa: E731
    make = {"두 모델 평균": lambda: both("모두"), NET: lambda: got["모두", "신경망"], "최근 1년 반만 배우기": lambda: both("최근"),
            STALE: lambda: both("처음"), LAST: lambda: both("모두") * (1 + level(errors[LAST])),
            NET_LAST: lambda: got["모두", "신경망"] * (1 + level(errors[NET_LAST])),
            SUN: lambda: mean(SUN_NETS), SUN_LAST: lambda: mean(SUN_NETS) * (1 + level(errors[SUN_LAST])),
            WIDE: lambda: mean(WIDE_NETS), WIDE_LAST: lambda: mean(WIDE_NETS) * (1 + level(errors[WIDE_LAST])),
            ALIKE: lambda: (mean(WIDE_NETS) + got["모두", ALIKE]) / 2,
            HOURLY: lambda: mix_by_hour(mean(WIDE_NETS), got["모두", ALIKE], errors[HOURLY]),
            AI_SUN: lambda: mix_by_hour(mean(AI_NETS), got["모두", AI_NEAR], errors[HOURLY]),
            NET_MIX: lambda: (got["모두", "신경망"] + got["모두", "신경망(추위 · 더위)"]) / 2 * (1 + level(errors[NET_MIX]))}
    return pd.DataFrame({w: make[w]() for w in ways})


def possible(today: pd.DataFrame, way: str) -> str:
    """햇빛과 습도 예보를 못 받은 날에는 그것 없이 배우는 방법으로 바꾼다. 전국의 햇빛만 없으면 도시의 햇빛으로 배운다."""
    import sun_hints
    if way == AI_SUN and not set(sun_hints.SMART) <= set(today):
        way = HOURLY
    if way in (WIDE, WIDE_LAST, ALIKE, HOURLY) and not set(sun_hints.WIDE) <= set(today):
        way = SUN_LAST
    return NET_MIX if way in (SUN, SUN_LAST) and not set(sun_hints.HINTS) <= set(today) else way


def begin(folder: Path, first: str, past: Path) -> None:
    """다시 계산해 둔 지난 넉 달의 예측(learn_past.py)을 한 번 넣고, 시작 방법을 정한다. 그날 미리 내 둔 예측은 그대로 두고,
    그때 없던 방법의 칸만 더한다."""
    import learn
    state = learn.load_state(folder, first)
    past = pd.read_csv(past, index_col="시각", parse_dates=True)
    if (state.get("되짚음") or "") >= f"{past.index[-1]:%Y-%m-%d}":
        return
    folder.mkdir(parents=True, exist_ok=True)
    for day, t in past.groupby(past.index.normalize()):
        t = t.dropna(axis=1, how="all")  # 나중에 더한 방법만 되짚은 날
        path = folder / f"{day:%Y-%m-%d}.csv"
        if path.exists():
            old = pd.read_csv(path, index_col="시각", parse_dates=True)
            t = old.join(t[[c for c in t if c not in old]])
        t.to_csv(path, index_label="시각", encoding="utf-8")
    if not state["기록"]:  # 아직 스스로 바꾼 적이 없으면 시작 방법을 새로 고른 것으로 한다
        state["지금"] = first
    learn.save_state(folder, state | {"되짚음": f"{past.index[-1]:%Y-%m-%d}"})


def begin_demand(folder: Path) -> None:
    import learn
    begin(folder, DEMAND_FIRST, Path(__file__).with_name("learn_demand.csv"))
    learn.save_state(folder, learn.load_state(folder, DEMAND_FIRST) | {"그만둠": DEMAND_OUT})


# ---------- 가격 ----------

FLOW = "가격 흐름까지 천천히 배우기"
PRICE_NEAR = "가격이 닮은 날도 찾아 배우기"  # FLOW에 닮은 날을 찾는 모델(price_alike.py)을 NEAR만큼 섞는다
NEAR = .3
PRICE_BIG = "미리 학습된 큰 모델도 섞기"  # FLOW에 공개 모델 Chronos-2(pretrained.py)의 답을 BIG만큼 섞는다. 그 답이 없는 날은 FLOW 그대로
BIG = .3
PRICE = ["기본 모델", LAST, STALE, FLOW, PRICE_NEAR, PRICE_BIG]
PRICE_OUT = ["최근 1년만 배우기", "기본 모델과 기준값 평균"]  # 뒤처져 겨루기에서 뺌(2026-12-31). 방법이 늘수록 우연에 속아 바꾸기 쉽다
PRICE_FIRST = PRICE_BIG  # 2027-01-02 가격부터. 2026-12-30부터는 FLOW, 그 전은 기본 모델. PRICE_NEAR는 최근 넉 달에 나아지지 않아 겨루기만 한다(README)


def begin_price(folder: Path) -> None:
    import learn
    begin(folder, PRICE_FIRST, Path(__file__).with_name("learn_price.csv"))
    learn.save_state(folder, learn.load_state(folder, PRICE_FIRST) | {"그만둠": PRICE_OUT})


def price(table: pd.DataFrame, day: pd.Timestamp, ways: list, errors: pd.DataFrame) -> pd.DataFrame:
    """price.make_table()의 표로 day의 24시간 가격을 방법마다 예측한다(원/kWh)."""
    return price_rows(table, pd.DatetimeIndex([day]), ways, errors)


def price_rows(table: pd.DataFrame, days: pd.DatetimeIndex, ways: list, errors: pd.DataFrame | None = None) -> pd.DataFrame:
    """days[0]보다 앞선 자료로 한 번 배워 days를 모두 예측한다."""
    import price as p
    when, day = table.index.get_level_values("날짜"), days[0]
    hints, rows = p.hints_of(table), table[when.isin(days)]
    fit = lambda a, b: p.fit_predict(table[(when >= a) & (when < b)], rows, hints)  # noqa: E731
    base = fit(pd.Timestamp(p.START), day) if set(ways) - {"최근 1년만 배우기", STALE, FLOW, PRICE_NEAR, PRICE_BIG} else None
    flow = None
    if set(ways) & {FLOW, PRICE_NEAR, PRICE_BIG}:
        flow = p.fit_predict(table[(when >= p.START) & (when < day)], rows, p.hints_of(table, flow=True), rounds=700, rate=0.025)

    def near():
        import price_alike
        return (NEAR * price_alike.fit_predict(table, days).reindex(rows.index) + (1 - NEAR) * flow).fillna(flow)
    make = {"기본 모델": lambda: base, "기본 모델과 기준값 평균": lambda: (base + rows[p.BASE]) / 2,
            "최근 1년만 배우기": lambda: fit(day - pd.DateOffset(years=1), day), STALE: lambda: fit(pd.Timestamp(p.START), min(day, FROZEN)),
            LAST: lambda: base * (1 + level(errors)),
            FLOW: lambda: flow, PRICE_NEAR: near, PRICE_BIG: lambda: (BIG * rows[p.BIG] + (1 - BIG) * flow).fillna(flow) if p.BIG in rows else flow}
    return pd.DataFrame({w: make[w]() for w in ways}).set_axis(pd.DatetimeIndex([d + pd.Timedelta(hours=int(h)) for d, h in rows.index], name="시각"))


# ---------- 지점별 기온 ----------

MIXED = "세 예보 섞기"
MIXED_LAST = "세 예보를 섞고 최근 오차만큼 고치기"
MAPS = "예보 지도에서 닮은 날도 찾기"  # 위의 것에 전국의 예보 지도를 통째로 본 값을 반 섞은 것(spots_map.py)
MAPS_LAST = "예보 지도에서 닮은 날도 찾고 최근 오차만큼 고치기"
SMART = "AI 예보까지 넣기"  # 세 예보에 유럽의 AI 날씨 모델(AIFS)까지 더해, 섞기와 지도 찾기를 모두 다시 배운 것
SMART_LAST = "AI 예보까지 넣고 최근 오차만큼 고치기"
TEMP = [LAST, "그대로", MIXED_LAST, MIXED, SMART_LAST, SMART]
TEMP_OUT = [MAPS_LAST, MAPS]  # 2027-01-03부터 겨루지 않는다. 같은 방법에 AI 예보를 더한 것이 대신한다
TEMP_BASE = {LAST: "그대로", MIXED_LAST: MIXED, SMART_LAST: SMART}  # 고치는 방법 → 무엇의 지난 오차로 고치나
TEMP_FIRST = SMART_LAST  # 2027-01-03부터. 1월 1 · 2일은 예보 지도에서 닮은 날도 찾고 최근 오차만큼 고치기, 그 전은 세 예보를 섞고 최근 오차만큼 고치기
FAR = 4  # 며칠 뒤까지 온전히 고치나. 2026년으로 재면 이레 뒤에는 고쳐도 나아지지 않아 그 뒤는 절반만 고친다


def temp_shift(folder: Path, day, actual: pd.Series, base: str = "그대로") -> pd.Series | float:
    """지점마다 요즘 예상이 실제보다 낮거나 높았던 만큼(°C). folder의 지난 base와 actual((날짜, 지점) → 기온)로 구한다."""
    rows = {}
    for path in sorted(folder.glob("20*.csv"))[-60:]:
        d = pd.Timestamp(path.stem)
        if d < pd.Timestamp(day):
            g = pd.read_csv(path, index_col=0)
            if base not in g:  # 다른 예보를 못 받은 날
                continue
            g = g[base]
            rows[d] = actual.reindex([(d, s) for s in g.index]).set_axis(g.index) - g
    return shift(pd.DataFrame(rows).T, 5, .65)


def begin_temp(folder: Path) -> None:
    """다시 계산해 둔 지난 넉 달의 예측(learn_past.py)을 한 번 넣는다. 이미 낸 예측은 그대로 두고, 그때 없던 방법의 칸만 더한다."""
    import learn
    past = pd.read_csv(Path(__file__).with_name("learn_temp.csv"))
    state, last = learn.load_state(folder, TEMP_FIRST), past["날짜"].max()
    if (state.get("되짚음") or "") >= last:
        return
    folder.mkdir(parents=True, exist_ok=True)
    for day, t in past.groupby("날짜"):
        t, path = t.drop(columns="날짜").set_index("지점"), folder / f"{day}.csv"
        if path.exists():
            old = pd.read_csv(path, index_col="지점")
            t = old.join(t[[c for c in t if c not in old]])
        t.to_csv(path, index_label="지점", encoding="utf-8")
    if not state["기록"]:
        state["지금"] = TEMP_FIRST
    learn.save_state(folder, state | {"되짚음": last, "그만둠": TEMP_OUT})


def temp(plain: pd.DataFrame, way: str, more) -> pd.DataFrame:
    """plain(날짜 × 지점, 오늘부터 이레)을 way로 고친 것."""
    if way not in TEMP_BASE or isinstance(more, float):
        return plain
    out = plain.copy()
    for i, d in enumerate(plain.index):
        out.loc[d] += more.reindex(plain.columns).fillna(0) * (1 if i < FAR else .5)
    return out


# ---------- 나머지 방법의 예측 남기기 ----------

def shadow(root: Path, what: str, day: pd.Timestamp) -> pd.DataFrame:
    """day 예측을 모든 방법으로 만든다. day보다 앞선 자료만 쓰므로 언제 돌려도 같다."""
    from analyst import store as collected
    folder = root / "learn" / what
    if what == "수요":
        import live
        recent = collected.load_demand(root)
        x, gfs = live.known(recent, root / "forecast" / "gfs.csv")
        past, today = live.rows(x, gfs, day)
        ways = [w for w in DEMAND if possible(today, w) == w]
        out = demand(past, today, ways, demand_errors(folder, day, x))
        n = len(past)
    else:
        import price_live
        import pretrained
        recent = collected.load_smp(root)["SMP"].dropna()
        t = price_live.table(*price_live.known(root, recent, day), day, pretrained.load(root, day))
        out = price(t, day, PRICE, recent_error(folder, PRICE[0], day, recent))
        n = int(t["가격"][t.index.get_level_values("날짜") >= "2022-02-01"].notna().sum())
    note(folder, day, n)
    return out


def note(folder: Path, day: pd.Timestamp, n: int) -> None:
    """언제 몇 시간 치로 배웠는지. 화면의 학습 기록이 읽는다."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "log.csv"
    old = pd.read_csv(path, dtype=str) if path.exists() else pd.DataFrame()
    new = pd.DataFrame([{"날짜": f"{day:%Y-%m-%d}", "배운 시간": str(n), "배운 때": f"{pd.Timestamp.now('Asia/Seoul'):%Y-%m-%d %H:%M}"}])
    pd.concat([old[old["날짜"] != f"{day:%Y-%m-%d}"] if len(old) else old, new]).sort_values("날짜").to_csv(path, index=False, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True, help="data 브랜치를 연 폴더")
    ap.add_argument("--what", choices=["수요", "가격"], required=True)
    ap.add_argument("--date", help="예측할 날(기본: 수요는 오늘, 가격은 내일)")
    args = ap.parse_args()
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize() + pd.Timedelta(days=args.what == "가격")
    path = args.store / "learn" / args.what / f"{day:%Y-%m-%d}.csv"
    if path.exists():
        return print(f"이미 있음: {path.name}")
    out = shadow(args.store, args.what, day)
    out.round(2 if args.what == "가격" else 0).to_csv(path, index_label="시각", encoding="utf-8")
    print(f"{args.what} 방법 {len(out.columns)}가지: {path.name}\n{out.mean().round(1).to_string()}")


if __name__ == "__main__":
    main()
