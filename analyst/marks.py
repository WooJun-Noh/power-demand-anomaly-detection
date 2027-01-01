"""미리 낸 예상이 얼마나 맞았는지를 갈래마다 한 줄로 모은다. 첫 화면의 「맞힌 기록」(cards.record)이 읽는다.

채점은 예상을 낸 코드가 날마다 한다(data 브랜치 forecast/*_scores.csv · gen_forecast/scores.csv). 여기서는 하루 앞서 낸 것의 최근 30일을 평균하고,
아무것도 배우지 않고 짐작한 것(기준)과 견주기만 한다. 전력 · 가격 · 기온 · 비는 cards.record가 따로 읽는다.

    python -m analyst.marks --store store    # 기준보다 못한 것을 찍는다
"""

import argparse
from pathlib import Path

import pandas as pd

RECENT, LONG = 30, 14  # LONG: 이만큼 쌓인 뒤에도 기준보다 못하면 모델을 다시 볼 것
# 이름, 파일, 가릴 값, 빗나감 칸, 기준 칸(여럿이면 더 잘 맞은 것), 기준의 이름, 단위, 갈래
KINDS = [
    ("하루 중 가장 센 바람", "forecast/wind_scores.csv", "최대 바람", "평균 차이", ["전날 그대로라면"], "전날 값 그대로", "m/s", "날씨/예보"),
    ("평균 습도", "forecast/wind_scores.csv", "습도", "평균 차이", ["전날 그대로라면"], "전날 값 그대로", "%p", "날씨/예보"),
    ("가장 낮은 체감온도", "forecast/wind_scores.csv", "최저 체감", "평균 차이", ["전날 그대로라면"], "전날 값 그대로", "°C", "날씨/예보"),
    ("해가 나는 시간의 비율", "forecast/clear_scores.csv", None, "볕 차이(%p)", ["보통 볕이라면", "전날 그대로라면"], "보통 때나 전날 값", "%p", "날씨/예보"),
    ("눈이 쌓일 확률", "forecast/snow_scores.csv", None, "확률 점수", ["보통 때로 말했다면"], "보통 때의 비율", "점", "날씨/예보"),
    ("안개가 낄 확률", "forecast/fog_scores.csv", None, "확률 점수", ["보통 때로 말했다면"], "보통 때의 비율", "점", "날씨/예보"),
    ("석탄과 가스로 만드는 전기의 비중", "gen_forecast/scores.csv", None, "비중 오차", ["지난주와 같다면"], "지난주 같은 요일 값", "%p", "전기/발전원"),
]


def sheet(root):
    """[{이름, 단위, 갈래, 날 수, 처음, 끝, 빗나감, 기준, 기준 이름, 이긴 날}]. 기준이 적힌 날만 센다. 확률은 점수(0이면 다 맞음)에 100을 곱한다."""
    out = []
    for name, file, only, miss, rules, rule_name, unit, path in KINDS:
        f = Path(root) / file
        if not f.exists():
            continue
        s = pd.read_csv(f)
        rules = [c for c in rules if c in s]
        if not rules:
            continue
        s = s[(s["며칠 뒤"] == 1) & (s["값"] == only if only else True)].dropna(subset=[miss, *rules]).sort_values("날짜")
        s = s[pd.to_datetime(s["날짜"]) > pd.to_datetime(s["날짜"]).max() - pd.Timedelta(days=RECENT)]
        if s.empty:
            continue
        k = 100 if unit == "점" else 1
        rule = min(rules, key=lambda c: s[c].mean())
        out.append({"이름": name, "단위": unit, "갈래": path, "날 수": len(s), "처음": s["날짜"].iloc[0], "끝": s["날짜"].iloc[-1], "빗나감": round(float(s[miss].mean() * k), 2),
                    "기준": round(float(s[rule].mean() * k), 2), "기준 이름": rule_name, "이긴 날": int((s[miss] < s[rule]).sum())})
    return out


def behind(rows):
    return [r for r in rows if r["날 수"] >= LONG and r["빗나감"] > r["기준"]]


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--store", required=True)
    rows = sheet(a.parse_args().store)
    for r in rows:
        print(f"{r['이름']}: {r['날 수']}일, {r['빗나감']}{r['단위']} (기준 {r['기준']})")
    for r in behind(rows):
        print(f"::warning::{r['이름']} 예상이 {r['날 수']}일 동안 {r['기준 이름']}보다 더 빗나감")
