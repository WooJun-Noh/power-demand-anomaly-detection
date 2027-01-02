"""지난 넉 달의 수요 · 가격 · 지점별 기온을 방법마다 다시 예측해 learn_demand.csv · learn_price.csv · learn_temp.csv에 둔다. 비교할 날이 쌓이기를 석 달 기다리지 않으려는 것이다.

2026년 수요를 뒤늦게 채운 뒤(history/kpx_2026.csv) 한 번 만들었다. 날마다 그날보다 앞선 자료만 쓴다. 다만 매일이 아니라
한 주에 한 번 다시 배운다(매일 배우면 한 시간쯤 걸림). 「새로 배우지 않기」는 멈춘 날(FROZEN)보다 앞이라 비교할 것이 없어 뺀다.

    OMP_NUM_THREADS=1 python part4_forecast/learn_past.py --store store                # 수요, 약 15분
    OMP_NUM_THREADS=1 python part4_forecast/learn_past.py --store store --what 가격    # 약 5분
    OMP_NUM_THREADS=1 python part4_forecast/learn_past.py --store store --what AI햇빛  # 수요의 새 방법 하나만 더함, 약 5분
    python part4_forecast/learn_past.py --store store --what 기온 --grabs 폴더           # 1분. 폴더는 sky_mix.py --tune에 주는 것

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
import price  # noqa: E402
import price_live  # noqa: E402
from analyst import store as collected  # noqa: E402

FIRST, END = pd.Timestamp("2026-09-02"), pd.Timestamp("2026-12-30")  # 120일(learn.WINDOW)
AI_END = pd.Timestamp("2027-01-01")  # --what AI햇빛이 되짚는 마지막 날. 이미 넣은 되짚음보다 뒤여야 learn_ways.begin()이 새 칸을 넣는다
WARM = 21  # 「최근 오차만큼 고치기」가 첫날부터 볼 지난 오차
PATH = Path(__file__).with_name("learn_demand.csv")
PRICE_FIRST, PRICE_END = pd.Timestamp("2026-09-02"), pd.Timestamp("2026-12-30")  # 120일
PRICE_PATH = Path(__file__).with_name("learn_price.csv")
TEMP_FIRST, TEMP_END = pd.Timestamp("2026-09-01"), pd.Timestamp("2027-01-01")
TEMP_PATH = Path(__file__).with_name("learn_temp.csv")


def job(args) -> pd.Series:
    kind, months, x, gfs, days = args
    past = live.rows(x, gfs, days[0])[0]
    if months:
        past = past[past.index >= days[0] - pd.DateOffset(months=months)]
    today = pd.concat([live.rows(x, gfs, d)[1] for d in days])
    return learn_ways._demand_part((kind, past, today))


def near_days(x, gfs, days) -> pd.Series:
    """닮은 날을 찾는 모델(alike.py). 배우는 데 1초도 안 걸려 매일처럼 날마다 다시 배운다."""
    import alike
    import sun_hints
    table = pd.concat(live.rows(x, gfs, days[-1])).drop(columns=sun_hints.SMART)
    return alike.predict_days(table, days)


def price_job(args) -> pd.DataFrame:
    t, days = args
    from threadpoolctl import threadpool_limits
    when = t.index.get_level_values("날짜")
    known = t[when <= days[-1]]
    with threadpool_limits(1):
        # 첫날 앞의 자료로 한 번 배워 한 주를 낸다. 고치는 방법은 날마다 달라 뒤에서 따로 만든다
        return learn_ways.price_rows(known, days, [w for w in learn_ways.PRICE if w not in (learn_ways.LAST, learn_ways.STALE)])


def prices(root: Path, big: Path) -> None:
    days = pd.date_range(PRICE_FIRST - pd.Timedelta(days=WARM), PRICE_END)
    recent = collected.load_smp(root)["SMP"].dropna()
    p, gfs = price_live.known(root, recent, PRICE_END)
    t = price.make_table(p, gfs, None)
    big = pd.read_csv(big, index_col="시각", parse_dates=True)["큰 모델"]
    t.loc[pd.MultiIndex.from_arrays([big.index.normalize(), big.index.hour]), price.BIG] = big.to_numpy()
    weeks = [days[i:i + 7] for i in range(0, len(days), 7)]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        out = pd.concat(pool.map(price_job, [(t, w) for w in weeks]))
    real = recent.reindex(out.index)
    base = out[learn_ways.PRICE[0]]
    miss = (real.groupby(real.index.normalize()).sum() / base.groupby(base.index.normalize()).sum() - 1).to_frame("하루")
    out[learn_ways.LAST] = base * (1 + out.index.normalize().map({d: learn_ways.level(miss[miss.index < d]) for d in days}))
    out = out[PRICE_FIRST:]
    out.round(2).to_csv(PRICE_PATH, index_label="시각", encoding="utf-8")
    print(out.sub(real, axis=0).abs().mean().round(2).to_string())


def temps(root: Path, folder: str) -> None:
    """하루 뒤의 지점별 기온. 「그대로」는 2025년, 「세 예보 섞기」와 「AI 예보…」는 2024 · 2025년으로 구한 고칠 값을 써서 2026년의 실제 값은 보지 않는다."""
    import sky_mix
    import spots_ahead
    import spots_map
    import spots_sky
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        mixed, smart = (sky_mix.past_mean(folder, sky_mix.real_mean(root / "history"), pool, names)[0].loc[1] for names in (("유럽", "미국 평균"), tuple(sky_mix.SOURCES)))
    maps = spots_map.past(root, ["기온"])[spots_map.MEAN].loc[1]
    v, ahead, days = spots_sky.read_grab(folder)
    grid = pd.DataFrame(v["평균"][ahead == 1], index=days[ahead == 1], columns=spots_ahead.GRID)
    base = {"그대로": spots_ahead.fixed(grid, pd.read_csv(spots_ahead.FIX, index_col="지점")), learn_ways.MIXED: mixed, learn_ways.SMART: (smart + maps.reindex(smart.index)[smart.columns].fillna(smart)) / 2}
    real = sky_mix.real_mean(root / "history")
    late = spots_ahead.actual(root).unstack()
    real = pd.concat([real, late[late.index > real.index[-1]]])
    out = []
    for d in pd.date_range(TEMP_FIRST, TEMP_END):
        got = {w: t.loc[d] for w, t in base.items()}
        for way, b in learn_ways.TEMP_BASE.items():
            miss = (real - base[b]).loc[d - pd.Timedelta(days=60):d - pd.Timedelta(days=1)]
            got[way] = got[b] + learn_ways.shift(miss, 5, .65)
        out.append(pd.DataFrame(got)[learn_ways.TEMP].rename_axis("지점").assign(날짜=f"{d:%Y-%m-%d}").reset_index())
    out = pd.concat(out)[["날짜", "지점", *learn_ways.TEMP]]
    out.round(2).to_csv(TEMP_PATH, index=False, encoding="utf-8")
    truth = real.stack().reindex(pd.MultiIndex.from_arrays([pd.to_datetime(out["날짜"]), out["지점"]])).to_numpy()
    print(out[learn_ways.TEMP].sub(truth, axis=0).abs().mean().round(3).to_string())


def add_smart(x, gfs) -> None:
    """이미 만든 learn_demand.csv에 「AI 날씨 모델의 햇빛까지 배우기」의 칸만 더한다. 다른 방법은 다시 배우지 않는다."""
    import alike
    import sun_hints
    days = pd.date_range(FIRST - pd.Timedelta(days=130), AI_END)  # 시각마다의 몫을 정할 지난 넉 달까지
    weeks = [days[i:i + 7] for i in range(0, len(days), 7)]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(job, [(k, 0, x, gfs, w) for k in learn_ways.AI_NETS for w in weeks]))
    net = pd.concat(got).groupby(level=0).mean()
    table = pd.concat(live.rows(x, gfs, days[-1]))
    table = table.assign(**{c[3:]: table[c] for c in sun_hints.SMART}).drop(columns=sun_hints.SMART)
    near, real = alike.predict_days(table, days).reindex(net.index), x.reindex(net.index)
    way, old = learn_ways.walk_by_hour(net, near.fillna(net), real)[FIRST:], pd.read_csv(PATH, index_col="시각", parse_dates=True)
    old = old.drop(columns=[learn_ways.AI_SUN], errors="ignore").reindex(way.index)
    out = old.assign(**{learn_ways.AI_SUN: way}).round(0).astype("Int64")
    out.to_csv(PATH, index_label="시각", encoding="utf-8")
    print(out[:END].astype(float).sub(real[FIRST:END], axis=0).abs().mean().round(0).to_string())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True, help="data 브랜치를 연 폴더")
    ap.add_argument("--what", choices=["수요", "AI햇빛", "가격", "기온"], default="수요")
    ap.add_argument("--grabs", help="기온: 지난 예보를 받아 둔 폴더")
    ap.add_argument("--big", type=Path, help="가격: pretrained.py --past로 만든 파일")
    args = ap.parse_args()
    if args.what == "가격":
        return prices(args.store, args.big)
    if args.what == "기온":
        return temps(args.store, args.grabs)
    x, gfs = live.known(collected.load_demand(args.store), args.store / "forecast" / "gfs.csv")
    if args.what == "AI햇빛":
        return add_smart(x, gfs)
    days = pd.date_range(FIRST - pd.Timedelta(days=WARM), END)
    weeks = [days[i:i + 7] for i in range(0, len(days), 7)]
    kinds = [(k, m) for m in (0, 18) for k in ("나무", "신경망")] + [(k, 0) for k in ("신경망(추위 · 더위)", *learn_ways.SUN_NETS, *learn_ways.WIDE_NETS)]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(job, [(k, m, x, gfs, w) for k, m in kinds for w in weeks]))
    n = len(weeks)
    tree, net, tree18, net18, warm, sun, sun_warm, wide, wide_warm = (pd.concat(got[i * n:(i + 1) * n]) for i in range(9))
    out = pd.DataFrame({"두 모델 평균": (tree + net) / 2, "신경망만": net, "최근 1년 반만 배우기": (tree18 + net18) / 2, learn_ways.SUN: (sun + sun_warm) / 2, learn_ways.WIDE: (wide + wide_warm) / 2})
    out[learn_ways.ALIKE] = (out[learn_ways.WIDE] + near_days(x, gfs, days)) / 2
    real = x.reindex(out.index)
    out[learn_ways.HOURLY] = learn_ways.walk_by_hour(out[learn_ways.WIDE], 2 * out[learn_ways.ALIKE] - out[learn_ways.WIDE], real)
    for way, base in learn_ways.FIXED.items():
        both = pd.DataFrame({"실제": real, "예측": out[base]}).dropna()
        daily = both.groupby(both.index.normalize()).agg(["sum", "count"])
        miss = (daily["실제", "sum"] / daily["예측", "sum"] - 1)[daily["실제", "count"] >= live.MIN_SCORED].to_frame("하루")
        more = {d: 1 + learn_ways.level(miss[miss.index < d]) for d in days}
        out[way] = ((net + warm) / 2 if way == learn_ways.NET_MIX else out[base]) * out.index.normalize().map(more)
    out = out.drop(columns=[w for w in learn_ways.DEMAND_OUT if w in out])
    out[FIRST:].round(0).astype(int).to_csv(PATH, index_label="시각", encoding="utf-8")
    print(out[FIRST:].sub(real, axis=0).abs().mean().round(0).to_string())


if __name__ == "__main__":
    main()
