"""수요 예측에 더하는 힌트: 세 시간마다의 햇빛, 습도, 자료가 시작된 뒤 흐른 날. learn_ways.py의 새 방법만 쓴다.

지붕 태양광이 만든 전기는 전력거래소의 수요에 잡히지 않는다. 그래서 햇빛이 센 시각일수록 수요가 줄고, 해마다 태양광이 늘어
그 폭도 커진다. 9~15시 햇빛 평균 하나로는 오전과 오후에 구름이 다르게 끼는 날을 구별하지 못해, 세 시간마다의 햇빛을 준다.
습도는 여름에 냉방을 더 쓰게 한다.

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
         "이슬점", "이슬점 하루", "이슬점 하루 - 지난주", "불쾌 넘침", "불쾌 넘침 어제", "흐른 날"]
SULTRY = 68  # 불쾌지수가 이보다 높은 만큼을 냉방 힌트로 준다
HOURS = range(0, 24, 3)


def one_day(day) -> dict:
    import eccodes
    import fetch_gfs
    row = {"날짜": f"{day:%Y-%m-%d}"}
    try:
        for hour in DEW.keys() | SUN.keys():
            url = fetch_gfs.URL.format(d=day - pd.Timedelta(days=1), h=hour)
            lines = fetch_gfs.get(url + ".idx").decode().splitlines()
            for key, names, less in ((":DPT:2 m above ground:", DEW, 273.15), (":DSWRF:surface:", SUN, 0)):
                if hour in names:
                    i = next(i for i, line in enumerate(lines) if key in line)
                    end = int(lines[i + 1].split(":")[1]) - 1 if i + 1 < len(lines) else ""
                    row[names[hour]] = round(fetch_gfs.city_mean(fetch_gfs.get(url, int(lines[i].split(":")[1]), end)) - less, 2)
    except (OSError, StopIteration, eccodes.CodesInternalError) as e:
        print(f"{day:%Y-%m-%d} 건너뜀: {e!r}", file=sys.stderr)
        return {}
    return row


def fetch(first, last, path) -> None:
    import fetch_gfs
    fetch_gfs.main(first, last, path, one_day, COLUMNS)


def load(new: Path | None = None) -> pd.DataFrame:
    """해마다 나눠 둔 것과 그동안 받은 것(new)을 이은 표."""
    files = train.history("gfs_more") + ([new] if new is not None and Path(new).exists() else [])
    t = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in files])
    return t[~t.index.duplicated(keep="last")].sort_index()


def hints(index: pd.DatetimeIndex, gfs: pd.DataFrame) -> pd.DataFrame:
    """시각마다의 HINTS. gfs는 fetch_gfs의 기온과 COLUMNS가 함께 있는 하루 한 줄의 표(날짜가 이어져 있어야 한다)."""
    day = index.normalize()
    daily = lambda s: s.reindex(day).to_numpy()  # noqa: E731

    def hourly(t):  # 날짜 × 24시각 → index 순서의 값
        row = t.index.get_indexer(day)
        return np.where(row >= 0, t.to_numpy()[row, index.hour], np.nan)

    three = lambda name: gfs[[f"{name}_{h:02d}" for h in HOURS]].set_axis(HOURS, axis=1)  # noqa: E731
    joined = lambda t: t.reindex(columns=range(24)).interpolate(axis=1).where(t.notna().all(axis=1))  # noqa: E731
    s = {h: gfs[f"햇빛_{h:02d}"] for h in (6, 9, 12, 15, 18, 21)}
    none = s[6] * 0
    # 여섯 시간 평균에서 앞 세 시간 몫을 빼 세 시간마다의 평균으로 푼다
    sun = pd.DataFrame({0: none, 3: s[6], 6: 2 * s[9] - s[6], 9: s[12], 12: 2 * s[15] - s[12], 15: s[18], 18: 2 * s[21] - s[18], 21: none}).clip(lower=0)
    step = sun.reindex(columns=range(24)).ffill(axis=1)
    smooth = pd.DataFrame({h: step[[max(h - 1, 0), h, min(h + 1, 23)]].mean(axis=1, skipna=False) for h in range(24)})
    temp, dew = three("기온"), three("이슬점")
    wet = np.clip(np.exp(17.27 * dew / (237.7 + dew) - 17.27 * temp / (237.7 + temp)), 0, 1)  # 상대습도
    sultry = (1.8 * temp - .55 * (1 - wet) * (1.8 * temp - 26) + 32 - SULTRY).clip(lower=0)
    return pd.DataFrame({
        "햇빛 시각": hourly(step), "햇빛 이은": hourly(smooth), "햇빛 이은 - 어제": hourly(smooth - smooth.shift(1)),
        "햇빛 이은 - 지난주": hourly(smooth - smooth.shift(7)), "햇빛 하루 - 어제": daily(s[15] - s[15].shift(1)),
        "이슬점": hourly(joined(dew)), "이슬점 하루": daily(dew.mean(axis=1, skipna=False)),
        "이슬점 하루 - 지난주": daily((dew - dew.shift(7)).mean(axis=1, skipna=False)),
        "불쾌 넘침": hourly(joined(sultry)), "불쾌 넘침 어제": daily(sultry.mean(axis=1, skipna=False).shift(1)),
        "흐른 날": (day - pd.Timestamp("2022-01-01")).days / 365.25}, index=index)[HINTS]


def load_table() -> pd.DataFrame:
    """neural.load_table()에 이 힌트를 더한 표(2022년부터). 연간 파일만 쓴다."""
    import neural
    t = neural.load_table()
    gfs = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in train.history("gfs")]).asfreq("D")
    return t.join(hints(t.index, gfs.join(load()))).dropna(subset=HINTS)


def _part(job):
    import learn_ways
    return learn_ways._demand_part(job)


def walk(edges=None) -> pd.DataFrame:
    """edges의 구간마다 그 앞 자료로 배워 예측하고 최근 오차만큼 고친 것(매일 쓰는 방법과 같음). 열: 예측 · 실제.
    범위(error_range.py)와 낮 고침(update_today.py)을 이것으로 정한다."""
    import os
    from concurrent.futures import ProcessPoolExecutor

    import learn_ways
    import neural
    edges = [pd.Timestamp(e) for e in edges or [*neural.EDGES[:-2], "2025-11-01"]]
    t = load_table()
    jobs = [(kind, t[t.index < a], t[(t.index >= a) & (t.index < b)]) for a, b in zip(edges, edges[1:]) for kind in learn_ways.SUN_NETS]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        guess = pd.concat(pool.map(_part, jobs)).groupby(level=0).mean()
    real = t["수요"].reindex(guess.index)
    day = guess.index.normalize()
    missed = (real.groupby(day).sum() / guess.groupby(day).sum() - 1).to_frame("하루")
    more = {d: 1 + learn_ways.level(missed[missed.index < d].tail(60)) for d in missed.index}
    return pd.DataFrame({"예측": guess * day.map(more), "실제": real})


if __name__ == "__main__":
    fetch(*sys.argv[1:4])
