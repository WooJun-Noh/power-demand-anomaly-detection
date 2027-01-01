"""시도 17곳의 오존(하루 가운데 가장 높은 한 시간 값)을 오늘부터 엿새 뒤까지 예측한다. 매일 자정 뒤에 한 번 만든다.

- 입력: dust.py가 쓰는 예보(미국 해양대기청 GEFS-Aerosols와 GEFS 평균, 전날 15시(KST)에 시작한 것)와 같은 GEFS 평균의 햇빛 · 구름. 저작권이 없다
- 정답: 국립환경과학원 대기오염도 확정자료(공공데이터포털 15070898, 이용허락범위 제한 없음). 하루에 열여덟 시간 넘게 잰 측정소마다 그날의 가장 높은 값을 구해 시도의 평균을 낸다
- 에어코리아의 실시간 값은 변경금지 조건이라 쓰지 않는다. 그래서 어제 값을 모르는 채로 예측한다
- 오존주의보(한 시간 0.12ppm)는 측정소 하나만 넘어도 내려진다. 시도의 평균과 따로, 시도 안에서 한 곳이라도 넘을 확률을 낸다

data 브랜치 ozone_forecast/<만든 날>.csv에 고치지 않고 남기고, 질문 화면은 ask/ozone.json을 읽는다. 단위는 ppb(1,000ppb = 1ppm).

    python part4_forecast/ozone.py --store store [--date 2027-01-02]
    python part4_forecast/ozone.py --grab 2023-01 2025-12 --out 폴더                # 지난 햇빛 예보 받기(한 달에 12초쯤)
    python part4_forecast/ozone.py --build 폴더 --dust dust.py로_받은_폴더 --real 폴더  # 배울 표(ozone_past.csv.gz)와 지난 해의 기록(ozone_years.json). real에는 확정자료를 air_<해>로 둔다
    python part4_forecast/ozone.py --tune                                           # 닮은 날 모델의 무게를 다시 정한다(1분 안)
    python part4_forecast/ozone.py --check                                          # 점수와 폭을 다시 구한다(1분쯤)
"""

import argparse
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import dust  # noqa: E402

PAST, ALIKE, WIDTH, SCORE, RISK, YEARS = (HERE / f"ozone_{k}" for k in ("past.csv.gz", "alike.csv", "width.csv", "score.csv", "risk.csv", "years.json"))
KEY = ["곳", "며칠 뒤", "날짜"]
DAYS, PLACES = dust.DAYS, dust.PLACES
SUN_HOURS, SUN = (18, 24, 30), (":DSWRF:surface", ":TCDC:")  # 9 · 15 · 21시(KST)에 끝나는 여섯 시간의 평균
WARN, BAD = 120, 90  # 오존주의보와 「나쁨」(ppb). 0.090ppm까지가 「보통」이다
SHARE = .5  # 닮은 날 모델의 몫
GROUPS = [("황사", "황사"), ("바깥", "|".join(dust.UPWIND)), ("먼지", "먼지"), ("때", "^[sc]2?$"), ("쉬는날", "쉬는날"), ("햇빛", "햇빛|구름"), ("안정", "안정"), ("기온", "기온"), ("습도", "습도"), ("비", "비"), ("바람", "")]


# ---------- 예보 받기와 배울 표 ----------

def sunlight(runs, workers=16):
    """→ (예보를 시작한 날, 며칠 뒤, 시각, 햇빛 · 구름, 위도, 경도)."""
    jobs = [(d, h + 24 * (a - 1)) for d in runs for a in DAYS for h in SUN_HOURS]
    one = lambda j: np.array([dust.crop(m) for m in dust.part(dust.GEFS.format(d=j[0], h=j[1]), [lambda x, w=w: w in x for w in SUN])], "f4")  # noqa: E731
    with ThreadPoolExecutor(workers) as ex:
        return np.array(list(ex.map(one, jobs))).reshape(len(runs), len(DAYS), len(SUN_HOURS), len(SUN), len(dust.LATS), len(dust.LONS))


def extra(x, sun, runs):
    """dust.hints()에 없는 힌트: 낮의 기온 · 습도 · 바람과 햇빛."""
    out = []
    for n, a in enumerate(DAYS):
        day = runs + pd.Timedelta(days=a)
        for s, (la, lo) in PLACES.items():
            i, j = np.abs(dust.LATS - la).argmin(), np.abs(dust.LONS - lo).argmin()
            g, q = x[:, n, :, 2:, i, j], sun[:, n, :, :, i - 1:i + 2, j - 1:j + 2].mean(axis=(3, 4))
            out.append(pd.DataFrame({
                "낮기온": g[:, 2, 2] - 273.15, "낮습도": g[:, 2, 3], "아침습도": g[:, 1, 3], "낮동서": g[:, 2, 0], "낮남북": g[:, 2, 1], "낮안정": g[:, 2, 4] - g[:, 2, 2], "낮위기온": g[:, 2, 4] - 273.15,
                "낮비": np.log1p(g[:, 1:3, 5].sum(axis=1)), "아침비": np.log1p(g[:, 1, 5]), "저녁비": np.log1p(g[:, 3, 5]), "아침햇빛": q[:, 0, 0], "낮햇빛": q[:, 1, 0], "저녁햇빛": q[:, 2, 0], "낮구름": q[:, 1, 1]},
                index=pd.MultiIndex.from_arrays([[s] * len(day), [a] * len(day), day], names=KEY)))
    return pd.concat(out)


def full(t):
    """dust.full()에 그 전날의 햇빛을 더한 것."""
    place, ahead, day = (t.index.get_level_values(k) for k in KEY)
    before = t["낮햇빛"].reindex(pd.MultiIndex.from_arrays([place, ahead - 1, day - pd.Timedelta(days=1)])).set_axis(t.index).fillna(t["낮햇빛"])
    return dust.full(t.drop(columns="최고", errors="ignore")).assign(**{"전날 햇빛": before})


def day_rows(f):
    """곳마다의 힌트를 여섯 지역의 평균으로 줄여 하루를 한 줄로. 칸마다의 묶음도 함께."""
    parts, groups = [], []
    for c in f.columns.drop([*PLACES, "ahead"]):
        w = f[c].unstack("곳")
        w = w[["서울"]].set_axis([c], axis=1) if c in dust.SAME else pd.DataFrame({f"{c} {k}": w[v].mean(axis=1) for k, v in dust.REGIONS.items()})
        parts.append(w)
        groups += [next(g for g, words in GROUPS if re.search(words, c))] * w.shape[1]
    return pd.concat(parts, axis=1), np.array(groups)


def day_targets(past):
    y = np.sqrt(past["실제"].unstack("곳")[list(PLACES)]).dropna()
    return (y - y.mean()) / y.std().mean(), y.mean().to_numpy(), y.std().mean()


def alike_days(past, rows, ahead):
    """조건이 닮은 지난 날들로 17곳을 한꺼번에 맞힌 값(제곱근). rows의 ahead일 뒤만."""
    import alike
    both, groups = day_rows(pd.concat([full(past), full(rows)], keys=[0, 1], names=["앞뒤"]))
    new, a = both.index.get_level_values("앞뒤") == 1, both.index.get_level_values("며칠 뒤")
    y, middle, size = day_targets(past)
    known = ~new & dust.together(a, ahead) & both.index.droplevel("앞뒤").isin(y.index)
    now = new & (a == ahead)
    z = alike._scaled(both, pd.Series(known, both.index))
    got = alike.answer(z[known], y.loc[both.index[known].droplevel("앞뒤")].to_numpy(), z[now], groups, pd.read_csv(ALIKE, index_col="이름")[dust.years(past)]) * size + middle
    return pd.DataFrame(got, both.index[now].droplevel("앞뒤"), pd.Index(list(PLACES), name="곳")).stack().reorder_levels(KEY)


def fit_predict(past, rows, ahead):
    """past(실제가 있는 표)로 배워 rows의 ahead일 뒤를 예측한다. 나무 모델 · 신경망 넷 · 닮은 날 모델을 섞는다. → 제곱근."""
    import warnings

    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.neural_network import MLPRegressor
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_limits
    use = dust.together(past.index.get_level_values("며칠 뒤").to_numpy(), ahead)
    x, y = full(past)[use].to_numpy(), np.sqrt(past["실제"].to_numpy()[use])
    z = full(rows)[rows.index.get_level_values("며칠 뒤") == ahead]
    with threadpool_limits(1), warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)  # 스물다섯 번만 배우고 멈추는 것이 고른 설정이다
        tree = HistGradientBoostingRegressor(max_iter=300, learning_rate=.05, max_leaf_nodes=15, min_samples_leaf=80, l2_regularization=10, max_features=.5, random_state=0).fit(x, y).predict(z.to_numpy())
        scale = StandardScaler().fit(x)
        see = lambda v: np.clip(scale.transform(v), -3.5, 3.5)  # noqa: E731
        net = [MLPRegressor(hidden_layer_sizes=(64, 32), alpha=1, learning_rate_init=2e-3, max_iter=25, batch_size=256, random_state=r).fit(see(x), y).predict(see(z.to_numpy())) for r in range(4)]
        near = alike_days(past, rows, ahead).reindex(z.index)
    return pd.Series(np.maximum((tree + np.mean(net, axis=0)) / 2 * (1 - SHARE) + near * SHARE, 1), z.index)


def load_past():
    """dust.py의 표에 오존에만 쓰는 힌트와 답을 붙인 것."""
    t = pd.read_csv(PAST, parse_dates=["날짜"]).set_index(KEY)
    return dust.load_past().drop(columns="실제").join(t, how="inner").sort_index()


def chance(p, risk):
    """제곱근 예측 → 시도 안의 한 곳이라도 오존주의보 기준을 넘을 확률(%)."""
    place, ahead = p.index.get_level_values("곳"), p.index.get_level_values("며칠 뒤").astype(str)
    z = risk["기울기"][ahead].to_numpy() * p.to_numpy() + risk["밑"][ahead].to_numpy() + risk["밑"][place].to_numpy()
    return pd.Series(100 / (1 + np.exp(-z)), p.index)


def table(p, width, risk):
    """제곱근 예측 → 오존, 열에 아홉이 드는 범위, 주의보 기준을 넘을 확률."""
    a = p.index.get_level_values("며칠 뒤").astype(str)
    low, high = (np.maximum(p.to_numpy() + width.loc[v, a].to_numpy(), 0) ** 2 for v in (5, 95))
    return pd.DataFrame({"오존": (p ** 2).round(1), "아래": low.round(), "위": high.round(), "주의보": chance(p, risk).round()}, p.index)


# ---------- 매일 ----------

def _job(args):
    return fit_predict(*args)


def predict(x, sun, run):
    runs = pd.DatetimeIndex([run])
    past, rows = load_past(), dust.hints(x, runs).join(extra(x, sun, runs))
    with ProcessPoolExecutor() as pool:
        p = pd.concat(pool.map(_job, [(past, rows, a) for a in DAYS]))
    return table(p, pd.read_csv(WIDTH, index_col="자리"), pd.read_csv(RISK, index_col="이름")).reset_index().sort_values(["날짜", "곳"])[["날짜", "곳", "오존", "아래", "위", "주의보"]]


def sheet(t, day):
    """질문 화면이 읽을 것."""
    return {"만든 날": f"{day:%Y-%m-%d}", "날": {f"{d:%Y-%m-%d}": {r["곳"]: [r["오존"], int(r["아래"]), int(r["위"]), int(r["주의보"])] for _, r in g.iterrows()} for d, g in t.groupby("날짜")},
            "빗나감": pd.read_csv(SCORE, index_col="며칠 뒤")["모델"].round(1).tolist()} | json.loads(YEARS.read_text(encoding="utf-8"))


# ---------- 다시 구하기 ----------

def grab(first, last, out):
    Path(out).mkdir(parents=True, exist_ok=True)
    for m in pd.period_range(first, last, freq="M"):
        runs = pd.date_range(m.start_time, m.end_time.normalize())
        np.savez_compressed(Path(out) / f"sun_{m}.npz", x=sunlight(runs, 40), runs=runs.strftime("%Y-%m-%d").to_numpy().astype(str))
        print(m, flush=True)


def real_days(path):
    """확정자료 → (시도, 측정소, 날)마다 그날의 가장 높은 한 시간 값(ppb). 열여덟 시간 넘게 잰 날만."""
    sys.path.insert(0, str(HERE.parent))
    from facts.build import table as read
    out = []
    for d in read(path, dtype=str, chunksize=1_000_000, usecols=["시도", "측정소코드", "측정일시", "오존"]):
        d = d.assign(날=d["측정일시"].str.replace(r"\D", "", regex=True).str[:8], v=pd.to_numeric(d["오존"], errors="coerce").where(lambda v: v >= 0) * 1000)
        out.append(d.groupby(["시도", "측정소코드", "날"])["v"].agg(["max", "count"]))
    d = pd.concat(out).groupby(level=[0, 1, 2]).agg({"max": "max", "count": "sum"}).reset_index()
    return d[d["count"] >= 18].assign(날=lambda t: pd.to_datetime(t["날"], errors="coerce"))


def build(folder, far, real):
    days = pd.concat([real_days(f) for f in sorted(Path(real).glob("air_20??"))])
    y = days.groupby(["시도", "날"])["max"].agg(["mean", "max"])
    y.index.names = ["곳", "날짜"]
    t = []
    for f in sorted(Path(far).glob("dust_*.npz")):
        z, runs = np.load(f), None
        x, runs = z["x"], pd.DatetimeIndex([str(r) for r in z["runs"]])
        if x.shape[1] < len(DAYS):  # 나흘 뒤부터를 따로 받아 둔 것
            x = np.concatenate([x, np.load(Path(far) / "late" / f.name.replace("dust_", "late_"))["x"]], axis=1)
        t.append(extra(x, np.load(Path(folder) / f.name.replace("dust_", "sun_"))["x"], runs))
    t = pd.concat(t)
    at = pd.MultiIndex.from_arrays([t.index.get_level_values("곳"), t.index.get_level_values("날짜")])
    t = t.round(1).assign(실제=y["mean"].reindex(at).round(1).to_numpy(), 최고=y["max"].reindex(at).round().to_numpy())
    t.dropna(subset=["실제"]).reset_index().to_csv(PAST, index=False, compression={"method": "gzip", "mtime": 0})
    year, month = y.index.get_level_values("날짜").year, y.index.get_level_values("날짜").month
    over = (y["max"] >= WARN).groupby([y.index.get_level_values("곳"), year]).sum().unstack()
    usual = y["mean"].groupby([y.index.get_level_values("곳"), month]).mean().unstack()
    YEARS.write_text(json.dumps({"넘은 날": {k: {str(c): int(v) for c, v in r.items()} for k, r in over.iterrows()}, "달마다": {k: [round(float(v)) for v in r] for k, r in usual.iterrows()}}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def tune():
    """닮은 날 모델의 무게를 배우는 해마다 따로 정한다. 겹치지 않게 내일의 예보만 본다."""
    import alike
    t, out = load_past(), {}
    year, ahead = t.index.get_level_values("날짜").year, t.index.get_level_values("며칠 뒤")
    x, groups = day_rows(full(t))
    with ProcessPoolExecutor() as pool:
        for use in ([2024], [2023], [2023, 2024], [2023, 2024, 2025]):
            y = day_targets(t[year.isin(use) & (ahead == 2)])[0]
            known = pd.Series(x.index.isin(y.index), x.index)
            out["·".join(map(str, use))] = alike.weigh(alike._scaled(x, known)[known.to_numpy()], y.loc[x.index[known]].to_numpy(), groups, pool, .1)
    pd.DataFrame(out).round(4).to_csv(ALIKE, index_label="이름", encoding="utf-8")


def fit_risk(p, over):
    """제곱근 예측과 넘었는지 → 며칠 뒤마다의 기울기와 밑, 곳마다의 밑."""
    from sklearn.linear_model import LogisticRegression
    place, ahead = pd.get_dummies(p.index.get_level_values("곳")), pd.get_dummies(p.index.get_level_values("며칠 뒤").astype(str))
    x = np.hstack([ahead.to_numpy() * (p.to_numpy()[:, None] - 9), ahead.to_numpy(float), place.to_numpy(float)])
    w = LogisticRegression(C=1, max_iter=3000, fit_intercept=False).fit(x, over).coef_[0]
    n = ahead.shape[1]
    return pd.concat([pd.DataFrame({"기울기": w[:n], "밑": w[n:2 * n] - 9 * w[:n]}, ahead.columns), pd.DataFrame({"기울기": 0., "밑": w[2 * n:]}, place.columns)]).rename_axis("이름").round(4)


def check():
    """2023 · 2024년은 서로 다른 해로 배워 맞히고(고른 기간), 2025년은 그 두 해로 배워 맞힌다."""
    t = load_past()
    year = t.index.get_level_values("날짜").year
    jobs = {(y, a): (t[(year != y) & (year < 2025)], t[year == y], a) for y in (2023, 2024, 2025) for a in DAYS}
    with ProcessPoolExecutor() as pool:
        p = pd.concat(pool.map(_job, jobs.values()))
    d = pd.DataFrame({"제곱근": p, "모델": p ** 2, "실제": t["실제"].reindex(p.index), "최고": t["최고"].reindex(p.index)})
    place, ahead, day = (d.index.get_level_values(k) for k in KEY)
    seen = t["실제"].groupby(["곳", "날짜"]).first()
    d["어제와 같다"] = seen.reindex(pd.MultiIndex.from_arrays([place, day - pd.Timedelta(days=1) * ahead])).to_numpy()
    for y in (2023, 2024, 2025):
        old = seen[(seen.index.get_level_values(1).year != y) & (seen.index.get_level_values(1).year < 2025)]
        mean = old.groupby([old.index.get_level_values(0), old.index.get_level_values(1).month]).mean()
        d.loc[day.year == y, "그달 평균"] = mean.reindex(pd.MultiIndex.from_arrays([place, day.month])[day.year == y]).to_numpy()
    d = d.dropna()
    ahead, day = d.index.get_level_values("며칠 뒤"), d.index.get_level_values("날짜")
    last, warm = day.year == 2025, (day.month >= 4) & (day.month <= 9)
    miss = d[["모델", "어제와 같다", "그달 평균"]].sub(d["실제"], axis=0).abs()
    print(miss.groupby([np.where(last, "2025년", "고른 기간"), ahead]).mean().round(2).to_string())
    print("4~9월만", miss[warm].groupby([np.where(last, "2025년", "고른 기간")[warm], ahead[warm]]).mean().round(2).to_string())
    off, over, parts = np.sqrt(d["실제"]) - d["제곱근"], d["최고"] >= WARN, [v / 100 for v in range(1, 100)]
    wide = lambda use: pd.DataFrame({str(a): off[use & (ahead == a)].quantile(parts).set_axis(range(1, 100)) for a in DAYS}).rename_axis("자리").round(4)  # noqa: E731
    s = table(d["제곱근"], wide(~last), fit_risk(d["제곱근"][~last], over[~last]))
    row = {}
    for a in DAYS:
        u = last & (ahead == a)
        n, c, o, said = d[u], s["주의보"][u], over[u], s["주의보"][u] >= 50
        rate = over[~last & (ahead == a)].groupby([d.index.get_level_values("곳")[~last & (ahead == a)], day.month[~last & (ahead == a)]]).mean()
        flat = rate.reindex(pd.MultiIndex.from_arrays([n.index.get_level_values("곳"), n.index.get_level_values("날짜").month])).to_numpy()
        row[a] = {"모델": miss["모델"][u].mean(), "그달 평균": miss["그달 평균"][u].mean(), "어제와 같다": miss["어제와 같다"][u].mean(), "범위 안": n["실제"].between(s["아래"][u], s["위"][u]).mean(), "넘은 비율": o.mean(),
                  "확률의 점수": ((c / 100 - o) ** 2).mean(), "그달 비율의 점수": ((flat - o) ** 2).mean(), "넘은 날 가운데 미리 말한 몫": said[o].mean(), "넘는다 했을 때 맞은 몫": o[said].mean()}
        print(a, pd.DataFrame({"말한 확률": c, "실제": o * 100, "수": 1}).groupby(pd.cut(c, [-1, 5, 10, 20, 30, 50, 70, 100]), observed=True).agg({"말한 확률": "mean", "실제": "mean", "수": "sum"}).round().T.to_string())
    out = pd.DataFrame(row).T.rename_axis("며칠 뒤").round(3)
    print(out.T.to_string())
    out.to_csv(SCORE, encoding="utf-8")
    # 매일 쓸 폭과 확률은 세 해 모두로 정한다
    wide(np.ones(len(d), bool)).to_csv(WIDTH, encoding="utf-8")
    fit_risk(d["제곱근"], over).to_csv(RISK, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--grab", nargs=2, metavar=("첫_달", "마지막_달"))
    ap.add_argument("--out", help="--grab이 쓸 폴더")
    ap.add_argument("--build", help="--grab으로 받은 폴더")
    ap.add_argument("--dust", help="dust.py --grab으로 받은 폴더")
    ap.add_argument("--real", help="확정자료를 둔 폴더")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--tune", action="store_true")
    args = ap.parse_args()
    if args.grab:
        return grab(*args.grab, args.out)
    if args.build:
        return build(args.build, args.dust, args.real)
    if args.tune:
        return tune()
    if args.check:
        return check()
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    path = args.store / "ozone_forecast" / f"{day:%Y-%m-%d}.csv"
    if path.exists():
        return print(f"이미 있음: {path.name}")
    run = day - pd.Timedelta(days=1)
    t = predict(dust.download([run]), sunlight([run]), run)
    path.parent.mkdir(exist_ok=True)
    t.to_csv(path, index=False, encoding="utf-8")
    (args.store / "ask").mkdir(exist_ok=True)
    (args.store / "ask" / "ozone.json").write_text(json.dumps(sheet(t, day), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(t.pivot(index="곳", columns="날짜", values="오존").to_string())


if __name__ == "__main__":
    main()
