"""부동산 규제가 걸리거나 풀린 뒤 집값과 거래가 어떻게 달라졌는지 견준다. 날짜와 지역은 rules.csv(국토교통부 발표 원문), 값은 아파트 실거래가다.

규제는 이미 많이 오른 곳에 걸린다. 그래서 걸린 곳과 안 걸린 곳을 그대로 견주면 규제가 집값을 올린 것처럼 보인다.
앞선 석 달 · 여섯 달 · 열두 달의 흐름이 같았다면 얼마나 달랐을지(흐름 뺀 차)를 함께 내고, 규제가 없던 2012~2016년에 같은 곳끼리 같은 셈을 해 본다(헛시험).
돌리기: python -m part5_money.rules <실거래 폴더> → rules_effect.json
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
METRO = {11, 28, 41}  # 서울 · 인천 · 경기
ZONE, HOT, LAND = "조정대상지역", "투기과열지구", "토지거래허가구역"
PUT = [("2018-12-31", 1), ("2020-02-21", 1), ("2020-06-19", 1), ("2020-06-19", 0), ("2020-11-20", 0), ("2020-12-18", 0), ("2025-10-16", 1), ("2026-07-01", 1)]  # 세 곳 넘게 한꺼번에 걸린 날, 수도권인지
OFF = [("2018-12-31", 0), ("2019-11-08", 0), ("2019-11-08", 1), ("2022-07-05", 0), ("2022-09-26", 0), ("2022-09-26", 1), ("2022-11-14", 1), ("2023-01-05", 1)]
# 서울의 같은 구 안에서 견주는 값대(억 원): 이름, 시행한 달, 덜 막힌 값대, 더 막힌 값대
LOANS = [("15억 원을 넘으면 대출 금지", "2019-12", (10, 14.5), (15.5, 22)), ("15억 원 대출 금지를 풂", "2022-12", (10, 14.5), (15.5, 22)),
         ("15억 원을 넘으면 4억 원까지", "2025-10", (10, 14.5), (15.5, 24)), ("25억 원을 넘으면 2억 원까지", "2025-10", (10, 14.5), (26, 60))]
CALM = ["2018-06", "2018-12", "2021-01", "2021-06", "2021-09", "2024-01", "2024-07", "2024-10"]  # 대출 규제가 바뀌지 않은 달. 같은 값대끼리 견준 헛시험


def read(path=HERE / "rules.csv"):
    with open(path, encoding="utf-8") as f:
        return [r | {"코드": int(r["코드"])} for r in csv.DictReader(f)]


def level(rows, code, day, kind=ZONE):
    """그날 그 시군구에 걸려 있으면 1, 일부에만 걸려 있으면 0.5, 아니면 0."""
    on = [r for r in rows if r["규제"] == kind and r["코드"] == code and r["시작"] <= day and (not r["끝"] or r["끝"] > day)]
    return 0 if not on else .5 if all(r["범위"] == "일부" for r in on) else 1


def turned(rows, code, a, b, kind=ZONE):
    """a를 지나 b까지 사이에 걸리거나 풀린 적이 있는지."""
    return any(r["규제"] == kind and r["코드"] == code and (a < r["시작"] <= b or (r["끝"] and a < r["끝"] <= b)) for r in rows)


def hints(index, rows, over=None):
    """집값 예측에 넣어 본 단서. index는 (시군구 코드, 달), over는 15억 원을 넘는 거래의 비율. 그달이 끝나고 보름 안에 시행된 것까지만 안다고 본다."""
    out = []
    for code, m in index:
        day = (m.end_time.normalize() + pd.Timedelta(days=15))
        d, back = day.strftime("%Y-%m-%d"), (day - pd.DateOffset(months=3)).strftime("%Y-%m-%d")
        now, was = level(rows, code, d), level(rows, code, back)
        ban = "2019-12-17" <= d < "2022-12-01"
        out.append((now, max(now - was, 0), float(was > now), ban * level(rows, code, d, HOT) * (0 if over is None else over.get((code, m), 0))))
    return pd.DataFrame(out, index=index, columns=["조정", "조정 막 걸림", "조정 막 풀림", "15억 금지"])


NEWS = ("규제 지역과 거래 허가", "대출 규제", "부동산 세금", "집 공급 대책")


def news(folder, index):
    """기사 제목에서 뽑은 흐름(비공개 저장소의 towns_ko · days_ko)을 집값 예측의 단서로. index는 (시군구 코드, 달)이고, 그달까지의 기사만 쓴다.

    같은 일을 여럿이 다룬 것은 한 번으로 센다. 동네마다, 그리고 전국에서 석 달 동안 그 흐름이 세졌다는 기사가 얼마나 우세했고(기운) 평소보다 얼마나 많았는지(수)를 본다.
    """
    load = lambda name: pd.concat([pd.read_parquet(f) for f in sorted(Path(folder).glob(name))], ignore_index=True)  # noqa: E731
    towns, whole, out = load("towns_ko_*.parquet"), load("days_ko_*.parquet"), {}
    towns["셈"] = 1 / (1 + towns["겹침"])
    towns["기운"] = towns["부호"] * towns["셈"]
    whole = whole.assign(셈=whole["일수"], 기운=whole["일강"] - whole["일약"])
    for d in (towns, whole):
        d["달"] = pd.PeriodIndex(pd.to_datetime(d["날"]), freq="M")
    first = towns["달"].min()
    months = pd.period_range(first, index.get_level_values(1).max(), freq="M")
    codes, at = sorted(set(index.get_level_values(0))), pd.MultiIndex.from_arrays([index.get_level_values(1), index.get_level_values(0)])
    for k in NEWS:
        for name, d in (("동네", towns), ("전국", whole)):
            g = d[d["흐름"] == k]
            by = (lambda c: g.assign(시군구=g["시군구"].astype(int)).pivot_table(index="달", columns="시군구", values=c, aggfunc="sum").reindex(index=months, columns=codes).fillna(0)) if name == "동네" else (lambda c: g.groupby("달")[c].sum().reindex(months).fillna(0).to_frame("전국"))  # noqa: B023
            n, s = by("셈"), by("기운")
            tone = s.rolling(3).sum() / (n.rolling(3).sum() + 3)
            more = np.log1p(n.rolling(3).sum()) - np.log1p(n.rolling(24, min_periods=6).sum() / n.rolling(24, min_periods=6).count() * 3)
            for what, v in (("기운", tone), ("수", more)):
                out[f"{name} {k} {what}"] = v.stack(future_stack=True).reindex(at).to_numpy() if name == "동네" else v[v.columns[0]].reindex(at.get_level_values(0)).to_numpy()
    return pd.DataFrame(out, index=index)


def ols(y, x, group=None):
    """첫 칸(t)의 계수와 표준오차(흩어짐이 고르지 않아도 맞는 것, group을 주면 묶음마다)."""
    x, y = np.column_stack([x, np.ones(len(x))]).astype(float), np.asarray(y, float)
    inv = np.linalg.pinv(x.T @ x)
    b = inv @ x.T @ y
    s = x * (y - x @ b)[:, None]
    n, k = x.shape
    if group is not None:
        s = pd.DataFrame(s).groupby(np.asarray(group)).sum().to_numpy()
    fix = n / (n - k) * (len(s) / (len(s) - 1) if group is not None else 1)
    return float(b[0]), float(np.sqrt((inv @ s.T @ s @ inv)[0, 0] * fix))


def sides(p, rows, day, metro, kind):
    """그날 걸린(풀린) 곳은 1, 그대로인 곳은 0."""
    d, before = day, (pd.Timestamp(day) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    out = {}
    for c in p.index.get_level_values(0).unique():
        if (c // 1000 in METRO) != bool(metro):
            continue
        x, y = level(rows, c, before), level(rows, c, d)
        hit = y > x if kind == "지정" else y < x
        if hit and max(x, y) < 1:  # 일부에만 걸린 곳은 뺀다
            continue
        if hit or (y != .5 and (x == 0 or kind != "지정")):
            out[c] = int(hit)
    return out


def table(p, side, month, h, rows=None, day=None):
    """시군구마다 앞선 흐름과 h달 뒤의 변화(%), 시행 다음 달부터 석 달의 거래 수(앞선 한 해에 견준 로그)."""
    b = pd.Period(month, "M") - 1
    e, count, out = b + h, p["거래"].unstack(), []
    for c, t in side.items():
        if (c, e) not in p.index or (c, b) not in p.index:
            continue
        if rows and turned(rows, c, day if t else (b - 2).start_time.strftime("%Y-%m-%d"), e.end_time.strftime("%Y-%m-%d")):
            continue
        v, w = p.loc[(c, e)], p.loc[(c, b)]
        if v[f"sale{h}_n"] < 20 or w["sale12_n"] < 20 or w["sale3_n"] < 20:
            continue
        per = lambda a, z: 100 * np.log((count.loc[c, a:z].sum() + 1) / (count.loc[c, b - 14:b - 3].sum() / 4 + 1))  # noqa: B023,E731
        out.append((c, t, v[f"sale{h}"] * 100, w["sale3"] * 100, w["sale6"] * 100, w["sale12"] * 100, per(b - 2, b), per(b + 2, b + 4)))
    return pd.DataFrame(out, columns=["코드", "t", "뒤", "앞3", "앞6", "앞12", "앞 거래", "거래"])


def compare(d):
    a, c = d[d.t == 1], d[d.t == 0]
    if len(a) < 3 or len(c) < 5:
        return None
    raw, _ = ols(d["뒤"], d[["t"]])
    adj, se = ols(d["뒤"], d[["t", "앞3", "앞6", "앞12"]])
    vol, vs = ols(d["거래"], d[["t", "앞3", "앞12", "앞 거래"]])
    r1 = lambda v: round(float(v), 1)  # noqa: E731
    return {"곳": [len(a), len(c)], "앞 12달(%)": [r1(a["앞12"].mean()), r1(c["앞12"].mean())], "뒤(%)": [r1(a["뒤"].mean()), r1(c["뒤"].mean())], "그대로 견준 차": r1(raw),
            "흐름 뺀 차": r1(adj), "±": r1(1.96 * se), "거래 차(%)": round(100 * (np.exp(vol / 100) - 1)), "거래 로그차": r1(vol), "거래 ±": r1(1.96 * vs)}


def placebo(p, side, h):
    """규제가 없던 2012~2016년에 같은 곳끼리 견준 차."""
    got = [x for b in pd.period_range("2012-07", "2016-03", freq="M")[::2] if (x := compare(table(p, side, b, h)))]
    return {"값": [round(float(np.mean([g["흐름 뺀 차"] for g in got])), 1), round(float(np.std([g["흐름 뺀 차"] for g in got])), 1)],
            "거래": [round(float(np.mean([g["거래 로그차"] for g in got])), 1), round(float(np.std([g["거래 로그차"] for g in got])), 1)]} if got else None


def tiers(s, month, low, high, h):
    """서울의 같은 구 안에서 두 값대의 h달 변화를 견준다. 값대는 변화를 재는 석 달과 겹치지 않는 앞선 아홉 달의 값으로 가른다."""
    b = pd.Period(month, "M") - 1
    b = b.year * 12 + b.month
    mid = lambda a, z: s[(s.t >= a) & (s.t <= z)].groupby("unit").won.median()  # noqa: E731
    x = pd.concat([(mid(b - 11, b - 3) / 1e4).rename("p"), (100 * np.log(mid(b + h - 2, b + h) / mid(b - 2, b))).rename("y")], axis=1).dropna()
    x = x[x.y.abs() < 70]
    x["t"] = np.where(x.p.between(*high), 1, np.where(x.p.between(*low), 0, np.nan))
    x = x.dropna()
    if min((x.t == 1).sum(), (x.t == 0).sum()) < 30:
        return None
    gu = x.index.str[:5]
    d = pd.get_dummies(gu, drop_first=True, dtype=float).to_numpy()
    diff, se = ols(x.y, np.column_stack([x.t, d]), gu)
    mean = lambda v: round(100 * (np.exp(x.y[x.t == v].mean() / 100) - 1), 1)  # noqa: E731
    return {"집": [int((x.t == 1).sum()), int((x.t == 0).sum())], "변화(%)": [mean(1), mean(0)], "같은 구 안의 차": round(diff, 1), "±": round(1.96 * se, 1)}


def study(p, sale, rows):
    """p는 homes.panel(3 · 6 · 12달 변화), sale은 realty.load의 매매."""
    last, out = p.index.get_level_values(1).max() - 1, {}  # 마지막 달은 신고가 덜 들어왔다
    for kind, days in (("지정", PUT), ("해제", OFF)):
        out[kind] = []
        for day, metro in days:
            side, row = sides(p, rows, day, metro, kind), {"날": day, "곳": "수도권" if metro else "지방"}
            for h in (3, 6, 12):
                b = pd.Period(day, "M") - 1
                if b + max(h, 4) <= last and (got := compare(table(p, side, day, h, rows, day))):
                    got = got if h == 3 else {k: v for k, v in got.items() if "거래" not in k}  # 거래는 시행 다음 달부터 석 달만 본다
                    row[f"{h}달"] = got | ({"헛시험": placebo(p, side, h)} if kind == "지정" and h == 3 else {})
            out[kind].append(row)
        for h in (3, 6, 12):
            v = np.array([r[f"{h}달"]["흐름 뺀 차"] for r in out[kind] if f"{h}달" in r])
            out[f"{kind} 평균 {h}달"] = {"번": len(v), "값": [round(float(v.mean()), 1), round(float(1.96 * v.std(ddof=1) / len(v) ** .5), 1)]}
        q = np.array([r["3달"]["거래 로그차"] for r in out[kind] if "3달" in r])
        wide = 1.96 * q.std(ddof=1) / len(q) ** .5
        out[f"{kind} 평균 3달"]["거래(%)"] = [round(100 * (float(np.exp(z / 100)) - 1)) for z in (q.mean(), q.mean() - wide, q.mean() + wide)]
    s = sale[sale.code.astype(int) // 1000 == 11]
    s = s.assign(t=s.month.dt.year * 12 + s.month.dt.month)
    out["대출"] = [{"규제": n, "시행": m, **{f"{h}달": tiers(s, m, lo, hi, h) for h in (3, 6, 12)}} for n, m, lo, hi in LOANS]
    out["대출 헛시험"] = {name: {f"{h}달": [x["같은 구 안의 차"] for m in CALM if (x := tiers(s, m, lo, hi, h))] for h in (6, 12)} for name, lo, hi in (("15억 원 위", (10, 14.5), (15.5, 22)), ("25억 원 위", (10, 14.5), (26, 60)))}
    return out | {"자료": f"국토교통부 아파트 실거래가, {last}까지"}


def main(folder):
    from part5_money import realty
    from part5_money.regions import REGIONS, store_name
    from part6_ahead import homes

    homes.SPANS = {"sale": (1, 3, 6, 12), "rent": (3, 12)}
    sale, rent = [], []
    for s in REGIONS:
        if (Path(folder) / store_name(s)).exists():
            a, b = realty.load(str(Path(folder) / store_name(s)), REGIONS[s])
            sale.append(a[["code", "m2", "built", "won", "day", "month", "unit"]])
            rent.append(b[["code", "won", "month", "unit", "contract"]])
    sale, rent = pd.concat(sale, ignore_index=True), pd.concat(rent, ignore_index=True)
    got = study(homes.panel(sale, rent, sale.month.max()), sale, read())
    (HERE / "rules_effect.json").write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
