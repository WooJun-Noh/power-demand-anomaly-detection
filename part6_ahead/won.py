"""석 달 뒤 환율을 나라 사이의 힘(금리 차, 물가, 주가, 외환보유액, 수출입, 외국인의 돈)과 기사의 흐름으로 내다볼 수 있는지 시험한다.

    python -m part6_ahead.won --world world_months.parquet            # 고르는 기간만
    python -m part6_ahead.won --world world_months.parquet --flows flows

원화 하나로는 석 달이 겹치지 않는 때가 스무 해에 여든 번뿐이라 우연과 가르기 어렵다. 그래서 달러에 견준 여러 나라의 돈을 함께 배운다.
한 나라의 금리가 미국보다 높을 때 그 돈이 어떻게 되었는지는 나라가 달라도 닮았기 때문이다. 원화에만 있는 자료(교역조건, 외국인 순매수)는 따로 더해 본다.
고르는 기간은 2022년까지다. 2023년부터는 lines.py가 이미 두 번 보았으므로 고르는 데 쓰지 않는다.
한국은행이 달마다 내는 값은 그달이 끝난 뒤에 나오므로 늦게 나오는 만큼 미뤄 쓴다(LATE).
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

H, BEGIN, END, CALM = 3, "2005-01", "2022-12", 5.
LATE = {"교역조건": 2, "국제수지": 2, "외환보유": 1, "물가": 1}


def ridge(X, y, x1, a):
    """열마다 크기를 맞춘 릿지. 빈 칸은 0(평균)으로 둔다."""
    m, s = np.nanmean(X, 0), np.nanstd(X, 0) + 1e-9
    Z, z1 = np.nan_to_num((X - m) / s), np.nan_to_num((x1 - m) / s)
    b = np.linalg.solve(Z.T @ Z + a * len(Z) / 100 * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    return z1.clip(-4, 4) @ b + y.mean()


def table(fx, other, alone=None):
    """달 × 나라의 긴 표. fx: 달러 하나의 값(로그), other: {이름: 달 × 나라}, alone: 원화에만 붙일 달 × 이름.

    흔들리는 크기가 나라마다 달라 한 달 흔들림으로 나눈다. 답은 석 달 뒤까지 움직인 만큼이고, 고치는 환율이 아니라 시장에서 정해지는 환율만 남긴다."""
    one = fx.diff()
    sd = one.rolling(60, min_periods=24).std()
    x = {f"제 값 {k}": (fx - fx.shift(k)) / sd for k in (1, 3, 12)} | {"다섯 해 평균에서": (fx - fx.rolling(60, min_periods=36).mean()) / sd}
    broad = one.median(axis=1)
    x |= {f"달러의 세기 {k}": pd.DataFrame({c: broad.rolling(k).sum() for c in fx}) / sd for k in (1, 3, 12)} | other
    d = pd.DataFrame({k: v.reindex(index=fx.index, columns=fx.columns).stack(future_stack=True) for k, v in x.items()})
    d["답"], d["sd"] = (fx.shift(-H) - fx).stack(future_stack=True), sd.stack(future_stack=True)
    d.index.names = ["달", "나라"]
    d = d[d["sd"] > .004].reset_index()
    if alone is not None:
        mine = alone.reindex(d["달"]).to_numpy() * (d["나라"] == "한국").to_numpy()[:, None]
        d[list(alone.columns)] = np.where(np.isnan(mine), 0, mine)
    return d


def walk(d, cols, who="한국", first=BEGIN, last=END, calm=CALM, pool=True, part=1.):
    """달마다 그때까지 답이 나온 것만으로 다시 배워 who의 석 달 뒤를 낸다. → (달, 답, 낸 값)"""
    d = d[np.isfinite(d["sd"])]
    out = []
    for r in d[(d["나라"] == who) & (d["달"] >= first) & (d["달"] <= last) & d["답"].notna()].itertuples():
        old = d[(d["달"] <= r.달 - H) & d["답"].notna() & (pool | (d["나라"] == who))]
        if len(old) < 60:
            continue
        v = ridge(old[cols].to_numpy(float), (old["답"] / old["sd"]).clip(-8, 8).to_numpy(), d.loc[[r.Index], cols].to_numpy(float), calm)[0]
        out.append((r.달, r.답, v * r.sd * part))
    return pd.DataFrame(out, columns=["달", "답", "낸 값"])


def marks(g):
    """그대로에 견준 오차(1보다 작으면 나음), 나아진 것의 t(겹치는 석 달만큼 흔들림을 키움), 방향."""
    a, b = g["답"].abs(), (g["답"] - g["낸 값"]).abs()
    e = (a - b).to_numpy()
    n, c = len(e), e - e.mean()
    v = c @ c / n + 2 * sum((1 - k / H) * (c[k:] @ c[:-k]) / n for k in range(1, H))
    return {"번": n, "비": round(float(b.mean() / a.mean()), 4), "t": round(float(e.mean() / np.sqrt(max(v, 1e-12) / n)), 2), "방향": round(float(((g["답"] > 0) == (g["낸 값"] > 0)).mean()), 3), "늘 오른다": round(float((g["답"] > 0).mean()), 3)}
