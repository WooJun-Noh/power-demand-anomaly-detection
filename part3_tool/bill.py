"""시간별 사용량으로 지금 요금표의 전기요금을 셈하고, 선택요금과 시간 옮기기를 견준다 (산업용전력(을) 고압A).

요금표
- 단가: 2026-04-16부터 적용하는 산업용전력(을) 고압A. 한전 요금표를 옮긴 글(에코케이코리아 2026-11-11, 원자료 한전
  「전기요금표(종합)」 2026-06-01 시행판)에서 가져왔다. 한전 사이버지점 웹페이지의 2023-11-09 표에 그 뒤 발표된 조정
  (2024-10 인상 +16.9원, 2026-04 개편의 최대부하 -16.9원 · 경부하 +5.1원)을 더한 값과 맞는다(2026-12-26 대조).
  봄 · 가을 최대부하는 13.2원 내린 셈인데, 이 폭을 적은 자료는 찾지 못했다.
  지금 시행하는 한전 표 원문은 직접 열어 보지 못했다.
- 시간대: 경부하 22~08시. 최대부하는 봄 · 여름 · 가을 15~21시, 겨울(11~2월) 9~12시와 16~19시. 나머지는 중간부하
- 일요일과 공휴일은 하루 내내 경부하, 토요일의 최대부하 시간은 중간부하로 셈한다(별표3 다만 1)
- 봄(3~5월) · 가을(9~10월)의 토 · 일 · 공휴일 11~14시는 전력량요금을 절반만 받는다

넣지 않은 것: 기후환경요금 · 연료비조정요금(분기마다 바뀜) · 역률 요금 · 부가가치세 · 전력산업기반기금. 앞의 둘은 모든 시간에 같은
단가라 선택요금이나 시간대를 견준 차이는 바뀌지 않는다. 그래서 실제 청구액보다 작다.
기본요금은 peak.py의 요금적용전력 후보로 셈하므로 그 한계(달력 월, 시간별 값이면 한 시간 평균)를 그대로 가진다.
입력 값은 kWh로 본다. 지난 기간의 자료도 지금 요금표로 셈한다.

    python bill.py 입력.csv [--contract 500] [--option 2]
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import detect
import peak

BANDS = ["경부하", "중간부하", "최대부하"]
SEASONS = ["여름", "봄·가을", "겨울"]
# 선택요금 → (기본요금 원/kW, {계절: (경부하, 중간부하, 최대부하) 원/kWh})
RATES = {
    "선택Ⅰ": (7220, {"여름": (121.5, 169.3, 234.5), "봄·가을": (121.5, 138.9, 156.4), "겨울": (128.5, 169.5, 210.1)}),
    "선택Ⅱ": (8320, {"여름": (116.0, 163.8, 229.0), "봄·가을": (116.0, 133.4, 150.9), "겨울": (123.0, 164.0, 204.6)}),
    "선택Ⅲ": (9810, {"여름": (115.1, 163.2, 216.6), "봄·가을": (115.1, 132.1, 142.6), "겨울": (122.4, 163.4, 193.4)}),
}
FULL = 0.9        # 한 달의 시간 가운데 이만큼 값이 있어야 요금을 견준다
SHIFT = 0.10      # 시간 옮기기 표에서 옮겨 보는 몫
NOTE = ("산업용전력(을) 고압A의 2026-04-16 개편 단가로 계산했습니다. 단가는 한전 요금표를 옮긴 글에서 가져와, 한전의 옛 요금표와 "
        "발표된 조정 폭에 맞는지 확인했습니다. 지금 시행 중인 요금표 원문은 직접 보지 못했습니다. 기후환경요금 · 연료비조정요금 · 역률 요금 · 부가가치세 · "
        "전력산업기반기금은 넣지 않아 실제 청구액보다 적게 나옵니다. 값은 kWh로 읽고, 지난 기간도 지금 단가로 계산합니다.")


def classify(index: pd.DatetimeIndex, country: str = "KR", subdiv=None) -> pd.DataFrame:
    """시각마다 계절 · 시간대 · 주말 할인 여부. h시 칸은 h:00부터 한 시간이다."""
    m, h = index.month, index.hour
    winter, summer = np.isin(m, [11, 12, 1, 2]), np.isin(m, [6, 7, 8])
    season = np.select([summer, winter], ["여름", "겨울"], "봄·가을")
    top = np.where(winter, ((h >= 9) & (h < 12)) | ((h >= 16) & (h < 19)), (h >= 15) & (h < 21))
    night = (h >= 22) | (h < 8)
    rest = (index.dayofweek == 6) | (detect.holiday_names(index, country, subdiv) != "").to_numpy()
    saturday = (index.dayofweek == 5) & ~rest
    band = np.select([night | rest, top & ~saturday], ["경부하", "최대부하"], "중간부하")
    half = (season == "봄·가을") & (rest | saturday) & (h >= 11) & (h < 14)
    return pd.DataFrame({"계절": season, "시간대": band, "할인": half}, index=index)


def unit_price(kind: pd.DataFrame, option: str) -> pd.Series:
    """시각마다 전력량요금 단가(원/kWh)."""
    table = {(s, b): p for s, row in RATES[option][1].items() for b, p in zip(BANDS, row)}
    price = pd.Series([table[k] for k in zip(kind["계절"], kind["시간대"])], index=kind.index, dtype=float)
    return price.where(~kind["할인"], price / 2)


def monthly(x: pd.Series, option: str, contract=None, country: str = "KR", subdiv=None, top=None) -> pd.DataFrame:
    """달마다 시간대별 사용량 · 전력량요금 · 기본요금 · 합. 값이 FULL만큼 차지 않은 달은 「꽉 참」이 False."""
    v = x.dropna()
    kind = classify(v.index, country, subdiv)
    month = v.index.to_period("M")
    use = v.groupby([month, kind["시간대"].to_numpy()]).sum().unstack(fill_value=0).reindex(columns=BANDS, fill_value=0)
    energy = (v * unit_price(kind, option)).groupby(month).sum()
    demand = peak.billing_demand(x if top is None else top, country, subdiv, contract=contract, price=RATES[option][0]).set_index("월")
    out = use.round(1)
    out["전력량요금(원)"] = energy.round()
    out["기본요금(원)"] = demand["기본요금(원)"].set_axis(pd.PeriodIndex(demand.index, freq="M")).reindex(out.index)
    out["합(원)"] = out["전력량요금(원)"] + out["기본요금(원)"]
    out["꽉 참"] = v.groupby(month).size() / (out.index.days_in_month * 24) >= FULL
    return out.rename_axis("월")


def options(x: pd.Series, contract=None, country: str = "KR", subdiv=None, top=None) -> pd.DataFrame:
    """꽉 찬 최근 달(열두 달까지)의 요금을 선택요금 셋으로 셈해 견준다."""
    rows = []
    for name in RATES:
        m = monthly(x, name, contract, country, subdiv, top)
        m = m[m["꽉 참"] & m["합(원)"].notna()].tail(12)
        if m.empty:
            return pd.DataFrame()
        rows.append({"선택요금": name, "셈한 달": len(m), "기본요금(원)": m["기본요금(원)"].sum(),
                     "전력량요금(원)": m["전력량요금(원)"].sum(), "합(원)": m["합(원)"].sum()})
    t = pd.DataFrame(rows)
    t["가장 싼 것보다(원)"] = t["합(원)"] - t["합(원)"].min()
    return t


def shift(x: pd.Series, option: str, share: float = SHIFT, country: str = "KR", subdiv=None) -> pd.DataFrame:
    """평일 최대부하 시간 사용량의 share를 같은 계절의 중간부하 · 경부하 시간으로 옮기면 전력량요금이 얼마 줄어드나.
    사용량은 줄지 않고 시간만 바뀐다고 본다. 피크가 함께 내려가 줄어드는 기본요금은 넣지 않는다(peak.shave가 따로 셈)."""
    v = x.dropna()
    v = v[v.index >= v.index.max().to_period("M").to_timestamp() - pd.DateOffset(months=11)]  # 최근 열두 달
    kind = classify(v.index, country, subdiv)
    top = v[kind["시간대"] == "최대부하"].groupby(kind["계절"]).sum()
    rows = []
    for s in SEASONS:
        if s in top.index:
            low, mid, high = RATES[option][1][s]
            moved = top[s] * share
            rows.append({"계절": s, "최대부하 사용량": round(top[s], 1), "옮긴 양": round(moved, 1),
                         "중간부하로(원)": round(moved * (high - mid)), "경부하로(원)": round(moved * (high - low))})
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("csv", type=Path)
    p.add_argument("--time", default=None)
    p.add_argument("--value", default=None)
    p.add_argument("--country", default="KR", help="공휴일 나라 코드")
    p.add_argument("--contract", type=float, default=None, help="계약전력(kW). 넣으면 30%% 하한을 적용")
    p.add_argument("--option", type=int, choices=[1, 2, 3], default=2, help="지금 쓰는 선택요금(기본 2)")
    a = p.parse_args()
    raw = detect.read_any(a.csv)
    x, top = detect.to_series(raw, a.time, a.value), detect.to_peak(raw, a.time, a.value)
    name = list(RATES)[a.option - 1]
    m = monthly(x, name, a.contract, a.country, top=top)
    m.to_csv(f"{a.csv.with_suffix('')}_전기요금.csv", encoding="utf-8-sig")
    print(f"달마다 요금({name})\n" + m.to_string())
    t = options(x, a.contract, a.country, top=top)
    print("\n선택요금 견주기\n" + (t.to_string(index=False) if len(t) else "값이 꽉 찬 달이 없음"))
    print(f"\n평일 최대부하 사용량의 {SHIFT:.0%}를 옮기면\n" + shift(x, name, country=a.country).to_string(index=False))
    print("\n" + NOTE)


if __name__ == "__main__":
    main()
