"""가게마다 앞으로 석 달 · 한 해 안에 닫을 확률을 배우고, 석 달 뒤 실제로 닫았는지로 채점한다.

    python -m part6_ahead.shops --licenses <licenses 브랜치> --out <ahead 브랜치>

자료는 행정안전부 인허가(licenses/)이고 결과는 비공개 저장소의 ahead 브랜치에만 둔다. 이 실행의 기록에는 수만 찍는다.

⚠ 인허가 자료에는 「지금」의 상호 · 넓이 · 업태만 있다. 살아남은 가게만 그 뒤에 상호를 바꿀 수 있으므로, 지난 때로 되짚어 배우면
앞날이 힌트에 섞인다. 그래서 되짚어 확인할 수 있는 것은 연 날 · 닫은 날 · 자리로 만든 힌트뿐이다(「자리만 보기」).
상호 · 넓이까지 보는 방법은 예측을 미리 남겨 두고 석 달 뒤에 채점해야 나은지 알 수 있다.
"""

import argparse
import datetime as dt
import json
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd

from cafe.shops import jibun
from licenses import tables

# 되짚었을 때 간단한 규칙보다 나았던 업종만. 체력단련장 · 동물병원은 낫지 않았고, 통신판매업은 닫은 날이 없는 곳이 많다
KINDS = {"restaurant": "일반음식점", "beauty": "미용업", "clinic": "의원", "cafe": "휴게음식점", "lodging": "숙박업", "pharmacy": "약국", "bakery": "제과점"}
SIMPLE, PLACE, FULL = "간단한 규칙", "자리만 보기", "상호와 넓이까지 보기"
SOON, LONG = 3, 12          # 달. 채점은 석 달로 하고, 표에는 한 해를 낸다
BACK = 4                    # 배우는 데 쓰는 지난 해 수
MOST = 200_000              # 업종마다 배우는 줄 수의 위
AGES = [-1, .5, 1, 2, 3, 4, 5, 7, 10, 15, 20, 999]
WORDS = {"brand", "area", "type"}  # 나중에 바뀔 수 있는 칸
LEAST = 20                  # 동네 표에 넣는 가게 수의 아래
KEYS = ["OPN_ATMY_GRP_CD", "MNG_NO"]


def shops(t):
    """받은 표에서 가게마다 연 날 · 닫은 날과 힌트로 쓸 칸. 닫았는데 날을 모르는 곳은 뺀다."""
    d = tables.dates(t)
    s = t.loc[d.index]
    col = lambda c: s[c] if c in s else pd.Series("", index=s.index)  # noqa: E731
    area = pd.to_numeric(col("LCTN_AREA"), errors="coerce")
    x, y = (pd.to_numeric(col(c), errors="coerce") for c in ("CRD_INFO_X", "CRD_INFO_Y"))
    lot = pd.Series([" ".join(jibun(a)).strip() for a in s["LOTNO_ADDR"]], index=s.index)
    d["id"] = s["MNG_NO"]
    d["type"] = col("BZSTAT_SE_NM").str.strip()
    d["area"] = np.log(area.where(area > 0))
    d["brand"] = s["BPLC_NM"].str.replace(r"\(주\)|주식회사|\(.*?\)", "", regex=True).str.split().str[0].str[:8]
    d["lot"] = (d["region"] + "|" + lot).where(lot != "")
    for name, size in (("cell", 300), ("big", 1000)):  # 걸어갈 만한 둘레와 그 바깥(m)
        d[name] = ((x // size).astype("Int64").astype(str) + "_" + (y // size).astype("Int64").astype(str)).where(x.notna() & y.notna())
    return d[~(d["gone"] & d["closed"].isna())].drop(columns="gone").reset_index(drop=True)


def hints(d, day):
    """day에 열려 있던 가게마다의 힌트. day까지의 일만 쓴다."""
    year, three = day - pd.DateOffset(years=1), day - pd.DateOffset(years=3)
    past = d[d["opened"] <= day]
    live = ~(past["closed"] <= day)
    one, many = ((past["closed"] <= day) & (past["closed"] > a) for a in (year, three))
    o = past[live].copy()
    o["age"] = (day - o["opened"]).dt.days / 365.25
    o["month"] = o["opened"].dt.month
    before = ((past["opened"] <= year) & ~(past["closed"] <= year)).sum()
    base = o["base"] = one.sum() / max(before, 1)
    for c in ("region", "dong", "cell", "big", "lot", "brand", "type"):
        g = past[c]
        n, a, b, new = (v.groupby(g).sum() for v in (live, one, many, past["opened"] > year))
        o[f"{c}_n"] = o[c].map(n)
        if c == "lot":
            o["lot_3y"], o["lot_ever"] = o[c].map(b), o[c].map((past["closed"] <= day).groupby(g).sum())
            continue
        o[f"{c}_3y"] = o[c].map((b + 60 * base) / (n + b / 2 + 20) / 3)  # 가게가 적은 곳은 전체 쪽으로 당긴다
        if c != "cell":
            o[f"{c}_1y"], o[f"{c}_new"] = o[c].map((a + 10 * base) / (n + a / 2 + 10)), o[c].map(new / n.clip(lower=1))
    return o


def shut(o, day, months):
    return (o["closed"] <= day + pd.DateOffset(months=months)).astype("int8")


def simple(learn, now, hit, pull=60):
    """같은 나이의 가게가 닫은 비율 × 그 시군구가 다른 곳보다 많이 닫은 정도."""
    age = lambda t: pd.cut(t["age"], AGES, labels=False)  # noqa: E731
    rate = hit.groupby(age(learn)).mean()
    g = pd.DataFrame({"r": learn["region"], "h": hit, "e": age(learn).map(rate)}).groupby("r").sum()
    more = (g["h"] + pull * hit.mean()) / (g["e"] + pull * hit.mean())
    return (age(now).map(rate).fillna(hit.mean()) * now["region"].map(more).fillna(1)).clip(1e-4, .95).to_numpy()


def columns(o, full):
    skip = {"id", "opened", "closed", "dong", "cell", "big", "lot", "brand"}
    return [c for c in o if c not in skip and (full or c.split("_")[0] not in WORDS)]


def model(learn, now, hit, full):
    import lightgbm as lgb
    cols = columns(learn, full)
    x = pd.concat([learn[cols], now[cols]], ignore_index=True)
    for c in ("region", "type"):
        if c in x:
            x[c] = x[c].astype("category")
    a, b = x.iloc[:len(learn)], x.iloc[len(learn):]
    pick = np.random.default_rng(1).permutation(len(a))[:MOST]
    how = {"objective": "binary", "learning_rate": .05, "num_leaves": 31, "min_data_in_leaf": 200, "feature_fraction": .6, "bagging_fraction": .7,
           "bagging_freq": 1, "lambda_l2": 20, "cat_smooth": 100, "cat_l2": 50, "num_threads": 1, "verbose": -1, "seed": 1}
    return lgb.train(how, lgb.Dataset(a.iloc[pick], hit.iloc[pick]), 150).predict(b)


def predict(kind, d, day):
    """day에 열려 있던 가게마다 석 달 · 한 해 안에 닫을 확률. 배우는 것은 한 해 뒤까지 결과가 나온 지난 해들뿐이다."""
    now = hints(d, day)
    days = [day - pd.DateOffset(years=y) for y in range(1, BACK + 1)]
    past = [hints(d, a) for a in days]
    learn = pd.concat(past, ignore_index=True)
    out = pd.DataFrame({"업종": kind, "region": now["region"], "id": now["id"], "dong": now["dong"]}).reset_index(drop=True)
    hit = {m: pd.concat([shut(o, a, m) for o, a in zip(past, days)], ignore_index=True) for m in (SOON, LONG)}
    out[SIMPLE] = simple(learn, now, hit[SOON])
    out[PLACE], out[FULL] = model(learn, now, hit[SOON], False), model(learn, now, hit[SOON], True)
    out["한 해"] = model(learn, now, hit[LONG], False)
    return out


def loss(hit, p):
    """확률이 실제와 어긋난 정도(로그 손실 × 100). 작을수록 잘 맞는다."""
    p = np.clip(np.asarray(p, float), 1e-5, 1 - 1e-5)
    return float(-(np.where(hit, np.log(p), np.log(1 - p))).mean() * 100)


def score(old, d, day):
    """지난 예측 한 업종을 실제와 비교한다. 그 뒤 자료에서 사라진 가게(다른 곳으로 옮김)는 뺀다."""
    real = old.merge(d[["region", "id", "closed"]].drop_duplicates(["region", "id"]), on=["region", "id"])
    hit = shut(real, day, SOON)
    return {"가게": len(real), "닫음": int(hit.sum()), **{w: round(loss(hit, real[w]), 4) for w in (SIMPLE, PLACE, FULL)}}


def towns(p):
    """동네 · 업종마다 앞으로 한 해에 닫을 것으로 보는 비율(%). 가게가 적은 곳은 내지 않는다."""
    g = p.groupby(["업종", "region", "dong"])["한 해"].agg(가게="size", 닫을="sum").reset_index()
    all_ = p.groupby("업종")["한 해"].mean()
    g = g[(g["가게"] >= LEAST) & (g["dong"] != "")]
    g["비율(%)"] = (100 * g["닫을"] / g["가게"]).round(1)
    g["업종 평균과의 차이(%p)"] = (g["비율(%)"] - 100 * g["업종"].map(all_)).round(1)
    return g.assign(닫을=g["닫을"].round(1)).sort_values(["업종", "비율(%)"], ascending=[True, False])


def _kind(args):
    kind, root, out, day, new = args
    files = sorted((Path(root) / kind).glob("*.csv.gz"))
    if not files:
        return kind, None, []
    use = {*KEYS, "SALS_STTS_CD", "DTL_SALS_STTS_NM", "DONG", "LCPMT_YMD", "CLSBIZ_YMD", "LCPMT_RTRCN_YMD", "BPLC_NM", "BZSTAT_SE_NM",
           "LCTN_AREA", "CRD_INFO_X", "CRD_INFO_Y", "LOTNO_ADDR"}
    d = shops(pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False, usecols=lambda c: c in use) for f in files], ignore_index=True))
    rows = []
    for path in sorted(Path(out, "pred").glob("*.csv.gz")):
        made = pd.Timestamp(path.name[:10])
        if made + pd.DateOffset(months=SOON) + pd.Timedelta(days=10) <= day:  # 늦게 들어오는 신고를 열흘 기다린다
            old = pd.read_csv(path, dtype={"region": str, "id": str})
            old = old[old["업종"] == kind]
            if len(old):
                rows.append({"예측한 날": f"{made:%Y-%m-%d}", "업종": kind, **score(old, d, made)})
    return kind, predict(kind, d, day) if new else None, rows


def run(root, out, day, workers=4):
    out, day = Path(out), pd.Timestamp(day)
    (out / "pred").mkdir(parents=True, exist_ok=True)
    new = not list((out / "pred").glob(f"{day:%Y-%m}-*.csv.gz"))
    jobs = [(k, str(root), str(out), day, new) for k in KINDS]
    if workers == 1:
        got = [_kind(j) for j in jobs]
    else:
        with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
            got = list(pool.map(_kind, jobs))
    made = [p for _, p, _ in got if p is not None]
    if made:
        p = pd.concat(made, ignore_index=True)
        p.drop(columns=["dong", "한 해"]).round(5).to_csv(out / "pred" / f"{day:%Y-%m-%d}.csv.gz", index=False)
        towns(p).to_csv(out / "towns.csv", index=False)
    rows = [r for *_, a in got for r in a]
    if rows:
        pd.DataFrame(rows).sort_values(["예측한 날", "업종"]).to_csv(out / "scores.csv", index=False)
    (out / "state.json").write_text(json.dumps({"본 날": f"{day:%Y-%m-%d}", "채점한 예측": len({r["예측한 날"] for r in rows})}, ensure_ascii=False), encoding="utf-8")
    return {k: len(p) for k, p, _ in got if p is not None}, len(rows)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--licenses", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--day", help="YYYY-MM-DD. 비우면 오늘의 이틀 전(자료가 이틀 늦음)")
    a = p.parse_args(argv)
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
    made, scored = run(a.licenses, a.out, a.day or today - dt.timedelta(days=2))
    print("예측한 가게", made or "이번 달 것은 이미 있음", "· 채점한 줄", scored)


if __name__ == "__main__":
    main()
