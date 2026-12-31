"""예측이 빗나갈 수 있는 범위를 정한다: 지난 예측 열에 아홉이 들어온 폭.

모델이 배우지 않은 기간을 예측했을 때(매일 쓰는 방법, sun_hints.walk(), 2024-01 ~ 2025-10)의 오차율을 모아, 시각마다 열에 아홉이
들어오는 폭(%)을 구한다. 공휴일은 날이 적어 시각을 나누지 않고 한 폭을 쓴다. live.py가 error_range.csv를 읽어
예측에 곱한다.

2027-01-02 예측부터는 시각마다의 폭을 그날 사정에 맞게 늘리고 줄인다. 쉬는 날, 햇빛, 기온, 어제와의 차이 등(day_hints)에서 그날이 보통 날보다
얼마나 더 빗나갈지를 일차식으로 배운다(error_range_days.csv). 햇빛 힌트가 없는 날에는 시각마다의 폭만 쓴다.

폭을 정한 날로 폭을 재면 후하게 나온다. 그래서 분기 하나를 빼고 나머지로 폭을 정한 뒤 뺀 분기로 재기를 되풀이한다.

    python part4_forecast/error_range.py    # 폭을 다시 구하고 맞는지 잼, 약 3분
"""

from pathlib import Path

import numpy as np
import pandas as pd

import holiday_hints

FILE = Path(__file__).with_name("error_range.csv")
DAYS = Path(__file__).with_name("error_range_days.csv")
INSIDE = 0.9
TEST = ["2026-01-01", "2026-04-01", "2026-07-01", "2026-08-29"]
HOLIDAY = "공휴일"
NEEDS = ["어제 공휴일", "이어 쉰 날수", "명절까지 날수", "예보 기온 - 지난주 예보", "햇빛 하루 - 어제", "햇빛 이은", "예보 하루 평균 기온"]
HOLD = 100  # 무게를 0 쪽으로 당기는 세기(고른 기간의 교차 검증으로 정함)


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


def day_hints(t: pd.DataFrame) -> pd.DataFrame:
    """수요 예측의 힌트 표(NEEDS가 있어야 함) → 날마다 한 줄의 힌트."""
    day = t.index.normalize()
    d = t[NEEDS].astype(float).groupby(day)
    mean, warm = d.mean(), d["예보 하루 평균 기온"].mean()
    days = mean.index
    return pd.DataFrame({"공휴일": is_holiday(days).astype(float), "토요일": days.dayofweek == 5, "일요일": days.dayofweek == 6, "어제 공휴일": mean["어제 공휴일"],
                         "이어 쉰 날수": mean["이어 쉰 날수"].clip(0, 4), "명절 가까이": mean["명절까지 날수"].abs() <= 5,
                         "기온이 달라진 폭": t["예보 기온 - 지난주 예보"].abs().groupby(day).mean(), "햇빛이 달라진 폭": t["햇빛 하루 - 어제"].abs().groupby(day).mean(),
                         "햇빛": mean["햇빛 이은"], "기온": warm, "덥거나 추운 정도": (warm - 15) ** 2}, index=days).astype(float)


def fit_days(rate: pd.Series, table: pd.DataFrame) -> pd.DataFrame:
    """그날의 폭을 정하는 무게. 줄: 힌트마다 가운데 · 흩어짐 · 무게, 그리고 「배수」(보통 날 · 공휴일)와 「끝」(가장 작은 · 큰 값)."""
    x, off, width = day_hints(table.loc[rate.index]), is_holiday(rate.index), fit(rate)
    base = pd.Series(rate.index.hour.astype(str).map(width), rate.index, dtype=float)
    y = np.log((rate / base).clip(lower=.02).groupby(rate.index.normalize()).mean()).reindex(x.index)
    mid, sd = x.mean(), x.std(ddof=0)
    z = ((x - mid) / sd).to_numpy()
    weight = np.linalg.solve(z.T @ z + HOLD * np.eye(z.shape[1]), z.T @ (y - y.mean()))
    more = pd.Series(z @ weight, x.index)
    ratio = rate / base / np.exp(more.reindex(rate.index.normalize()).to_numpy())
    out = pd.DataFrame({"가운데": mid, "흩어짐": sd, "무게": weight})
    out.loc["배수"] = [ratio[~off].quantile(INSIDE), ratio[off].quantile(INSIDE), 0]
    out.loc["끝"] = [more.min(), more.max(), 0]
    return out


def spread_days(table: pd.DataFrame, width: pd.Series, days: pd.DataFrame) -> pd.Series:
    """그날 사정에 맞춘 시각마다의 폭. 힌트가 없거나 비면 시각마다의 폭 그대로."""
    plain = spread(table.index, width)
    if not set(NEEDS) <= set(table) or table[NEEDS].isna().any(axis=None):
        return plain
    x, how = day_hints(table), days.drop(["배수", "끝"])
    more = (((x - how["가운데"]) / how["흩어짐"]) @ how["무게"]).clip(*days.loc["끝"].iloc[:2])
    base = table.index.hour.astype(str).map(width).to_numpy(float) * np.exp(more.reindex(table.index.normalize()).to_numpy())
    return pd.Series(base * np.where(is_holiday(table.index), days.loc["배수", "흩어짐"], days.loc["배수", "가운데"]), table.index)


def load_days() -> pd.DataFrame:
    return pd.read_csv(DAYS, index_col="힌트")


def load() -> pd.Series:
    return pd.read_csv(FILE, index_col="시각", dtype={"시각": str})["폭(%)"] / 100


def points(rate: pd.Series, width: pd.Series) -> pd.Series:
    """날마다의 점수(%, 작을수록 좋음): 범위의 폭에, 벗어난 만큼의 20배를 더한 것."""
    return (2 * width + 2 / (1 - INSIDE) * (rate - width).clip(lower=0)).groupby(rate.index.normalize()).mean() * 100


def main():
    import sun_hints
    import train
    table = sun_hints.load_table()
    known, test = ((g["실제"] - g["예측"]).abs().div(g["예측"]).dropna() for g in (sun_hints.walk(), sun_hints.walk(TEST)))
    quarter = known.index.to_period("Q")
    parts = [(known[quarter != q], known[quarter == q]) for q in quarter.unique()]
    for name, pairs in (("검증(뺀 분기로 잼)", parts), ("확인 기간 2026-01 ~ 08(여러 번 봄)", [(known, test)])):
        rate = pd.concat([b for _, b in pairs])
        off, got = is_holiday(rate.index), {}
        for way, wide in (("시각마다", lambda a, b: spread(b.index, fit(a))), ("그날 사정까지", lambda a, b: spread_days(table.loc[b.index], fit(a), fit_days(a, table)))):
            w = pd.concat([wide(a, b) for a, b in pairs])
            got[way] = points(rate, w)
            print(f"{name} · {way}: 든 시간 {(rate <= w).mean():.1%}, 공휴일만 {(rate <= w)[off].mean():.1%}({off.sum() // 24}일), 폭 ±{w.mean():.2%}, 점수 {got[way].mean():.2f}")
        gain = got["시각마다"] - got["그날 사정까지"]
        print("  줄어든 점수 {:.2f}, 95% 범위".format(gain.mean()), [round(float(v), 2) for v in train.gain_range(gain.to_numpy())])
    width = fit(known)
    (width * 100).round(2).rename("폭(%)").to_csv(FILE, index_label="시각", encoding="utf-8")
    fit_days(known, table).round(4).to_csv(DAYS, index_label="힌트", encoding="utf-8")
    w = spread_days(table.loc[known.index], load(), load_days()).groupby(known.index.normalize()).mean()
    print(f"하루 평균 폭: 가장 좁은 5%의 날 ±{w.quantile(.05):.1%}, 가장 넓은 5%의 날 ±{w.quantile(.95):.1%} → {DAYS.name}")


if __name__ == "__main__":
    main()
