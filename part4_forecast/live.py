"""매일 자정이 지나면 그날 24시간의 수요를 예측해 남기고, 지난 예측을 실제 값으로 채점한다.

쓰는 값은 전날까지의 수요와 전날 15시에 시작한 예보뿐이다. 자정 뒤 몇 시에 돌아도 예측은 같다.
날마다 새 자료까지 넣어 처음부터 다시 학습하고, 어느 방법으로 학습할지는 learn.py가 지난 점수로 고른다.
data 브랜치의 forecast/ 에 남긴다.
- <날짜>.csv: 시간별 예측과 열에 아홉이 들어올 범위(error_range.py). 한 번 만들면 고치지 않는다
- gfs.csv · gfs_more.csv: 그동안 받은 예보. 뒤엣것은 습도와 세 시간마다의 햇빛(sun_hints.py)
- scores.csv · README.md: 채점표. 전력거래소가 낸 예측수요(육지 + 제주)도 나란히 잰다

    python part4_forecast/live.py --store store [--date 2026-12-25]
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import error_range  # noqa: E402
import holiday_hints  # noqa: E402
import learn  # noqa: E402
import learn_ways  # noqa: E402
import sun_hints  # noqa: E402
import train  # noqa: E402
from analyst import store as collected  # noqa: E402

FIRST_YEAR = 2022  # 3단계 모의고사(more_years.py)에서 고른 값
MIN_HOURS = 12     # 하루에 이만큼은 실제 값이 있어야 나머지를 메운다
MIN_SCORED = 20    # 채점하려면 실제 값이 이만큼 있어야 한다


def fill_gaps(x: pd.Series) -> pd.Series:
    """빠진 시간을 다른 날 같은 시각 값에 그날의 크기 비율을 곱해 메운다. 힌트에만 쓰고 채점에는 안 쓴다.
    일주일 전 → 하루 · 이틀 전 → (x 안에 이미 있는) 일주일 뒤 → 1~4일 뒤 순으로 찾는다."""
    x = x.copy()
    for day in x.index.normalize().unique():
        idx = pd.date_range(day, periods=24, freq="h")
        for back in (7, 1, 2, -7, -1, -2, -3, -4):
            now = x.reindex(idx)
            if now.notna().all() or now.notna().sum() < MIN_HOURS:
                break
            old = x.reindex(idx - pd.Timedelta(days=back)).set_axis(idx)
            both = now.notna() & old.notna()
            if both.sum() >= MIN_HOURS:
                x.loc[idx] = now.fillna(old * now[both].sum() / old[both].sum())
    return x


def known(recent: pd.Series, new_gfs: Path) -> tuple:
    """학습에 쓸 지난 자료 전부: 연간 파일에 쌓인 것을 이은 (수요, 하루 뒤 예보)."""
    years = [p for p in train.history("gfs") if int(p.stem[-4:]) >= FIRST_YEAR]
    gfs = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in years + [new_gfs]])
    gfs = gfs[~gfs.index.duplicated(keep="last")].sort_index()  # 연말에는 연간 파일과 그동안 받은 것이 겹친다
    past = pd.concat([train.detect.to_series(train.detect.read_any(p)) for p in train.history("kpx")])
    more = sun_hints.load(Path(new_gfs).with_name("gfs_more.csv"))
    wide = sun_hints.load_wide(Path(new_gfs).parents[1] / "solar_forecast" / "weather.csv")
    return collected.with_history(recent, past[f"{FIRST_YEAR}":]), gfs.asfreq("D").join(more).join(wide)


def rows(x: pd.Series, gfs: pd.DataFrame, day: pd.Timestamp) -> tuple:
    """(배울 지난 시각들, 예측할 day의 24시각). x에서 day 뒤의 값은 버리고 시작한다."""
    x = fill_gaps(x[:day - pd.Timedelta(hours=1)].asfreq("h"))
    x = x.reindex(pd.date_range(x.index[0], day + pd.Timedelta(hours=23), freq="h"))
    table = train.make_table(x, None, gfs, drop=False)
    table["연중 며칠째"] = table.index.dayofyear
    table = holiday_hints.add(table, x)
    base = list(table)
    if set(sun_hints.COLUMNS) <= set(gfs):
        more = sun_hints.hints(table.index, gfs, x)
        if more[day:].notna().all(axis=None):  # 오늘 것을 못 받았으면 이 힌트를 쓰는 방법을 뺀다
            table = table.join(more)
            if set(sun_hints.WIDE_COLUMNS) <= set(gfs):
                wide = sun_hints.wide_hints(table.index, gfs)
                if wide[day:].notna().all(axis=None):
                    table = table.join(wide)
                    if set(sun_hints.SMART_COLUMNS) <= set(gfs):
                        table = table.join(sun_hints.smart_hints(table.index, gfs))
    today = table.loc[day:]
    missing = [c for c in today.columns if c != "수요" and today[c].isna().any()]
    if missing:
        raise SystemExit(f"{day:%Y-%m-%d} 예측 못 함 — 빈 힌트: {', '.join(missing)}")
    return table[:day - pd.Timedelta(hours=1)].dropna(subset=base), today


def predict(past: pd.DataFrame, today: pd.DataFrame, way: str = learn_ways.DEMAND[0], errors=None) -> pd.DataFrame:
    """rows()의 결과로 낸 24시간 예측과 범위. way는 지금 쓰는 방법(learn.py가 고른다)."""
    model = learn_ways.demand(past, today, [way], errors)[way]
    width = error_range.spread_days(today, error_range.load(), error_range.load_days())
    return pd.DataFrame({"모델": model, "지난주 같은 시각": today["지난주 같은 시각"],
                         "범위 아래": model * (1 - width), "범위 위": model * (1 + width)}).round(0).astype(int)


def score(out: Path, actual: pd.Series, official: pd.Series) -> pd.DataFrame:
    """하루가 다 지난 예측을 채점한다(평균 절대 오차 MW)."""
    rows = []
    for path in sorted(out.glob("20*.csv")):
        p = pd.read_csv(path, index_col="시각", parse_dates=True)
        real = actual.reindex(p.index)
        if real.notna().sum() < MIN_SCORED or p.index[-1] > actual.last_valid_index():
            continue
        p["전력거래소 예측"] = official.reindex(p.index)
        row = {"날짜": path.stem, "채점한 시간": int(real.notna().sum())}
        row.update({c: p[c].sub(real).abs().mean() for c in ("모델", "지난주 같은 시각", "전력거래소 예측")})
        row["모델 오차율(%)"] = (p["모델"].sub(real).abs() / real).mean() * 100
        if "범위 아래" in p:  # 2026-12-26까지의 파일에는 범위가 없다
            row["범위 안(%)"] = real.dropna().between(p["범위 아래"].reindex(real.dropna().index),
                                                   p["범위 위"].reindex(real.dropna().index)).mean() * 100
        row["만든 시각"] = p["만든 시각"].iloc[0]
        rows.append(row)
    return pd.DataFrame(rows)


def write_scores(out: Path, s: pd.DataFrame) -> None:
    lines = ["# 내일 수요 예측 채점표", "", "평균 절대 오차(MW, 작을수록 잘 맞힘). 자정까지 아는 값만으로 낸 예측을 다음 날 실제 값과 견줍니다.",
             "「범위 안에 든 시간」은 함께 낸 범위에 실제 값이 들어온 비율입니다. 90%쯤이면 범위가 알맞은 것입니다.", ""]
    if s.empty:
        lines.append("아직 채점한 날이 없습니다.")
    else:
        s.round(2).to_csv(out / "scores.csv", index=False, encoding="utf-8-sig")
        mean = s.drop(columns=["날짜", "만든 시각"]).mean()
        lines += ["| 날짜 | 모델 | 지난주 같은 시각 | 전력거래소 예측 | 모델 오차율 | 범위 안에 든 시간 | 채점한 시간 | 예측을 만든 시각 |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for name, r in [(f"평균({len(s)}일)", mean)] + [(r["날짜"], r) for _, r in s[::-1].iterrows()]:
            mw = " | ".join("-" if pd.isna(r[c]) else f"{r[c]:,.0f}" for c in ("모델", "지난주 같은 시각", "전력거래소 예측"))
            inside = r.get("범위 안(%)")
            inside = "-" if pd.isna(inside) else f"{inside:.0f}%"
            lines.append(f"| {name} | {mw} | {r['모델 오차율(%)']:.2f}% | {inside} | {r['채점한 시간']:.0f} | {r.get('만든 시각', '')} |")
    (out / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측할 날(기본: 오늘, KST)")
    args = ap.parse_args()
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    out = args.store / "forecast"
    out.mkdir(exist_ok=True)

    recent = collected.load_demand(args.store)
    path, ways = out / f"{day:%Y-%m-%d}.csv", args.store / "learn" / "수요"
    if not path.exists():
        import fetch_gfs  # 예보를 받을 때만 eccodes가 필요하다
        fetch_gfs.main(recent.index[0].normalize(), day, out / "gfs.csv")
        sun_hints.fetch(recent.index[0].normalize(), day, out / "gfs_more.csv")
        x, gfs = known(recent, out / "gfs.csv")
        learn_ways.begin_demand(ways)
        way = learn.turn(ways, x, MIN_SCORED, day, learn_ways.DEMAND_FIRST)  # 다시 계산해 넣은 지난 넉 달도 채점하도록 연간 파일까지 이은 x로 잰다
        made = f"{pd.Timestamp.now('Asia/Seoul'):%Y-%m-%d %H:%M}"
        past, today = rows(x, gfs, day)
        way = learn_ways.possible(today, way)
        predict(past, today, way, learn_ways.demand_errors(ways, day, x)).assign(**{"만든 시각": made}).to_csv(path, index_label="시각", encoding="utf-8-sig")
        print(f"예측함: {path.name} · {way}")
    s = score(out, recent, collected.load_smp(args.store)["예측수요"])
    write_scores(out, s)
    print(s.round(1).to_string(index=False) if len(s) else "채점할 날이 아직 없음")


if __name__ == "__main__":
    main()
