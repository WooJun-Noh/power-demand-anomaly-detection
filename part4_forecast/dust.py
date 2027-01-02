"""시도 17곳의 초미세먼지(하루 평균, ㎍/㎥)를 오늘부터 엿새 뒤까지 숫자로 예측한다. 매일 자정 뒤에 한 번 만든다.

에어코리아 예보는 「좋음」 「보통」 같은 등급이고 모레까지다. 이 모델은 숫자와 「나쁨」일 확률을 엿새 뒤까지 낸다.
- 입력: 미국 해양대기청의 에어로졸 예보(GEFS-Aerosols)와 31개 예보 평균(GEFS)의 바람 · 습도 · 기온 · 비. 전날 15시(KST)에 시작한 것. 저작권이 없다
- 에어로졸 예보는 120시간 앞(나흘 뒤 낮)에서 끝난다. 그 뒤는 마지막 값을 이어 쓰고 날씨 예보만 새로 본다
- 정답: 국립환경과학원 대기오염도 확정자료(공공데이터포털 15070898, 이용허락범위 제한 없음). 시도 안 측정소들의 하루 평균
- 에어코리아의 실시간 값은 변경금지 조건이라 배우거나 고치는 데 쓰지 않는다. 그래서 어제 값을 모르는 채로 예측한다
- 2022년까지의 에어로졸 예보는 중국 쪽 값이 지금의 두 배쯤이라(2022년에 바뀐 것으로 보임) 2023년부터만 배운다

data 브랜치 dust_forecast/<만든 날>.csv에 고치지 않고 남기고, 질문 화면은 ask/dust.json을 읽는다.

    python part4_forecast/dust.py --store store [--date 2026-12-30]
    python part4_forecast/dust.py --grab 2023-01 2025-12 --out 폴더     # 지난 예보 받기(한 달에 25초쯤)
    python part4_forecast/dust.py --build 폴더 --real 폴더              # 배울 표(dust_past.csv.gz). real에는 확정자료를 air_<해>로 둔다
    python part4_forecast/dust.py --tune                                # 닮은 날 모델의 무게(dust_alike.csv)를 다시 정한다(1분 안)
    python part4_forecast/dust.py --check                               # 점수와 폭을 다시 구한다(1분쯤)
"""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
PAST, WIDTH, SCORE, WAY = HERE / "dust_past.csv.gz", HERE / "dust_width.csv", HERE / "dust_score.csv", HERE / "dust_way.json"
CHEM = "https://noaa-gefs-pds.s3.amazonaws.com/gefs.{d:%Y%m%d}/06/chem/pgrb2ap25/gefs.chem.t06z.a2d_0p25.f{h:03d}.grib2"
GEFS = "https://noaa-gefs-pds.s3.amazonaws.com/gefs.{d:%Y%m%d}/06/atmos/pgrb2ap5/geavg.t06z.pgrb2a.0p50.f{h:03d}"
LATS, LONS = np.arange(44, 29.9, -1.0), np.arange(110, 133.1, 1.0)
DAYS, HOURS = (1, 2, 3, 4, 5, 6, 7), (12, 18, 24, 30)  # 예보를 시작한 날로부터 며칠 뒤, 그날의 3 · 9 · 15 · 21시(KST)
CHEM_END = 120  # 에어로졸 예보가 끝나는 시각
DUST = ("total aerosol", "dust dry")
SKY = (":UGRD:10 m above", ":VGRD:10 m above", ":TMP:2 m above", ":RH:2 m above", ":TMP:850 mb", ":APCP:", ":UGRD:850 mb", ":VGRD:850 mb")
PLACES = {"서울": (37.55, 127), "인천": (37.45, 126.6), "경기": (37.4, 127.1), "강원": (37.7, 128.3), "충북": (36.8, 127.7), "충남": (36.6, 126.9), "세종": (36.5, 127.3), "대전": (36.35, 127.4), "전북": (35.75, 127.1),
          "전남": (34.9, 126.9), "광주": (35.15, 126.9), "경북": (36.3, 128.8), "대구": (35.87, 128.6), "경남": (35.3, 128.3), "부산": (35.15, 129.05), "울산": (35.55, 129.3), "제주": (33.4, 126.55)}
UPWIND = {"북경": ((37, 41), (114, 119)), "상해": ((30, 35), (116, 121)), "서해": ((34, 39), (121, 125))}
BEFORE = ["먼지", "안정", "비", "바람"]  # 같은 예보로 본 그 전날의 값도 함께 본다
REGIONS = {"서북": ["서울", "인천", "경기"], "강원": ["강원"], "충청": ["충북", "충남", "세종", "대전"], "호남": ["전북", "전남", "광주"], "영남": ["경북", "대구", "경남", "부산", "울산"], "제주": ["제주"]}
ALIKE, SHARE = HERE / "dust_alike.csv", .3  # 닮은 날 모델(alike.py의 셈)의 무게와 몫
SAME = [*UPWIND, "s", "c", "s2", "c2", "쉬는날"]  # 어느 곳이나 같은 힌트
GROUPS = [("황사", "황사"), ("바깥", "|".join(UPWIND)), ("먼지", "먼지"), ("때", "^[sc]2?$"), ("쉬는날", "쉬는날"), ("안정", "안정"), ("날씨", "기온|습도|비"), ("바람", "")]
BAD = 35.5  # 반올림해 36부터 「나쁨」


# ---------- 예보 받기 ----------

def crop(message, wide=0):
    """GRIB 조각 → LATS × LONS. wide면 둘레 아홉 칸의 평균."""
    import eccodes
    g = eccodes.codes_new_from_message(message)
    try:
        v = eccodes.codes_get_values(g).reshape(eccodes.codes_get(g, "Nj"), eccodes.codes_get(g, "Ni"))
    finally:
        eccodes.codes_release(g)
    per = v.shape[1] // 360
    i, j = ((90 - LATS) * per).astype(int), (LONS * per).astype(int)
    near = range(-wide, wide + 1)
    return np.mean([v[np.ix_(i + a, j + b)] for a in near for b in near], axis=0)


def part(url, hits):
    """파일 하나에서 hits마다 맞는 첫 조각을 읽는다."""
    import fetch_gfs
    lines = fetch_gfs.get(url + ".idx").decode().splitlines()
    for hit in hits:
        i = next((i for i, x in enumerate(lines) if hit(x)), None)
        if i is None:
            raise ValueError(f"예보에 없는 칸: {url}")
        yield fetch_gfs.get(url, int(lines[i].split(":")[1]), int(lines[i + 1].split(":")[1]) - 1)


def hour(run, h):
    """(에어로졸 둘 + 날씨 여덟, 위도, 경도). 에어로졸 예보가 끝난 뒤는 빈칸."""
    dust = [np.full((len(LATS), len(LONS)), np.nan)] * 2 if h > CHEM_END else [crop(m, 1) for m in part(CHEM.format(d=run, h=h), [lambda x, w=w: ":PMTF:surface" in x and w in x.lower() for w in DUST])]
    sky = [crop(m) for m in part(GEFS.format(d=run, h=h), [lambda x, w=w: w in x for w in SKY])]
    return np.array(dust + sky, "f4")


def download(runs, workers=16):
    """→ (예보를 시작한 날, 며칠 뒤, 시각, 칸, 위도, 경도). 하나라도 못 받으면 멈춘다."""
    jobs = [(d, h + 24 * (a - 1)) for d in runs for a in DAYS for h in HOURS]
    with ThreadPoolExecutor(workers) as ex:
        return np.array(list(ex.map(lambda j: hour(*j), jobs))).reshape(len(runs), len(DAYS), len(HOURS), len(DUST) + len(SKY), len(LATS), len(LONS))


# ---------- 배울 표 ----------

def carry(x):
    """에어로졸의 빈칸을 같은 예보의 마지막 값으로 채운다."""
    x = x.copy()
    c = x[:, :, :, :2].reshape(len(x), -1, 2, *x.shape[4:])
    for i in range(1, c.shape[1]):
        c[:, i] = np.where(np.isnan(c[:, i]), c[:, i - 1], c[:, i])
    x[:, :, :, :2] = c.reshape(x[:, :, :, :2].shape)
    return x


def hints(x, runs):
    """download()의 결과 → (곳, 며칠 뒤, 날짜)마다 한 줄."""
    x = carry(x)
    log = lambda v: np.log1p(np.maximum(v, 0))  # noqa: E731
    out = []
    for n, a in enumerate(DAYS):
        c, m, day = x[:, n, :, :2], x[:, n, :, 2:], runs + pd.Timedelta(days=a)
        far = {k: log(c[:, :, 0][..., (LATS >= la[0]) & (LATS <= la[1]), :][..., (LONS >= lo[0]) & (LONS <= lo[1])].mean(axis=(1, 2, 3))) for k, (la, lo) in UPWIND.items()}
        for s, (la, lo) in PLACES.items():
            i, j = np.abs(LATS - la).argmin(), np.abs(LONS - lo).argmin()
            q, g = c[..., i - 1:i + 2, j - 1:j + 2].mean(axis=(3, 4)), m[..., i, j]
            wind = np.hypot(g[:, :, 0], g[:, :, 1])
            out.append(pd.DataFrame({
                "먼지": log(q[:, :, 0].mean(axis=1)), "황사": log(q[:, :, 1].mean(axis=1)), "먼지최대": log(q[:, :, 0].max(axis=1)), "먼지처음": log(q[:, 0, 0]), "먼지끝": log(q[:, 3, 0]), **far,
                "바람": np.hypot(g[:, :, 0], g[:, :, 1]).mean(axis=1), "동서": g[:, :, 0].mean(axis=1), "남북": g[:, :, 1].mean(axis=1), "기온": g[:, :, 2].mean(axis=1) - 273.15, "습도": g[:, :, 3].mean(axis=1),
                "안정": (g[:, :, 4] - g[:, :, 2]).mean(axis=1), "비": np.log1p(g[:, :, 5].sum(axis=1)), "위동서": g[:, :, 6].mean(axis=1), "위남북": g[:, :, 7].mean(axis=1), "밤바람": wind[:, 0], "낮바람": wind[:, 2]},
                index=pd.MultiIndex.from_arrays([[s] * len(day), [a] * len(day), day], names=["곳", "며칠 뒤", "날짜"])))
    return pd.concat(out)


def full(t):
    """때와 곳, 그 전날의 값까지 붙인 입력. 첫날은 전날 값이 없어 그날 것을 넣는다."""
    place, ahead, day = (t.index.get_level_values(k) for k in ("곳", "며칠 뒤", "날짜"))
    w = 2 * np.pi * day.dayofyear.to_numpy() / 365.25
    out = t.drop(columns="실제", errors="ignore").assign(s=np.sin(w), c=np.cos(w), s2=np.sin(2 * w), c2=np.cos(2 * w), 쉬는날=(day.dayofweek >= 5).astype(float), ahead=ahead)
    before = t[BEFORE].reindex(pd.MultiIndex.from_arrays([place, ahead - 1, day - pd.Timedelta(days=1)])).set_axis(t.index)
    out = out.join(before.fillna(t[BEFORE]).add_prefix("전날 "))
    return out.assign(**{s: (place == s).astype(float) for s in PLACES}).astype(float)


def day_rows(f):
    """full()의 표 → (며칠 뒤, 날짜)마다 한 줄. 곳마다의 힌트는 여섯 지역의 평균으로 줄인다. 칸마다의 묶음도 함께."""
    import re
    parts, groups = [], []
    for c in f.columns.drop([*PLACES, "ahead"]):
        w = f[c].unstack("곳")
        w = w[["서울"]].set_axis([c], axis=1) if c in SAME else pd.DataFrame({f"{c} {k}": w[v].mean(axis=1) for k, v in REGIONS.items()})
        parts.append(w)
        groups += [("전날 " if c.startswith("전날") else "") + next(g for g, words in GROUPS if re.search(words, c))] * w.shape[1]
    return pd.concat(parts, axis=1), np.array(groups)


def day_targets(past):
    """→ (17곳의 로그 농도를 맞춘 답, 평균, 크기). 한 곳이라도 빈 날은 뺀다."""
    y = np.log1p(past["실제"].unstack("곳")[list(PLACES)]).dropna()
    return (y - y.mean()) / y.std().mean(), y.mean().to_numpy(), y.std().mean()


def years(past):
    return "·".join(map(str, sorted(set(past.index.get_level_values("날짜").year))))


def together(a, ahead):
    """함께 배울 예보. 이틀째까지는 하루 앞뒤, 그 뒤로는 그날과 더 정확한 앞의 이틀."""
    return np.abs(a - ahead) <= 1 if ahead < 3 else (a <= ahead) & (a >= ahead - 2)


def alike_days(past, rows, ahead):
    """조건이 닮은 지난 날들로 17곳을 한꺼번에 맞힌 값(로그). rows의 ahead일 뒤만."""
    import alike
    both, groups = day_rows(pd.concat([full(past), full(rows)], keys=[0, 1], names=["앞뒤"]))
    new, a = both.index.get_level_values("앞뒤") == 1, both.index.get_level_values("며칠 뒤")
    y, middle, size = day_targets(past)
    known = ~new & together(a, ahead) & both.index.droplevel("앞뒤").isin(y.index)
    now = new & (a == ahead)
    known, now = (pd.Series(v, both.index) for v in (known, now))
    z = alike._scaled(both, known)
    got = alike.answer(z[known], y.loc[both.index[known].droplevel("앞뒤")].to_numpy(), z[now], groups, pd.read_csv(ALIKE, index_col="이름")[years(past)]) * size + middle
    return pd.DataFrame(got, both.index[now].droplevel("앞뒤"), pd.Index(list(PLACES), name="곳")).stack().reorder_levels(["곳", "며칠 뒤", "날짜"])


def fit_predict(past, rows, ahead):
    """past(실제가 있는 표)로 배워 rows의 ahead일 뒤를 예측한다. 가까운 날의 예보도 함께 배운다. 나무 모델과 신경망 넷의 평균에 닮은 날 모델을 섞는다."""
    import warnings

    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.neural_network import MLPRegressor
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_limits
    a = past.index.get_level_values("며칠 뒤").to_numpy()
    use = together(a, ahead) & past["실제"].notna().to_numpy()
    x, y = full(past)[use].to_numpy(), np.log1p(past["실제"].to_numpy()[use])
    z = full(rows)[rows.index.get_level_values("며칠 뒤") == ahead]
    with threadpool_limits(1), warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)  # 스물다섯 번만 배우고 멈추는 것이 고른 설정이다
        tree = HistGradientBoostingRegressor(max_iter=250, learning_rate=.05, max_leaf_nodes=15, min_samples_leaf=80, l2_regularization=10, max_features=.5, random_state=0).fit(x, y).predict(z.to_numpy())
        scale = StandardScaler().fit(x)
        see = lambda v: np.clip(scale.transform(v), -3.5, 3.5)  # noqa: E731
        net = [MLPRegressor(hidden_layer_sizes=(64, 32), alpha=1, learning_rate_init=2e-3, max_iter=25, batch_size=256, random_state=r).fit(see(x), y).predict(see(z.to_numpy())) for r in range(4)]
        near = alike_days(past, rows, ahead).reindex(z.index)
    return pd.Series(np.maximum(np.expm1((tree + np.mean(net, axis=0)) / 2 * (1 - SHARE) + near * SHARE), 1), z.index)


def load_past():
    return pd.read_csv(PAST, parse_dates=["날짜"]).set_index(["곳", "며칠 뒤", "날짜"]).sort_index()


def spread(p, width):
    """예측값 → 아래, 위(열에 아홉이 드는 범위), 「나쁨」일 확률(%). width는 며칠 뒤마다 로그 오차의 1~99% 자리."""
    q, base = width.to_numpy(), np.log1p(p.to_numpy())
    low, high = (np.maximum(np.expm1(base + np.interp(v, width.index, q)), 0) for v in (5, 95))
    return pd.DataFrame({"초미세먼지": p.round(1), "아래": low.round(), "위": high.round(), "나쁨": (100 - np.interp(np.log1p(BAD) - base, q, width.index, 0, 100)).round()}, p.index)


# ---------- 매일 ----------

def _job(args):
    return fit_predict(*args)


def predict(x, run):
    past, rows, width = load_past(), hints(x, pd.DatetimeIndex([run])), pd.read_csv(WIDTH, index_col="자리")
    with ProcessPoolExecutor() as pool:
        got = pool.map(_job, [(past, rows, a) for a in DAYS])
        return pd.concat([spread(p, width[str(a)]) for a, p in zip(DAYS, got)]).reset_index().sort_values(["날짜", "곳"])[["날짜", "곳", "초미세먼지", "아래", "위", "나쁨"]]


def sheet(t, day):
    """질문 화면이 읽을 것."""
    return {"만든 날": f"{day:%Y-%m-%d}", "날": {f"{d:%Y-%m-%d}": {r["곳"]: [r["초미세먼지"], int(r["아래"]), int(r["위"]), int(r["나쁨"])] for _, r in g.iterrows()} for d, g in t.groupby("날짜")},
            "빗나감": pd.read_csv(SCORE, index_col="며칠 뒤")["모델"].round(1).tolist()}


# ---------- 다시 구하기 ----------

def grab(first, last, out):
    Path(out).mkdir(parents=True, exist_ok=True)
    for m in pd.period_range(first, last, freq="M"):
        runs = pd.date_range(m.start_time, m.end_time.normalize())
        np.savez_compressed(Path(out) / f"dust_{m}.npz", x=download(runs, 40), runs=runs.strftime("%Y-%m-%d").to_numpy().astype(str))
        print(m, flush=True)


def build(folder, real):
    sys.path.insert(0, str(HERE.parent))
    from facts.build import air_days
    t = []
    for f in sorted(Path(folder).glob("dust_*.npz")):
        z = np.load(f)
        t.append(hints(z["x"], pd.DatetimeIndex(z["runs"])))
    t = pd.concat(t)
    d = pd.concat([air_days(f) for f in sorted(Path(real).glob("air_20??"))])
    d = d.assign(v=(d["b"] / d["bn"]).where(d["bn"] >= 18), 날=pd.to_datetime(d["날"], errors="coerce"))
    y = d.groupby(["시도", "날"])["v"].mean()
    t["실제"] = y.reindex(pd.MultiIndex.from_arrays([t.index.get_level_values("곳"), t.index.get_level_values("날짜")])).to_numpy()
    t.dropna(subset=["실제"]).round(2).reset_index().to_csv(PAST, index=False, compression={"method": "gzip", "mtime": 0})


def tune():
    """무게를 배우는 해마다 따로 정한다. 겹치지 않게 내일의 예보만 본다."""
    import alike
    t, out = load_past(), {}
    year, ahead = t.index.get_level_values("날짜").year, t.index.get_level_values("며칠 뒤")
    x, groups = day_rows(full(t))
    with ProcessPoolExecutor() as pool:
        for use in ([2024], [2023], [2023, 2024], [2023, 2024, 2025]):
            y = day_targets(t[year.isin(use) & (ahead == 2)])[0]
            known = pd.Series(x.index.isin(y.index), x.index)
            out["·".join(map(str, use))] = alike.weigh(alike._scaled(x, known)[known], y.loc[x.index[known]].to_numpy(), groups, pool, .1)
    pd.DataFrame(out).round(4).to_csv(ALIKE, index_label="이름", encoding="utf-8")


def check():
    """2023 · 2024년은 서로 다른 해로 배워 맞히고(고른 기간), 2025년은 그 두 해로 배워 맞힌다."""
    t = load_past()
    year = t.index.get_level_values("날짜").year
    jobs = {(y, a): (t[(year != y) & (year < 2025)], t[year == y], a) for y in (2023, 2024, 2025) for a in DAYS}
    with ProcessPoolExecutor() as pool:
        p = pd.concat(pool.map(_job, jobs.values()))
    d = pd.DataFrame({"모델": p, "실제": t["실제"].reindex(p.index)})
    place, ahead, day = (d.index.get_level_values(k) for k in ("곳", "며칠 뒤", "날짜"))
    seen = t["실제"].groupby(["곳", "날짜"]).first()
    d["어제와 같다"] = seen.reindex(pd.MultiIndex.from_arrays([place, day - pd.Timedelta(days=1) * ahead])).to_numpy()
    for y in (2023, 2024, 2025):
        old = seen[(seen.index.get_level_values(1).year != y) & (seen.index.get_level_values(1).year < 2025)]
        mean = old.groupby([old.index.get_level_values(0), old.index.get_level_values(1).month]).mean()
        d.loc[day.year == y, "그달 평균"] = mean.reindex(pd.MultiIndex.from_arrays([place, day.month])[day.year == y]).to_numpy()
    d = d.dropna()
    ahead, last = d.index.get_level_values("며칠 뒤"), d.index.get_level_values("날짜").year == 2025
    miss = d[["모델", "어제와 같다", "그달 평균"]].sub(d["실제"], axis=0).abs()
    print(miss.groupby([np.where(last, "2025년", "고른 기간"), ahead]).mean().round(2).to_string())
    off = np.log1p(d["실제"]) - np.log1p(d["모델"])
    grade = lambda v: np.digitize(v.round(), [15.5, 35.5, 75.5])  # noqa: E731
    row = {}
    for a in DAYS:
        n = d[last & (ahead == a)]
        old = off[~last & (ahead == a)].quantile(np.arange(1, 100) / 100).set_axis(range(1, 100))
        s = spread(n["모델"], old)
        bad, said = n["실제"] > BAD, s["나쁨"] >= 50
        row[a] = {"모델": miss["모델"][last & (ahead == a)].mean(), "등급 맞힘": (grade(n["실제"]) == grade(n["모델"])).mean(), "늘 보통이라 할 때": (grade(n["실제"]) == 1).mean(), "범위 안": n["실제"].round().between(s["아래"], s["위"]).mean(),
                  "나쁨 비율": bad.mean(), "나쁨 가운데 미리 말한 몫": said[bad].mean(), "나쁨이라 했을 때 맞은 몫": bad[said].mean()}
        print(a, pd.DataFrame({"말한 확률": s["나쁨"], "실제": bad * 100, "수": 1}).groupby(pd.cut(s["나쁨"], [-1, 5, 10, 20, 30, 50, 70, 100]), observed=True).agg({"말한 확률": "mean", "실제": "mean", "수": "sum"}).round().T.to_string())
    out = pd.DataFrame(row).T.rename_axis("며칠 뒤").round(3)
    print(out.T.to_string())
    out.to_csv(SCORE, encoding="utf-8")
    # 매일 쓸 폭은 세 해의 오차 모두로 정한다
    pd.DataFrame({a: off[ahead == a].quantile(np.arange(1, 100) / 100).set_axis(range(1, 100)) for a in DAYS}).rename_axis("자리").round(4).to_csv(WIDTH, encoding="utf-8")
    return d


def ways():
    """내일이 오늘보다 나쁠지 나을지를 얼마나 맞혔나(2025년). 평소 빗나가는 만큼의 넷에 하나보다 덜 달라질 때는 방향을 말하지 않은 것으로 보고 뺀다."""
    t = load_past()
    year = t.index.get_level_values("날짜").year
    p = fit_predict(t[year < 2025], t[year == 2025], 1)
    seen = t["실제"].groupby(["곳", "날짜"]).first()
    was = seen.reindex(pd.MultiIndex.from_arrays([p.index.get_level_values("곳"), p.index.get_level_values("날짜") - pd.Timedelta(days=1)])).to_numpy()
    d = pd.DataFrame({"말": p - was, "답": t["실제"].reindex(p.index) - was}).dropna()
    miss = (d["말"] - d["답"]).abs().mean()
    d = d[d["답"] != 0]
    told = d[d["말"].abs() >= miss / 4]
    WAY.write_text(json.dumps({"맞힘": round(100 * float((told["말"] * told["답"] > 0).mean())), "오른 몫": round(100 * float((told["답"] > 0).mean())), "말한 몫": round(100 * len(told) / len(d)),
                               "날": int(d.index.get_level_values("날짜").nunique()), "곳": len(PLACES), "빗나감": round(float(miss), 2)}, ensure_ascii=False) + "\n", encoding="utf-8")
    print(WAY.read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--grab", nargs=2, metavar=("첫_달", "마지막_달"))
    ap.add_argument("--out", help="--grab이 쓸 폴더")
    ap.add_argument("--build", help="--grab으로 받은 폴더")
    ap.add_argument("--real", help="확정자료를 둔 폴더")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--tune", action="store_true")
    ap.add_argument("--ways", action="store_true", help="오를지 내릴지를 얼마나 맞혔나(dust_way.json)")
    args = ap.parse_args()
    if args.grab:
        return grab(*args.grab, args.out)
    if args.build:
        return build(args.build, args.real)
    if args.tune:
        return tune()
    if args.ways:
        return ways()
    if args.check:
        check()
        return
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    path = args.store / "dust_forecast" / f"{day:%Y-%m-%d}.csv"
    if path.exists():
        return print(f"이미 있음: {path.name}")
    run = day - pd.Timedelta(days=1)
    t = predict(download([run]), run)
    path.parent.mkdir(exist_ok=True)
    t.to_csv(path, index=False, encoding="utf-8")
    (args.store / "ask").mkdir(exist_ok=True)
    (args.store / "ask" / "dust.json").write_text(json.dumps(sheet(t, day), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"초미세먼지 예측: {path.name}")


if __name__ == "__main__":
    main()
