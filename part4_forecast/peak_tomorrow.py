"""건물 하나의 「내일 최대 사용량과 그 시각」을 전날 자정까지의 값만으로 맞혀 본다.

데이터: LEAD 건물 200개(2016년 시간별 전력). 날씨는 넣지 않는다.
시각은 최근 4주 같은 요일의 가운데 값이 가장 높은 시각으로 맞힌다.
모델은 건물마다 따로 배우지 않고 여러 건물을 한꺼번에 배운다. 값을 그 건물의 지난 7일 평균으로 나눠 크기가 다른
건물을 함께 쓸 수 있게 한다. 그래서 자료가 4주쯤뿐인 처음 보는 건물에도 바로 쓸 수 있다.

- 설정: 건물 100개의 2~8월로 배우고 9~10월로 고름
- 시험: 그 100개의 2~10월로 배우고, 배운 적 없는 다른 건물 100개의 11~12월로 한 번 잼

    python part2_building/01_baseline_vs_labels.py     # LEAD를 처음 받을 때
    python part2_building/04_discriminate_holidays.py  # 건물 시간대 정보를 처음 받을 때
    python part4_forecast/peak_tomorrow.py             # 약 10초
    python part4_forecast/peak_tomorrow.py 내파일.csv   # 배운 모델을 국내 사업장 파일에 대 봄
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.ensemble import HistGradientBoostingRegressor

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "part3_tool"))

import detect  # noqa: E402
from check_lead import DATA, HOURS, country_of  # noqa: E402

AS_IS = ["요일", "휴일", "어제 휴일", "지난주 휴일"]
HINTS = ["어제 최대", "지난주 최대", "이틀 전 최대", "같은 요일 최대", "7일 최대", "28일 최대", "어제 평균", "지난주 평균", *AS_IS]
LEAVES = 31  # 9~10월에서 고른 값


def lead(b, g, tz):
    return building(b, g.set_index("timestamp")["meter_reading"].reindex(HOURS), *country_of(tz))


def building(b, x, country, sub=None):
    """건물 하나의 시간별 값(하루가 0시에 시작) → 날마다 표. 모든 힌트는 그날 0시 전의 값으로만 만든다."""
    grid = pd.DataFrame(x.to_numpy().reshape(-1, 24), index=x.index[::24])
    enough = grid.notna().sum(axis=1) >= 20
    grid[~enough] = np.nan
    top, mean = grid.max(axis=1), grid.mean(axis=1)
    unit = mean.shift(1).rolling(7, min_periods=5).mean()
    unit = unit.where(unit > 0)
    off = pd.Series((detect.holiday_names(grid.index, country, sub) != "").to_numpy().astype(int), index=grid.index)
    same = pd.concat([top.shift(7 * k) for k in (1, 2, 3, 4)], axis=1).median(axis=1, skipna=True)
    day = pd.DataFrame({
        "최대": top, "실제 시각": grid.fillna(-1).idxmax(axis=1), "단위": unit, "어제 최대": top.shift(1), "지난주 최대": top.shift(7),
        "이틀 전 최대": top.shift(2), "같은 요일 최대": same, "7일 최대": top.shift(1).rolling(7, min_periods=5).max(),
        "28일 최대": top.shift(1).rolling(28, min_periods=20).max(), "어제 평균": mean.shift(1), "지난주 평균": mean.shift(7),
        "요일": grid.index.dayofweek, "휴일": off, "어제 휴일": off.shift(1), "지난주 휴일": off.shift(7), "건물": b})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # 네 주가 모두 빈 시각
        usual = np.nanmedian(np.stack([grid.shift(7 * k).to_numpy() for k in (1, 2, 3, 4)]), axis=0)
    for name, shape in (("어제 최대", grid.shift(1).to_numpy()), ("지난주 최대", grid.shift(7).to_numpy()), ("같은 요일 최대", usual)):
        day[f"{name} 시각"] = np.where(np.isnan(shape), -1, shape).argmax(axis=1)
    ok = day[["최대", "단위", "어제 최대", "지난주 최대", "28일 최대"]].notna().all(axis=1) & (day["최대"] > 0)
    return day[ok].rename_axis("날짜").reset_index()


def scaled(t):
    return pd.DataFrame({c: t[c] if c in AS_IS else (t[c] / t["단위"]).clip(-20, 20) for c in HINTS})


def learn(t, leaves=LEAVES):
    m = HistGradientBoostingRegressor(loss="absolute_error", max_iter=200, learning_rate=0.05, max_leaf_nodes=leaves,
                                      early_stopping=False, random_state=0)
    return m.fit(scaled(t), (t["최대"] / t["단위"]).clip(0, 20))


def predict(model, t):
    return pd.Series(model.predict(scaled(t)), index=t.index) * t["단위"]


def report(t, guess, title):
    """건물마다 오차율을 내고 건물끼리 가운데 값을 본다(사용량이 큰 건물 몇 곳이 결과를 정하지 않게)."""
    print(f"\n{title}: 건물 {t['건물'].nunique()}개 · {len(t):,}일")
    rows, per, total = [], {}, t["최대"].groupby(t["건물"]).sum()
    for name in ("어제 최대", "지난주 최대", "같은 요일 최대", "모델"):
        value = guess if name == "모델" else t[name]
        per[name] = (value - t["최대"]).abs().groupby(t["건물"]).sum() / total * 100
        row = {"방법": name, "최대 오차율(%)": per[name].median()}
        if name != "모델":  # 시각은 모델로 맞혀도 「같은 요일」보다 나아지지 않아 따로 배우지 않는다
            near = (t[f"{name} 시각"] - t["실제 시각"]).abs() <= 1
            row["시각을 1시간 안으로 맞힌 날(%)"] = near.groupby(t["건물"]).mean().median() * 100
        rows.append(row)
    print(pd.DataFrame(rows).round(1).to_string(index=False, na_rep="-"))
    if len(total) == 1:  # 건물이 하나면 건물끼리 다시 뽑을 수 없어 날을 이레씩 묶어 다시 뽑는다
        gain = ((t["같은 요일 최대"] - t["최대"]).abs() - (guess - t["최대"]).abs()).to_numpy() / t["최대"].mean() * 100
        rng, at = np.random.default_rng(0), np.arange(7)
        boot = [gain[(rng.integers(0, len(gain) - 6, len(gain) // 7)[:, None] + at)].mean() for _ in range(5000)]
        print(f"「같은 요일 최대」보다 줄어든 오차율 {gain.mean():.1f}%p (95% {np.quantile(boot, .025):.1f} ~ {np.quantile(boot, .975):.1f})")
        return
    gain = (per["같은 요일 최대"] - per["모델"]).to_numpy()
    rng = np.random.default_rng(0)
    boot = [np.median(rng.choice(gain, len(gain))) for _ in range(5000)]
    print(f"「같은 요일 최대」보다 줄어든 오차율 {np.median(gain):.1f}%p (건물 다시 뽑기 95% {np.quantile(boot, .025):.1f} ~ "
          f"{np.quantile(boot, .975):.1f}), 나아진 건물 {(gain > 0).mean():.0%}")


def main():
    d = pd.read_csv(DATA / "lead1.0-small.csv", parse_dates=["timestamp"])
    m = pd.read_csv(DATA / "bdg2_metadata.csv").dropna(subset=["building_id_kaggle"])
    tz = dict(zip(m["building_id_kaggle"].astype(int), m["timezone"]))
    order = np.random.default_rng(0).permutation(np.sort(d["building_id"].unique()))
    day = pd.concat(Parallel(n_jobs=-1)(delayed(lead)(b, g, tz[b]) for b, g in d.groupby("building_id")))

    def cut(ids, a, b):
        return day[day["건물"].isin(ids) & (day["날짜"] >= a) & (day["날짜"] < b)]
    known, unseen = order[:100], order[100:]
    if len(sys.argv) > 1:  # 내 파일: LEAD로 배운 모델을 그대로 대 본다. 그 파일로는 배우지 않는다
        raw = detect.read_any(Path(sys.argv[1]))
        model = learn(cut(known, "2016-02-01", "2016-11-01"), LEAVES)
        for title, x in (("시간별 최대", detect.to_series(raw)), ("한 시간 안의 15분 최대", detect.to_peak(raw))):
            rows = building(0, x, "KR")
            report(rows, predict(model, rows), f"{Path(sys.argv[1]).name} · {title}")
            work = rows[(rows["요일"] < 5) & (rows["휴일"] == 0)]
            report(work, predict(model, work), f"{Path(sys.argv[1]).name} · {title} · 평일만")
        return
    for leaves in (7, 15, 31):
        rows = cut(known, "2016-09-01", "2016-11-01")
        report(rows, predict(learn(cut(known, "2016-02-01", "2016-09-01"), leaves), rows), f"설정 고르기(9~10월, 잎 {leaves})")
    rows = cut(unseen, "2016-11-01", "2017-01-01")
    report(rows, predict(learn(cut(known, "2016-02-01", "2016-11-01"), LEAVES), rows),
           f"시험(처음 보는 건물, 11~12월, 잎 {LEAVES})")


if __name__ == "__main__":
    main()
