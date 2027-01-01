"""ETF마다 한 주 · 한 달 · 석 달 뒤의 값을 하나로 예측하고 채점한다.

    python -W ignore -m part6_ahead.funds --charts etf.parquet --store data브랜치 --out ask/etf_price.json

방법: 지난 세 해의 꾸준한 흐름만큼 이어 간다고 보되, 그 흐름이 우연일 수 있는 만큼 줄인다. 채권처럼 꾸준히 오르는 것은 거의 그대로 잇고, 주식처럼 크게 흔들리는 것은 조금만 움직인다.
회사 주가(price.py)처럼 값의 흐름과 시장 · 환율 · 금리를 배우는 모델도 시험했지만 「그대로다」보다 더 빗나가 쓰지 않는다(README.md).
값은 비공개 저장소의 charts 브랜치(part5_money/charts.py)에 있는 날마다의 종가다. 분배금은 넣지 않는다. 예측은 learn/ETF/값/에 남기고 고치지 않는다.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from analyst.sources.base import now_kst
from part5_money.charts import funded

from .firms import SIDES
from .price import AHEAD, opens, score

LONG, LEAST = 750, 250  # 거래일. 흐름을 보는 길이, 이만큼은 상장해 있어야 예측한다
WITHIN = [None, .69, .64]  # 시험 기간(2025~2026년)에 실제 값이 범위에 든 비율. 한 주는 적을 만큼 모자라지 않아 비운다
DOUBT = 8               # 흐름을 얼마나 의심하나. 2에서 32까지 비슷해 가운데를 골랐다


class Funds:
    def __init__(self, charts):
        d = pd.read_parquet(charts).sort_values(["코드", "날"])
        d["이은"] = np.concatenate([funded(g.set_index("날")).to_numpy() for _, g in d.groupby("코드", sort=False)])
        self.days = pd.DatetimeIndex(sorted(d["날"].unique()))
        wide = lambda c: d.pivot(index="날", columns="코드", values=c).reindex(self.days)  # noqa: E731
        self.price = wide("종가")
        self.step = np.log(wide("이은")).diff().where(lambda v: v.abs() < .7)
        self.line = self.step.fillna(0).cumsum()
        self.names = d.groupby("코드")["이름"].last()

    def came(self, i, h):
        return self.line.iloc[i + h] - self.line.iloc[i], 0.

    def __call__(self, i):
        """→ ETF마다 하루에 나아가는 만큼(m)과 하루 흔들림(s)."""
        r = self.step.iloc[max(0, i - LONG + 1):i + 1]
        n, mean, sd = r.notna().sum(), r.mean(), r.std()
        t = mean / (sd / np.sqrt(n)).clip(1e-9)
        x = pd.DataFrame({"m": mean * t ** 2 / (t ** 2 + DOUBT), "s": np.sqrt((r.iloc[-21:].std() ** 2 + r.iloc[-250:].std() ** 2) / 2).clip(1e-5)})
        return x[self.price.iloc[i].notna() & (self.price.iloc[max(0, i - LEAST + 1):i + 1].notna().sum() >= LEAST - 5)]

    def sides(self, last):
        """지난 때에 열에 여덟이 들었던 폭. 예상에서 얼마나 벗어났는지를 흔들림으로 나눈 것이다."""
        out = {h: [] for h in AHEAD}
        for i in range(last - min(AHEAD), LEAST - 1, -21):
            x = self(i)
            for h in AHEAD:
                if i + h <= last:
                    out[h].append((self.came(i, h)[0].reindex(x.index) - x["m"] * h) / x["s"])
        return {h: pd.concat(v).quantile(list(SIDES)).to_numpy() for h, v in out.items()}


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--charts", type=Path, required=True)
    a.add_argument("--store", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args(argv)
    keep = a.store / "learn/ETF/값"
    keep.mkdir(parents=True, exist_ok=True)
    p = Funds(a.charts)
    i = len(p.days) - 1
    x, q, f = p(i), p.sides(i), keep / f"{p.days[i]:%Y-%m-%d}.csv"
    made = pd.DataFrame({k: v for h in AHEAD for k, v in ((f"{h}", x["m"] * h), (f"아래{h}", x["m"] * h + q[h][0] * x["s"]), (f"위{h}", x["m"] * h + q[h][1] * x["s"]))})
    if f.exists():  # 낸 예상은 고치지 않는다
        made = pd.read_csv(f, dtype={"코드": str}).set_index("코드") / 1e4
    else:
        (made * 1e4).round().astype(int).to_csv(f, index_label="코드")
    rows, _, new = score(p, keep)
    (keep / "점수.json").write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
    now, step = p.price.iloc[i], lambda v: int(round(v / 5) * 5) if v >= 2000 else int(round(v))  # ETF의 호가는 2천 원부터 5원
    out = {"만든 때": f"{now_kst():%Y-%m-%d %H:%M}", "날": f"{p.days[i]:%Y-%m-%d}", "끝": opens(p.days[i], AHEAD), "점수": rows[-60:], "안": WITHIN,
           "ETF": {c: {"이름": p.names[c], "지금": int(now[c]), "앞": [[step(now[c] * np.exp(v[k])) for k in (f"{h}", f"아래{h}", f"위{h}")] for h in AHEAD]} | ({"결과": new[c]} if c in new else {}) for c, v in made.iterrows() if now.get(c) == now.get(c)}}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print("ETF", len(out["ETF"]), "· 채점", len(rows))


if __name__ == "__main__":
    main()
