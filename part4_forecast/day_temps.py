"""하루 안의 기온: 세 시간마다(0시, 3시 … 21시)와 아침 최저(3~9시). 지점 97곳, 엿새 뒤까지. 「내일 아침 몇 도야?」 「퇴근할 때 추워?」의 답.

하루 최저기온은 대개 해 뜰 무렵에 나오지만, 낮부터 추워지는 날에는 그날 밤늦게 나온다. 그런 날 하루 최저를 아침 기온이라고 하면 몇 도씩 틀린다(2026-12-31 서울: 하루 최저 -7.3°C는 밤 것).
spots_sky.py가 받은 네 예보(유럽 · 유럽 AI · 미국 · 미국 평균)의 같은 시각 기온을 지점에 맞춰 고치고 평균한다. 고치는 법과 몫은 sky_mix.py의 최저 · 최고기온과 같다.
따로 돌리지 않고 spots_sky.py가 불러 forecast/sky/<만든 날>.csv에 칸으로 붙인다. 미국과 유럽 예보 가운데 하나라도 못 받은 날에는 칸이 없다.

    python part4_forecast/day_temps.py --tune 폴더 --real store/history  # 고칠 값과 점수를 다시 구한다. 폴더는 sky_mix.py --tune과 같은 것
"""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import sky_mix  # noqa: E402
import spots_sky as sky  # noqa: E402
from spots_sky import CLOCK, MORNING  # noqa: E402

KEYS = [*CLOCK, MORNING]
FIT, SCORE = HERE / "day_temps.csv", HERE / "day_temps_score.csv"
WIDTH, SPREAD = HERE / "day_temps_width.csv", HERE / "day_temps_spread.csv"  # 하루 뒤의 폭(지점 × 칸), 그날의 폭을 정하는 계수(sky_mix.py와 같은 방법)
NEED = ("평균", "최고", "최저", "비")  # temp_hints가 함께 보는 값


def predict(first, more, days, temps):
    """(날짜, 지점) × (KEYS와 그 폭 「아침폭」 …). first는 GFS 값, more는 sky_mix.download()의 결과. 모두 하루 ~ 이레 뒤 순서."""
    views, out = {sky_mix.PLAIN: first, **more}, {}
    width, spread = pd.read_csv(WIDTH, index_col="지점"), pd.read_csv(SPREAD, index_col=["칸", "며칠 뒤"])
    for key in KEYS:
        got = {s: {n: sky_mix.one_source(n, v, key, s, days, temps) for n, v in views.items()} for s in sky_mix.rain_cells()}
        each = {s: np.array([*x.values()]) for s, x in got.items()}
        out[key] = pd.DataFrame({s: sky_mix.together(x) for s, x in got.items()}, index=days).stack()
        w = spread.loc[key].reindex(sky.DAYS).to_numpy()
        out[key + "폭"] = pd.DataFrame({s: width.at[s, key] * np.exp((sky_mix.spread_hints(x.std(axis=0, ddof=1), days) * w).sum(axis=1)) for s, x in each.items()}, index=days).stack()
    return pd.DataFrame(out).rename_axis(["날짜", "지점"])


def add(t, first, more, days):
    """sky_mix.mix()의 표에 KEYS 칸을 붙인다. 어느 시각도 그날의 최저와 최고 밖으로 나가지 않게 한다."""
    got = predict(first, more, days, load_fit()).reindex(t.index)
    return t.join(got[KEYS].clip(t["최저"], t["최고"], axis=0)).join(got.drop(columns=KEYS))


def load_fit():
    return pd.read_csv(FIT, index_col=["예보", "값", "며칠 뒤", "지점"]).sort_index()


def real_hours(folder):
    """{칸: 날짜 × 지점 이름}. 하루 24시간이 다 있는 날만."""
    names = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"]
    t = pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True) for f in sorted(Path(folder).glob("asos_*_기온.csv.gz"))]).rename(columns=names)
    whole = t.resample("D").count() == 24
    out = {k: t[t.index.hour == int(k[:-1])] for k in CLOCK} | {MORNING: t[t.index.hour.isin(range(3, 10))].resample("D").min(), "최저": t.resample("D").min()}
    return {k: x.set_axis(x.index.normalize()).where(whole) for k, x in out.items()}


def keep_width(d):
    """(며칠 뒤, 날짜, 지점)마다의 예상 · 실제 · 갈림 → 빗나갈 폭을 정하는 두 파일."""
    got = sky_mix.tune_spread(d, KEYS)
    pd.DataFrame({k: base for k, (base, *_) in got.items()}).rename_axis("지점").round(2).to_csv(WIDTH, encoding="utf-8")
    # 며칠 뒤마다의 배는 상수에 넣어 둔다
    pd.concat({k: w.assign(밑=w["밑"] + np.log(times)) for k, (_, times, w) in got.items()}, names=["칸", "며칠 뒤"]).round(4).to_csv(SPREAD, encoding="utf-8")


def tune(folder, real_folder):
    real, spots = real_hours(real_folder), list(sky_mix.rain_cells())
    each, rows = {}, {}
    with ProcessPoolExecutor() as pool:
        for name in (sky_mix.PLAIN, *sky_mix.SOURCES):
            v, a, d = sky.read_grab(folder) if name == sky_mix.PLAIN else sky_mix.read_grab(folder, name)
            jobs = ((name, key, s, {k: v[k] for k in {*NEED, key}}, a, d, real[key][s].reindex(d).to_numpy()) for key in KEYS for s in spots)
            for _, key, s, g, r in pool.map(sky_mix.fit_temp, jobs, chunksize=4):
                each.setdefault(key, {}).setdefault(name, {})[s] = g
                rows |= r
            print(name, flush=True)
    import spots_map  # 예보 지도 전체로 본 값도 반 섞는다
    maps, score, past = spots_map.past(Path(real_folder).parent, ["기온"]), {}, {}
    long = lambda x: x.rename_axis(["며칠 뒤", "날짜"]).stack().rename_axis(["며칠 뒤", "날짜", "지점"])  # noqa: E731
    for key in KEYS:
        named = {n: pd.DataFrame(x) for n, x in each[key].items()}
        got, on = [*named.values()], sky_mix.common(named.values())
        guess = sky_mix.together({n: g.loc[on] for n, g in named.items()})
        past[f"{key} 갈림"] = long(pd.DataFrame(np.std([g.loc[on, guess.columns] for g in got], axis=0, ddof=1), on, guess.columns))
        guess = (guess + maps[key].reindex(on)[guess.columns].fillna(guess)) / 2
        past[key], past[f"실제 {key}"] = long(guess), long(real[key].reindex(on.get_level_values(1))[guess.columns].set_axis(on))
        miss = (guess - real[key].reindex(on.get_level_values(1)).set_axis(on)).abs()
        for a, e in miss.groupby(level=0):
            score[a, key] = {"평균 차이": e.stack().mean(), "폭": e.stack().quantile(.9), "GFS만 평균 차이": (got[0].loc[e.index] - real[key].reindex(e.index.get_level_values(1)).set_axis(e.index)).abs().stack().mean(), "수": e.count().sum()}
    keep_width(pd.DataFrame(past))
    pd.DataFrame(rows).T.rename_axis(["예보", "값", "며칠 뒤", "지점"]).infer_objects().round(3).to_csv(FIT, encoding="utf-8")
    out = pd.DataFrame(score).T.rename_axis(["며칠 뒤", "칸"]).sort_index().round(3).astype({"수": int})
    out.to_csv(SCORE, encoding="utf-8")
    print(out["평균 차이"].unstack()[KEYS].to_string(), "\n", out["폭"].unstack()[KEYS].to_string())
    return each


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tune", required=True, help="spots_sky.py와 sky_mix.py의 --grab으로 받은 폴더")
    ap.add_argument("--real", required=True, help="asos_history.py가 받아 둔 폴더")
    args = ap.parse_args()
    tune(args.tune, args.real)
