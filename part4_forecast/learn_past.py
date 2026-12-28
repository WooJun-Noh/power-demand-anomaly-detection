"""지난 넉 달의 수요를 방법마다 다시 예측해 learn_demand.csv에 둔다. 비교할 날이 쌓이기를 석 달 기다리지 않으려는 것이다.

2026년 수요를 뒤늦게 채운 뒤(history/kpx_2026.csv) 한 번 만들었다. 날마다 그날보다 앞선 자료만 쓴다. 다만 매일이 아니라
한 주에 한 번 다시 배운다(매일 배우면 한 시간쯤 걸림). 「새로 배우지 않기」는 멈춘 날(FROZEN)보다 앞이라 비교할 것이 없어 뺀다.

    OMP_NUM_THREADS=1 python part4_forecast/learn_past.py --store store    # 약 10분

이 넉 달은 방법을 고르는 데 썼으므로, 앞으로 예측을 시험하는 기간으로 쓰면 안 된다.
"""

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[1])]

import learn_ways  # noqa: E402
import live  # noqa: E402
from analyst import store as collected  # noqa: E402

FIRST, END = pd.Timestamp("2026-08-29"), pd.Timestamp("2026-12-26")  # 120일(learn.WINDOW)
WARM = 21  # 「최근 오차만큼 고치기」가 첫날부터 볼 지난 오차
PATH = Path(__file__).with_name("learn_demand.csv")


def job(args) -> pd.Series:
    kind, months, x, gfs, days = args
    past = live.rows(x, gfs, days[0])[0]
    if months:
        past = past[past.index >= days[0] - pd.DateOffset(months=months)]
    today = pd.concat([live.rows(x, gfs, d)[1] for d in days])
    return learn_ways._demand_part((kind, past, today))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True, help="data 브랜치를 연 폴더")
    args = ap.parse_args()
    x, gfs = live.known(collected.load_demand(args.store), args.store / "forecast" / "gfs.csv")
    days = pd.date_range(FIRST - pd.Timedelta(days=WARM), END)
    weeks = [days[i:i + 7] for i in range(0, len(days), 7)]
    kinds = [(k, m) for m in (0, 18) for k in ("나무", "신경망")] + [("신경망(추위 · 더위)", 0)]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(job, [(k, m, x, gfs, w) for k, m in kinds for w in weeks]))
    n = len(weeks)
    tree, net, tree18, net18, warm = (pd.concat(got[i * n:(i + 1) * n]) for i in range(5))
    out = pd.DataFrame({"두 모델 평균": (tree + net) / 2, "신경망만": net, "최근 1년 반만 배우기": (tree18 + net18) / 2})
    real = x.reindex(out.index)
    for way, base in learn_ways.FIXED.items():
        both = pd.DataFrame({"실제": real, "예측": out[base]}).dropna()
        daily = both.groupby(both.index.normalize()).agg(["sum", "count"])
        miss = (daily["실제", "sum"] / daily["예측", "sum"] - 1)[daily["실제", "count"] >= live.MIN_SCORED].to_frame("하루")
        more = {d: 1 + learn_ways.level(miss[miss.index < d]) for d in days}
        out[way] = ((net + warm) / 2 if way == learn_ways.NET_MIX else out[base]) * out.index.normalize().map(more)
    out[FIRST:].round(0).astype(int).to_csv(PATH, index_label="시각", encoding="utf-8")
    print(out[FIRST:].sub(real, axis=0).abs().mean().round(0).to_string())


if __name__ == "__main__":
    main()
