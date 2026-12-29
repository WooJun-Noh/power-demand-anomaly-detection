"""5단계: 신경망을 학습시켜 4단계 모델과 반씩 평균한다. 매일 예측(live.py)이 쓰는 모델이다.

4단계 모델(나무)은 값을 구간으로 나눠 계단처럼 맞히고, 신경망은 힌트에 가중치를 곱해 더하는 일을 층마다 되풀이해
부드럽게 맞힌다. 배우는 방식이 달라 서로 다르게 틀리므로, 평균하면 오차가 줄어든다.

- 은닉층 둘(128개 · 64개), 자료를 40번 되풀이해 학습. 첫 가중치(씨앗)를 달리한 다섯 개를 평균한다
- 신경망은 숫자의 크기에 민감하다. 그래서 수요는 「지난 평일 평균의 몇 배인가」로 바꾸고, 요일 · 시각처럼 순서가 아닌
  값은 칸마다 0과 1로 펼치고, 모든 힌트를 평균 0 · 흩어짐 1로 맞춘다
- 그래픽카드 없이 CPU에서 1분 안에 학습한다

    python part4_forecast/neural.py    # 검증 · 시험 점수, 약 2분 반
"""

import os
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

import holiday_hints
import train

UNIT = "지난 평일 평균"
AS_RATIO = ["어제 같은 시각", "지난주 같은 시각", "어제 평균", "어제 평균 - 그 일주일 전", "지난 일요일 같은 시각",
            "지난 일요일 평균", "지난 평일 같은 시각"]
SEEDS = 5
TEMPS = ["예보 기온", "예보 하루 평균 기온", "어제 예보 기온"]
COLD, HOT = 12, 22  # °C. 이보다 추우면 난방, 더우면 냉방이 는다고 본다


def prepare(t: pd.DataFrame, degrees: bool = False) -> pd.DataFrame:
    """holiday_hints.add()를 거친 표 → 신경망에 넣을 숫자 표. degrees면 난방 · 냉방이 필요한 만큼의 온도를 힌트로 더한다."""
    x = t.drop(columns=["수요", "어제 기온", "어제 기온 - 지난주 기온"], errors="ignore").astype(float)
    x[AS_RATIO] = x[AS_RATIO].div(x[UNIT], axis=0)
    for name, values in (("요일", range(7)), ("휴일 종류", range(6)), ("시각", range(24))):
        for v in values:
            x[f"{name} {v}"] = (t[name] == v).astype(float)
    season = t.index.dayofyear.to_numpy() / 365.25 * 2 * np.pi  # 12월 31일과 1월 1일이 이어지게
    for k in (1, 2):
        x[f"계절 sin{k}"], x[f"계절 cos{k}"] = np.sin(k * season), np.cos(k * season)
    if degrees:
        for c in TEMPS:
            x[f"{c} 추위"], x[f"{c} 더위"] = (COLD - t[c]).clip(lower=0), (t[c] - HOT).clip(lower=0)
    return x.drop(columns=["요일", "휴일 종류"])


def fit_predict(train_rows: pd.DataFrame, rows: pd.DataFrame, degrees: bool = False, turn: int = 0) -> pd.Series:
    """신경망 다섯의 평균 예측. turn을 바꾸면 시작 값이 다른 다섯이 된다."""
    known, new = prepare(train_rows, degrees), prepare(rows, degrees)
    scale = StandardScaler().fit(known)
    # 학습 때 못 본 크기의 값이 들어와도 예측이 튀지 않게 끝을 자른다
    known, new = (np.clip(scale.transform(v), -6, 6).astype("float32") for v in (known, new))
    y = train_rows["수요"] / train_rows[UNIT]
    target = ((y - y.mean()) / y.std()).to_numpy("float32")
    out = []
    for seed in range(SEEDS * turn, SEEDS * (turn + 1)):
        m = MLPRegressor(hidden_layer_sizes=(128, 64), alpha=0.1, batch_size=256, max_iter=40, n_iter_no_change=40,
                         random_state=seed)
        # 행렬이 작아 계산을 여러 갈래로 나누면 오히려 몇 배 느려진다
        with warnings.catch_warnings(), threadpool_limits(1, "blas"):
            warnings.simplefilter("ignore", ConvergenceWarning)  # 40번에서 일부러 멈춘다
            m.fit(known, target)
        out.append(m.predict(new) * y.std() + y.mean())
    return pd.Series(np.mean(out, axis=0), index=rows.index) * rows[UNIT]


def both(train_rows: pd.DataFrame, rows: pd.DataFrame) -> pd.Series:
    """매일 쓰는 예측: 4단계 모델과 신경망의 평균."""
    return (holiday_hints.fit_predict(train_rows, rows) + fit_predict(train_rows, rows)) / 2


EDGES = ["2024-01-01", "2024-04-01", "2024-07-01", "2024-10-01", "2025-01-01", "2025-04-01", "2025-07-01",
         "2025-11-01", "2026-01-01"]  # 석 달(넉 달)씩 앞선 자료로만 학습. 마지막 두 달이 시험


def walk(table: pd.DataFrame) -> pd.DataFrame:
    """EDGES의 구간마다 그 앞 자료로 학습한 예측. 열: 나무 · 신경망 · 평균."""
    rows = [(table[(table.index >= "2022-01-01") & (table.index < a)], table[(table.index >= a) & (table.index < b)])
            for a, b in zip(EDGES, EDGES[1:])]
    tree = pd.concat([holiday_hints.fit_predict(*r) for r in rows])
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        net = pd.concat(pool.map(fit_predict, *zip(*rows)))
    return pd.DataFrame({"4단계(나무)": tree, "신경망": net, "평균(5단계)": (tree + net) / 2})


def load_table() -> pd.DataFrame:
    import more_years
    x = pd.concat([train.detect.to_series(train.detect.read_any(p)) for p in train.history("kpx")]).asfreq("h")
    return holiday_hints.add(more_years.load_table(), x)


def main():
    table = load_table()
    guess = walk(table)
    real = table["수요"].reindex(guess.index)
    kind = holiday_hints.day_table(real.index.normalize().unique())["휴일 종류"]
    for title, part in (("검증: 2024-01 ~ 2025-10", slice("2025-10-31")), ("시험: 2025-11 ~ 12", slice("2025-11-01", None))):
        e = guess[part].sub(real[part], axis=0).abs()
        rate = e.div(real[part], axis=0).mean() * 100
        e = e.groupby(e.index.normalize()).mean()
        off = kind.reindex(e.index).between(1, 4)
        print(f"\n{title}(평균 절대 오차 MW)")
        print(pd.DataFrame({f"전체 {len(e)}일": e.mean().round(), "오차율(%)": rate.round(2),
                            f"공휴일 {off.sum()}일": e[off].mean().round(),
                            "공휴일 아닌 날": e[~off].mean().round()}).to_string())
        gain = e["4단계(나무)"] - e["평균(5단계)"]
        lo, hi = train.gain_range(gain.to_numpy())
        print(f"4단계보다 줄어든 오차 {gain.mean():,.0f}MW (95% {lo:,.0f} ~ {hi:,.0f})")


if __name__ == "__main__":
    main()
