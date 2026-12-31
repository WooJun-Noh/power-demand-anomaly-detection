"""매일 오전 9시가 지나면 내일 24시간의 육지 전력가격(SMP)을 예측해 남기고, 지난 예측을 실제 가격으로 채점한다.

쓰는 값은 오늘까지의 가격(어제 발표됨)과 오늘 새벽 3시에 시작한 예보뿐이다. 몇 시에 돌아도, 내일 가격이 이미
들어와 있어도 쓰지 않으므로 예측은 같다. data 브랜치의 price_forecast/ 에 남긴다.
- <날짜>.csv: 시간별 예측과 열에 아홉이 들어올 범위(price_range.py). 한 번 만들면 고치지 않는다
- gfs_morning.csv: 그동안 받은 예보
- scores.csv · README.md: 채점표

    python part4_forecast/price_live.py --store store [--date 2026-12-27]   # --date는 예측할 날(기본: 내일)
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import learn  # noqa: E402
import learn_ways  # noqa: E402
import pretrained  # noqa: E402
import price  # noqa: E402
import price_range  # noqa: E402
import train  # noqa: E402
from analyst import store as collected  # noqa: E402

WAYS = ["모델", price.BASE, "지난주 같은 시각"]


def all_prices(recent: pd.Series) -> pd.DataFrame:
    """연간 파일 뒤에 매일 모은 가격을 잇는다. 24시간이 다 있는 날만 쓴다."""
    new = recent.groupby([recent.index.normalize(), recent.index.hour]).first().unstack().reindex(columns=range(24)).dropna()
    old = price.load_prices()
    return pd.concat([old, new[new.index > old.index[-1]]]).asfreq("D")


def table(p: pd.DataFrame, gfs: pd.DataFrame, day: pd.Timestamp, big: pd.Series | None = None) -> pd.DataFrame:
    """day까지의 힌트 표. day와 그 뒤의 가격은 버리고 시작한다. big은 미리 학습된 모델이 낸 day의 24시간(없을 수 있음)."""
    p = p[p.index < day].reindex(pd.date_range(p.index[0], day, name="날짜"))
    if p.iloc[-2].isna().any() or day not in gfs.index or gfs.loc[day].isna().any():
        raise SystemExit(f"{day:%Y-%m-%d} 예측 못 함 — 전날 가격이나 예보가 아직 없음")
    t = price.make_table(p, gfs, None)
    if big is not None:
        t.loc[[day], price.BIG] = big.to_numpy()
    return t


def predict(t: pd.DataFrame, day: pd.Timestamp, way: str = learn_ways.PRICE[0], errors=pd.DataFrame()) -> pd.DataFrame:
    """table()의 표로 낸 day 0~23시 예측. way는 지금 쓰는 방법(learn.py가 고른다)."""
    guess = learn_ways.price(t, day, [way], errors)[way]
    today = t[t.index.get_level_values("날짜") == day].set_axis(guess.index)
    out = today[[price.BASE, "지난주 같은 시각"]].assign(모델=guess)[WAYS]
    return out.join(price_range.predict(t, day, guess.to_numpy()).set_axis(guess.index)).round(2)


def score(out: Path, actual: pd.Series) -> pd.DataFrame:
    rows = []
    for path in sorted(out.glob("20*.csv")):
        g = pd.read_csv(path, index_col="시각", parse_dates=True)
        real = actual.reindex(g.index)
        if real.isna().any():
            continue
        inside = real.between(g["범위 아래"], g["범위 위"]).mean() * 100 if "범위 아래" in g else float("nan")  # 2026-12-31까지의 파일에는 범위가 없다
        rows.append({"날짜": path.stem, "실제 평균 가격": real.mean(), "예측 평균 가격": g["모델"].mean(),
                     **{c: g[c].sub(real).abs().mean() for c in WAYS}, "범위 안(%)": inside, "만든 시각": g["만든 시각"].iloc[0]})
    return pd.DataFrame(rows)


def write_scores(out: Path, s: pd.DataFrame) -> None:
    lines = ["# 내일 전력가격(육지 SMP) 예측 채점표", "",
             "평균 절대 오차(원/kWh, 작을수록 잘 맞힘). 전날 오전 9시까지 아는 값만으로 낸 예측을 실제 가격과 견줍니다.",
             f"「{price.BASE}」은 어제 · 지난주 · 최근 비슷한 날의 같은 시각 가격을 평균한 단순한 방법입니다.", ""]
    if s.empty:
        lines.append("아직 채점한 날이 없습니다.")
    else:
        s.round(2).to_csv(out / "scores.csv", index=False, encoding="utf-8-sig")
        lines += [f"| 날짜 | 모델 | {price.BASE} | 지난주 같은 시각 | 실제 평균 가격 | 예측 평균 가격 | 예측을 만든 시각 |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        mean = s.drop(columns=["날짜", "만든 시각"]).mean()
        for name, r in [(f"평균({len(s)}일)", mean)] + [(r["날짜"], r) for _, r in s[::-1].iterrows()]:
            lines.append(f"| {name} | " + " | ".join(f"{r[c]:.1f}" for c in WAYS + ["실제 평균 가격", "예측 평균 가격"])
                         + f" | {r.get('만든 시각', '')} |")
    (out / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def known(store: Path, recent: pd.Series, day: pd.Timestamp) -> tuple:
    """(가격, 예보) 전부. 아직 안 받은 예보는 받아 둔다."""
    gfs, live = price.load_weather(), store / "price_forecast" / "gfs_morning.csv"
    if day > gfs.index[-1]:
        import fetch_gfs_morning  # 예보를 받을 때만 eccodes가 필요하다
        fetch_gfs_morning.main(gfs.index[-1] + pd.Timedelta(days=1), day, live)
        gfs = pd.concat([gfs, pd.read_csv(live, index_col="날짜", parse_dates=True)]).asfreq("D")
    return all_prices(recent), gfs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측할 날(기본: 내일, KST)")
    args = ap.parse_args()
    now = pd.Timestamp.now("Asia/Seoul").tz_localize(None)
    day = pd.Timestamp(args.date) if args.date else now.normalize() + pd.Timedelta(days=1)
    out = args.store / "price_forecast"
    out.mkdir(exist_ok=True)
    recent = collected.load_smp(args.store)["SMP"].dropna()
    path, ways = out / f"{day:%Y-%m-%d}.csv", args.store / "learn" / "가격"
    if not path.exists():
        learn_ways.begin_price(ways)
        way = learn.turn(ways, recent, 24, day, learn_ways.PRICE_FIRST)
        big = pretrained.load(args.store, day)
        errors = learn_ways.recent_error(ways, learn_ways.PRICE[0], day, recent)
        predict(table(*known(args.store, recent, day), day, big), day, way, errors).assign(**{"만든 시각": f"{now:%Y-%m-%d %H:%M}"}).to_csv(path, encoding="utf-8-sig")
        print(f"예측함: {path.name} · {way} · 큰 모델 {'없음' if big is None else '있음'}")
    s = score(out, recent)
    write_scores(out, s)
    print(s.round(1).to_string(index=False) if len(s) else "채점할 날이 아직 없음")


if __name__ == "__main__":
    main()
