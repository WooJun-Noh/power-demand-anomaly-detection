"""첫 화면(index.html)이 읽는 오늘 요약: 지금 수요 · 오늘 예측 · 오늘과 내일 가격 · 걸린 문제를 JSON 한 장으로 낸다.

    python -m analyst.today --collected data --out data/dashboard

대시보드 요약(summary.json)을 먼저 만든 뒤에 돌린다. 「오늘」 「내일」 같은 말은 화면이 보는 때의 날짜로 붙이므로
여기에는 날짜만 적는다.
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from . import alert, store
from .dashboard import _num, forecast
from .sources.base import now_kst


def demand_now(x):
    """마지막 시간 값과 지난주 같은 시각 값. 자료가 없으면 None."""
    x = x.dropna()
    if x.empty:
        return None
    t = x.index[-1]
    return {"시각": f"{t:%Y-%m-%dT%H}", "값": _num(x.iloc[-1]), "지난주": _num(x.get(t - pd.Timedelta(days=7)))}


def day_price(p):
    return {"날짜": f"{p.index[0]:%Y-%m-%d}", "값": [_num(v, 2) for v in p]}


def prices(root, smp):
    """24시간이 다 찬 가장 최근 날의 실제 가격, 그 뒤 날의 예측, 가장 최근 채점. 없는 것은 None."""
    out = {"실제": None, "예측": None, "채점": None}
    smp = smp.dropna()
    days = [] if smp.empty else [g for _, g in smp.groupby(smp.index.normalize()) if len(g) == 24]
    if days:
        out["실제"] = day_price(days[-1])
    folder = Path(root) / "price_forecast"
    files = sorted(folder.glob("20*.csv"))
    if files and (not days or files[-1].stem > out["실제"]["날짜"]):
        out["예측"] = day_price(pd.read_csv(files[-1], index_col="시각", parse_dates=True)["모델"])
    if (folder / "scores.csv").exists():
        s = pd.read_csv(folder / "scores.csv")
        if len(s):
            out["채점"] = {"날짜": s["날짜"].iloc[-1], "오차": _num(s["모델"].iloc[-1], 1)}
    return out


def yesterday(root):
    """대시보드 요약에서 24시간이 다 찬 가장 최근 날의 판정."""
    path = Path(root) / "dashboard" / "summary.json"
    if not path.exists():
        return None
    full = [d for d in json.loads(path.read_text(encoding="utf-8"))["날"] if d["자료"] == 24]
    return {k: full[-1][k] for k in ("날짜", "최대", "최대시", "이상", "판정불가")} if full else None


def build(root, now):
    demand, smp = store.load_demand(root), store.load_smp(root)
    return {"갱신": now.isoformat(timespec="minutes"),
            "문제": [{"제목": t, "설명": d} for t, d in alert.check(root, pd.Timestamp(now).tz_localize(None)).items()],
            "수요": demand_now(demand), "예측": forecast(root, demand, smp["예측수요"], n=1),
            "어제": yesterday(root), "가격": prices(root, smp["SMP"])}


def main(argv=None):
    p = argparse.ArgumentParser(description="첫 화면 요약 JSON")
    p.add_argument("--collected", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / "today.json"
    path.write_text(json.dumps(build(a.collected, now_kst()), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
