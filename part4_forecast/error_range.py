"""예측이 빗나갈 수 있는 범위를 정한다: 지난 예측 열에 아홉이 들어온 폭.

모델이 배우지 않은 기간을 예측했을 때(매일 쓰는 방법, sun_hints.walk(), 2024-01 ~ 2025-10)의 오차율을 모아, 시각마다 열에 아홉이
들어오는 폭(%)을 구한다. 공휴일은 날이 적어 시각을 나누지 않고 한 폭을 쓴다. live.py가 error_range.csv를 읽어
예측에 곱한다.

폭을 정한 날로 폭을 재면 후하게 나온다. 그래서 분기 하나를 빼고 나머지로 폭을 정한 뒤 뺀 분기로 재기를 되풀이한다.

    python part4_forecast/error_range.py    # 폭을 다시 구하고 맞는지 잼, 약 2분 반
"""

from pathlib import Path

import pandas as pd

import holiday_hints

FILE = Path(__file__).with_name("error_range.csv")
INSIDE = 0.9
TEST = ["2026-01-01", "2026-04-01", "2026-07-01", "2026-08-29"]
HOLIDAY = "공휴일"


def is_holiday(index: pd.DatetimeIndex) -> pd.Series:
    day = index.normalize()
    kind = holiday_hints.day_table(day.unique())["휴일 종류"].reindex(day)
    return pd.Series(((kind > 0) & (kind < 5)).to_numpy(), index=index)


def fit(rate: pd.Series) -> pd.Series:
    """오차율(예측 대비, 0~1) → 시각 0~23과 「공휴일」의 폭."""
    off = is_holiday(rate.index)
    normal = rate[~off]
    width = normal.groupby(normal.index.hour).quantile(INSIDE)
    width.index = width.index.astype(str)
    width[HOLIDAY] = rate[off].quantile(INSIDE)
    return width


def spread(index: pd.DatetimeIndex, width: pd.Series) -> pd.Series:
    """시각마다 쓸 폭."""
    by_hour = pd.Series(index.hour.astype(str).map(width), index=index, dtype=float)
    return by_hour.mask(is_holiday(index), width[HOLIDAY])


def load() -> pd.Series:
    return pd.read_csv(FILE, index_col="시각", dtype={"시각": str})["폭(%)"] / 100


def main():
    import sun_hints
    known, test = ((g["실제"] - g["예측"]).abs().div(g["예측"]).dropna() for g in (sun_hints.walk(), sun_hints.walk(TEST)))

    quarter = known.index.to_period("Q")
    inside = pd.concat([known[quarter == q] <= spread(known.index[quarter == q], fit(known[quarter != q]))
                        for q in quarter.unique()]).sort_index()
    width = fit(known)
    inside_test = test <= spread(test.index, width)
    for name, i in (("검증(뺀 분기로 잼)", inside), ("확인 기간 2026-01 ~ 08(여러 번 봄)", inside_test)):
        off = is_holiday(i.index)
        print(f"{name}: 범위 안에 든 시간 {i.mean():.1%}, 공휴일만 {i[off].mean():.1%}({off.sum() // 24}일)")
    (width * 100).round(2).rename("폭(%)").to_csv(FILE, index_label="시각", encoding="utf-8")
    print(f"폭: 보통 날 {width.drop(HOLIDAY).min():.1%} ~ {width.drop(HOLIDAY).max():.1%}, 공휴일 {width[HOLIDAY]:.1%} → {FILE.name}")


if __name__ == "__main__":
    main()
