"""모레부터 엿새 뒤까지의 육지 전력도매가격(SMP, 원/kWh)을 시각마다 예측한다. 매일 오전 9시 뒤, 내일 가격(price_live.py) 다음에 한 번.

내일 가격과 같이 오늘까지의 가격만 안다. 두 모델을 반씩 섞는다.
- 나무 모델: 「기준값」(지난주 · 최근 비슷한 날 하루와 사흘 · 최근 이레의 평균)에서 얼마나 벗어날지를 며칠 뒤마다 따로 배운다. 날씨는 나아지지 않아 넣지 않았다
- 미리 학습된 공개 모델(pretrained.py): 지난 4,096시간만 보고 엿새를 이어 낸다. 못 받은 날은 나무 모델만 쓴다
하루 평균이 열에 여덟 드는 범위는 최근 두 주의 가격이 흔들린 만큼 넓히고 좁힌다(price_week.csv).

price_forecast/week/<내일>.csv(고치지 않음) · price_forecast/week_scores.csv(채점) · ask/price_week.json(질문 화면이 읽음)에 남긴다.

    python part4_forecast/price_week.py --store store [--date 2027-01-02]        # --date는 내일
    python part4_forecast/price_week.py --store store --check big_week.csv       # 지난 세 기간의 점수를 다시 재고 price_week.csv를 쓴다(3분). 파일은 pretrained.py --past … --week의 것
"""

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]

import holiday_hints  # noqa: E402
import price  # noqa: E402
import price_live  # noqa: E402
from analyst import store as collected  # noqa: E402

LEADS = (2, 3, 4, 5, 6)  # 오늘에서 며칠 뒤
FILE = Path(__file__).with_name("price_week.csv")
BIG = "price_forecast/big/week"
SPANS = {"고른 기간": ("2024-07", "2025-06"), "다음 한 해": ("2025-07", "2026-06"), "지난가을": ("2026-09", "2026-12")}
LAST, SAME = "지난주 같은 시각", "비슷한 날 3"


def table(p: pd.DataFrame, lead: int) -> pd.DataFrame:
    """날짜 · 시각마다 한 줄: 정답과, lead일 앞까지의 가격으로 아는 힌트. 가격 힌트는 기준값과의 차이로 준다."""
    days, kind = p.index, price.day_type(p.index)
    info, known = holiday_hints.day_table(days).reindex(days), p.shift(lead)
    week = known.rolling(7, min_periods=5)

    def same(n):
        out = pd.DataFrame(index=days, columns=range(24), dtype=float)
        for k in (0, 1, 2):
            on = (kind == k).to_numpy()
            out[on] = p[on].dropna().rolling(n).mean().reindex(days).ffill().shift(lead)[on]
        return out

    wide = {LAST: p.shift(7), "비슷한 날 1": same(1), SAME: same(3), "비슷한 날 5": same(5), "마지막 날": known, "최근 7일": week.mean(),
            "최근 28일": known.rolling(28, min_periods=20).mean(), "두 주 전": p.shift(14), "최근 7일 최저": week.min(), "앞 시각": known.shift(1, axis=1), "뒤 시각": known.shift(-1, axis=1)}
    level = p.mean(axis=1).shift(lead)
    flat = {"마지막 날 평균": level, "7일 평균": level.rolling(7, min_periods=5).mean(), "28일 평균": level.rolling(28, min_periods=20).mean()}
    wide |= {c: pd.DataFrame(np.repeat(v.to_numpy(float)[:, None], 24, axis=1), days) for c, v in flat.items()}
    base = (wide[LAST].fillna(wide[SAME]) + wide["비슷한 날 1"] + wide[SAME] + wide["최근 7일"]) / 4
    t = pd.DataFrame({"가격": p.to_numpy().ravel(), price.BASE: base.to_numpy().ravel()}, index=pd.MultiIndex.from_product([days, range(24)], names=["날짜", "시각"]))
    for c, v in wide.items():
        t[c] = (v - base).to_numpy().ravel()
    for c, v in {"요일": days.dayofweek, "날 종류": kind, "휴일 종류": info["휴일 종류"], "이어 쉰 날수": info["이어 쉰 날수"], "이어 쉴 날수": info["이어 쉴 날수"], "명절까지 날수": info["명절까지 날수"],
                 "마지막 날 종류": kind.shift(lead), "연중 며칠째": days.dayofyear, "며칟날": days.day, "흩어짐": week.std().mean(axis=1)}.items():
        t[c] = np.repeat(np.asarray(v, float), 24)
    t["시각"] = np.tile(np.arange(24), len(days))
    return t


def tree(p: pd.DataFrame, lead: int, first: pd.Timestamp, last: pd.Timestamp) -> pd.DataFrame:
    """first ~ last의 가격을 first를 낼 때 아는 가격으로만 배워 낸다."""
    t = table(p, lead)
    day = t.index.get_level_values("날짜")
    rows = t[(day >= first) & (day <= last)].dropna(subset=[price.BASE])
    past = t[(day >= price.START) & (day <= first - pd.Timedelta(days=lead))]
    guess = price.fit_predict(past, rows, [c for c in t if c not in ("가격", price.BASE)], leaves=31, rounds=350, seeds=2, rate=.03)
    return pd.DataFrame({"모델": guess, price.BASE: rows[price.BASE], LAST: rows[LAST] + rows[price.BASE], SAME: rows[SAME] + rows[price.BASE], "실제": rows["가격"]})


def shake(p: pd.DataFrame, lead: int, day: pd.Timestamp) -> float:
    """그날을 낼 때 아는 두 주의 가격이 같은 시각끼리 흔들린 크기(원)."""
    return float(p[:day - pd.Timedelta(days=lead)].tail(14).std().mean())


# ---------- 매일 ----------

def forecast(p: pd.DataFrame, day: pd.Timestamp, big: pd.Series | None) -> pd.DataFrame:
    """day(내일)의 다음 날부터 닷새의 시각마다 예측과 그날 평균의 범위."""
    p, out = p[p.index < day], []
    if p.index[-1] != day - pd.Timedelta(days=1) or p.iloc[-1].isna().any():
        raise SystemExit(f"{day:%Y-%m-%d} 예측 못 함 — 오늘 가격이 아직 없음")
    size, p = pd.read_csv(FILE, index_col="며칠 뒤"), p.reindex(pd.date_range(p.index[0], day + pd.Timedelta(days=LEADS[-1] - 1), name="날짜"))
    for lead in LEADS:
        d = day + pd.Timedelta(days=lead - 1)
        g = tree(p, lead, d, d)
        g.index = pd.DatetimeIndex([d + pd.Timedelta(hours=h) for h in range(24)], name="시각")
        if big is not None:
            g["모델"] = (g["모델"] + big.reindex(g.index).to_numpy()) / 2
        mean, wide = g["모델"].mean(), shake(p, lead, d)
        out.append(g[["모델", LAST, SAME]].assign(**{"평균 아래": max(mean + size["아래"][lead] * wide, 0), "평균 위": mean + size["위"][lead] * wide, "며칠 뒤": lead}))
    return pd.concat(out).round(2)


def score(folder: Path, actual: pd.Series) -> pd.DataFrame:
    rows = []
    for path in sorted(folder.glob("20*.csv")):
        for lead, g in pd.read_csv(path, index_col="시각", parse_dates=True).groupby("며칠 뒤"):
            real = actual.reindex(g.index)
            if real.notna().all():
                rows.append({"만든 날": f"{pd.Timestamp(path.stem) - pd.Timedelta(days=1):%Y-%m-%d}", "날짜": f"{g.index[0]:%Y-%m-%d}", "며칠 뒤": lead, **{c: round(g[c].sub(real).abs().mean(), 2) for c in ("모델", LAST, SAME)},
                             "예측 평균": round(g["모델"].mean(), 2), "실제 평균": round(real.mean(), 2), "범위 안": int(g["평균 아래"].iloc[0] <= real.mean() <= g["평균 위"].iloc[0])})
    return pd.DataFrame(rows)


def sheet(out: pd.DataFrame, p: pd.DataFrame, now: pd.Timestamp, tomorrow: pd.Series | None, s: pd.DataFrame) -> dict:
    """질문 화면이 읽는 것. 내일은 price_live.py가 낸 값이다."""
    days = {f"{tomorrow.index[0]:%Y-%m-%d}": {"평균": round(tomorrow.mean(), 1), "시각": tomorrow.round(1).tolist()}} if tomorrow is not None else {}
    for d, g in out.groupby(out.index.normalize()):
        days[f"{d:%Y-%m-%d}"] = {"평균": round(g["모델"].mean(), 1), "아래": round(g["평균 아래"].iloc[0], 1), "위": round(g["평균 위"].iloc[0], 1), "시각": g["모델"].round(1).tolist()}
    size = pd.read_csv(FILE, index_col="며칠 뒤")
    return {"만든 시각": f"{now:%Y-%m-%d %H:%M}", "이레": round(float(p.dropna().tail(7).to_numpy().mean()), 1), "날": days, "잰 것": json.loads(size.to_json(orient="index", force_ascii=False)),
            "채점": {"날 수": len(s)} | ({c: round(s[c].mean(), 1) for c in ("모델", LAST)} if len(s) else {})}


def run(store: Path, day: pd.Timestamp) -> None:
    recent, folder = collected.load_smp(store)["SMP"].dropna(), store / "price_forecast" / "week"
    path, big = folder / f"{day:%Y-%m-%d}.csv", store / BIG / f"{day:%Y-%m-%d}.csv"
    if not path.exists():
        p, now = price_live.all_prices(recent), pd.Timestamp.now("Asia/Seoul").tz_localize(None)
        out = forecast(p, day, pd.read_csv(big, index_col="시각", parse_dates=True)["큰 모델"] if big.exists() else None)
        folder.mkdir(parents=True, exist_ok=True)
        out.to_csv(path, encoding="utf-8")
        one = store / "price_forecast" / path.name
        s = sheet(out, p[p.index < day], now, pd.read_csv(one, index_col="시각", parse_dates=True, encoding="utf-8-sig")["모델"] if one.exists() else None, score(folder, recent))
        (store / "ask").mkdir(exist_ok=True)
        (store / "ask" / "price_week.json").write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"예측함: {path.name} · 큰 모델 {'있음' if big.exists() else '없음'}", {d: v["평균"] for d, v in s["날"].items()})
    s = score(folder, recent)
    if len(s):
        s.to_csv(store / "price_forecast" / "week_scores.csv", index=False, encoding="utf-8")


# ---------- 다시 재기 ----------

def _month(job):
    p, lead, m = job
    return tree(p, lead, m.start_time, m.end_time.normalize()).assign(며칠=lead)


def check(store: Path, big: Path) -> None:
    p = price_live.all_prices(collected.load_smp(store)["SMP"].dropna())
    months = [m for a, b in SPANS.values() for m in pd.period_range(a, b, freq="M")]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        d = pd.concat(pool.map(_month, [(p, lead, m) for lead in LEADS for m in months])).dropna()
    b = pd.read_csv(big, parse_dates=["날짜"]).rename(columns={"며칠 뒤": "며칠"}).set_index(["날짜", "시각", "며칠"])["큰 모델"]
    d = d.set_index("며칠", append=True).join(b, how="inner")
    d["섞음"] = (d["모델"] + d["큰 모델"]) / 2
    ways = ["섞음", "모델", "큰 모델", price.BASE, LAST, SAME]
    day = d.index.get_level_values("날짜")
    mean = d.groupby(level=["며칠", "날짜"]).mean()
    mean["폭"] = [shake(p, lead, x) for lead, x in mean.index]
    lean = (mean["실제"] - mean["섞음"]) / mean["폭"]
    for name, (a, z) in SPANS.items():
        s = d[(day >= a) & (day <= pd.Period(z).end_time)]
        e = s[ways].sub(s["실제"], axis=0).abs().groupby(level=["며칠", "날짜"]).mean()
        print(f"\n{name} {len(e) // len(LEADS)}일씩\n{e.groupby(level='며칠').mean().round(2).to_string()}\n평균 {e.mean().round(2).to_dict()}")
        by = e.groupby(level="날짜").mean()
        for c in (LAST, SAME):
            gap = (by[c] - by["섞음"]).to_numpy()
            print(f"  「{c}」보다 줄어든 오차 {gap.mean():.2f}원 (95% {' ~ '.join(f'{v:.2f}' for v in price.train.gain_range(gap))})")
    first = mean.index.get_level_values("날짜") <= pd.Period(SPANS["고른 기간"][1]).end_time
    q = lean[first].groupby(level="며칠").quantile([.1, .9]).unstack()
    for name, (a, z) in list(SPANS.items())[1:]:
        s = lean[(lean.index.get_level_values("날짜") >= a) & (lean.index.get_level_values("날짜") <= pd.Period(z).end_time)]
        k = s.index.get_level_values("며칠")
        print(f"{name}에 범위에 든 비율 {(s.to_numpy() >= q[.1].reindex(k).to_numpy())[s.to_numpy() <= q[.9].reindex(k).to_numpy()].sum() / len(s) * 100:.0f}%")
    q = lean.groupby(level="며칠").quantile([.1, .9]).unstack()  # 쓰는 폭은 세 기간을 모두 보고 정한다
    use = d[day <= pd.Period(SPANS["다음 한 해"][1]).end_time]
    e = use[["섞음", LAST, SAME]].sub(use["실제"], axis=0).abs().groupby(level="며칠").mean()
    out = pd.DataFrame({"아래": q[.1], "위": q[.9], "오차": e["섞음"], "지난주라면": e[LAST], "비슷한 날이라면": e[SAME]}).round(3).rename_axis("며칠 뒤")
    out.to_csv(FILE, encoding="utf-8")
    print(out.to_string())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="내일(기본: 내일, KST)")
    ap.add_argument("--check", type=Path, help="지난 날들의 큰 모델 답")
    args = ap.parse_args()
    if args.check:
        return check(args.store, args.check)
    run(args.store, pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize() + pd.Timedelta(days=1))


if __name__ == "__main__":
    main()
