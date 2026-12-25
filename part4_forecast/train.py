"""내일 24시간의 전국 전력수요를 예측하는 모델 하나를 학습시키고 단순 기준과 견준다.

예측 시점은 전날 자정(전날 24시까지의 값을 모두 앎)이다. 그래서 예측할 날의 실측 기온처럼 그때 알 수 없는 값은 쓰지 않는다.
날씨는 전날 15시에 시작한 예보(fetch_gfs.py)를 쓴다. 전날 저녁이면 받을 수 있는 값이다.

- 공부(학습): 2025-01-09 ~ 10-31
- 모의고사(검증): 7 · 8 · 9 · 10월을 한 달씩, 그 달보다 앞선 자료로만 학습시켜 예측 → 설정 고르기
- 본시험(시험): 2025-11-01 ~ 12-31. 설정을 고른 뒤에 한 번만 잰다

    python part4_forecast/train.py            # 점수 출력
    python part4_forecast/train.py --out 폴더  # 시험 기간의 시간별 예측 CSV도 저장
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "part3_tool"))

import detect  # noqa: E402

DEMAND = ROOT / "analyst" / "history" / "kpx_2025.csv"
WEATHER = ROOT / "analyst" / "history" / "weather_2025.csv"
FORECAST = ROOT / "analyst" / "history" / "gfs_2025.csv"
TEST_START = pd.Timestamp("2025-11-01")
VALID_MONTHS = [7, 8, 9, 10]

# 모의고사로 고를 후보: 어떤 힌트까지 줄까 × 나무 크기. 1단계에서 진 「지난주와의 차이 맞히기」는 뺐다
TEMP_HINTS = ["예보 기온", "예보 하루 평균 기온", "예보 기온 - 지난주 예보"]
SUN_HINTS = ["예보 일사", "예보 일사 - 지난주 예보"]
LIVE_HINT = ["어제 예보 기온"]
HINT_SETS = {"예보 없음(1단계)": TEMP_HINTS + SUN_HINTS + LIVE_HINT, "+ 기온 예보": SUN_HINTS + LIVE_HINT,
             "+ 기온 · 일사 예보": LIVE_HINT,  # 값은 뺄 힌트
             # 매일 자정에 돌릴 때(live.py)는 어제 실측 기온이 아직 없어 어제 치 예보로 대신한다
             "매일용": ["어제 기온", "어제 기온 - 지난주 기온"]}
CANDIDATES = [(hints, leaves) for hints in list(HINT_SETS)[:3] for leaves in (7, 15, 31)]


def history(kind: str) -> list:
    """해마다 나눠 둔 자료 파일(kind: kpx 수요 · gfs 예보)을 오래된 해부터."""
    return sorted((ROOT / "analyst" / "history").glob(f"{kind}_20??.csv"))


def make_table(x: pd.Series, weather: pd.DataFrame, forecast: pd.DataFrame, country: str = "KR",
               drop: bool = True) -> pd.DataFrame:
    """시각마다 한 줄: 정답(수요)과, 전날 자정에 이미 아는 힌트들. drop이면 빈칸이 있는 줄을 뺀다."""
    t = pd.DataFrame({"수요": x})
    day = x.index.normalize()
    t["시각"] = x.index.hour
    t["요일"] = x.index.dayofweek
    off = detect.holiday_names(x.index, country) != ""
    t["공휴일"] = off.astype(int)

    # 24시간 전과 168시간 전은 예측할 날의 24시간 모두에서 전날 자정 이전이다
    t["어제 같은 시각"] = x.shift(24)
    t["지난주 같은 시각"] = x.shift(168)
    t["어제 공휴일"] = t["공휴일"].shift(24)
    t["지난주 공휴일"] = t["공휴일"].shift(168)

    daily = x.resample("D").mean()
    t["어제 평균"] = daily.shift(1).reindex(day).values
    t["어제 평균 - 그 일주일 전"] = (daily.shift(1) - daily.shift(8)).reindex(day).values
    if weather is not None:
        temp = weather["기온"]
        t["어제 기온"] = temp.shift(1).reindex(day).values
        t["어제 기온 - 지난주 기온"] = (temp.shift(1) - temp.shift(7)).reindex(day).values

    # 예보: 기온은 3시간 간격 값을 시각마다 이어 쓰고, 일사는 해가 센 9~15시 평균을 하루 값으로 쓴다
    hourly = forecast.filter(like="기온_")
    hourly = pd.Series(hourly.to_numpy().ravel(),
                       index=[d + pd.Timedelta(hours=int(c[-2:])) for d in hourly.index for c in hourly.columns])
    t["예보 기온"] = hourly.reindex(x.index).ffill(limit=2)
    mean = forecast.filter(like="기온_").mean(axis=1)
    sun = forecast["일사_09_15"]
    t["예보 하루 평균 기온"] = mean.reindex(day).values
    t["예보 기온 - 지난주 예보"] = (mean - mean.shift(7)).reindex(day).values
    t["예보 일사"] = sun.reindex(day).values
    t["예보 일사 - 지난주 예보"] = (sun - sun.shift(7)).reindex(day).values
    t["어제 예보 기온"] = mean.shift(1).reindex(day).values
    return t.dropna() if drop else t


def fit_predict(train: pd.DataFrame, test: pd.DataFrame, hint_set: str, leaves: int) -> pd.Series:
    """train으로 학습시키고 test를 예측한다."""
    hints = [c for c in train.columns if c != "수요" and c not in HINT_SETS[hint_set]]
    model = HistGradientBoostingRegressor(
        max_iter=300, learning_rate=0.05, max_leaf_nodes=leaves, early_stopping=False,
        categorical_features=["요일"], random_state=0)
    model.fit(train[hints], train["수요"])
    return pd.Series(model.predict(test[hints]), index=test.index)


def score(actual: pd.Series, pred: pd.Series) -> dict:
    """평균 절대 오차(MW)와 평균 절대 백분율 오차(%)."""
    err = (actual - pred).abs()
    return {"MW": err.mean(), "%": (err / actual).mean() * 100}


def gain_range(gain: np.ndarray, block: int = 7, n: int = 5000) -> tuple:
    """날마다 줄어든 오차의 평균이 우연히 얼마나 흔들릴 수 있는지(95% 범위). 이어진 7일씩 다시 뽑아 잰다."""
    rng = np.random.default_rng(0)
    starts = rng.integers(0, len(gain) - block + 1, (n, len(gain) // block + 1))
    picks = (starts[..., None] + np.arange(block)).reshape(n, -1)[:, :len(gain)]
    return tuple(np.percentile(gain[picks].mean(axis=1), [2.5, 97.5]))


def choose(table: pd.DataFrame) -> tuple:
    """모의고사: 후보마다 네 달의 오차 평균을 재고 가장 작은 것을 고른다."""
    results = {}
    for cand in CANDIDATES:
        months = []
        for m in VALID_MONTHS:
            start = pd.Timestamp(2025, m, 1)
            fold = table[(table.index >= start) & (table.index < start + pd.offsets.MonthBegin(1))]
            months.append(score(fold["수요"], fit_predict(table[table.index < start], fold, *cand))["MW"])
        results[cand] = sum(months) / len(months)
        print(f"  {cand[0]:<14} 잎 {cand[1]:>2}개  {results[cand]:7,.0f}MW   달마다 "
              + " · ".join(f"{v:,.0f}" for v in months))
    return min(results, key=results.get)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, help="시험 기간의 시간별 예측 CSV를 둘 폴더")
    args = ap.parse_args()

    x = detect.to_series(detect.read_any(DEMAND))
    weather = pd.read_csv(WEATHER, index_col="일시", parse_dates=True)
    forecast = pd.read_csv(FORECAST, index_col="날짜", parse_dates=True).asfreq("D")
    table = make_table(x, weather, forecast)
    before, test = table[table.index < TEST_START], table[table.index >= TEST_START]
    print(f"학습 {before.index[0]:%Y-%m-%d} ~ {before.index[-1]:%Y-%m-%d} {len(before):,}시간 · "
          f"시험 {test.index[0]:%Y-%m-%d} ~ {test.index[-1]:%Y-%m-%d} {len(test):,}시간")

    print("\n모의고사(7~10월 평균 오차)")
    best = choose(before)
    print(f"  → 고른 설정: {best[0]} · 잎 {best[1]}개")

    preds = pd.DataFrame({"실제": test["수요"], "모델": fit_predict(before, test, *best),
                          "1단계 모델": fit_predict(before, test, "예보 없음(1단계)", 15),
                          "지난주 같은 시각": test["지난주 같은 시각"], "어제 같은 시각": test["어제 같은 시각"]})
    ways = ["지난주 같은 시각", "어제 같은 시각", "1단계 모델", "모델"]
    print("\n본시험(11~12월)")
    for w in ways:
        s = score(preds["실제"], preds[w])
        print(f"  {w:<10} {s['MW']:7,.0f}MW  {s['%']:.2f}%")

    err = preds[ways].sub(preds["실제"], axis=0).abs()
    groups = {"11월": test.index.month == 11, "12월": test.index.month == 12,
              "평일": (test["요일"] < 5) & (test["공휴일"] == 0), "토": test["요일"] == 5, "일": test["요일"] == 6,
              "성탄절": test["공휴일"] == 1}
    print("\n나눠 보기(평균 오차 MW)")
    print(pd.DataFrame({k: err[v].mean() for k, v in groups.items()}).T.round(0).astype(int).to_string())
    daily = err.groupby(test.index.normalize()).mean()
    print(f"\n모델이 지난주 기준보다 나은 날: {(daily['모델'] < daily['지난주 같은 시각']).sum()}일 / {len(daily)}일")
    for other in ("지난주 같은 시각", "1단계 모델"):
        gain = (daily[other] - daily["모델"]).to_numpy()
        lo, hi = gain_range(gain)
        print(f"「{other}」보다 줄어든 오차: 하루 평균 {gain.mean():,.0f}MW (95% 범위 {lo:,.0f} ~ {hi:,.0f}MW)")
    print(f"모델 예측의 치우침(예측 - 실제): {(preds['모델'] - preds['실제']).mean():,.0f}MW")
    print("모델이 가장 크게 틀린 날:", " · ".join(f"{d:%m-%d} {v:,.0f}MW" for d, v in daily["모델"].nlargest(5).items()))

    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        preds.round(0).to_csv(args.out / "forecast_test.csv", index_label="시각", encoding="utf-8-sig")


if __name__ == "__main__":
    main()
