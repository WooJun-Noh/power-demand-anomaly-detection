"""4단계: 공휴일을 더 자세히 알려주고, 모델 셋의 예측을 평균한다. 5단계(neural.py)에서 신경망과 다시 평균한다.

힌트는 전날 자정에 이미 아는 값(달력과 지난 수요)만 쓴다.

「공휴일인가」 하나로는 명절 당일과 현충일이 같은 날로 보인다. 그래서 어떤 날인지와,
크기를 견줄 만한 날(가장 최근 일요일 · 가장 최근 보통 평일)의 수요를 함께 준다.

모델 셋은 같은 자료를 조금씩 다르게 본다. 나무마다 힌트의 40%만 골라 보게 해서 한 힌트에 치우치지 않게 하고,
씨앗 둘을 평균한다. 셋이 서로 다르게 틀리는 만큼 평균하면 오차가 줄어든다.
1) 휴일 종류 · 앞뒤 힌트   2) 1에 비슷한 날의 수요를 더함   3) 2와 같되 「지난 평일 평균의 몇 배인가」를 맞힘

    python part4_forecast/holiday_hints.py    # 검증 · 시험 점수, 약 2분
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

import train

KIND = ["휴일 종류"]
NEAR = ["명절까지 날수", "이어 쉰 날수", "이어 쉴 날수"]
ALIKE = ["지난 일요일 같은 시각", "지난 평일 같은 시각", "지난 일요일 평균", "지난 평일 평균"]


def day_table(days: pd.DatetimeIndex) -> pd.DataFrame:
    """날짜마다: 휴일 종류 · 명절까지 날수 · 앞뒤로 이어 쉬는 날수 · 보통 평일인가."""
    pad = pd.date_range(days[0] - pd.Timedelta(days=15), days[-1] + pd.Timedelta(days=15))
    name = train.detect.holiday_names(pad, "KR")
    d = pd.DataFrame(index=pad)
    big = name.str.contains(r"^(?:설날|추석)$|; ?(?:설날|추석)$|^(?:설날|추석);")
    kind = pd.Series(0, index=pad)
    kind[name != ""] = 1                                          # 보통 공휴일
    kind[name.str.contains("설날|추석") & ~big] = 2                # 명절 앞뒤 · 대체 휴일
    kind[big] = 3                                                 # 명절 당일
    kind[(pad.month == 1) & (pad.day == 1)] = 4                   # 새해 첫날
    kind[(pad.month == 5) & (pad.day == 1) & (kind == 0)] = 5     # 근로자의 날: 공휴일은 아니지만 많은 곳이 쉰다
    d["휴일 종류"] = kind
    when = pad[big.to_numpy()]
    gap = np.array([min(((t - w).days for w in when), key=abs, default=99) for t in pad])
    d["명절까지 날수"] = np.clip(gap, -10, 10)
    rest = ((pad.dayofweek >= 5) | (kind > 0)).to_numpy()
    before, after = np.zeros(len(pad)), np.zeros(len(pad))
    for i in range(1, len(pad)):
        before[i] = before[i - 1] + 1 if rest[i - 1] else 0
    for i in range(len(pad) - 2, -1, -1):
        after[i] = after[i + 1] + 1 if rest[i + 1] else 0
    d["이어 쉰 날수"], d["이어 쉴 날수"] = before, after
    d["보통 평일"] = ~rest
    return d


def last_like(x: pd.Series, is_like: pd.Series, ahead: int = 1) -> pd.DataFrame:
    """시각마다, 그날보다 ahead일 이상 앞선 날 가운데 is_like인 가장 최근 날의 (같은 시각 값, 그날 평균)."""
    grid = x.groupby([x.index.normalize(), x.index.hour]).first().unstack()
    use = grid[is_like.reindex(grid.index, fill_value=False).to_numpy()].reindex(grid.index)
    prev = use.ffill().shift(ahead)  # shift로 그날 자신은 빠진다
    day, hour = x.index.normalize(), x.index.hour
    same = prev.stack().reindex(pd.MultiIndex.from_arrays([day, hour])).to_numpy()
    return pd.DataFrame({"같은 시각": same, "평균": prev.mean(axis=1, skipna=False).reindex(day).to_numpy()}, index=x.index)


def add(table: pd.DataFrame, x: pd.Series, ahead: int = 1) -> pd.DataFrame:
    """train.make_table의 표에 휴일 힌트를 붙인다. x는 표를 만든 수요(예측할 날은 빈칸이어도 됨).
    ahead는 며칠 뒤를 예측하는 표인가(1이면 전날까지의 수요를 앎)."""
    d = day_table(x.index.normalize().unique())
    t = table.copy()
    day = t.index.normalize()
    for c in KIND + NEAR:
        t[c] = d[c].reindex(day).to_numpy()
    sunday = pd.Series((d.index.dayofweek == 6) & (d["휴일 종류"] == 0), index=d.index)
    for name, like in (("일요일", sunday), ("평일", d["보통 평일"])):
        v = last_like(x, like, ahead).reindex(t.index)
        t[f"지난 {name} 같은 시각"], t[f"지난 {name} 평균"] = v["같은 시각"], v["평균"]
    return t


def fit_predict(train_rows: pd.DataFrame, rows: pd.DataFrame) -> pd.Series:
    """add()를 거친 표로 모델 셋을 학습시켜 평균 예측을 낸다."""
    every = [c for c in train_rows.columns if c not in ("수요", "어제 기온", "어제 기온 - 지난주 기온")]
    near = [c for c in every if c not in ALIKE]
    out = []
    for hints, unit in ((near, None), (every, None), (every, "지난 평일 평균")):
        size, size_new = (train_rows[unit], rows[unit]) if unit else (1, 1)
        for seed in range(2):
            m = HistGradientBoostingRegressor(
                max_iter=300, learning_rate=0.05, max_leaf_nodes=63, max_features=0.4, early_stopping=False,
                categorical_features=["요일", "휴일 종류"], random_state=seed)
            m.fit(train_rows[hints], train_rows["수요"] / size)
            out.append(m.predict(rows[hints]) * size_new)
    return pd.Series(np.mean(out, axis=0), index=rows.index)


def main():
    import more_years
    x = pd.concat([train.detect.to_series(train.detect.read_any(p)) for p in train.history("kpx")]).asfreq("h")
    before = more_years.load_table()
    after = add(before, x)
    days = day_table(x.index.normalize().unique())

    def compare(title, edges):
        old, new = [], []
        for a, b in zip(edges, edges[1:]):
            past, rows = (after.index >= "2022-01-01") & (after.index < a), (after.index >= a) & (after.index < b)
            old.append(train.fit_predict(before[past], before[rows], "매일용", 63))
            new.append(fit_predict(after[past], after[rows]))
        e = pd.DataFrame({"3단계": pd.concat(old), "4단계": pd.concat(new)})
        e["지난주 같은 시각"] = before["지난주 같은 시각"].reindex(e.index)
        real = after["수요"].reindex(e.index)
        rate = (e["4단계"] - real).abs().div(real).mean() * 100
        e = e.sub(real, axis=0).abs().groupby(e.index.normalize()).mean()
        kind = days["휴일 종류"].reindex(e.index)
        off = (kind > 0) & (kind < 5)
        print(f"\n{title}(평균 절대 오차 MW, 4단계 오차율 {rate:.2f}%)")
        print(pd.DataFrame({f"전체 {len(e)}일": e.mean(), f"공휴일 {off.sum()}일": e[off].mean(),
                            "공휴일 아닌 날": e[~off].mean()}).round(0).astype(int).to_string())
        lo, hi = train.gain_range((e["3단계"] - e["4단계"]).to_numpy())
        print(f"3단계보다 줄어든 오차 {(e['3단계'] - e['4단계']).mean():,.0f}MW (95% {lo:,.0f} ~ {hi:,.0f})")

    quarters = ["2024-01-01", "2024-04-01", "2024-07-01", "2024-10-01", "2025-01-01", "2025-04-01", "2025-07-01"]
    compare("검증: 2024-01 ~ 2025-10, 석 달(마지막은 넉 달)씩 앞선 자료로만 학습", [pd.Timestamp(d) for d in quarters + ["2025-11-01"]])
    compare("시험: 2025-11 ~ 12", [pd.Timestamp("2025-11-01"), pd.Timestamp("2026-01-01")])


if __name__ == "__main__":
    main()
