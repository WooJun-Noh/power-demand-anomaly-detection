"""「사고팔기를 반복하면 그냥 들고 있는 것보다 나은가」를 과거 주가로 시험한다.

    python part5_money/stock_rules.py                  # 미국 S&P 500 월별 자료를 내려받아 시험
    python part5_money/stock_rules.py --csv data.csv

자료: Robert Shiller의 월별 주가 · 배당(1871~), datasets/s-and-p-500이 CSV로 정리(PDDL).
규칙은 널리 알려진 것 셋만, 흔히 쓰는 숫자 그대로 쓴다. 결과를 보고 숫자를 고르지 않는다.

- 열 달 평균: 주가가 지난 열 달 평균보다 높으면 주식, 낮으면 현금
- 열두 달 흐름: 한 해 전보다 올랐으면 주식, 내렸으면 현금
- 떨어지면 사기: 지난 열두 달 최고보다 10% 넘게 떨어져 있을 때만 주식

이 자료의 달 값은 그달 하루하루의 평균이라, 그달 값으로 판단하고 바로 다음 달 수익을 얻는다고 치면
평균 때문에 생긴 가짜 흐름까지 수익으로 잡힌다. 그래서 판단한 뒤 한 달을 쉬고 옮긴다(LAG=2).
"""

import argparse
import io
import urllib.request

import numpy as np
import pandas as pd

URL = "https://raw.githubusercontent.com/datasets/s-and-p-500/main/data/data.csv"
COST = 0.0025   # 한 번 옮길 때(사거나 팔거나) 드는 값. 수수료 · 거래세 · 호가 차이를 뭉뚱그린 가정
TAX = 0.22      # 해외주식 양도소득세율. 한 해 250만 원 공제와 손익 통산은 넣지 않아 실제보다 조금 무겁다
LAG = 2


def load(path=None):
    if path is None:
        with urllib.request.urlopen(URL, timeout=60) as r:
            path = io.StringIO(r.read().decode("utf-8"))
    d = pd.read_csv(path, parse_dates=["Date"], index_col="Date")
    d = d[["SP500", "Dividend", "Consumer Price Index", "Long Interest Rate"]]
    d.columns = ["주가", "배당", "물가", "장기금리"]
    return d[d["배당"].notna()].astype(float)  # 배당이 아직 없는 최근 몇 달은 뺀다


def returns(d):
    """달마다의 총수익률(배당 포함). 배당은 한 해치를 열둘로 나눠 받는다고 본다."""
    return (d["주가"] + d["배당"] / 12) / d["주가"].shift(1) - 1


def signals(p):
    return {
        "열 달 평균": p > p.rolling(10).mean(),
        "열두 달 흐름": p > p.shift(12),
        "떨어지면 사기": p < 0.9 * p.rolling(12).max(),
    }


def run(r, hold, cash, cost=COST, tax=0.0):
    """hold(그달 주식을 들고 있으면 True)대로 굴린 1원의 끝값. 세금은 팔아서 남았을 때만, 끝에는 모두 판다."""
    w, base, inside, moves = 1.0, 1.0, False, 0
    for ret, h, c in zip(r, hold, cash):
        if h != inside:
            moves += 1
            w *= 1 - cost
            if h:
                base = w
            else:
                w -= tax * max(w - base, 0)
            inside = h
        w *= 1 + (ret if inside else c)
    if inside:
        w *= 1 - cost
        w -= tax * max(w - base, 0)
    return w, moves


def annual(w, months):
    return w ** (12 / months) - 1


def compare(d, start, end, cash_mode="금리", lag=LAG, cost=COST, tax=0.0):
    r_all, sig = returns(d), signals(d["주가"])
    r = r_all[start:end]
    # 단기금리가 자료에 없다. 장기금리를 그대로 주면 현금에 후하고, 0이면 박하다 — 둘 다 본다
    cash = (d["장기금리"].shift(1)[r.index] / 100 / 12) if cash_mode == "금리" else pd.Series(0.0, r.index)
    rows = {}
    for name, h in {"사서 들고 있기": pd.Series(True, d.index), **sig}.items():
        if name != "사서 들고 있기":
            h = h.astype(float).shift(lag).fillna(0) > 0
        h = h[r.index]
        w, moves = run(r.to_numpy(), h.to_numpy(), cash.to_numpy(), cost, tax)
        path = (1 + r.where(h, cash)).cumprod()
        rows[name] = {"한 해 수익률(%)": annual(w, len(r)) * 100, "1원이 된 값": w,
                      "가장 크게 잃은 폭(%)": (path / path.cummax() - 1).min() * 100,
                      "옮긴 횟수": moves, "주식을 든 달(%)": h.mean() * 100}
    return pd.DataFrame(rows).T


def windows(d, years, start="1926-01"):
    """아무 달에나 사서 years년 들고 있었을 때, 물가를 빼고도 잃은 경우의 비율과 한 해 수익률의 분포."""
    real = (1 + returns(d)) / (d["물가"] / d["물가"].shift(1))
    cum = np.log(real[start:]).cumsum()
    n = years * 12
    g = (np.exp((cum.shift(-n) - cum).dropna()) ** (1 / years) - 1) * 100
    return {"해": years, "잃은 비율(%)": (g < 0).mean() * 100, "가장 나쁨(%)": g.min(),
            "가운데(%)": g.median(), "가장 좋음(%)": g.max(), "시작한 달 수": len(g)}


def beat_rate(d, years=10, start="1926-01", tax=0.0, cash_mode="금리"):
    """시작한 해를 하나씩 옮기며 years년씩 굴렸을 때 규칙이 「들고 있기」를 이긴 비율."""
    last = d.index[-1]
    wins = {k: [] for k in signals(d["주가"])}
    for s in pd.date_range(start, last - pd.DateOffset(years=years), freq="YS"):
        t = compare(d, s, s + pd.DateOffset(years=years) - pd.DateOffset(months=1), cash_mode, tax=tax)["1원이 된 값"]
        for k in wins:
            wins[k].append(t[k] > t["사서 들고 있기"])
    return {k: (100 * np.mean(v), len(v)) for k, v in wins.items()}


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--csv")
    d = load(a.parse_args(argv).csv)
    print(f"자료 {d.index[0]:%Y-%m}~{d.index[-1]:%Y-%m}")
    fmt = "{:,.2f}".format
    for s, e in (("1926-01", None), ("1990-01", None), ("2010-01", None)):
        for mode in ("금리", "0"):
            for tax in (0.0, TAX):
                print(f"\n## {s}~ · 현금 이자 {mode} · 세금 {tax:.0%}")
                print(compare(d, s, e, mode, tax=tax).to_string(float_format=fmt))
    print("\n## 판단한 바로 다음 달부터 옮긴다고 치면(가짜 흐름이 섞인 값), 1926-01~")
    print(compare(d, "1926-01", None, lag=1).to_string(float_format=fmt))
    print("\n## 오래 들고 있을수록 잃을 확률은(물가를 뺀 값)")
    print(pd.DataFrame([windows(d, y) for y in (1, 3, 5, 10, 15, 20, 30)]).to_string(index=False, float_format=fmt))
    for tax in (0.0, TAX):
        print(f"\n## 10년씩 굴렸을 때 「들고 있기」를 이긴 비율 · 세금 {tax:.0%}")
        for k, (v, n) in beat_rate(d, tax=tax).items():
            print(f"  {k}: {v:.0f}% ({n}번 중)")


if __name__ == "__main__":
    main()
