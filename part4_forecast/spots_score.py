"""지점 97곳의 기온(하루 · 아침 · 세 시간마다)과 비 예상이 얼마나 맞았는지 날마다 채점한다. 예상은 spots_ahead.py(평균기온)와 spots_sky.py(최저 · 최고기온, 비가 올 확률)가 낸 것을 고치지 않고 읽는다.

아무것도 배우지 않고 짐작한 것과 나란히 적는다. 기온은 「만든 날의 전날 값 그대로」와 「그맘때 값」, 비는 「그맘때 비가 오던 비율을 그대로 말하기」다.
data 브랜치 forecast/spots_scores.csv에 며칠 뒤 · 값마다 하루 한 줄, 답과 화면이 읽는 최근 30일은 ask/spots_score.json에 남긴다.

    python part4_forecast/spots_score.py --store store
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import rain_hours  # noqa: E402
import spots_far  # noqa: E402
import spots_map as maps  # noqa: E402
import spots_sky as sky  # noqa: E402

SCORES, SHEET, RECENT, ENOUGH = "forecast/spots_scores.csv", "ask/spots_score.json", 30, 50
HOURLY, TEMPS = "비 세 시간", "기온 세 시간"
QUIET = (HOURLY, TEMPS, sky.MORNING)  # 채점표에만 두고 화면의 성적에는 넣지 않는다
WARM = {"평균": None, "최저": "최저폭", "최고": "최고폭"}  # 값 → 함께 말한 폭이 든 칸


def made_on(store, stem):
    """그날 만든 예상. (날짜, 지점) 줄에 평균 · 최저 · 최고 · 폭 · 비."""
    parts = []
    if (f := store / "forecast" / "sky" / f"{stem}.csv").exists():
        t = pd.read_csv(f, index_col=["날짜", "지점"], parse_dates=["날짜"])
        parts.append(t[[c for c in ("최저", "최고", "최저폭", "최고폭", "비") if c in t]])
    if (f := store / "forecast" / "spots" / f"{stem}.csv").exists():
        parts.append(pd.read_csv(f, index_col="날짜", parse_dates=True).stack().rename_axis(["날짜", "지점"]).rename("평균").to_frame())
    return pd.concat(parts, axis=1) if parts else pd.DataFrame()


def usual(actual, key, made, days):
    """만든 날 전까지의 자료로 낸 그맘때 값(날짜 × 지점)."""
    y = actual[key]
    return pd.DataFrame(spots_far.usual(actual, key, y.index < made, days), index=days, columns=y.columns)


def hourly(store, stem, actual, made, days):
    """세 시간마다의 비 확률(rain_hours.py). 하루 여덟 칸을 모아 한 줄로 적는다."""
    f = store / "forecast" / "sky" / f"{stem}.csv"
    if not f.exists() or (t := pd.read_csv(f, index_col=["날짜", "지점"], parse_dates=["날짜"])).columns.intersection(rain_hours.KEYS).empty:
        return []
    out, said, then = [], {k: t[k].unstack() for k in rain_hours.KEYS}, {k: usual(actual, k, made, days) for k in rain_hours.KEYS}
    for d in days:
        g = pd.DataFrame({(k, n): x.loc[d] for k in rain_hours.KEYS for n, x in (("말", said[k]), ("실제", actual[k]), ("그맘때", then[k]))}).stack(level=0, future_stack=True).dropna()
        if len(g) < ENOUGH * len(rain_hours.KEYS):
            continue
        v, y, yes = g["말"] / 100, g["실제"], g["말"] >= 50
        out.append({"날짜": f"{d:%Y-%m-%d}", "며칠 뒤": (d - made).days, "값": HOURLY, "지점 수": len(g) // len(rain_hours.KEYS), "빗나감": ((v - y) ** 2).mean(), "그맘때라면": ((g["그맘때"].clip(0, 1) - y) ** 2).mean(),
                    "온 곳": y.sum(), "온다고 한 곳": yes.sum(), "그 가운데 온 곳": y[yes].sum(), "맞힌 비율": (yes == (y > 0)).mean() * 100})
    return out


def clock(store, stem, actual, made, days):
    """세 시간마다의 기온과 아침 최저(day_temps.py). 기온은 하루 여덟 칸을 모아 한 줄로 적는다."""
    f = store / "forecast" / "sky" / f"{stem}.csv"
    if not f.exists() or sky.MORNING not in (t := pd.read_csv(f, index_col=["날짜", "지점"], parse_dates=["날짜"])):
        return []
    out = []
    for name, keys in ((TEMPS, sky.CLOCK), (sky.MORNING, [sky.MORNING])):
        then = {k: usual(actual, k, made, days) for k in keys}
        for d in days:
            g = pd.concat([pd.DataFrame({"말": t.loc[d, k], "실제": actual[k].loc[d], "그맘때": then[k].loc[d], "폭": t.loc[d].get(k + "폭")}) for k in keys])
            g = g.dropna(subset=["말", "실제"])
            if len(g) < ENOUGH * len(keys):
                continue
            e = g["말"] - g["실제"]
            row = {"날짜": f"{d:%Y-%m-%d}", "며칠 뒤": (d - made).days, "값": name, "지점 수": len(g) // len(keys), "빗나감": e.abs().mean(), "치우침": e.mean(), "그맘때라면": (g["그맘때"] - g["실제"]).abs().mean(), "2도 안": (e.abs() <= 2).mean() * 100}
            out.append(row | ({"범위 안": (e.abs() <= g["폭"]).mean() * 100} if g["폭"].notna().all() else {}))
    return out


def score(store, actual):
    rows, real = [], {k: actual[{"평균": maps.MEAN}.get(k, k)] for k in (*WARM, "비")}
    last = real["평균"].dropna(how="all").index.max()
    for stem in sorted({f.stem for k in ("sky", "spots") for f in (store / "forecast" / k).glob("20*.csv")}):
        made = pd.Timestamp(stem)
        if made > last or (p := made_on(store, stem)).empty:
            continue
        days = pd.DatetimeIndex(sorted(d for d in p.index.get_level_values(0).unique() if d <= last))
        rows += hourly(store, stem, actual, made, days) + clock(store, stem, actual, made, days)
        for k in [c for c in real if c in p]:
            then = usual(actual, {"평균": maps.MEAN}.get(k, k), made, days)
            said, was = p[k].unstack(), real[k]
            before = was[was.index < made].tail(1).squeeze()
            for d in days:
                v, r = said.loc[d].dropna(), was.loc[d].dropna()
                at = v.index.intersection(r.index)
                if len(at) < ENOUGH:
                    continue
                v, r, c = v[at], r[at], then.loc[d, at]
                row = {"날짜": f"{d:%Y-%m-%d}", "며칠 뒤": (d - made).days, "값": k, "지점 수": len(at)}
                if k == "비":
                    yes, c = v >= 50, c.clip(0, 1)
                    row |= {"빗나감": ((v / 100 - r) ** 2).mean(), "그맘때라면": ((c - r) ** 2).mean(), "온 곳": r.sum(), "온다고 한 곳": yes.sum(), "그 가운데 온 곳": r[yes].sum(), "맞힌 비율": (yes == (r > 0)).mean() * 100}
                else:
                    e = (v - r).abs()
                    row |= {"빗나감": e.mean(), "치우침": (v - r).mean(), "그맘때라면": (c - r).abs().mean(), "전날 그대로라면": (before[at] - r).abs().mean(), "2도 안": (e <= 2).mean() * 100}
                    if WARM[k] in p:
                        row["범위 안"] = (e <= p[WARM[k]].unstack().loc[d, at]).mean() * 100
                rows.append(row)
    return pd.DataFrame(rows)


def sheet(s):
    """최근 30일의 하루 뒤 · 사흘 뒤 · 엿새 뒤 성적과 날마다의 하루 뒤 성적."""
    one = lambda v, n=1: None if pd.isna(v) else round(float(v), n)  # noqa: E731
    s = s[~s["값"].isin(QUIET) & (s["날짜"] > f"{pd.Timestamp(s['날짜'].max()) - pd.Timedelta(days=RECENT):%Y-%m-%d}")]
    out = {"처음": s["날짜"].min(), "끝": s["날짜"].max(), "값": {}, "날": []}
    for (k, a), g in s[s["며칠 뒤"].isin([1, 3, 5])].groupby(["값", "며칠 뒤"]):
        w = g["지점 수"]
        mean = lambda c: one(np.average(g[c], weights=w), 3 if k == "비" else 1) if c in g and g[c].notna().all() else None  # noqa: E731
        row = {"날 수": len(g), "빗나감": mean("빗나감"), "그맘때라면": mean("그맘때라면")}
        if k == "비":
            row |= {"맞힌 비율": one(np.average(g["맞힌 비율"], weights=w), 0), "한쪽만 말했다면": one(max(v := g["온 곳"].sum() / w.sum(), 1 - v) * 100, 0), **{c: int(g[c].sum()) for c in ("온 곳", "온다고 한 곳", "그 가운데 온 곳")}}
        else:
            row |= {"전날 그대로라면": mean("전날 그대로라면"), "2도 안": mean("2도 안"), "범위 안": mean("범위 안")}
        out["값"].setdefault(k, {})[str(a)] = row
    near = s[s["며칠 뒤"] == 1].pivot(index="날짜", columns="값")
    for d in near.index[-14:]:
        get = lambda c, k: one(near.loc[d].get((c, k), np.nan))  # noqa: E731
        out["날"].append([d, *(get("빗나감", k) for k in WARM), get("맞힌 비율", "비")])
    return out


def run(store):
    store = Path(store)
    s = score(store, maps.real(store))
    if s.empty:
        return print("채점할 것이 없음")
    path = store / SCORES
    if path.exists():
        s = pd.concat([pd.read_csv(path), s.round(4)]).drop_duplicates(["날짜", "며칠 뒤", "값"], keep="last")
    s = s.sort_values(["날짜", "며칠 뒤", "값"]).round(3)
    s.to_csv(path, index=False, encoding="utf-8")
    (store / SHEET).write_text(json.dumps(sheet(s), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"기온과 비 채점: {len(s)}줄, {s['날짜'].min()} ~ {s['날짜'].max()}")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--store", required=True)
    run(a.parse_args().store)
