"""하루 중간에 남은 시간의 예측을 고친다: 지금까지 예측이 얼마나 빗나갔는지 보고 저녁까지를 다시 맞춘다.

자정에 낸 예측(live.py)은 그날 실제 값을 모른다. 낮까지 예측보다 5% 더 썼다면 저녁도 얼마쯤은 더 쓸 것이다.
「얼마쯤」을 지난 예측의 오차에서 배운다. 마지막 값이 h시일 때 남은 시각마다 선형 회귀 둘을 배워 평균한다.
- 하나는 힌트 셋만 본다: 마지막 시간의 오차율, 최근 세 시간의 평균, 오늘 지금까지의 평균
- 다른 하나는 오늘 시각마다의 오차율과 어제 낮 · 저녁 · 밤의 오차율을 본다. 당기는 세기는 하루씩 빼고 맞혀 보며 고른다
- 배운 자료: 모델이 배우지 않은 기간을 예측했을 때의 오차(매일 쓰는 방법, sun_hints.walk(), 2024-01 ~ 2025-10)
- 계수와 열에 아홉이 들어오는 폭은 update_today.csv에 있다. 자정 예측 파일은 고치지 않는다
- 폭은 오늘 지금까지와 어제 얼마나 빗나갔는지에 따라 넓히고 좁힌다(update_today_range.csv). 잘 맞고 있는 날은 좁고, 크게 흔들리는 날은 넓다

    python part4_forecast/update_today.py    # 검증 · 시험하고 계수를 다시 구함, 약 2분 반
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

FILE = Path(__file__).with_name("update_today.csv")
HINTS = ["마지막 시간", "최근 세 시간", "오늘 평균"]
RANGE = Path(__file__).with_name("update_today_range.csv")
SWAY = ["오늘의 흔들림", "오늘 빗나간 크기", "어제 빗나간 크기"]
HOLD = 100       # 폭을 정하는 무게를 0쪽으로 당기는 세기(error_range.py와 같음)
SHRINK = 0.05    # 계수를 0쪽으로 당기는 세기(릿지)
MIN_HOURS = 3    # 실제 값이 이만큼은 있어야 고친다
INSIDE = 0.9
HOURS = [f"{h}시" for h in range(24)]
YESTERDAY = {"어제 낮": slice(9, 15), "어제 저녁": slice(15, 20), "어제 밤": slice(20, 24)}
PULLS = np.logspace(0, 4, 13)


def hints(rate: pd.DataFrame) -> pd.DataFrame:
    """날 × 지난 시각의 오차율 표 → 힌트 셋. 빈 시각은 건너뛰고 평균 낸다."""
    filled = rate.ffill(axis=1)
    return pd.DataFrame({HINTS[0]: filled.iloc[:, -1], HINTS[1]: rate.iloc[:, -3:].mean(axis=1), HINTS[2]: rate.mean(axis=1)}).fillna(0)


def wide(rate: pd.DataFrame, before: pd.DataFrame | None) -> pd.DataFrame:
    """두 번째 회귀의 힌트. before는 날마다 그 전날 24시각의 오차율이고, 없으면 0으로 본다."""
    x = rate.ffill(axis=1).set_axis(HOURS[:rate.shape[1]], axis=1)
    old = {k: before.iloc[:, part].mean(axis=1).reindex(rate.index) if before is not None else 0. for k, part in YESTERDAY.items()}
    return x.assign(**old).fillna(0)


def day_before(rate: pd.DataFrame) -> pd.DataFrame:
    """날 × 24시각의 표를 하루 뒤로 옮긴 것."""
    return rate.reindex(rate.index - pd.Timedelta(days=1)).set_axis(rate.index)


def ridge(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """PULLS 가운데 하루씩 빼고 맞혀 본 오차가 가장 작은 세기로 구한 계수. x와 y는 평균이 0이어야 한다."""
    u, s, v = np.linalg.svd(x, full_matrices=False)
    best = None
    for pull in PULLS:
        keep = s ** 2 / (s ** 2 + pull)
        off = (y - (u * keep) @ (u.T @ y)) / (1 - (u ** 2) @ keep)[:, None]
        if best is None or (off ** 2).mean() < best[0]:
            best = (off ** 2).mean(), pull
    return v.T @ ((s / (s ** 2 + best[1]))[:, None] * (u.T @ y))


def fit(rate: pd.DataFrame, before: pd.DataFrame | None = None) -> pd.DataFrame:
    """날 × 24시각의 오차율 표에서 (마지막 시각, 고칠 시각)마다의 계수. 두 회귀를 평균한 것 하나로 합쳐 둔다."""
    rows = []
    for last in range(MIN_HOURS - 1, 23):
        now, y = rate.iloc[:, :last + 1], rate.iloc[:, last + 1:].to_numpy()
        x = hints(now)
        size = x.std()
        z = (x / size).to_numpy()
        few = np.linalg.solve(z.T @ z + SHRINK * len(z) * np.eye(3), z.T @ y) / size.to_numpy()[:, None]
        x = wide(now, before)
        mean, size = x.mean().to_numpy(), x.std().replace(0, 1).to_numpy()
        many = ridge((x.to_numpy() - mean) / size, y - y.mean(axis=0)) / size[:, None]
        start = y.mean(axis=0) - mean @ many
        rows.append(pd.DataFrame(np.vstack([start, few, many]).T / 2, columns=["더할 값", *HINTS, *x.columns]).assign(**{"마지막 시각": last, "시각": range(last + 1, 24)}))
    return pd.concat(rows).set_index(["마지막 시각", "시각"])[["더할 값", *HINTS, *YESTERDAY, *HOURS[:23]]].fillna(0)


def correction(rate: pd.DataFrame, coef: pd.DataFrame, before: pd.DataFrame | None = None) -> pd.DataFrame:
    """지난 시각의 오차율 표(날 × 0~마지막 시각) → 남은 시각에 더할 비율(날 × 시각)."""
    c = coef.loc[rate.columns[-1]]
    x = hints(rate).join(wide(rate, before))
    return pd.DataFrame(x.to_numpy() @ c[x.columns].to_numpy().T + c["더할 값"].to_numpy(), index=rate.index, columns=c.index)


def sway(rate: pd.DataFrame, before: pd.DataFrame | None) -> pd.DataFrame:
    """폭을 정하는 힌트 셋(로그). 어제를 모르면 빈 값."""
    old = np.log(before.abs().mean(axis=1) + 1e-3).reindex(rate.index) if before is not None else np.nan
    return pd.DataFrame({SWAY[0]: np.log(rate.diff(axis=1).abs().mean(axis=1) + 1e-4), SWAY[1]: np.log(rate.abs().mean(axis=1) + 1e-3), SWAY[2]: old}, index=rate.index)


def fit_sway(off: pd.DataFrame, width: np.ndarray, x: pd.DataFrame) -> pd.Series:
    """고친 뒤의 오차율(날 × 남은 시각)과 시각마다의 폭 → 그날의 폭을 몇 배로 할지 정하는 값 한 줄."""
    ratio = off / width
    y = np.log(ratio.clip(lower=.02).mean(axis=1))
    mid, sd = x.mean(), x.std()
    z = ((x - mid) / sd).fillna(0).to_numpy()
    weight = np.linalg.solve(z.T @ z + HOLD * np.eye(len(SWAY)), z.T @ (y - y.mean()).to_numpy())
    more = z @ weight
    row = {f"{k} {n}": v for k, a, b, c in zip(SWAY, mid, sd, weight) for n, v in (("가운데", a), ("흩어짐", b), ("무게", c))}
    return pd.Series({**row, "가장 작게": more.min(), "가장 크게": more.max(), "배수": np.quantile(ratio.to_numpy() / np.exp(more)[:, None], INSIDE)})


def times(x: pd.DataFrame, how: pd.Series) -> pd.Series:
    """힌트 → 그날의 폭을 몇 배로 할지."""
    more = sum(((x[k] - how[f"{k} 가운데"]) / how[f"{k} 흩어짐"]).fillna(0) * how[f"{k} 무게"] for k in SWAY)
    return how["배수"] * np.exp(more.clip(how["가장 작게"], how["가장 크게"]))


def load() -> pd.DataFrame:
    """계수와 시각마다의 폭에, 그날의 폭을 정하는 값(마지막 시각마다 한 줄)을 붙인 표."""
    return pd.read_csv(FILE, index_col=["마지막 시각", "시각"]).join(pd.read_csv(RANGE, index_col="마지막 시각"))


def update(guess: pd.Series, real: pd.Series, coef: pd.DataFrame, yesterday: pd.Series | None = None) -> pd.DataFrame:
    """guess: 그날 24시간 예측, real: 실제(없는 시각은 빈 값), yesterday: 어제의 24시간 예측(없으면 어제 오차를 0으로 봄). 남은 시각의 고친 예측과 범위. 못 고치면 빈 표."""
    before = None if yesterday is None else (real.reindex(yesterday.index) / yesterday - 1).to_frame().T.set_axis(yesterday.index.hour, axis=1).reindex(columns=range(24))
    real = real.reindex(guess.index)
    empty = pd.DataFrame(columns=["예측", "범위 아래", "범위 위"], dtype=float)
    if real.notna().sum() < MIN_HOURS or real.last_valid_index().hour == 23:
        return empty
    last = real.last_valid_index().hour
    rate = (real / guess - 1).to_frame().T.set_axis(range(24), axis=1).iloc[:, :last + 1]
    if last < MIN_HOURS - 1:
        return empty
    before = None if before is None else before.set_axis(rate.index)
    add = correction(rate, coef, before).iloc[0]
    rest = guess[guess.index.hour > last]
    new = rest * (1 + add.to_numpy())
    width = coef.loc[last, "폭(%)"].to_numpy() / 100 * times(sway(rate, before), coef.loc[last].iloc[0]).iloc[0]
    return pd.DataFrame({"예측": new, "범위 아래": new * (1 - width), "범위 위": new * (1 + width)})


def errors(guess: pd.DataFrame, rate: pd.DataFrame, coef: pd.DataFrame, last: int, before: pd.DataFrame | None = None) -> tuple:
    """마지막 시각이 last일 때 남은 시각의 오차(MW): 그대로 둔 예측과 고친 예측."""
    rest = guess.iloc[:, last + 1:]
    real = rest * (1 + rate.iloc[:, last + 1:])
    return (rest - real).abs(), (rest * (1 + correction(rate.iloc[:, :last + 1], coef, before)) - real).abs()


def main():
    sys.path.insert(0, str(Path(__file__).parent))
    import error_range
    import sun_hints
    import train
    t = pd.concat([sun_hints.walk(), sun_hints.walk(error_range.TEST)])
    g = t["예측"]
    by_day = lambda s: s.groupby([s.index.normalize(), s.index.hour]).first().unstack()  # noqa: E731
    guess, rate = by_day(g), by_day(t["실제"] / g - 1)
    full = rate.notna().all(axis=1)
    guess, rate = guess[full], rate[full]
    day, before = rate.index, day_before(rate)

    folds = [("2025-01-01", "2025-07-01"), ("2025-07-01", "2025-11-01"), ("2026-01-01", "2026-08-29")]
    print("남은 시각의 평균 절대 오차(MW): 그대로 → 고침")
    for a, b in folds:
        part = (day >= a) & (day < b)
        coef = fit(rate[day < a], before[day < a])
        name = "확인 기간" if a == folds[-1][0] else "검증"
        print(f"\n{name} {a} ~ {b} 앞({part.sum()}일)")
        for last in (5, 8, 11, 14, 17, 20):
            old, new = (e.mean(axis=1) for e in errors(guess[part], rate[part], coef, last, before[part]))
            lo, hi = train.gain_range((old - new).to_numpy())
            print(f"  {last + 1:2}시에 고침: {old.mean():5,.0f} → {new.mean():5,.0f}  줄어듦 95% {lo:,.0f} ~ {hi:,.0f}, 나아진 날 {(new < old).mean():.0%}")

    known = day < "2025-11-01"
    coef = fit(rate[known], before[known])
    # 폭은 분기 하나를 빼고 배운 계수로 그 분기를 고쳤을 때의 오차율에서 구한다
    quarter = day[known].to_period("Q")
    left_out = {q: fit(rate[known][quarter != q], before[known][quarter != q]) for q in quarter.unique()}
    late = day >= folds[-1][0]
    points = lambda off, width: ((2 * width + 2 / (1 - INSIDE) * (off - width).clip(lower=0)).mean(axis=1) * 100)  # noqa: E731
    rows, got = {}, []
    for last in range(MIN_HOURS - 1, 23):
        miss = lambda part, c: ((1 + rate[part].iloc[:, last + 1:]) / (1 + correction(rate[part].iloc[:, :last + 1], c, before[part])) - 1).abs()  # noqa: E731, B023
        off = pd.concat([miss(known & (day.to_period("Q") == q), c) for q, c in left_out.items()])
        x = sway(rate.iloc[:, :last + 1], before)
        width = off.quantile(INSIDE).to_numpy()
        coef.loc[last, "폭(%)"] = width * 100
        rows[last] = fit_sway(off, width, x[known])
        pairs = {"검증(뺀 분기로 잼)": [(off[quarter != q], off[quarter == q]) for q in left_out], "확인 기간": [(off, miss(late, coef))]}
        for name, both in pairs.items():
            for a, b in both:
                plain = a.quantile(INSIDE).to_numpy()
                w = np.outer(times(x.loc[b.index], fit_sway(a, plain, x.loc[a.index])), plain)
                got.append(pd.DataFrame({"기간": name, "마지막 시각": last, "한 폭": points(b, np.tile(plain, (len(b), 1))), "그날 폭": points(b, w),
                                         "한 폭에 든": (b <= plain).mean(axis=1), "그날 폭에 든": (b <= w).mean(axis=1)}))
    got = pd.concat(got)
    print("\n범위의 점수(%, 작을수록 좋음)와 범위 안에 든 비율: 시각마다 한 폭 → 그날 사정에 맞춘 폭")
    for (name, last), g in got[got["마지막 시각"].isin((5, 8, 11, 14, 17, 20))].groupby(["기간", "마지막 시각"], sort=False):
        lo, hi = train.gain_range((g["한 폭"] - g["그날 폭"]).to_numpy())
        print(f"  {name} {last + 1:2}시: {g['한 폭'].mean():.2f} → {g['그날 폭'].mean():.2f}(줄어듦 95% {lo:.2f} ~ {hi:.2f}), 든 비율 {g['한 폭에 든'].mean():.1%} → {g['그날 폭에 든'].mean():.1%}")
    print(got.groupby("기간")[["한 폭", "그날 폭", "한 폭에 든", "그날 폭에 든"]].mean().round(3).to_string())
    pd.DataFrame(rows).T.round(4).to_csv(RANGE, index_label="마지막 시각", encoding="utf-8")
    coef.round(4).to_csv(FILE, encoding="utf-8")
    print(f"저장: {FILE.name}({len(coef)}줄)")


if __name__ == "__main__":
    main()
