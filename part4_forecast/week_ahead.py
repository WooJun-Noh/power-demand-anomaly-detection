"""6단계: 내일부터 엿새 뒤까지 날마다의 수요를 예측한다. 매일 자정 뒤에 live.py 다음으로 돌린다.

오늘을 뺀 날은 전날 수요를 아직 모른다. 그래서 「며칠 뒤인가」마다 모델을 따로 학습시키고, 「어제」 힌트 자리에는
그때 알고 있는 마지막 날의 값을 넣는다. 자정에 오늘 치를 내는 것이 「하루 뒤」이므로 내일은 이틀 뒤, 엿새 뒤는 이레 뒤다.

날씨는 전날 15시에 시작한 예보를 이레 뒤까지 읽는다. 학습에는 하루 뒤 예보(analyst/history/gfs_20??.csv)를 쓴다.
며칠 뒤 예보로 학습시키면 빗나간 예보를 보고 배우게 되어 검증에서 오히려 나빴다(이레 뒤 3.54% 대 3.25%).

2026-12-30부터는 나무 모델에, 세 시간마다의 햇빛과 습도까지 배운 신경망 둘(sun_hints.py)을 섞는다. 나무의 몫은 내일 30%, 모레 40%, 그 뒤 50%다.
2026-12-31부터는 그 두 신경망이 전국 108곳의 햇빛(sun_hints.WIDE)도 본다. 전날 밤 태양광 예측이 받아 둔 것(solar_forecast/far_weather.csv)을 쓴다.
같은 날부터 이렇게 섞은 것과 닮은 날을 찾는 모델(alike.py)을 다시 반씩 섞는다. 무게는 하루 뒤를 예측하며 정한 것을 그대로 쓴다.
2027-01-03부터 전국의 햇빛은 유럽의 AI 날씨 모델(AIFS)까지 섞은 것이다(smart). 그것을 못 받은 날은 전과 같은 값을 쓴다.
전국의 햇빛을 못 받은 날에는 도시의 햇빛만으로, 습도와 햇빛도 못 받은 날에는 전처럼 나무 모델과 신경망의 평균으로 낸다.

그다음 요즘 빗나간 만큼을 고친다. 같은 신경망이 하루 뒤를 예측해 빗나간 몫(learn/수요/)의 최근 평균을 절반만 더하거나 뺀다.

2027-01-01부터는 끝으로 미리 학습된 공개 모델(pretrained.py)의 답을 10% 섞는다. 자정과 밤 9시에만 섞고, 못 받으면 섞지 않는다.
환경 변수 BIG_PYTHON에 그 모델을 깔아 둔 파이썬의 자리를 적어 준다.

낮 12시와 밤 9시가 지나면 그때까지의 오늘 수요를 넣어 다시 낸다(--again). 낮에는 자정에 받은 날씨로 내일만, 밤에는 오늘 15시에
시작한 새 예보로 엿새를 모두 낸다. 오늘 남은 시간은 고친 예측(update_today.py)으로 채운다. 낮에 모레부터는 다시 내도 나아진다고 볼 수 없었다.

data 브랜치 forecast/week/ 에 남긴다.
- <만든 날>.csv: 내일부터 엿새의 시간별 예측. 한 번 만들면 고치지 않는다
- ../weather/<만든 날>.csv: 그때 본 내일부터 엿새의 날씨 예보(fetch_gfs와 sun_hints의 칸). 기온 예상(outlook.py)이 읽는다
- again/<만든 날>_12.csv · _21.csv: 낮과 밤에 다시 낸 것. 화면은 가장 새것을 쓴다(week_top.py)
- big/<만든 날>.csv · big/<만든 날>_21.csv: 미리 학습된 모델만의 답
- scores.csv · again/scores.csv: 하루가 다 지난 예측의 채점

    python part4_forecast/week_ahead.py --store store [--date 2026-12-26]
    python part4_forecast/week_ahead.py --store store --again 12    # 또는 21
    python part4_forecast/week_ahead.py --check later.csv    # 점수와 폭을 다시 구함, 약 50분(닮은 날 모델도 석 달마다 배워 조금 불리하게 나온다)
"""

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import holiday_hints  # noqa: E402
import learn_ways  # noqa: E402
import live  # noqa: E402
import neural  # noqa: E402
import pretrained  # noqa: E402
import sun_hints  # noqa: E402
import train  # noqa: E402
import update_today  # noqa: E402
import week_top  # noqa: E402
from analyst import store as collected  # noqa: E402

DAYS = range(2, 8)
TREE = {1: 0, 2: .3, 3: .4}  # 새 방법에서 나무 모델의 몫. 가까운 날일수록 신경망이 낫다. 적지 않은 날은 절반
NEAR = .5  # 새 방법에서 닮은 날을 찾는 모델(alike.py)의 몫. 나머지를 나무와 신경망이 나눈다
CITY = "도시의 햇빛만"
BIG, BIG_LONG = .1, 2048  # 미리 학습된 모델의 몫과 그 모델이 보는 지난 시간
BIG_HINTS = ["예보 기온", "예보 하루 평균 기온", "예보 일사", "햇빛 이은", "이슬점", "많은 곳 이은", "공휴일", "휴일 종류", "이어 쉰 날수", "이어 쉴 날수", "명절까지 날수", "휴가철", "요일"]
AGAIN = {12: range(1, 2), 21: range(1, 7)}  # 다시 내는 때 → 내일부터 며칠 치를 내나
WAYS = {"새 방법": learn_ways.WIDE_NETS, CITY: learn_ways.SUN_NETS, "전 방법": ["신경망"]}  # 나무와 섞는 신경망
FIXED_BY = {"새 방법": learn_ways.WIDE_LAST, CITY: learn_ways.SUN_LAST, "전 방법": learn_ways.NET_LAST}  # 방법 → 무엇의 요즘 오차로 고치나


def make_table(x: pd.Series, own: pd.DataFrame, near: pd.DataFrame, ahead: int) -> pd.DataFrame:
    """ahead일 뒤를 예측하는 표. own은 예측할 날의 예보(ahead일 뒤 예보), near는 지난날의 하루 뒤 예보."""
    t = train.make_table(x, None, own, drop=False)
    day = t.index.normalize()
    on = lambda daily: daily.reindex(day).to_numpy()  # noqa: E731
    mean, temp, temp_near = x.resample("D").mean(), own.filter(like="기온_").mean(axis=1), near.filter(like="기온_").mean(axis=1)
    # 「어제」 자리에는 아는 마지막 날을 넣는다. 지난주 같은 요일은 이레 뒤를 예측할 때도 이미 안다
    t["어제 같은 시각"] = x.shift(24 * ahead)
    t["어제 공휴일"] = t["공휴일"].shift(24 * ahead)
    t["어제 평균"] = on(mean.shift(ahead))
    t["어제 평균 - 그 일주일 전"] = on(mean.shift(ahead) - mean.shift(ahead + 7))
    t["어제 예보 기온"] = on(temp_near.shift(ahead))
    t["예보 기온 - 지난주 예보"] = on(temp - temp_near.shift(7))
    t["예보 일사 - 지난주 예보"] = on(own["일사_09_15"] - near["일사_09_15"].shift(7))
    t["연중 며칠째"] = t.index.dayofyear
    t = holiday_hints.add(t, x, ahead)
    if set(sun_hints.COLUMNS) <= set(own):
        t = t.join(sun_hints.hints(t.index, own, x, near, ahead))
    if set(sun_hints.WIDE_COLUMNS) <= set(own):
        t = t.join(sun_hints.wide_hints(t.index, own, near, ahead))
    return t


def shares(way: str, ahead: int) -> dict:
    """ahead일 뒤를 낼 때 섞는 모델마다의 몫."""
    tree = .5 if way == "전 방법" else TREE.get(ahead, .5)
    near = NEAR if way == "새 방법" else 0
    return {"나무": tree * (1 - near)} | {net: (1 - tree) * (1 - near) / len(WAYS[way]) for net in WAYS[way]} | ({learn_ways.ALIKE: near} if near else {})


def mix(jobs: list, ways: list, days: list) -> list:
    """jobs의 (배울 표, 예측할 표)마다 그 방법과 며칠 뒤인지에 맞게 모델들을 섞은 예측."""
    parts = [(k, kind, share) for k, (way, a) in enumerate(zip(ways, days)) for kind, share in shares(way, a).items() if share]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(learn_ways._demand_part, [(kind, *jobs[k]) for k, kind, _ in parts]))
    return [sum(g * share for (n, _, share), g in zip(parts, got) if n == k) for k in range(len(jobs))]


def big_frame(x: pd.Series, tables: list, day: pd.Timestamp) -> pd.DataFrame:
    """미리 학습된 모델에 보여 줄 표: 시각마다의 수요(day부터는 빈 칸)와 BIG_HINTS. tables는 며칠 뒤마다의 표이고, 저마다 마지막 날이 예측할 날이다."""
    hints = pd.concat([tables[0][day - pd.Timedelta(hours=BIG_LONG):], *(t.iloc[-24:] for t in tables[1:])])[BIG_HINTS]
    return hints.astype(float).assign(수요=x[x.index < day].reindex(hints.index))


def ask_big(path: Path):
    """미리 학습된 모델에게 묻고 답을 path에 남기는 함수. 그 모델을 깔아 둔 파이썬이 없으면 None."""
    python = os.environ.get("BIG_PYTHON")
    return (lambda frame: pretrained.outside(python, frame, "수요", path)) if python else None


def smart(gfs: pd.DataFrame, weather: dict) -> tuple:
    """전국의 햇빛 칸을 AI 예보까지 섞은 값으로 바꾼 (gfs, weather). AI 예보를 하나도 못 받았으면 그 칸만 뺀 것, 어느 날만 없으면 그날은 그대로."""
    names = dict(zip(sun_hints.SMART_COLUMNS, sun_hints.WIDE_COLUMNS))
    has = {a: all(pd.notna(w.get(c)) for c in names) for a, w in weather.items()}
    use = set(names) <= set(gfs) and any(has.values())
    past = gfs.drop(columns=[c for c in names if c in gfs])
    if use:
        past = past.assign(**{c: gfs[n].fillna(gfs[c]) for n, c in names.items()})
    return past, {a: {k: v for k, v in w.items() if k not in names} | ({c: w[n] for n, c in names.items()} if use and has[a] else {}) for a, w in weather.items()}


def predict(x: pd.Series, gfs: pd.DataFrame, weather: dict, day: pd.Timestamp, more: dict | None = None, ask=None) -> tuple:
    """(day의 자정에 본 다음 날부터 엿새의 예측, 쓴 방법). weather는 며칠 뒤마다의 예보, more는 방법마다의 요즘 빗나간 비율(learn_ways.level).

    ask는 big_frame()의 표를 받아 미리 학습된 모델의 답을 주는 함수. 없거나 답이 없으면 섞지 않는다."""
    x = live.fill_gaps(x[:day - pd.Timedelta(hours=1)].asfreq("h"))
    gfs, weather = smart(gfs, weather)
    jobs, tables = [], []
    for a in weather:
        target = day + pd.Timedelta(days=a - 1)
        longer = x.reindex(pd.date_range(x.index[0], target + pd.Timedelta(hours=23), freq="h"))
        own = pd.concat([gfs[:day], pd.DataFrame(weather[a], index=[target])]).asfreq("D")
        table = make_table(longer, own, gfs.reindex(own.index), a)
        rows = table[target:]
        base = [c for c in table if c not in sun_hints.HINTS + sun_hints.WIDE]
        missing = [c for c in base if c != "수요" and rows[c].isna().any()]
        if missing:
            raise SystemExit(f"{target:%Y-%m-%d} 예측 못 함 — 빈 힌트: {', '.join(missing)}")
        tables.append(table)
        jobs.append((table[:day - pd.Timedelta(hours=1)].dropna(subset=base), rows))
    full = lambda hints: all(set(hints) <= set(rows) and rows[hints].notna().all(axis=None) for _, rows in jobs)  # noqa: E731
    way = "전 방법" if not full(sun_hints.HINTS) else "새 방법" if full(sun_hints.WIDE) else CITY  # 예보를 하루라도 못 받았으면 그것 없이 낸다
    out = pd.concat(mix(jobs, [way] * len(jobs), list(weather)))
    out = out * (1 + (more or {}).get(way, 0))
    big = ask(big_frame(x, tables, day)) if ask and set(BIG_HINTS) <= set(tables[0]) else None
    if big is not None:
        out, way = (1 - BIG) * out + BIG * big.reindex(out.index).fillna(out), way + " · 큰 모델 있음"
    return pd.DataFrame({"모델": out.round(0).astype(int)}), way


def level(store: Path, day: pd.Timestamp, x: pd.Series) -> dict:
    """방법마다의 요즘 빗나간 비율."""
    errors = learn_ways.demand_errors(store / "learn" / "수요", day, x)
    return {way: learn_ways.level(errors[last]) for way, last in FIXED_BY.items()}


def saved_sun(store: Path, first: pd.Timestamp) -> pd.DataFrame:
    """전날 밤 태양광 예측이 받아 둔 first부터의 전국 햇빛. 그 밤에 받은 것이 아니면 빈 표."""
    file = store / "solar_forecast" / "far_weather.csv"
    t = pd.read_csv(file, index_col="날짜", parse_dates=True) if file.exists() else pd.DataFrame()
    return t[sun_hints.WIDE_COLUMNS + [c for c in sun_hints.SMART_COLUMNS if c in t]] if len(t) and t.index[0] == first else pd.DataFrame()


def fresh_sun(run: pd.Timestamp, days) -> dict:
    """run일에 시작한 예보로 본 며칠 뒤마다의 전국 햇빛. 하나라도 못 받으면 빈 것."""
    import eccodes

    import solar
    fit, line = solar.load_fit(), lambda columns, v: dict(zip(columns, v[:len(solar.SUNS) - 1].ravel().round(3)))  # noqa: E731
    out = {}
    try:
        for a in days:
            three = solar.three(run, a, fit)
            out[a] = line(sun_hints.WIDE_COLUMNS, solar.narrow(*three, fit))
            try:
                out[a] |= line(sun_hints.SMART_COLUMNS, solar.narrow(*three, fit, solar.smart(run, 24 * (a - 1))))
            except (OSError, StopIteration, IndexError, ValueError, RuntimeError, eccodes.CodesInternalError) as e:
                print(f"{a}일 뒤 AI 예보 없이 만듦: {e!r}", file=sys.stderr)
        return out
    except (OSError, StopIteration, IndexError, ValueError, KeyError, RuntimeError, eccodes.CodesInternalError) as e:
        print(f"전국의 햇빛 예보를 아직 못 받음: {e!r}", file=sys.stderr)
        return {}


def fill_today(guess: pd.Series, real: pd.Series, yesterday: pd.Series | None = None) -> pd.Series:
    """오늘 24시간: 지난 시각은 실제, 남은 시각은 자정 예측을 지금까지 빗나간 만큼 고친 것. 못 고치면 빈 것."""
    rest = update_today.update(guess, real, update_today.load(), yesterday)
    return real.reindex(guess.index).combine_first(rest["예측"]) if len(rest) else pd.Series(dtype=float)


def again(store: Path, day: pd.Timestamp, hour: int, recent: pd.Series) -> str:
    """day의 hour시까지 본 수요로 내일부터를 다시 예측해 남긴다. 아직 낼 수 없으면 까닭을 돌려준다."""
    folder = store / "forecast"
    path = folder / "week" / "again" / f"{day:%Y-%m-%d}_{hour}.csv"
    if path.exists():
        return f"이미 있음: {path.name}"
    if recent.dropna().index[-1] < day + pd.Timedelta(hours=hour - 1):
        return f"{hour - 1}시 수요가 아직 없음"
    read = lambda d: pd.read_csv(folder / f"{d:%Y-%m-%d}.csv", index_col="시각", parse_dates=True)["모델"].astype(float) if (folder / f"{d:%Y-%m-%d}.csv").exists() else None  # noqa: E731
    guess, saved = read(day), folder / "weather" / f"{day:%Y-%m-%d}.csv"
    if guess is None or not saved.exists():
        return "자정 예측이 없음"
    today = fill_today(guess, recent, read(day - pd.Timedelta(days=1)))
    if today.isna().any() or len(today) < 24:
        return "오늘 수요를 채우지 못함"
    if hour >= 21:
        import fetch_gfs
        weather = fetch_gfs.later(day, AGAIN[hour])
        for a, row in sun_hints.later(day, AGAIN[hour]).items():
            weather[a].update(row)
        for a, row in fresh_sun(day, AGAIN[hour]).items():
            weather[a].update(row)
    else:
        rows = pd.read_csv(saved, index_col="날짜", parse_dates=True)
        weather = {a: rows.loc[day + pd.Timedelta(days=a)].dropna().to_dict() for a in AGAIN[hour]}
    x, gfs = live.known(recent, folder / "gfs.csv")
    x = pd.concat([x[:day - pd.Timedelta(hours=1)], today])
    tomorrow = day + pd.Timedelta(days=1)
    more = level(store, tomorrow, x)
    week, way = predict(x, gfs[:day], weather, tomorrow, more, ask_big(folder / "week" / "big" / path.name) if hour >= 21 else None)
    path.parent.mkdir(parents=True, exist_ok=True)
    week.to_csv(path, index_label="시각", encoding="utf-8-sig")
    return f"다시 예측함: {path.name} · {way} · 요즘 빗나간 만큼 {more.get(way.split(' · ')[0], 0):+.2%}"


def score(folder: Path, actual: pd.Series) -> pd.DataFrame:
    """24시간이 다 찬 날마다, 며칠 전에 낸 예측이 얼마나 빗나갔나."""
    rows = []
    for path in sorted(folder.glob("20*.csv")):
        week = week_top.load(path)
        for d, top in week_top.top_days(week).iterrows():
            guess = week.loc[f"{d:%Y-%m-%d}", "예측"]
            real = actual.reindex(guess.index)
            if real.isna().any():
                continue
            rows.append({"날짜": f"{d:%Y-%m-%d}", "만든 날": path.stem.replace("_", " ") + ("시" if "_" in path.stem else ""), "오차율(%)": round(((guess - real).abs() / real).mean() * 100, 2),
                         "최대 오차율(%)": round(abs(top["최대"] / real.max() - 1) * 100, 2), "최대가 범위 안": int(top["아래"] <= real.max() <= top["위"])})
    return pd.DataFrame(rows)


def check(path) -> None:
    """지난 며칠 뒤 예보(날짜 · 며칠 뒤 · fetch_gfs와 sun_hints의 칸, 전국의 햇빛까지)로 방법들의 점수를 내고 폭을 week_top.FILE에 쓴다."""
    x = pd.concat([train.detect.to_series(train.detect.read_any(p)) for p in train.history("kpx")]).asfreq("h")
    near = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in train.history("gfs")]).asfreq("D").join(sun_hints.load()).join(sun_hints.load_wide())
    later = pd.read_csv(path, index_col="날짜", parse_dates=True).sort_index()
    spans = {"검증 2024-01 ~ 2025-10": neural.EDGES[:-1], "2026-01-01 ~ 08-28": ["2026-01-01", "2026-04-01", "2026-07-01", "2026-08-29"]}
    # 요즘 빗나간 만큼: 같은 신경망으로 하루 뒤를 예측해 그날까지 빗나간 몫
    one = pd.concat([sun_hints.walk(edges) for edges in spans.values()])
    day = one.index.normalize()
    missed = (one["실제"].groupby(day).sum(min_count=24) / one["신경망"].groupby(day).sum() - 1).dropna().to_frame("하루")
    jobs, ways, tags = [], [], []
    for a in DAYS:
        known = make_table(x, near, near, a).dropna()
        new = make_table(x, later[later["며칠 뒤"] == a].drop(columns="며칠 뒤").asfreq("D"), near, a).dropna()
        for span, edges in spans.items():
            for start, end in zip(edges, edges[1:]):
                for way in WAYS:
                    jobs.append((known[(known.index >= "2022-01-01") & (known.index < start)], new[(new.index >= start) & (new.index < end)]))
                    ways.append(way)
                    tags.append((span, a, way))
    rows = []
    for (span, a, way), p, (_, new) in zip(tags, mix(jobs, ways, [a for _, a, _ in tags]), jobs):
        made = p.index.normalize() - pd.Timedelta(days=a - 1)
        if way != "전 방법":
            p = p * made.map({d: 1 + learn_ways.level(missed[missed.index < d].tail(60)) for d in made.unique()})
        rows.append(pd.DataFrame({"기간": span, "며칠 뒤": a, "방법": way, "만든 날": made, "예측": p, "실제": new["수요"]}))
    d = pd.concat(rows)
    d["오차율(%)"], d["오차(MW)"] = (d["예측"] / d["실제"] - 1).abs() * 100, (d["예측"] - d["실제"]).abs()
    print(d.groupby(["기간", "며칠 뒤", "방법"])[["오차율(%)", "오차(MW)"]].mean().unstack().round(2).to_string())
    for span, g in d.groupby("기간"):  # 같은 날 만든 엿새는 함께 빗나가므로 만든 날마다 평균해 견준다
        t = g.pivot_table(index="만든 날", columns="방법", values="오차(MW)")
        gain = (t[CITY] - t["새 방법"]).dropna()
        low, high = train.gain_range(gain.to_numpy())
        print(f"{span}: 새 방법이 「{CITY}」보다 평균 {gain.mean():.0f}MW 작음(만든 날 {len(gain)}일, 95% {low:.0f} ~ {high:.0f}MW)")
    d = d[d["방법"] == "새 방법"]
    top = d.groupby(["기간", "며칠 뒤", d.index.normalize().rename("날짜")])[["예측", "실제"]].max()
    top["최대 폭(%)"] = (top["실제"] / top["예측"] - 1).abs() * 100
    valid, other = (top.loc[span] for span in spans)
    width = valid.groupby("며칠 뒤")["최대 폭(%)"].quantile(0.9)
    inside = other["최대 폭(%)"] <= width.reindex(other.index.get_level_values("며칠 뒤")).to_numpy()
    print(f"확인 기간(2026-01 ~ 08, 여러 번 봄)에 그날 최대가 범위에 든 비율 {inside.mean():.1%}")
    score = d[d["기간"] == list(spans)[0]].groupby("며칠 뒤")["오차율(%)"].mean()
    pd.DataFrame({"오차율(%)": score, "최대 폭(%)": width}).round(2).to_csv(week_top.FILE, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--again", type=int, choices=list(AGAIN), help="오늘 이 시각까지의 수요로 내일부터를 다시 예측한다")
    ap.add_argument("--check", help="지난 며칠 뒤 예보를 모은 CSV로 점수를 다시 잰다")
    args = ap.parse_args()
    if args.check:
        return check(args.check)
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    folder = args.store / "forecast" / "week"
    folder.mkdir(parents=True, exist_ok=True)
    recent = collected.load_demand(args.store)
    if args.again:
        return print(again(args.store, day, args.again, recent))
    path, seen = folder / f"{day:%Y-%m-%d}.csv", args.store / "forecast" / "weather" / f"{day:%Y-%m-%d}.csv"
    if not path.exists() or not seen.exists():
        import fetch_gfs  # 예보를 받을 때만 eccodes가 필요하다
        weather = fetch_gfs.later(day - pd.Timedelta(days=1), DAYS)
        for a, row in sun_hints.later(day - pd.Timedelta(days=1), DAYS).items():
            weather[a].update(row)
        wide = saved_sun(args.store, day + pd.Timedelta(days=1))
        for a in DAYS:
            if (d := day + pd.Timedelta(days=a - 1)) in wide.index:
                weather[a].update(wide.loc[d])
        seen.parent.mkdir(exist_ok=True)
        pd.DataFrame(weather.values(), index=[day + pd.Timedelta(days=a - 1) for a in weather]).to_csv(seen, index_label="날짜", encoding="utf-8")
    if not path.exists():
        x, gfs = live.known(recent, args.store / "forecast" / "gfs.csv")
        more = level(args.store, day, x)
        week, way = predict(x, gfs, weather, day, more, ask_big(folder / "big" / path.name))
        week.to_csv(path, index_label="시각", encoding="utf-8-sig")
        print(f"예측함: {path.name} · {way} · 요즘 빗나간 만큼 {more.get(way.split(' · ')[0], 0):+.2%}")
    s = score(folder, recent)
    if len(s):
        s.to_csv(folder / "scores.csv", index=False, encoding="utf-8-sig")
    if (folder / "again").exists() and len(new := score(folder / "again", recent)):
        new.to_csv(folder / "again" / "scores.csv", index=False, encoding="utf-8-sig")
    print(s.tail(12).to_string(index=False) if len(s) else "채점할 날이 아직 없음")


if __name__ == "__main__":
    main()
