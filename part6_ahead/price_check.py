"""price.py의 방법을 지난 때로 되짚어 「그대로다」와 견주고, 재료를 하나씩 뺐을 때와도 견준다. 쓰는 코드는 날마다 예측할 때와 같다.

    python -W ignore -m part6_ahead.price_check --stocks 폴더 --begin 2022-07 --end 2024-12 --each           # 고르는 기간. --each는 재료를 하나씩 뺀 것까지
    python -W ignore -m part6_ahead.price_check --stocks 폴더 --begin 2025-01 --end 2026-12 --out 되짚음.json   # 시험 기간. 본 횟수를 README.md에 적을 것

배울 때는 판단하는 날까지 정답이 나온 표본만 쓴다. --out은 한 달 뒤 예상을 회사마다 남긴 것으로, 화면이 「지난 때로 되짚은 시험」이라고 밝히고 보인다.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import price as P

EVERY = 3  # 판단하는 날(21거래일 간격) 셋마다 다시 배운다


def back(p, begin, end, drop=(), spans=P.AHEAD, all_=None, wide=False):
    """→ 줄마다 (판단한 날, 기간, 회사)의 예상과 실제. drop: 빼고 배울 재료. wide: 그때 함께 냈을 범위(lo, hi)도 낸다."""
    at = [i for i in range(len(p.days) - 1 - 21, P.LONG, -21) if begin <= p.days[i] <= end][::-1]
    all_ = P.lessons(p, at[-1]) if all_ is None else all_
    out = []
    for n in range(0, len(at), EVERY):
        span = P.Span(p, p.w, at[n]) if wide else None
        for h in spans:
            t = all_[all_["i"] + h <= at[n]]
            for g in drop:
                t = t.assign(**{c: np.float32(np.nan) for c in P.GROUPS[g] if c != "size"})
            m = P.Price(t, h)
            for i in at[n:n + EVERY]:
                if i + h >= len(p.days):
                    continue
                x = p.look(i)
                size = x["size"].rank(ascending=False)
                for g in drop:
                    x = x.assign(**{c: np.nan for c in P.GROUPS[g] if c not in ("size", "v250")})  # v250은 보통 크기를 재는 데에도 쓰므로 남긴다. 배울 때 비워 두어 예상을 움직이지 않는다
                y, market = p.came(i, h)
                c = m(x)
                c = c.assign(p=c.sum(axis=1), y=y.reindex(x.index), m=market, h=h, i=i, 크기=size)
                if wide:
                    lo, hi = span(P.seen(p.w, i, p.codes).reindex(x.index))[h]
                    c = c.assign(lo=c["p"] + lo, hi=c["p"] + hi)
                out.append(c)
    return pd.concat(out).dropna(subset=["y"]), all_


def tell(name, d):
    for h, g in d.groupby("h"):
        say = []
        for who, s in (("모두", g), ("큰 200곳", g[g["크기"] <= 200])):
            e, r = P.miss(s["p"], s["y"]), P.miss(0 * s["y"], s["y"])
            won = (e.groupby(s["i"]).mean() < r.groupby(s["i"]).mean()).mean()
            say.append(f"{who} 빗나감 {e.mean():.3f}% 그대로 {r.mean():.3f}% 이긴 때 {won:.0%} 방향 {((s['p'] > 0) == (s['y'] > 0)).mean():.1%}(늘 내린다 {(s['y'] <= 0).mean():.1%})")
        ic = pd.DataFrame({"p": g["p"], "y": g["y"], "i": g["i"]}).groupby("i")[["p", "y"]].apply(lambda q: q["p"].corr(q["y"], method="spearman"))
        print(f"{name} {P.NAMED[h]} {g['i'].nunique()}번 | " + " | ".join(say) + f" | 차례 상관 {ic.mean():.3f}", flush=True)


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--stocks", type=Path, required=True)
    a.add_argument("--begin", required=True)
    a.add_argument("--end", required=True)
    a.add_argument("--each", action="store_true")
    a.add_argument("--out", type=Path)
    a = a.parse_args(argv)
    p = P.Panel(a.stocks)
    begin, end = pd.Timestamp(a.begin), pd.Timestamp(a.end) + pd.offsets.MonthEnd(1)
    d, t = back(p, begin, end, wide=True)
    tell("모두 넣음", d)
    d = d.assign(**{"안": d["y"].between(d["lo"], d["hi"])})
    within = [round(float(d.loc[d["h"] == h, "안"].mean()), 4) for h in P.AHEAD]
    print("범위에 든 비율", dict(zip(P.NAMED.values(), within)), "· 가장 나빴던 때", {P.NAMED[h]: round(float(g.groupby("i")["안"].mean().min()), 2) for h, g in d.groupby("h")}, flush=True)
    say = d[d["h"] == 21].drop(columns=["y", "m", "h", "i", "크기", "lo", "hi", "안"])
    print("재료마다 한 달 예상을 움직인 크기(%)", {k: round(float(say[k].abs().mean()) * 100, 2) for k in say}, flush=True)
    if a.each:
        for g in P.GROUPS:
            tell(f"{g} 뺌", back(p, begin, end, [g], all_=t)[0])
    if a.out:
        m = d[d["h"] == 21].assign(hit=lambda s: (s["p"] > 0) == (s["y"] > 0), miss=lambda s: P.miss(s["p"], s["y"]), rule=lambda s: P.miss(0 * s["y"], s["y"]))
        days = sorted(m["i"].unique())
        bp = (m.set_index("i", append=True)["p"] * 1e4).round().unstack().reindex(columns=days)
        whole = [int(m["i"].nunique()), round(float(m["hit"].mean()), 4), round(float(m["miss"].mean()), 2), round(float(m["rule"].mean()), 2), round(float((m["y"] <= 0).mean()), 4)]
        a.out.write_text(json.dumps({"낸 날": [f"{p.days[i]:%Y-%m-%d}" for i in days], "모두": whole, "안": within, "회사": P.tally(m), "예상": {c: [None if v != v else int(v) for v in r] for c, r in zip(bp.index, bp.to_numpy())}}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
