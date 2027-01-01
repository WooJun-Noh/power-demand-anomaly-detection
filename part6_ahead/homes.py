"""앞으로 석 달의 아파트값을 시군구마다 예측한다. 다른 방법들과 지난 예측을 견줘 점수를 남기고, 더 나은 것이 확실해지면 바꾼다.

    python part6_ahead/homes.py --work work --store store        # GitHub Actions에서(gh 필요)
    python part6_ahead/homes.py --local 폴더 --store store       # 풀어 둔 원자료(폴더/<시도코드>)로

맞히는 값: 기준 달까지 석 달과 그 뒤 석 달에 모두 팔린 같은 단지 · 같은 면적만 견준 변화(로그). 집값이 오르내린 것과 비싼 집이 많이 팔린 것을 섞지 않는다.
배우는 것: 그 구 · 시도 · 수도권의 지난 1~36달 집값 변화, 전세 변화, 전세가율, 거래 수의 변화, 철. 모두 기준 달까지의 것만 쓴다.
거래가 2006년부터 다 들어온 서울 · 인천 · 경기만 한다. 다른 시도는 방법이 맞는지 따로 확인한 뒤에 더한다.

data 브랜치에 내는 것
- learn/집값/<기준 달>-01.csv: 방법마다의 예측. 한 번 만들면 고치지 않는다. scores.csv · state.json은 part4_forecast/learn.py와 같은 꼴이고 한 줄이 한 달이다
- ask/homes_ahead.json: 질문 화면이 읽는 것
"""

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
import learn  # noqa: E402
from part5_money import nation, realty  # noqa: E402
from part5_money.regions import REGIONS, store_name  # noqa: E402

SIDOS = ["서울", "인천", "경기"]
START = pd.Period("2006-01", "M")
AHEAD = 3                    # 석 달 뒤
FROM = pd.Period("2014-01", "M")   # 배우기 시작하는 기준 달. 전세 자료가 2011년부터라 36달 변화는 이때부터 있다
FIRST = pd.Period("2016-01", "M")  # 되짚어 채점하는 첫 기준 달
ENOUGH = 30                  # 견준 집이 이보다 적은 구는 맞았는지 재지 않는다
RIPE = 15                    # 달이 끝나고 이만큼 지나야 기준 달로 쓴다. 신고가 한 달까지 늦는다
SPANS = {"sale": (1, 3, 6, 12, 24, 36), "rent": (3, 6, 12, 24)}
MIX, TREES, LINE, AGAIN, SAME = "두 모델과 지난 석 달 섞기", "나무 모델만", "선형 모델만", "지난 석 달만큼 또", "그대로"
QUARTERS = 12  # 화면의 그래프에 이을 지난 석 달들의 수
FEW = [f"{side}sale{k}" for side in ("", "시도 ") for k in (3, 6, 12)] + ["sale1"] + [f"수도권 sale{k}" for k in (3, 6, 12)]  # 선형 모델은 지난 집값 변화만 배운다


# ---------- 표 ----------

def windows(d, months):
    """석 달 창마다 단지 · 면적의 로그 값 평균. (단지 번호 × months + 창의 마지막 달) → 값, 단지 번호 → 시군구."""
    t = (d["month"] - START).map(lambda x: x.n).to_numpy()
    unit, names = pd.factorize(d["unit"])
    at = np.concatenate([unit * months + t + j for j in range(3)])
    ok = np.concatenate([t + j < months for j in range(3)])
    g = pd.Series(np.tile(np.log(d["won"].to_numpy(float)), 3)[ok]).groupby(at[ok]).mean()
    return g.index.to_numpy(), g.to_numpy(), pd.Series(names).str.split("|").str[0].astype(int).to_numpy(), names


def moved(keys, vals, area, codes, months, k):
    """k달 앞 창과 견준 변화의 평균과 견준 집 수(시군구 × 달)."""
    i = np.minimum(np.searchsorted(keys, keys + k), len(keys) - 1)
    ok = (keys[i] == keys + k) & (keys % months + k < months)
    d = vals[i[ok]] - vals[ok]
    near = np.abs(d) < .7  # 두 배 넘게 바뀐 것은 잘못 적은 값으로 본다
    at = np.searchsorted(codes, area[keys[ok][near] // months]) * months + keys[ok][near] % months + k
    size = len(codes) * months
    n, s = np.bincount(at, minlength=size), np.bincount(at, d[near], minlength=size)
    with np.errstate(invalid="ignore"):
        return (s / n), n


def panel(sale, rent, last):
    """시군구 × 달 표. sale · rent는 realty.load의 것, last는 마지막 달."""
    months, codes = (last - START).n + 1, np.array(sorted(sale["code"].astype(int).unique()))
    index = pd.MultiIndex.from_product([codes, pd.period_range(START, last, freq="M")], names=["구", "달"])
    out, kept = pd.DataFrame(index=index), {}
    for kind, d in (("sale", sale), ("rent", rent[rent["contract"] != "갱신"])):
        d = d[d["month"].between(START, last)]
        keys, vals, area, names = windows(d, months)
        kept[kind] = pd.Series(vals, index=pd.MultiIndex.from_arrays([np.asarray(names)[keys // months], keys % months]))
        for k in SPANS[kind]:
            out[f"{kind}{k}"], out[f"{kind}{k}_n"] = moved(keys, vals, area, codes, months, k)
    out["거래"] = sale.groupby([sale["code"].astype(int), "month"]).size().reindex(index, fill_value=0)
    both = pd.concat([kept["sale"].rename("s"), kept["rent"].rename("r")], axis=1, join="inner")
    unit, t = both.index.get_level_values(0).str.split("|").str[0].astype(int), START + both.index.get_level_values(1).to_numpy()
    out["전세가율"] = (both["r"] - both["s"]).groupby([unit, pd.PeriodIndex(t, freq="M")]).median().reindex(index)
    return out


def hints(p):
    """표 → 배우는 것. 집이 적게 견줘진 변화는 0 쪽으로 당긴다."""
    x = pd.DataFrame(index=p.index)
    month, sido = p.index.get_level_values("달"), p.index.get_level_values("구") // 1000
    for kind, ks in SPANS.items():
        for k in ks:
            v, n = p[f"{kind}{k}"], p[f"{kind}{k}_n"]
            x[f"{kind}{k}"] = (v * n / (n + 10)).where(n >= 5)
            for name, by in (("시도", [sido, month]), ("수도권", month)):
                if name == "시도" or kind == "sale":
                    x[f"{name} {kind}{k}"] = (v * n).groupby(by).transform("sum") / n.groupby(by).transform("sum")
    x["전세가율"], x["시도 전세가율"] = p["전세가율"], p["전세가율"].groupby([sido, month]).transform("mean")
    # 기준 달의 거래는 아직 덜 신고됐을 수 있어 거래 수는 한 달 앞의 것까지만 쓴다
    one = p["거래"].groupby(level="구").shift(1)
    for name, c in (("거래", one), ("수도권 거래", one.groupby(month).transform("sum"))):
        s = lambda w, c=c: c.groupby(level="구").transform(lambda v: v.rolling(w).sum())  # noqa: E731
        three = s(3)
        x[f"{name} 석 달"] = np.log((three + 3) / (s(12) / 4 + 3))
        x[f"{name} 한 해"] = np.log((s(12) + 5) / (s(36) / 3 + 5))
        x[f"{name} 작년보다"] = np.log((three + 3) / (three.groupby(level="구").shift(12) + 3))
    x["철 1"], x["철 2"] = np.sin(2 * np.pi * month.month / 12), np.cos(2 * np.pi * month.month / 12)
    return x


def answers(p):
    """기준 달마다 석 달 뒤까지의 실제 변화와 견준 집 수."""
    y, n = (p[c].groupby(level="구").shift(-AHEAD) for c in (f"sale{AHEAD}", f"sale{AHEAD}_n"))
    return y.where(n >= ENOUGH), n


# ---------- 예측 ----------

def predict(x, y, n, day, full):
    """기준 달 day의 방법별 예측(시군구 × 방법). day에 결과를 이미 알 수 있던 달로만 배운다. full은 거래가 다 신고된 마지막 달."""
    import lightgbm as lgb
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    month = x.index.get_level_values("달")
    ok = (month >= FROM) & (month + AHEAD <= min(day - 1, full)) & y.notna()
    now = x[month == day].droplevel("달")
    now = now[now[f"sale{AHEAD}"].notna()]
    common = dict(n_estimators=200, learning_rate=.03, num_leaves=8, min_child_samples=100, subsample=.7, subsample_freq=1,
                  colsample_bytree=.5, verbose=-1, n_jobs=1, deterministic=True, force_row_wise=True)
    fit = lambda **k: lgb.LGBMRegressor(**common, **k).fit(x[ok].to_numpy(), y[ok], sample_weight=n[ok].clip(upper=200)).predict(now.to_numpy())  # noqa: E731
    mean = np.mean([fit(objective="l2", reg_lambda=10, random_state=s) for s in range(3)], axis=0)
    middle = fit(objective="l1", random_state=0)
    line = make_pipeline(StandardScaler(), Ridge(100)).fit(x.loc[ok, FEW].fillna(0), y[ok], ridge__sample_weight=n[ok].clip(upper=200)).predict(now[FEW].fillna(0))
    trees, again = (mean + middle) / 2, now[f"sale{AHEAD}"]
    return pd.DataFrame({MIX: (trees + line + again) / 3, TREES: trees, LINE: line, AGAIN: again, SAME: 0.0}, index=now.index)


def percent(v):
    return (np.exp(v) - 1) * 100


def base_month(today):
    """기준 달: 끝난 지 RIPE일이 지난 마지막 달."""
    m = pd.Period(today, "M") - 1
    return m if (pd.Timestamp(today) - m.end_time.normalize()).days >= RIPE else m - 1


def run(p, today, folder):
    """빠진 기준 달의 예측을 남기고 채점해 (이번에 쓸 방법, 기준 달, 그 예측 %)를 돌려준다."""
    day, full = base_month(today), realty.settled(pd.Timestamp(today))
    x, (y, n) = hints(p), answers(p)
    month = y.index.get_level_values("달")
    y = y.where(month + AHEAD <= full)  # 덜 신고된 달로는 채점하지도 배우지도 않는다
    folder.mkdir(parents=True, exist_ok=True)
    new = [m for m in pd.period_range(FIRST, day, freq="M") if not (folder / f"{m}-01.csv").exists()]
    with ProcessPoolExecutor(min(len(new), os.cpu_count()) or 1, get_context("spawn")) as pool:
        for m, got in zip(new, pool.map(predict, *zip(*[(x, y, n, m, full) for m in new])) if new else []):
            percent(got).round(3).to_csv(folder / f"{m}-01.csv", index_label="구")
    state = learn.load_state(folder, MIX)
    if len(new) > 1 and not (folder / "state.json").exists():
        learn.save_state(folder, state | {"되짚음": f"{day - 1}-01"})
    real = percent(y).dropna()
    real.index = pd.MultiIndex.from_arrays([real.index.get_level_values("달").to_timestamp(), real.index.get_level_values("구")])
    way = learn.turn(folder, real, ENOUGH, day.to_timestamp(), MIX)
    return way, day, pd.read_csv(folder / f"{day}-01.csv", index_col="구"), real


def sheet(p, folder, way, day, guess, real, now):
    """질문 화면이 읽는 것. 시도 값은 견준 집 수로 무게를 둔 평균이다."""
    names = {int(c): (s, g) for s in SIDOS for c, g in REGIONS[s].items()}
    weight = p[f"sale{AHEAD}_n"]
    side = lambda v, m: (v * weight.xs(m, level="달").reindex(v.index)).groupby(v.index // 1000).sum() / weight.xs(m, level="달").reindex(v.index).groupby(v.index // 1000).sum()  # noqa: E731
    gu, whole, rows = [], [], []
    scores = learn.load_scores(folder).tail(learn.WINDOW)
    for m in scores.index:
        got, true = pd.read_csv(folder / f"{m:%Y-%m-%d}.csv", index_col="구"), real[m]
        true = true.reindex(got.index).dropna()
        got = got.loc[true.index]
        gu.append(got[way] - true)
        a, b = side(got[way], pd.Period(m, "M")), side(true, pd.Period(m, "M"))
        whole.append(a - b)
        rows.append({"기준": f"{m:%Y-%m}", **{names[c][0]: [round(a[c // 1000], 1), round(b[c // 1000], 1)] for c in {k // 1000: k for k in got.index}.values()}})
    wide = lambda e: round(float(pd.concat(e).abs().quantile(.9)), 1)  # noqa: E731
    out = {"만든 때": now.isoformat(timespec="minutes"), "출처": "국토교통부 실거래가(공공데이터포털)", "기준": str(day), "끝": str(day + AHEAD), "방법": way,
           "잰 달": len(scores), "첫 달": f"{scores.index[0]:%Y-%m}", "오차": {k: round(float(v), 2) for k, v in scores.mean().items()},
           "폭": {"구": wide(gu), "시도": wide(whole)}, "지난 예측": rows[-6:], "시도": {}, "구": {s: {} for s in SIDOS}}
    past = percent(p[f"sale{AHEAD}"].xs(day, level="달"))
    steps = [side(percent(p[f"sale{AHEAD}"].xs(day - AHEAD * i, level="달")).reindex(guess.index).dropna(), day - AHEAD * i) for i in range(QUARTERS)][::-1]  # 그래프에 이을 지난 값
    out["석 달마다"] = {names[c][0]: [round(float(v[c // 1000]), 2) for v in steps] for c in {k // 1000: k for k in guess.index}.values()}
    ahead, back = side(guess[way], day), side(past.reindex(guess.index), day)
    for code, v in guess[way].items():
        s, g = names[code]
        out["구"][s][g] = [round(float(v), 1), round(float(past[code]), 1)]
        out["시도"][s] = [round(float(ahead[code // 1000]), 1), round(float(back[code // 1000]), 1)]
    return out


def load(a):
    sale, rent = [], []
    for s in SIDOS:
        folder = a.local / store_name(s) if a.local else a.work / "store"
        if not a.local:
            nation.down(store_name(s), folder)
        one = realty.load(folder, REGIONS[s])
        sale.append(one[0])
        rent.append(one[1])
    return pd.concat(sale, ignore_index=True), pd.concat(rent, ignore_index=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True, help="data 브랜치를 받아 둔 곳")
    ap.add_argument("--work", type=Path, default=Path("work"))
    ap.add_argument("--local", type=Path)
    ap.add_argument("--keep", type=Path, help="표를 두고 다시 쓸 파일(시험할 때)")
    a = ap.parse_args(argv)
    now = datetime.now(timezone(timedelta(hours=9)))
    folder, out = a.store / "learn" / "집값", a.store / "ask" / "homes_ahead.json"
    day = base_month(now.date())
    p = pd.read_pickle(a.keep) if a.keep and a.keep.exists() else panel(*load(a), day)
    if a.keep and not a.keep.exists():
        p.to_pickle(a.keep)
    way, day, guess, real = run(p, now.date(), folder)
    s = sheet(p, folder, way, day, guess, real, now)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"기준 {s['기준']} · 방법 {way} · 잰 달 {s['잰 달']} · 오차 {s['오차']} · 폭 {s['폭']} · {s['시도']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
