"""수요 예측에 더하는 힌트: 세 시간마다의 햇빛, 습도, 자료가 시작된 뒤 흐른 날, 어젯밤 수요. learn_ways.py의 새 방법만 쓴다.

지붕 태양광이 만든 전기는 전력거래소의 수요에 잡히지 않는다. 그래서 햇빛이 센 시각일수록 수요가 줄고, 해마다 태양광이 늘어
그 폭도 커진다. 9~15시 햇빛 평균 하나로는 오전과 오후에 구름이 다르게 끼는 날을 구별하지 못해, 세 시간마다의 햇빛을 준다.
습도는 여름에 냉방을 더 쓰게 한다.

남은 오차의 4분의 3은 하루 전체가 높거나 낮게 나온 몫이었다. 자정에 아는 가장 새로운 값인 어젯밤 수요가 지난주보다
얼마나 높은지를 따로 주어, 그 높이를 어제 하루 평균보다 먼저 알아채게 한다.

예보는 fetch_gfs.py와 같은 것(전날 15시에 시작, 12개 도시 평균)이다. 이슬점과 햇빛만 더 받아 따로 쌓는다.

    python part4_forecast/sun_hints.py 2026-01-01 2026-12-28 analyst/history/gfs_more_2026.csv    # 한 해에 5분쯤
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

import train

DEW = {9 + h: f"이슬점_{h:02d}" for h in range(0, 24, 3)}
# 예보의 햇빛은 여섯 시간마다 새로 평균을 낸다. 시작에서 15시간 뒤 값은 다음 날 3~6시, 18시간 뒤 값은 3~9시의 평균이다
SUN = {9 + h: f"햇빛_{h:02d}" for h in (6, 9, 12, 15, 18, 21)}
COLUMNS = [*DEW.values(), *SUN.values()]
HINTS = ["햇빛 시각", "햇빛 이은", "햇빛 이은 - 어제", "햇빛 이은 - 지난주", "햇빛 하루 - 어제",
         "이슬점", "이슬점 하루", "이슬점 하루 - 지난주", "불쾌 넘침", "불쾌 넘침 어제", "흐른 날",
         "어제 밤 - 지난주 밤", "어제 밤 - 그제 밤", "어제 저녁 - 지난주 저녁", "어제 23시 - 22시", "어제 밤 이음"]
# 전국 108곳의 햇빛(예보 셋을 섞은 것, solar.py가 전날 밤에 받아 둔다). 태양광이 많은 곳에 무게를 둔 것과 나라를 여섯으로 나눈 것
RICH, PARTS = "많은 곳", ["곳00", "곳01", "곳10", "곳11", "곳20", "곳21"]
WIDE_COLUMNS = [f"{n}_{h:02d}" for n in (RICH, *PARTS) for h in range(3, 21, 3)]
WIDE = ["많은 곳 이은", "많은 곳 시각", "많은 곳 이은 - 어제", "많은 곳 이은 - 지난주", "많은 곳 하루 - 어제", *(f"{n} 이은" for n in PARTS)]
# 여름 휴가철. 달력만 보면 되지만, 수요가 줄어드는 때가 해마다 두세 주뿐이라 모델이 혼자 알아채지 못했다(README의 「여름 휴가철」)
VACATION = ["휴가철", "휴가철 앞뒤", "휴가 한가운데", "지난주 휴가철"]
SMART = [f"AI {c}" for c in WIDE]  # 같은 힌트를 AI 날씨 모델의 햇빛까지 섞은 것(solar.SMART)으로 셈한 것. 그 예보가 없는 날은 위와 같은 값
SMART_COLUMNS = [f"AI {c}" for c in WIDE_COLUMNS]
WIDE += VACATION
WIDE_OLD = Path(__file__).resolve().parents[1] / "analyst" / "history" / "solar_weather_2022.csv"
SULTRY = 68  # 불쾌지수가 이보다 높은 만큼을 냉방 힌트로 준다
HOURS = range(0, 24, 3)


def fields(run, hour, more=0) -> dict:
    """예보 파일 하나의 이슬점과 햇빛. more를 주면 그만큼(시간) 더 뒤의 같은 시각을 본다."""
    import fetch_gfs
    url = fetch_gfs.URL.format(d=run, h=hour + more)
    lines, out = fetch_gfs.get(url + ".idx").decode().splitlines(), {}
    for key, names, less in ((":DPT:2 m above ground:", DEW, 273.15), (":DSWRF:surface:", SUN, 0)):
        if hour in names:
            i = next(i for i, line in enumerate(lines) if key in line)
            end = int(lines[i + 1].split(":")[1]) - 1 if i + 1 < len(lines) else ""
            out[names[hour]] = round(fetch_gfs.city_mean(fetch_gfs.get(url, int(lines[i].split(":")[1]), end)) - less, 2)
    return out


def one_day(day) -> dict:
    import eccodes
    row = {"날짜": f"{day:%Y-%m-%d}"}
    try:
        for hour in DEW.keys() | SUN.keys():
            row.update(fields(day - pd.Timedelta(days=1), hour))
    except (OSError, StopIteration, eccodes.CodesInternalError) as e:
        print(f"{day:%Y-%m-%d} 건너뜀: {e!r}", file=sys.stderr)
        return {}
    return row


def later(run, days) -> dict:
    """run일 15시에 시작한 예보로 본 며칠 뒤의 이슬점과 햇빛. {며칠 뒤: COLUMNS의 값}. 하나라도 못 받으면 빈 것."""
    from concurrent.futures import ThreadPoolExecutor

    import eccodes
    jobs = [(a, h) for a in days for h in DEW.keys() | SUN.keys()]
    out = {a: {} for a in days}
    try:
        with ThreadPoolExecutor(16) as pool:
            for (a, _), row in zip(jobs, pool.map(lambda j: fields(run, j[1], 24 * (j[0] - 1)), jobs)):
                out[a].update(row)
    except (OSError, StopIteration, eccodes.CodesInternalError) as e:
        print(f"며칠 뒤의 습도와 햇빛 예보를 못 받음: {e!r}", file=sys.stderr)
        return {}
    return out


def fetch(first, last, path) -> None:
    import fetch_gfs
    fetch_gfs.main(first, last, path, one_day, COLUMNS)


def load(new: Path | None = None) -> pd.DataFrame:
    """해마다 나눠 둔 것과 그동안 받은 것(new)을 이은 표."""
    files = train.history("gfs_more") + ([new] if new is not None and Path(new).exists() else [])
    t = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in files])
    return t[~t.index.duplicated(keep="last")].sort_index()


def load_wide(new: Path | None = None) -> pd.DataFrame:
    """전국의 햇빛: 2022년 것 · 태양광 예측이 배우는 것(solar.WEATHER) · 매일 받은 것(new)을 이은 표. WIDE_COLUMNS와, AI 예보까지 섞은 SMART_COLUMNS(그것이 없는 날은 WIDE_COLUMNS와 같은 값)."""
    import solar
    t = pd.concat([pd.read_csv(WIDE_OLD, index_col="날짜", parse_dates=True), solar.load_weather(new)])
    t = t[~t.index.duplicated(keep="last")].sort_index()
    return t[WIDE_COLUMNS].join(t[SMART_COLUMNS].fillna(t[WIDE_COLUMNS].set_axis(SMART_COLUMNS, axis=1)))


def _steps(sun: pd.DataFrame) -> tuple:
    """세 시간마다의 평균(칸은 시작 시각 0 · 3 · … · 21) → 날짜 × 24시각의 (그대로, 앞뒤로 이은 것)."""
    step = sun.reindex(columns=range(24)).ffill(axis=1)
    return step, pd.DataFrame({h: step[[max(h - 1, 0), h, min(h + 1, 23)]].mean(axis=1, skipna=False) for h in range(24)})


def _hourly(t: pd.DataFrame, index: pd.DatetimeIndex):
    """날짜 × 24시각의 표 → index 순서의 값."""
    row = t.index.get_indexer(index.normalize())
    return np.where(row >= 0, t.to_numpy()[row, index.hour], np.nan)


def vacation(index: pd.DatetimeIndex) -> pd.DataFrame:
    """8월 2일을 꼭대기로 앞뒤 열엿새 동안 낮아지는 세모. 지난주 것도 주어, 지난주와 견준 힌트가 휴가 때문에 낮은 것인지 알게 한다."""
    day = index.normalize()
    from_peak = np.asarray((day - pd.DatetimeIndex([pd.Timestamp(y, 8, 2) for y in day.year])).days)
    hill = lambda n: np.clip(1 - abs(n) / 16, 0, 1)  # noqa: E731
    return pd.DataFrame({"휴가철": hill(from_peak), "휴가철 앞뒤": np.where(abs(from_peak) <= 16, from_peak / 16, 0),
                         "휴가 한가운데": ((from_peak >= -5) & (from_peak <= 7)) * 1., "지난주 휴가철": hill(from_peak - 7)}, index=index)


def wide_hints(index: pd.DatetimeIndex, wide: pd.DataFrame, near: pd.DataFrame | None = None, ahead: int = 1) -> pd.DataFrame:
    """시각마다의 WIDE. wide는 WIDE_COLUMNS가 있는 하루 한 줄의 표(날짜가 이어져 있어야 한다). near와 ahead는 hints()와 같다."""
    def parts(t, name):
        sun = t[[f"{name}_{h:02d}" for h in range(3, 21, 3)]].set_axis(range(3, 21, 3), axis=1)
        return *_steps(sun.assign(**{"0": sun[3] * 0, "21": sun[3] * 0}).rename(columns={"0": 0, "21": 21}).sort_index(axis=1)), sun[[9, 12]].mean(axis=1, skipna=False)
    step, smooth, noon = parts(wide, RICH)
    _, old, old_noon = (step, smooth, noon) if near is None else parts(near, RICH)
    past = lambda t, days: t.shift(days).reindex(wide.index)  # noqa: E731
    out = {"많은 곳 이은": smooth, "많은 곳 시각": step, "많은 곳 이은 - 어제": smooth - past(old, ahead), "많은 곳 이은 - 지난주": smooth - past(old, 7)}
    out = {k: _hourly(t, index) for k, t in out.items()} | {"많은 곳 하루 - 어제": (noon - past(old_noon, ahead)).reindex(index.normalize()).to_numpy()}
    return pd.DataFrame(out | {f"{n} 이은": _hourly(parts(wide, n)[1], index) for n in PARTS}, index=index).join(vacation(index))[WIDE]


def smart_hints(index: pd.DatetimeIndex, wide: pd.DataFrame) -> pd.DataFrame:
    """시각마다의 SMART. wide에는 SMART_COLUMNS가 있어야 한다."""
    return wide_hints(index, wide[SMART_COLUMNS].set_axis(WIDE_COLUMNS, axis=1)).drop(columns=VACATION).add_prefix("AI ")


def _shapes(gfs: pd.DataFrame) -> dict:
    """하루 한 줄의 예보에서 날짜 × 24시각의 표를 만든다."""
    three = lambda name: gfs[[f"{name}_{h:02d}" for h in HOURS]].set_axis(HOURS, axis=1)  # noqa: E731
    joined = lambda t: t.reindex(columns=range(24)).interpolate(axis=1).where(t.notna().all(axis=1))  # noqa: E731
    s = {h: gfs[f"햇빛_{h:02d}"] for h in (6, 9, 12, 15, 18, 21)}
    none = s[6] * 0
    # 여섯 시간 평균에서 앞 세 시간 몫을 빼 세 시간마다의 평균으로 푼다
    sun = pd.DataFrame({0: none, 3: s[6], 6: 2 * s[9] - s[6], 9: s[12], 12: 2 * s[15] - s[12], 15: s[18], 18: 2 * s[21] - s[18], 21: none}).clip(lower=0)
    step, smooth = _steps(sun)
    temp, dew = three("기온"), three("이슬점")
    wet = np.clip(np.exp(17.27 * dew / (237.7 + dew) - 17.27 * temp / (237.7 + temp)), 0, 1)  # 상대습도
    sultry = (1.8 * temp - .55 * (1 - wet) * (1.8 * temp - 26) + 32 - SULTRY).clip(lower=0)
    return {"step": step, "smooth": smooth, "noon": s[15], "dew": joined(dew), "dew_day": dew.mean(axis=1, skipna=False),
            "sultry": joined(sultry), "sultry_day": sultry.mean(axis=1, skipna=False)}


def hints(index: pd.DatetimeIndex, gfs: pd.DataFrame, x: pd.Series, near: pd.DataFrame | None = None, ahead: int = 1) -> pd.DataFrame:
    """시각마다의 HINTS. x는 수요, gfs는 fetch_gfs의 기온과 COLUMNS가 함께 있는 하루 한 줄의 표(날짜가 이어져 있어야 한다).
    며칠 뒤를 예측할 때는 near에 지난날의 하루 뒤 예보를 따로 주고, 「어제」 자리에는 ahead일 전을 쓴다."""
    day = index.normalize()
    daily = lambda s: s.reindex(day).to_numpy()  # noqa: E731
    hourly = lambda t: _hourly(t, index)  # noqa: E731
    now = _shapes(gfs)
    old = now if near is None else _shapes(near)
    past = lambda name, days: old[name].shift(days).reindex(gfs.index)  # noqa: E731
    by_day = x.groupby([x.index.normalize(), x.index.hour]).first().unstack().reindex(columns=range(24)).asfreq("D")
    night, evening = by_day[[21, 22, 23]].mean(axis=1, skipna=False), by_day[[18, 19, 20]].mean(axis=1, skipna=False)
    rise = night - night.shift(7)
    return pd.DataFrame({
        "햇빛 시각": hourly(now["step"]), "햇빛 이은": hourly(now["smooth"]), "햇빛 이은 - 어제": hourly(now["smooth"] - past("smooth", ahead)),
        "햇빛 이은 - 지난주": hourly(now["smooth"] - past("smooth", 7)), "햇빛 하루 - 어제": daily(now["noon"] - past("noon", ahead)),
        "이슬점": hourly(now["dew"]), "이슬점 하루": daily(now["dew_day"]),
        "이슬점 하루 - 지난주": daily(now["dew_day"] - past("dew_day", 7)),
        "불쾌 넘침": hourly(now["sultry"]), "불쾌 넘침 어제": daily(past("sultry_day", ahead)),
        "흐른 날": (day - pd.Timestamp("2022-01-01")).days / 365.25,
        "어제 밤 - 지난주 밤": daily(rise.shift(ahead)), "어제 밤 - 그제 밤": daily((night - night.shift(1)).shift(ahead)),
        "어제 저녁 - 지난주 저녁": daily((evening - evening.shift(7)).shift(ahead)), "어제 23시 - 22시": daily((by_day[23] - by_day[22]).shift(ahead)),
        # 지난주 같은 요일의 수요를 어젯밤만큼 올리거나 내린 것이 어제 같은 시각보다 얼마나 높은가
        "어제 밤 이음": hourly(by_day.shift(7).add(rise.shift(ahead), axis=0) - by_day.shift(ahead))}, index=index)[HINTS]


def load_table() -> pd.DataFrame:
    """neural.load_table()에 이 힌트를 더한 표(2022년부터). 연간 파일만 쓴다."""
    import neural
    t = neural.load_table()
    x = pd.concat([train.detect.to_series(train.detect.read_any(p)) for p in train.history("kpx")]).asfreq("h")
    gfs = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in train.history("gfs")]).asfreq("D")
    return t.join(hints(t.index, gfs.join(load()), x)).join(wide_hints(t.index, load_wide().asfreq("D"))).dropna(subset=HINTS + WIDE)


def _part(job):
    import learn_ways
    return learn_ways._demand_part(job)


def _near_part(job):
    import alike
    return alike.predict_days(*job)


def walk(edges=None) -> pd.DataFrame:
    """edges의 구간마다 그 앞 자료로 배워 예측한 것. 열: 예측(매일 쓰는 방법, 신경망과 alike.py를 시각마다 다르게 섞음) · 신경망 · 실제.
    닮은 날을 찾는 모델은 배우는 데 1초도 안 걸려 매일처럼 날마다 다시 배운다.
    범위(error_range.py)와 낮 고침(update_today.py)을 이것으로 정한다."""
    import os
    from concurrent.futures import ProcessPoolExecutor

    import learn_ways
    import neural
    edges = [pd.Timestamp(e) for e in edges or [*neural.EDGES[:-2], "2025-11-01"]]
    t = load_table()
    jobs = [(kind, t[t.index < a], t[(t.index >= a) & (t.index < b)]) for a, b in zip(edges, edges[1:]) for kind in learn_ways.WIDE_NETS]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        guess = pd.concat(pool.map(_part, jobs)).groupby(level=0).mean()
        days = guess.index.normalize().unique()
        near = pd.concat(pool.map(_near_part, [(t, days[i::8]) for i in range(8)])).reindex(guess.index)
    real = t["수요"].reindex(guess.index)
    return pd.DataFrame({"예측": learn_ways.walk_by_hour(guess, near.fillna(guess), real), "신경망": guess, "실제": real})


if __name__ == "__main__":
    fetch(*sys.argv[1:4])
