"""이상탐지 방법 네 가지를 정답 표시가 있는 건물 데이터로 견준다.

- 지금 방법: detect.py 방법 A(앞뒤 4주 같은 요일 · 같은 시각의 중앙값과 견줌)
- Isolation Forest: 정답을 보지 않고, 다른 시간들과 동떨어진 시간을 찾음
- 예상값 모델: 건물마다 평소 사용량을 학습시켜 예상과 실제의 차이를 봄(예상할 주는 학습에서 뺌)
- 정답으로 학습: 튜닝용 건물의 사람 표시를 정답으로 보여 주고 이상을 맞히게 함

데이터: LEAD 건물 200개(2016년 시간별 전력, 사람이 이상을 표시). 2편 · check_lead.py와 같은 나눔.
기준점(이상으로 볼 점수)은 튜닝용 100개에서 F1이 가장 높은 값으로 정하고, 검증용 100개는 그 기준으로 한 번만 잰다.
전국 수요에는 정답이 없어 이 비교를 할 수 없다.

    python part2_building/01_baseline_vs_labels.py   # LEAD를 처음 받을 때
    python part2_building/04_discriminate_holidays.py  # 건물 시간대 정보를 처음 받을 때
    python part4_forecast/compare_anomaly.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor, IsolationForest
from sklearn.metrics import average_precision_score, precision_recall_curve
from sklearn.model_selection import GroupKFold

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "part3_tool"))

import detect  # noqa: E402
from check_lead import DATA, HOURS, country_of  # noqa: E402

HINTS = ["값/중앙값", "평소와의 차이", "예상과의 차이", "앞 시간과의 차이", "뒤 시간과의 차이", "하루 흔들림", "하루 평균/중앙값",
         "이어진 같은 값", "시각", "요일", "휴일"]
FOREST_HINTS = HINTS[:7]


def expected(x: pd.Series, off: pd.Series) -> pd.Series:
    """평소 사용량 모델: 한 주씩 다섯 묶음으로 나눠, 예상할 묶음을 빼고 학습시킨다."""
    f = pd.DataFrame({"시각": x.index.hour, "요일": x.index.dayofweek, "휴일": off.to_numpy(), "날": x.index.dayofyear})
    fold = (np.arange(len(x)) // 168) % 5
    known, out = x.notna().to_numpy(), np.full(len(x), np.nan)
    for k in range(5):
        a, b = known & (fold != k), fold == k
        if a.sum() < 500:
            return pd.Series(np.nan, index=x.index)
        m = HistGradientBoostingRegressor(loss="absolute_error", max_iter=100, max_leaf_nodes=15, random_state=0)
        out[b] = m.fit(f[a], x[a]).predict(f[b])
    return pd.Series(out, index=x.index)


def building(b: int, g: pd.DataFrame, tz: str) -> pd.DataFrame:
    """건물 하나의 시간별 힌트 · 점수 · 정답."""
    g = g.set_index("timestamp").reindex(HOURS)
    x = g["meter_reading"]
    country, sub = country_of(tz)
    d = detect.classify(x, country, sub)
    off = (d["공휴일"] != "").astype(int)
    med = max(x.median(), 1e-6)
    exp = x - expected(x, off)
    t = pd.DataFrame({
        "값/중앙값": x / med, "평소와의 차이": d["차이"] / med, "예상과의 차이": exp / med,
        "앞 시간과의 차이": x.diff() / med, "뒤 시간과의 차이": -x.diff(-1) / med,
        "하루 흔들림": x.rolling(25, center=True, min_periods=6).std() / med,
        "하루 평균/중앙값": x.rolling(25, center=True, min_periods=6).mean() / med,
        "이어진 같은 값": x.groupby((x != x.shift()).cumsum()).transform("size"),
        "시각": x.index.hour, "요일": x.index.dayofweek, "휴일": off}, index=x.index)
    known = x.notna()
    t["지금 방법"] = d["z"].abs().where(off == 0)  # 방법 A는 공휴일을 이상으로 치지 않는다
    t["예상값 모델"] = (exp / exp.std()).abs()
    forest = IsolationForest(n_estimators=200, random_state=0)
    clean = t.loc[known, FOREST_HINTS].fillna(0).clip(-50, 50)
    t.loc[known, "Isolation Forest"] = -forest.fit(clean).score_samples(clean)
    t["정답"] = g["anomaly"].fillna(0).astype(int)
    t["건물"] = b
    return t[known]


def best_cut(label, points):
    p, r, cut = precision_recall_curve(label, points)
    f1 = 2 * p * r / np.maximum(p + r, 1e-12)
    return cut[np.argmax(f1[:-1])]


def main():
    d = pd.read_csv(DATA / "lead1.0-small.csv", parse_dates=["timestamp"])
    m = pd.read_csv(DATA / "bdg2_metadata.csv").dropna(subset=["building_id_kaggle"])
    tz = dict(zip(m["building_id_kaggle"].astype(int), m["timezone"]))
    ids = np.sort(d["building_id"].unique())
    order = np.random.default_rng(0).permutation(ids)
    t = pd.concat(Parallel(n_jobs=-1)(delayed(building)(b, g, tz[b]) for b, g in d.groupby("building_id")))
    tune, check = t[t["건물"].isin(order[:100])].copy(), t[t["건물"].isin(order[100:])].copy()

    # 정답으로 학습: 튜닝용 안에서는 자기 건물을 빼고 학습한 점수로 기준점을 정한다
    def learner():
        return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=15, random_state=0)
    tune["정답으로 학습"] = np.nan
    col = tune.columns.get_loc("정답으로 학습")
    for a, b in GroupKFold(5).split(tune, groups=tune["건물"]):
        model = learner().fit(tune.iloc[a][HINTS], tune.iloc[a]["정답"])
        tune.iloc[b, col] = model.predict_proba(tune.iloc[b][HINTS])[:, 1]
    check["정답으로 학습"] = learner().fit(tune[HINTS], tune["정답"]).predict_proba(check[HINTS])[:, 1]

    print(f"튜닝용 {len(tune):,}시간(이상 {tune['정답'].mean():.2%}) · 검증용 {len(check):,}시간(이상 {check['정답'].mean():.2%})")
    print("방법 | 기준점 | 튜닝 F1 | 검증 정밀도 | 검증 재현율 | 검증 F1 | 검증 평균정밀도 | 건물 다시뽑기 F1 95%")
    fixed = check["지금 방법"].fillna(0) >= 2.5
    rows = {"지금 방법": None, "Isolation Forest": None, "예상값 모델": None, "정답으로 학습": None}
    hits = {"지금 방법(기준 2.5)": fixed}
    for name in rows:
        a, b = tune[name].fillna(0), check[name].fillna(0)
        cut = best_cut(tune["정답"], a)
        hits[name] = b >= cut
        report(name, cut, prf(a >= cut, tune["정답"])[2], hits[name], check, average_precision_score(check["정답"], b))
    report("지금 방법(기준 2.5)", 2.5, prf(tune["지금 방법"].fillna(0) >= 2.5, tune["정답"])[2], fixed, check, np.nan)


def prf(hit, label):
    tp = int((hit & (label == 1)).sum())
    p, r = tp / max(int(hit.sum()), 1), tp / int(label.sum())
    return p, r, 2 * p * r / max(p + r, 1e-12)


def report(name, cut, tune_f1, hit, check, ap):
    p, r, f = prf(hit, check["정답"])
    c = pd.DataFrame({"tp": hit & (check["정답"] == 1), "hit": hit, "lab": check["정답"] == 1}).groupby(
        check["건물"].to_numpy()).sum().to_numpy()
    s = c[np.random.default_rng(0).integers(0, len(c), (2000, len(c)))].sum(axis=1)
    lo, hi = np.percentile(2 * s[:, 0] / (s[:, 1] + s[:, 2]), [2.5, 97.5])
    print(f"{name} | {cut:.3f} | {tune_f1:.3f} | {p:.3f} | {r:.3f} | {f:.3f} | {ap:.3f} | {lo:.3f} ~ {hi:.3f}")


if __name__ == "__main__":
    main()
