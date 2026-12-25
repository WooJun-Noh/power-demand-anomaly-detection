"""3단계: 2024년 이전 자료까지 배우게 하면 나아지나.

매일 돌리는 모델(live.py)과 같은 힌트를 쓴다. 과거 해는 실측 기온을 모아 두지 않아 예보만 쓴다.
1) 모의고사(2025년 7~10월, 앞선 자료로만 학습)로 몇 해치를 배울지, 연중 며칠째인지를 알려줄지, 나무 크기를 고른다
2) 고른 설정으로 본시험(2025년 11~12월)을 재고, 같은 두 달을 2023 · 2024년에도 그때까지의 자료로만 학습시켜 잰다

    python part4_forecast/more_years.py    # 약 1분
"""

import numpy as np
import pandas as pd

import train

START_YEARS = [2025, 2024, 2023, 2022, 2021]
DAY_OF_YEAR = "연중 며칠째"


def load_table() -> pd.DataFrame:
    """2021~2025년 수요와 예보를 이어 만든 표."""
    x = pd.concat([train.detect.to_series(train.detect.read_any(p)) for p in train.history("kpx")]).asfreq("h")
    gfs = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in train.history("gfs")]).asfreq("D")
    t = train.make_table(x, None, gfs)
    t[DAY_OF_YEAR] = t.index.dayofyear
    return t


def run(t, start_year, end, stop, use_day, leaves):
    """start_year ~ end 직전으로 학습시켜 end ~ stop 직전을 예측한다."""
    cols = t.columns if use_day else t.columns.drop(DAY_OF_YEAR)
    a = t.loc[(t.index >= f"{start_year}-01-01") & (t.index < end), cols]
    b = t.loc[(t.index >= end) & (t.index < stop), cols]
    return b["수요"], train.fit_predict(a, b, "매일용", leaves), b


def validate(t, start_year, use_day, leaves):
    out = []
    for m in train.VALID_MONTHS:
        s = pd.Timestamp(2025, m, 1)
        y, p, _ = run(t, start_year, s, s + pd.offsets.MonthBegin(1), use_day, leaves)
        out.append(train.score(y, p)["MW"])
    print(f"  {start_year}년부터 · 연중 며칠째 {'넣음' if use_day else '안 넣음':<4} · 잎 {leaves:>2}개  "
          f"{np.mean(out):6,.0f}MW   달마다 " + " · ".join(f"{v:,.0f}" for v in out), flush=True)
    return np.mean(out)


def main():
    t = load_table()
    print(f"{t.index[0]:%Y-%m-%d} ~ {t.index[-1]:%Y-%m-%d} {len(t):,}시간\n\n모의고사(2025년 7~10월)")
    res = {(y, False, 15): validate(t, y, False, 15) for y in START_YEARS}
    year = min(res, key=res.get)[0]
    for use_day, leaves in ((True, 15), (False, 31), (True, 31), (True, 63)):
        res[(year, use_day, leaves)] = validate(t, year, use_day, leaves)
    best = min(res, key=res.get)
    print(f"  → 고른 설정: {best[0]}년부터 · 연중 며칠째 {'넣음' if best[1] else '안 넣음'} · 잎 {best[2]}개")

    print("\n본시험(11~12월) 평균 절대 오차")
    for y in (2025, 2024, 2023):
        a, b = pd.Timestamp(y, 11, 1), pd.Timestamp(y + 1, 1, 1)
        # 고른 햇수만큼 앞에서 시작한다(자료가 2021년부터라 모자라면 있는 만큼)
        real, new, rows = run(t, max(best[0] - (2025 - y), START_YEARS[-1]), a, b, *best[1:])
        old = run(t, y, a, b, False, 15)[1]
        err = pd.DataFrame({"지난주 같은 시각": rows["지난주 같은 시각"] - real, "그해 자료만": old - real, "여러 해": new - real}).abs()
        day = err.groupby(err.index.normalize()).mean()
        gain = (day["그해 자료만"] - day["여러 해"]).to_numpy()
        lo, hi = train.gain_range(gain)
        print(f"  {y}년: " + " · ".join(f"{c} {v:,.0f}MW" for c, v in err.mean().items())
              + f" · 여러 해 오차율 {train.score(real, new)['%']:.2f}%"
              + f"\n         여러 해로 줄어든 오차 {gain.mean():,.0f}MW (95% {lo:,.0f} ~ {hi:,.0f}) · 성탄절 {day.loc[f'{y}-12-25'].round(0).astype(int).to_dict()}")


if __name__ == "__main__":
    main()
