"""그맘때의 지점별 기온과 비. 지난 해들의 하루 날씨에 매끈한 곡선을 맞춰 analyst/ask/usual.csv에 둔다. 「평년보다 추워?」의 답(analyst/ask/usual.py)이 읽는다.

기상청 평년값(서른 해의 평균)이 아니다. data 브랜치 history/에 있는 해(days_<해>.csv.gz와 asos_<해>_*.csv.gz) 가운데 다 끝난 해만 쓰고, 열 해가 넘으면 최근 열 해만 쓴다.
기온은 한 해에 세 번까지 오르내리는 곡선, 비의 양은 장마를 담게 여섯 번까지 오르내리는 곡선이다.

    python -m part4_forecast.usual_days store          # 새해가 되거나 지난 해를 더 받으면 다시 돌린다
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analyst import store
from analyst.ask import past, usual

WET = .1  # 이만큼(mm) 넘게 온 날을 비나 눈이 온 날로 센다
MOST = 10
ENOUGH = 3 * 365  # 관측이 세 해가 안 되는 지점은 뺀다


def load(root):
    """(날짜, 지점 번호) → 평균 · 최저 · 최고 · 강수. 2023년까지는 줄여 둔 하루 값, 그 뒤는 시간 자료를 모은 것과 매일 모은 것."""
    old = [pd.read_csv(f, parse_dates=["날짜"], dtype={"지점": str}).set_index(["날짜", "지점"])[["평균", "최저", "최고", "강수"]] for f in sorted((Path(root) / "history").glob("days_*.csv.gz"))]
    new = past.load(root).rename(columns={"기온": "평균"})[["평균", "최저", "최고", "강수"]].rename_axis(["날짜", "지점"])
    late = store.load_spots(root).rename(columns={"기온": "평균"})[["평균", "최저", "최고", "강수"]].rename_axis(["날짜", "지점"])
    return pd.concat([*old, new, late[~late.index.isin(new.index)]]).sort_index()


def full_years(t):
    """다 끝난 해들. 하루 평균기온이 있는 날이 360일을 넘어야 한다. 12월 31일이 아직 없는 해는 견주는 쪽이므로 뺀다."""
    days = t["평균"].dropna().index.get_level_values(0).unique()
    n = pd.Series(1, days).groupby(days.year).sum()
    return sorted(y for y in n[n > 360].index if days.max() >= pd.Timestamp(y, 12, 31))[-MOST:]


def fit(t):
    years = full_years(t)
    t = t[t.index.get_level_values(0).year.isin(years)]
    names = pd.read_csv(Path(past.__file__).parents[1] / "sources" / "asos_stations.csv", dtype=str).set_index("stnId")["stnNm"]
    t = t.assign(비=(t["강수"] >= WET).astype(float).where(t["강수"].notna()))
    rows = []
    for stn, d in t.groupby(level=1):
        d = d.droplevel(1)
        if d["평균"].count() < ENOUGH:
            print(f"뺌: {names[stn]} 관측 {d['평균'].count()}일")
            continue
        for k in usual.KEYS:
            y = d[k].dropna()
            w = np.linalg.lstsq(usual.curve(y.index, usual.WAVES.get(k, 3)), y.to_numpy(), rcond=None)[0]
            rows.append([names[stn], k, years[0], years[-1], *np.round(w, 4 if k == "비" else 3)])
    out = pd.DataFrame(rows)
    return out.set_axis(["지점", "값", "첫해", "끝해", *(f"c{i}" for i in range(out.shape[1] - 4))], axis=1)


def months(t):
    """지점 · 달마다 해들의 평균기온과 강수량. 「다음 달 추울까?」의 답(analyst/ask/months.py)이 읽는다. 스무닷새가 안 되는 달은 비워 둔다."""
    from analyst.ask.months import KEYS
    years = full_years(t)
    t = t[t.index.get_level_values(0).year.isin(years)]
    names = pd.read_csv(Path(past.__file__).parents[1] / "sources" / "asos_stations.csv", dtype=str).set_index("stnId")["stnNm"]
    at = t.index.get_level_values(0)
    g = t[t["평균"].notna()].groupby([t[t["평균"].notna()].index.get_level_values(1).map(names), at[t["평균"].notna()].month, at[t["평균"].notna()].year])
    full = g["평균"].count() >= 25
    out = pd.concat({KEYS[0]: g["평균"].mean()[full].round(1), KEYS[1]: g["강수"].sum()[full].round(0)}, names=["값", "지점", "달", "해"]).unstack()
    return out[out.notna().sum(axis=1) >= 3]


def main(root):
    from analyst.ask.months import FILE
    t = load(root)
    out = fit(t)
    out.to_csv(usual.FILE, index=False, encoding="utf-8")
    months(t).to_csv(FILE, encoding="utf-8", float_format="%g")
    print(f"{out['첫해'][0]}~{out['끝해'][0]}년, 지점 {out['지점'].nunique()}곳")


if __name__ == "__main__":
    main(sys.argv[1])
