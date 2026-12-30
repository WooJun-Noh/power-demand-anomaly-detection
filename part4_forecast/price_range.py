"""내일 전력가격이 어디까지 빗나갈 수 있는지: 시각마다 열에 아홉이 들어올 범위를 낸다. price_live.py가 예측과 함께 남긴다.

가격은 날마다 빗나가는 폭이 크게 다르다. 그래서 폭을 하나로 두지 않고, 가격 모델과 같은 힌트로 「열에 하나쯤만 그 밖으로 나갈」
아래와 위를 따로 배운다(나무 모델의 5% · 95% 분위). 배운 범위는 실제보다 조금 좁게 나오므로(열에 여덟 남짓만 들어옴),
지난 한 해를 다달이 다시 배워 맞혀 보고 모자란 만큼을 시각마다 늘린다(price_range.csv). 까닭과 점수는 README의 「가격의 범위」.

    python part4_forecast/price_range.py --store store    # 늘릴 만큼을 다시 구함, 약 2분
"""

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]

import price  # noqa: E402

FILE = Path(__file__).with_name("price_range.csv")
COLUMNS = ["범위 아래", "범위 위"]
ENDS = (.05, .95)
NARROW = 5  # 원. 배운 폭이 이보다 좁으면 이만큼으로 보고 늘린다
NEAR = 2    # 늘릴 만큼은 앞뒤 두 시각까지 묶어 구한다


def ends(table: pd.DataFrame, first: pd.Timestamp, last: pd.Timestamp) -> pd.DataFrame:
    """first보다 앞선 자료로 배운 first ~ last의 아래와 위(늘리기 전)."""
    day = table.index.get_level_values("날짜")
    hints = price.hints_of(table, flow=True)
    past = table[(day >= price.START) & (day < first)].dropna(subset=["가격", price.BASE])
    rows = table[(day >= first) & (day <= last)]
    out = {}
    for name, q in zip(COLUMNS, ENDS):
        m = HistGradientBoostingRegressor(loss="quantile", quantile=q, max_iter=250, learning_rate=.05, max_leaf_nodes=15,
                                          min_samples_leaf=100, max_features=.4, early_stopping=False, random_state=0)
        out[name] = m.fit(past[hints], past["가격"] - past[price.BASE]).predict(rows[hints]) + rows[price.BASE]
    return pd.DataFrame(out, index=rows.index)


def widen(raw: pd.DataFrame, more: pd.DataFrame) -> pd.DataFrame:
    """배운 폭의 몇 배만큼 옮긴 아래와 위. more는 시각마다의 배수. 가격은 0원 아래로 내려가지 않는다."""
    low, high = (raw[c] for c in COLUMNS)
    size = (high - low).clip(lower=NARROW)
    m = more.reindex(raw.index.get_level_values("시각"))
    return pd.DataFrame({c: (raw[c] + size * m[c].to_numpy()).clip(lower=0) for c in COLUMNS})


def fit(raw: pd.DataFrame, real: pd.Series) -> pd.DataFrame:
    """시각마다 옮길 배수: 실제가 아래(위) 끝에서 벗어난 정도의 5%(95%) 자리."""
    size = (raw[COLUMNS[1]] - raw[COLUMNS[0]]).clip(lower=NARROW)
    off = {c: ((real - raw[c]) / size).unstack() for c in COLUMNS}
    return pd.DataFrame({c: [np.nanquantile(off[c][[(h + k) % 24 for k in range(-NEAR, NEAR + 1)]], q) for h in range(24)]
                         for c, q in zip(COLUMNS, ENDS)}, index=pd.RangeIndex(24, name="시각"))


def predict(table: pd.DataFrame, day: pd.Timestamp, guess: np.ndarray) -> pd.DataFrame:
    """day 0~23시의 범위. 예측(guess)은 늘 범위 안에 든다."""
    out = widen(ends(table, day, day), pd.read_csv(FILE, index_col="시각"))
    return pd.DataFrame({COLUMNS[0]: np.minimum(out[COLUMNS[0]], guess), COLUMNS[1]: np.maximum(out[COLUMNS[1]], guess)}, index=out.index)


def main():
    import price_live
    from analyst import store as collected
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True, help="data 브랜치를 연 폴더")
    args = ap.parse_args()
    recent = collected.load_smp(args.store)["SMP"].dropna()
    p = price_live.all_prices(recent)
    gfs = price_live.known(args.store, recent, p.index[-1])[1]
    table = price.make_table(p, gfs, None)
    first = (p.index[-1] - pd.DateOffset(months=12)).to_period("M").to_timestamp()
    months = pd.date_range(first, p.index[-1], freq="MS")
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        raw = pd.concat(pool.map(ends, [table] * len(months), months, months + pd.offsets.MonthEnd(1)))
    raw = raw[raw.index.get_level_values("날짜") > p.index[-1] - pd.Timedelta(days=365)]
    more = fit(raw, table["가격"].reindex(raw.index))
    more.round(3).to_csv(FILE, encoding="utf-8")
    print(more.round(3).T.to_string())


if __name__ == "__main__":
    main()
