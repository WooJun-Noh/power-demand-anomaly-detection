"""이번 달부터 여덟 달 뒤까지의 전력수요: 달마다의 최대와 평균, 겨울(12~2월)과 여름(6~8월)의 최대. 매일 자정 뒤, 두 주 뒤까지의 수요(week_far.py) 다음에 한 번.

두 주보다 먼 날의 날씨는 알 수 없다. 그래서 지난 해들의 그맘때 날씨가 그대로 다시 온다고 치고(앞뒤로 며칠씩 밀어 한 해에 다섯 벌) 벌마다 수요를 셈해,
가장 높은 시각의 수요가 어디쯤에 얼마나 자주 떨어지는지를 본다.

- 수요: 하루의 최대와 평균을 요일 · 쉬는 날 · 기온(어제와 그제까지) · 철 · 해마다 달라진 만큼으로 배운다(능선 회귀, 로그). 최근 네 주에 빗나간 만큼을 더한다
- 날씨: 2014년부터의 아홉 도시 기온. 해마다 더워진 만큼(자료에서 잼)을 더해 지금의 날씨로 옮긴다
- 두 주 뒤까지는 이미 내어 둔 예측(week_ahead.py · week_far.py)과 그 폭을 쓰고, 달의 지난 날은 실제 값을 쓴다
- 그 뒤는 모델과 지난 해의 그 기간 값을 반씩 섞는다(최대는 지난해, 평균은 지난 세 해). 섞는 짝은 2023 · 2024년으로 골랐다(README)

forecast/season/<만든 날>.csv(고치지 않음) · forecast/season_scores.csv(달이 끝난 뒤 채점) · ask/season.json(질문 화면이 읽음)에 남긴다.

    python part4_forecast/season.py --store store [--date 2027-01-01]
    python part4_forecast/season.py --store store --check     # 지난 달마다 점수를 다시 재고 season_width.csv를 쓴다(1분쯤)
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import holiday_hints  # noqa: E402
import train  # noqa: E402
import week_top  # noqa: E402
from analyst import store as collected  # noqa: E402
from part4_forecast import usual_days  # noqa: E402

WIDTH = HERE / "season_width.csv"
CITIES = {"108": .3, "119": .12, "112": .08, "133": .1, "131": .08, "143": .1, "159": .1, "156": .07, "152": .05}  # 서울 수원 인천 대전 청주 대구 부산 광주 울산
KINDS = {"최대": np.max, "평균": np.mean}
PAST = {"최대": 1, "평균": 3}  # 섞을 지난 해 값: 최대는 지난해, 평균은 지난 세 해
FIRST = 2014
SHIFTS = (-6, -3, 0, 3, 6)
HALF, FADE, HOLD = 5., 60, 5  # 다섯 해 전 날은 반만큼 배움, 최근에 빗나간 만큼은 예순 날 뒤 반으로 줄임, 무게를 누르는 세기
RECENT, NOISE = 28, 4
ENDS = (.1, .9)  # 열에 여덟이 드는 범위
MONTHS = 9


def actual(store):
    """하루 최대 · 평균. 24시간이 다 있는 날만."""
    past = pd.concat([train.detect.to_series(train.detect.read_any(p)) for p in train.history("kpx")])
    x = collected.with_history(collected.load_demand(Path(store)), past)
    by = x.dropna().groupby(x.dropna().index.normalize())
    return by.agg(["max", "mean"])[by.size() == 24].set_axis(list(KINDS), axis=1)


def temps(store):
    t = usual_days.load(store)["평균"].unstack()
    return sum(t[k].interpolate(limit=5) * v for k, v in CITIES.items()).asfreq("D").interpolate()


def calendar(days):
    h = holiday_hints.day_table(days).reindex(days)
    kind, near = h["휴일 종류"].fillna(0).to_numpy(), h["명절까지 날수"].abs().to_numpy()
    off, md = (kind > 0) | (days.dayofweek == 6), days.month * 100 + days.day
    c = [(days.dayofweek == i) & ~off for i in range(6)] + [kind == j for j in range(1, 6)]
    c += [near == 0, near == 1, (near == 2) | (near == 3), (h["이어 쉰 날수"].to_numpy() > 0) & ~off, (h["이어 쉴 날수"].to_numpy() > 0) & ~off]
    return np.column_stack(c + [(md >= 729) & (md <= 816), (md >= 801) & (md <= 807), (md >= 1229) | (md <= 102)]).astype(float)


def hints(days, cal, t):
    """t: (날, 그제 · 어제 · 오늘의 기온)."""
    felt, w, off = t @ [.1, .3, .6], 2 * np.pi * np.asarray(days.dayofyear) / 365.25, np.asarray(days.dayofweek >= 5, float)
    warm = [np.maximum(c - felt, 0) for c in (16, 8, 0)] + [np.maximum(felt - c, 0) for c in (18, 23, 27)]
    return np.column_stack([cal, *warm, t[:, 2] - felt, warm[0] * off, warm[4] * off, np.sin(w), np.cos(w), (days - pd.Timestamp("2021-01-01")).days / 365.25])


def lags(t, days):
    return np.column_stack([t.reindex(days - pd.Timedelta(days=k)).to_numpy(float) for k in (2, 1, 0)])


def warming(t):
    """해마다 따뜻해진 정도(°C)."""
    w = 2 * np.pi * np.asarray(t.index.dayofyear) / 365.25
    c = np.column_stack([np.ones(len(t)), (t.index - t.index[0]).days / 365.25, *(f(k * w) for k in (1, 2) for f in (np.sin, np.cos))])
    return np.linalg.lstsq(c, t.to_numpy(), rcond=None)[0][1]


def weathers(t, days):
    """지난 해들의 그맘때 날씨 여러 벌. t는 아는 날까지만."""
    more, out = warming(t), []
    for year in range(max(FIRST, t.index[0].year), days[0].year):
        for shift in SHIFTS:
            back = days[0].year - year
            x = lags(t, pd.DatetimeIndex([d - pd.DateOffset(years=back) + pd.Timedelta(days=shift) for d in days]))
            if not np.isnan(x).any():
                out.append(x + more * back)
    return out


def learn(x, y, weight):
    mean, sd, mid, w = np.average(x, axis=0, weights=weight), x.std(axis=0) + 1e-9, np.average(y, weights=weight), weight[:, None]
    z = (x - mean) / sd
    b = np.linalg.solve(z.T @ (z * w) + HOLD * np.eye(z.shape[1]), z.T @ ((y - mid) * weight))
    return lambda q: mid + (q - mean) / sd @ b


def paths(y, t, days, seed=0):
    """{최대 · 평균: (벌, 날)의 하루 값}. y와 t는 days보다 앞선 것만."""
    y, t = y[y.index < days[0]], t[t.index < days[0]]
    past = y.index[np.isin(y.index, t.index)]
    x, weight = hints(past, calendar(past), lags(t, past)), .5 ** ((days[0] - past).days.to_numpy() / 365.25 / HALF)
    ok, cal, sims, random = ~np.isnan(x).any(axis=1), calendar(days), weathers(t, days), np.random.default_rng(seed)
    fade = .5 ** ((days - past[-1]).days.to_numpy() / FADE)
    starts = random.integers(0, min(730, ok.sum()) - len(days), size=(len(sims), NOISE))
    out = {}
    for k in KINDS:
        real = np.log(y.loc[past[ok], k].to_numpy())
        f = learn(x[ok], real, weight[ok])
        off = real - f(x[ok])
        recent = off[-730:]
        out[k] = np.exp(np.array([f(hints(days, cal, s)) + off[-RECENT:].mean() * fade + recent[i:i + len(days)] for s, row in zip(sims, starts) for i in row]))
    return out


def before(y, days, k):
    """지난 해(들)의 같은 기간 값."""
    got = [y[k].reindex(days - pd.DateOffset(years=i)).dropna() for i in range(1, 4)]
    got = [KINDS[k](g) for g in got if len(g) > .9 * len(days)]  # 빈 날이 많은 해(2026년 2월 등)는 건너뛰고 그 앞의 해를 쓴다
    return np.mean(got[:PAST[k]]) if got else np.nan


def guess(y, t, months, known=None):
    """달마다 {최대 · 평균: 벌마다의 값}. 벌의 차례가 모든 달에서 같아, 철의 값은 달들을 벌끼리 모으면 된다(whole).

    known(날 → 최대 · 평균 · 폭)은 이미 내어 둔 예측이나 실제 값(폭 0)."""
    days = pd.DatetimeIndex(np.concatenate([pd.date_range(m.start_time, m.end_time.normalize()) for m in months]))
    known = pd.DataFrame(columns=["최대", "평균", "폭"], index=days[:0], dtype=float) if known is None else known[known.index.isin(days)]
    late, random = days[~days.isin(known.index)], np.random.default_rng(1)
    far = paths(y, t, pd.date_range(late[0], days[-1])) if len(late) else None
    n, out = len(far["최대"]) if far else 400, {m: {} for m in months}
    for k, how in KINDS.items():
        sure = known[k].to_numpy(float) * np.exp(random.normal(size=(n, len(known))) * known["폭"].to_numpy(float) / 1.645 * (1 if k == "최대" else .6))
        for m in months:
            sims, rest = sure[:, known.index.to_period("M") == m], late[late.to_period("M") == m]
            if len(rest):
                v, last = far[k][:, pd.date_range(late[0], days[-1]).isin(rest)], before(y, rest, k)
                sims = np.hstack([sims, v if np.isnan(last) else v * np.sqrt(last / np.median(how(v, axis=1)))])
            out[m][k] = how(sims, axis=1)
    return out


def whole(got, months, k):
    v = np.array([got[m][k] for m in months])
    return v.max(axis=0) if k == "최대" else np.average(v, axis=0, weights=[m.days_in_month for m in months])


def row(v, more):
    """가운데 값과 범위. 지난 달들로 잰 만큼(more) 범위를 늘린다."""
    mid = np.median(v)
    return [mid, *(mid * (q / mid) ** more for q in np.quantile(v, ENDS))]


def seasons(month):
    """month부터 MONTHS달 안에 끝나는 겨울과 여름. 이미 시작한 철은 지난 달도 넣는다."""
    out = []
    for y in (month.year - 1, month.year):
        for name, a, b in ((f"{y}년 여름", f"{y}-06", f"{y}-08"), (f"{y}~{y + 1}년 겨울", f"{y}-12", f"{y + 1}-02")):
            ms = list(pd.period_range(a, b, freq="M"))
            if month <= ms[-1] < month + MONTHS:
                out.append((name, ms))
    return out


def spans(month):
    return [(f"{m}", [m]) for m in (month + i for i in range(MONTHS))] + seasons(month)


# ---------- 매일 ----------

def near(store, day):
    """이미 내어 둔 두 주 뒤까지의 예측을 하루 값으로."""
    w = week_top.latest(store, far=True)
    path = Path(store) / "forecast" / f"{day:%Y-%m-%d}.csv"
    first = pd.read_csv(path, index_col="시각", parse_dates=True)["모델"].astype(float) if path.exists() else pd.Series(dtype=float)
    hours = pd.concat([pd.DataFrame({"예측": first}), w[w.index >= day + pd.Timedelta(days=1)]]) if len(w) else pd.DataFrame({"예측": first})
    by = hours.groupby(pd.DatetimeIndex(hours.index).normalize())
    wide = by["최대 폭(%)"].first().fillna(3.) / 100 if len(w) else 0.03
    return pd.DataFrame({"최대": by["예측"].max(), "평균": by["예측"].mean(), "폭": wide})[by.size() == 24]


def forecast(store, day):
    y, t = actual(store), temps(store)
    y, t = y[y.index < day], t[t.index < day]
    known = pd.concat([y.assign(폭=0.), near(store, day)])
    known = known[~known.index.duplicated()]
    top, width, rows, parts = y["최대"].max(), pd.read_csv(WIDTH, index_col="값")["늘림"], [], spans(day.to_period("M"))
    got = guess(y, t, sorted({m for _, ms in parts for m in ms}), known)
    for name, ms in parts:
        days = pd.date_range(ms[0].start_time, ms[-1].end_time.normalize())
        for k in KINDS:
            v, last = whole(got, ms, k), y[k].reindex(days - pd.DateOffset(years=1))
            rows.append([name, f"{days[0]:%Y-%m-%d}", f"{days[-1]:%Y-%m-%d}", k, *row(v, width[k]), KINDS[k](last) if last.notna().mean() > .9 else None, (v > top).mean() * 100 if k == "최대" else None,
                         " ".join(f"{m.month}:{c * 100:.0f}" for m, c in zip(ms, np.bincount(np.argmax([got[m][k] for m in ms], axis=0), minlength=len(ms)) / len(v))) if len(ms) > 1 and k == "최대" else None])
    return pd.DataFrame(rows, columns=["기간", "첫날", "끝날", "값", "예측", "아래", "위", "지난해", "역대 최고를 넘을 확률(%)", "가장 높을 달(%)"]).round(0), y


def sheet(t, y, day):
    """질문 화면이 읽는 것."""
    s, top = pd.read_csv(WIDTH, index_col="값"), y["최대"]
    return {"만든 날": f"{day:%Y-%m-%d}", "역대": [f"{top.idxmax():%Y-%m-%d}", round(top.max())], "첫해": y.index[0].year, "기간": json.loads(t.to_json(orient="records", force_ascii=False)),
            "잰 것": json.loads(s.to_json(orient="index", force_ascii=False))}


def score(store):
    """끝난 기간을 실제와 견준다. 기간마다 그 첫날에 낸 것만."""
    y, rows = actual(store), []
    for f in sorted((Path(store) / "forecast" / "season").glob("20*.csv")):
        for _, r in pd.read_csv(f).iterrows():
            days = pd.date_range(r["첫날"], r["끝날"])
            if r["첫날"] == f.stem and days.isin(y.index).mean() > .97:
                real = KINDS[r["값"]](y.loc[days[days.isin(y.index)], r["값"]])
                rows.append({"기간": r["기간"], "값": r["값"], "예측": r["예측"], "실제": round(real), "오차율(%)": round(abs(r["예측"] / real - 1) * 100, 2),
                             "지난해라면(%)": round(abs(r["지난해"] / real - 1) * 100, 2), "범위 안": int(r["아래"] <= real <= r["위"])})
    return pd.DataFrame(rows)


def run(store, day):
    store = Path(store)
    path = store / "forecast" / "season" / f"{day:%Y-%m-%d}.csv"
    t, y = forecast(store, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    t.to_csv(path, index=False, encoding="utf-8")
    (store / "ask").mkdir(exist_ok=True)
    (store / "ask" / "season.json").write_text(json.dumps(sheet(t, y, day), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if len(s := score(store)):
        s.to_csv(store / "forecast" / "season_scores.csv", index=False, encoding="utf-8")
    print(t.to_string(index=False))


# ---------- 다시 재기 ----------

def check(store, first="2023-01", last=None):
    """달마다 그 첫날에 낸다고 치고 잰다. 두 주 앞의 예보는 쓰지 않아 실제로 낼 때보다 조금 불리하다."""
    y, t, rows = actual(store), temps(store), []
    for m in pd.period_range(first, last or (y.index[-1] + pd.Timedelta(days=1)).to_period("M") - 1, freq="M"):
        parts = [(name, ms) for name, ms in spans(m) if m <= ms[0]]
        got = guess(y, t, sorted({x for _, ms in parts for x in ms}))
        for name, ms in parts:
            days = pd.date_range(ms[0].start_time, ms[-1].end_time.normalize())
            if days.isin(y.index).mean() < .97:
                continue
            for k in KINDS:
                rows.append([name, "달" if len(ms) == 1 else "철", (ms[0] - m).n, m.year, k, KINDS[k](y[k].reindex(days).dropna()), *row(whole(got, ms, k), 1.), before(y[y.index < m.start_time], days, k)])
    d = pd.DataFrame(rows, columns=["기간", "꼴", "몇 달 뒤", "해", "값", "실제", "예측", "아래", "위", "지난 해"])
    gap = np.log(d["실제"] / d["예측"])
    d["배"] = gap / np.where(gap > 0, np.log(d["위"] / d["예측"]), np.log(d["아래"] / d["예측"]))  # 1이면 범위의 끝
    d["오차율(%)"], d["지난 해라면(%)"] = (abs(d[c] / d["실제"] - 1) * 100 for c in ("예측", "지난 해"))
    d["때"] = np.where(d["해"] <= 2024, "고른 해(2023~24년에 냄)", "그 뒤")
    months = d[d["꼴"] == "달"]
    width = months[months["해"] <= 2024].groupby("값")["배"].quantile(.8).clip(lower=1)
    d["든"] = d["배"] <= d["값"].map(width)
    print(d.groupby(["꼴", "값", "몇 달 뒤", "때"])[["오차율(%)", "지난 해라면(%)", "든"]].agg("mean").round(2).assign(수=d.groupby(["꼴", "값", "몇 달 뒤", "때"]).size()).to_string())
    m = d.groupby(["값", "꼴"])
    out = pd.DataFrame({"늘림": width.round(3).reindex(KINDS)}).join([m[c].mean().unstack().round(2).add_prefix(f"{c} ") for c in ("오차율(%)", "지난 해라면(%)")] + [(m["든"].mean() * 100).round().unstack().add_prefix("든 비율(%) ")])
    out.rename_axis("값").to_csv(WIDTH, encoding="utf-8")
    print(out.T.to_string())
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="만드는 날(기본: 오늘, KST)")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args.store)
    run(args.store, pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize())


if __name__ == "__main__":
    main()
