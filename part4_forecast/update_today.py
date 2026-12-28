"""하루 중간에 남은 시간의 예측을 고친다: 지금까지 예측이 얼마나 빗나갔는지 보고 저녁까지를 다시 맞춘다.

자정에 낸 예측(live.py)은 그날 실제 값을 모른다. 낮까지 예측보다 5% 더 썼다면 저녁도 얼마쯤은 더 쓸 것이다.
「얼마쯤」을 지난 예측의 오차에서 배운다. 마지막 값이 h시일 때 남은 시각마다 선형 회귀 하나씩을 쓴다.
- 힌트 셋: 마지막 시간의 오차율, 최근 세 시간의 평균, 오늘 지금까지의 평균
- 배운 자료: 모델이 배우지 않은 기간을 예측했을 때의 오차(매일 쓰는 방법, sun_hints.walk(), 2024-01 ~ 2025-10)
- 계수와 열에 아홉이 들어오는 폭은 update_today.csv에 있다. 자정 예측 파일은 고치지 않는다

    python part4_forecast/update_today.py    # 검증 · 시험하고 계수를 다시 구함, 약 2분 반
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

FILE = Path(__file__).with_name("update_today.csv")
HINTS = ["마지막 시간", "최근 세 시간", "오늘 평균"]
SHRINK = 0.05    # 계수를 0쪽으로 당기는 세기(릿지)
MIN_HOURS = 3    # 실제 값이 이만큼은 있어야 고친다
INSIDE = 0.9


def hints(rate: pd.DataFrame) -> pd.DataFrame:
    """날 × 지난 시각의 오차율 표 → 힌트 셋. 빈 시각은 건너뛰고 평균 낸다."""
    filled = rate.ffill(axis=1)
    return pd.DataFrame({HINTS[0]: filled.iloc[:, -1], HINTS[1]: rate.iloc[:, -3:].mean(axis=1), HINTS[2]: rate.mean(axis=1)}).fillna(0)


def fit(rate: pd.DataFrame) -> pd.DataFrame:
    """날 × 24시각의 오차율 표에서 (마지막 시각, 고칠 시각)마다의 계수."""
    rows = []
    for last in range(MIN_HOURS - 1, 23):
        x = hints(rate.iloc[:, :last + 1])
        size = x.std()
        z = (x / size).to_numpy()
        w = np.linalg.solve(z.T @ z + SHRINK * len(z) * np.eye(3), z.T @ rate.iloc[:, last + 1:].to_numpy())
        for i, h in enumerate(range(last + 1, 24)):
            rows.append([last, h, *(w[:, i] / size.to_numpy())])
    return pd.DataFrame(rows, columns=["마지막 시각", "시각", *HINTS]).set_index(["마지막 시각", "시각"])


def correction(rate: pd.DataFrame, coef: pd.DataFrame) -> pd.DataFrame:
    """지난 시각의 오차율 표(날 × 0~마지막 시각) → 남은 시각에 더할 비율(날 × 시각)."""
    c = coef.loc[rate.columns[-1]]
    return pd.DataFrame(hints(rate).to_numpy() @ c[HINTS].to_numpy().T, index=rate.index, columns=c.index)


def load() -> pd.DataFrame:
    return pd.read_csv(FILE, index_col=["마지막 시각", "시각"])


def update(guess: pd.Series, real: pd.Series, coef: pd.DataFrame) -> pd.DataFrame:
    """guess: 그날 24시간 예측, real: 그날 실제(없는 시각은 빈 값). 남은 시각의 고친 예측과 범위. 못 고치면 빈 표."""
    real = real.reindex(guess.index)
    empty = pd.DataFrame(columns=["예측", "범위 아래", "범위 위"], dtype=float)
    if real.notna().sum() < MIN_HOURS or real.last_valid_index().hour == 23:
        return empty
    last = real.last_valid_index().hour
    rate = (real / guess - 1).to_frame().T.set_axis(range(24), axis=1).iloc[:, :last + 1]
    if last < MIN_HOURS - 1:
        return empty
    add = correction(rate, coef).iloc[0]
    rest = guess[guess.index.hour > last]
    new = rest * (1 + add.to_numpy())
    width = coef.loc[last, "폭(%)"].to_numpy() / 100
    return pd.DataFrame({"예측": new, "범위 아래": new * (1 - width), "범위 위": new * (1 + width)})


def errors(guess: pd.DataFrame, rate: pd.DataFrame, coef: pd.DataFrame, last: int) -> tuple:
    """마지막 시각이 last일 때 남은 시각의 오차(MW): 그대로 둔 예측과 고친 예측."""
    rest = guess.iloc[:, last + 1:]
    real = rest * (1 + rate.iloc[:, last + 1:])
    return (rest - real).abs(), (rest * (1 + correction(rate.iloc[:, :last + 1], coef)) - real).abs()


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
    day = rate.index

    folds = [("2025-01-01", "2025-07-01"), ("2025-07-01", "2025-11-01"), ("2026-01-01", "2026-08-29")]
    print("남은 시각의 평균 절대 오차(MW): 그대로 → 고침")
    for a, b in folds:
        part = (day >= a) & (day < b)
        coef = fit(rate[day < a])
        name = "시험" if a == folds[-1][0] else "검증"
        print(f"\n{name} {a} ~ {b} 앞({part.sum()}일)")
        for last in (5, 8, 11, 14, 17, 20):
            old, new = (e.mean(axis=1) for e in errors(guess[part], rate[part], coef, last))
            lo, hi = train.gain_range((old - new).to_numpy())
            print(f"  {last + 1:2}시에 고침: {old.mean():5,.0f} → {new.mean():5,.0f}  줄어듦 95% {lo:,.0f} ~ {hi:,.0f}, 나아진 날 {(new < old).mean():.0%}")

    known = day < "2025-11-01"
    coef = fit(rate[known])
    # 폭은 분기 하나를 빼고 배운 계수로 그 분기를 고쳤을 때의 오차율에서 구한다
    quarter = day[known].to_period("Q")
    left_out = {q: fit(rate[known][quarter != q]) for q in quarter.unique()}
    inside = []
    for last in range(MIN_HOURS - 1, 23):
        off = []
        for q, c in left_out.items():
            r = rate[known][quarter == q]
            add = correction(r.iloc[:, :last + 1], c)
            off.append(((1 + r.iloc[:, last + 1:]) / (1 + add) - 1).abs())
        coef.loc[last, "폭(%)"] = (pd.concat(off).quantile(INSIDE) * 100).to_numpy()
        test = rate[day >= folds[-1][0]]
        e = ((1 + test.iloc[:, last + 1:]) / (1 + correction(test.iloc[:, :last + 1], coef)) - 1).abs()
        inside.append((e <= coef.loc[last, "폭(%)"] / 100).to_numpy().mean())
    print(f"\n시험 기간에 범위 안에 든 비율: 평균 {np.mean(inside):.1%}")
    coef.round(4).to_csv(FILE, encoding="utf-8")
    print(f"저장: {FILE.name}({len(coef)}줄)")


if __name__ == "__main__":
    main()
