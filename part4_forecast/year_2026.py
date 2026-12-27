"""한 번도 보지 않은 2026년(1월 1일 ~ 12월 18일)으로 매일 쓰는 예측을 시험한다.

달마다 그 앞의 자료로만 학습해 그달을 예측한다. 설정은 하나도 고르지 않는다. 약 4분.

    OMP_NUM_THREADS=1 python part4_forecast/year_2026.py
"""

import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[1])]

import error_range  # noqa: E402
import holiday_hints  # noqa: E402
import neural  # noqa: E402


def job(args):
    model, known, rows = args
    return (holiday_hints if model == "나무" else neural).fit_predict(known, rows)


def main():
    t = neural.load_table()
    t = t[t.index >= "2022-01-01"]
    months = list(pd.date_range("2026-01-01", "2026-12-01", freq="MS")) + [pd.Timestamp("2027-01-01")]
    parts = [(t[t.index < a], t[(t.index >= a) & (t.index < b)]) for a, b in zip(months, months[1:])]
    once = (t[t.index < months[0]], t[t.index >= months[0]])  # 2025년까지만 배우고 한 해를 그대로 쓰기
    jobs = [(m, *p) for p in parts + [once] for m in ("나무", "신경망")]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(job, jobs))
    f = pd.DataFrame({"다달이 다시 배움": (pd.concat(got[0:-2:2]) + pd.concat(got[1:-2:2])) / 2,
                      "2025년까지만 배움": (got[-2] + got[-1]) / 2, "지난주 같은 시각": once[1]["지난주 같은 시각"]})
    real = once[1]["수요"]
    miss = f.sub(real, axis=0)
    rate = miss.div(real, axis=0) * 100
    print(f"{len(real)}시간, {real.index[0]:%Y-%m-%d} ~ {real.index[-1]:%Y-%m-%d}")
    print(pd.DataFrame({"평균 오차(MW)": miss.abs().mean().round(), "오차율(%)": rate.abs().mean().round(2), "치우침(%)": rate.mean().round(2)}))
    print("\n달마다 오차율(%)\n" + rate.abs().groupby(rate.index.month).mean().round(2).to_string())
    model = f["다달이 다시 배움"]
    width = error_range.spread(model.index, error_range.load())
    print(f"\n열에 아홉이 들어온다던 범위에 실제로 든 비율: {(miss['다달이 다시 배움'].abs() <= model * width).mean() * 100:.1f}%")
    days = rate["다달이 다시 배움"].groupby(rate.index.date).mean()
    print("\n가장 크게 틀린 날(하루 평균, %)\n" + days[days.abs().sort_values().index[-8:]].round(1).to_string())


if __name__ == "__main__":
    main()
