"""질문용 분석 넷. 숫자는 모두 여기서 나오고, 각 분석은 (사실 dict, 마크다운 줄 목록)을 돌려준다.

요약     기간의 평균 · 최대 · 최소 · 평일/주말 평균
이상     detect.py 방법 A(앞뒤 4주 같은 요일·같은 시각)로 기간의 이상 구간
비교     두 기간의 평균 · 최대 차이
날씨관계  날마다 평균 수요와 기온 · 일조의 상관(평일만)
"""

import numpy as np
import pandas as pd

from ..analyses import anomaly

KINDS = {
    "요약": "기간의 시간별 수요 평균 · 최대(시각) · 최소(시각) · 평일 평균 · 주말 평균",
    "이상": "기간 안에서 앞뒤 4주 같은 요일·같은 시각보다 2.5표준편차 넘게 벗어난 구간(공휴일은 따로)과 날씨로 본 이유",
    "비교": "기간(시작~끝)과 비교 기간(비교_시작~비교_끝)의 평균 · 최대 수요와 차이",
    "날씨관계": "기간의 평일마다 평균 수요와 평균기온 · 일조시간의 상관계수와 기울기",
}
WD = "월화수목금토일"


def mw(v):
    return f"{v:,.0f}MW"


def _slice(x, a, b):
    return x[pd.Timestamp(a):pd.Timestamp(b) + pd.Timedelta(hours=23)]


def _stats(s):
    s = s.dropna()
    return {"평균": round(s.mean()), "최대": round(s.max()), "최대 시각": f"{s.idxmax():%Y-%m-%d %H}시",
            "최소": round(s.min()), "최소 시각": f"{s.idxmin():%Y-%m-%d %H}시", "자료 시간": int(len(s))}


def summary(data, a, b, **_):
    s = _slice(data.demand, a, b).dropna()
    if s.empty:
        return None, [f"{a}~{b}에는 수요 자료가 없습니다."]
    f = _stats(s)
    wk = s[s.index.dayofweek < 5]
    we = s[s.index.dayofweek >= 5]
    if len(wk):
        f["평일 평균"] = round(wk.mean())
    if len(we):
        f["주말 평균"] = round(we.mean())
    lines = [f"**{a}~{b} 요약** (자료 {f['자료 시간']}시간)", "",
             f"- 평균 {mw(f['평균'])} · 최대 {mw(f['최대'])}({f['최대 시각']}) · 최소 {mw(f['최소'])}({f['최소 시각']})"]
    if "평일 평균" in f and "주말 평균" in f:
        lines.append(f"- 평일 평균 {mw(f['평일 평균'])} · 주말 평균 {mw(f['주말 평균'])}")
    return f, lines


def anomalies(data, a, b, **_):
    x = data.demand
    if _slice(x, a, b).dropna().empty:
        return None, [f"{a}~{b}에는 수요 자료가 없습니다."]
    d = anomaly.detect.classify(x)
    d = anomaly.detect.add_weather(d, day=data.weather)
    d = _slice(d, a, b)
    n = d["분류"].value_counts().to_dict()
    seg = anomaly.segments(d)
    f = {"이상 시간": int(n.get("이상", 0)), "공휴일(정상) 시간": int(n.get("공휴일(정상)", 0)),
         "판정 불가 시간": int(n.get("판정 불가", 0)), "전체 시간": int(len(d)), "구간 수": int(len(seg)),
         "이상 구간 수": int((seg["분류"] == "이상").sum()) if len(seg) else 0}
    lines = [f"**{a}~{b} 이상 판정** (전체 {f['전체 시간']}시간)", "",
             f"- 이상 {f['이상 시간']}시간 · 공휴일(정상) {f['공휴일(정상) 시간']}시간 · 판정 불가 {f['판정 불가 시간']}시간"]
    if len(seg):
        top = seg.reindex(seg["최대 |z|"].sort_values(ascending=False).index).head(10)
        f["구간"] = []
        lines += ["", "| 시작 | 끝 | 분류 | 방향 | 최대 z(절댓값) | 이유 |", "| --- | --- | --- | --- | --- | --- |"]
        for _, r in top.iterrows():
            f["구간"].append({"시작": f"{r['시작']:%Y-%m-%d %H}시", "끝": f"{r['끝']:%Y-%m-%d %H}시",
                             "분류": r["분류"], "방향": r["방향"], "최대 z": float(r["최대 |z|"])})
            lines.append(f"| {r['시작']:%Y-%m-%d}({WD[r['시작'].dayofweek]}) {r['시작']:%H}시 | {r['끝']:%H}시 | "
                         f"{r['분류']} | {r['방향']} | {r['최대 |z|']:.2f} | {r['이유']} |")
        if len(seg) > 10:
            lines.append(f"\n가장 크게 벗어난 10개만 실었습니다(전체 {len(seg)}개).")
    return f, lines


def compare(data, a, b, a2=None, b2=None, **_):
    if not (a2 and b2):
        return None, ["비교할 두 번째 기간이 없습니다."]
    s1, s2 = _slice(data.demand, a, b).dropna(), _slice(data.demand, a2, b2).dropna()
    if s1.empty or s2.empty:
        return None, [f"{a}~{b} 또는 {a2}~{b2}에 수요 자료가 없습니다."]
    f1, f2 = _stats(s1), _stats(s2)
    diff = f1["평균"] - f2["평균"]
    f = {"기간": f1, "비교 기간": f2, "평균 차이": diff, "평균 차이(%)": round(diff / f2["평균"] * 100, 1),
         "최대 차이": f1["최대"] - f2["최대"]}
    lines = [f"**{a}~{b} 와 {a2}~{b2} 비교**", "",
             "| 기간 | 평균 | 최대(시각) | 최소(시각) | 자료 시간 |", "| --- | --- | --- | --- | --- |",
             f"| {a}~{b} | {mw(f1['평균'])} | {mw(f1['최대'])}({f1['최대 시각']}) | {mw(f1['최소'])}({f1['최소 시각']}) | {f1['자료 시간']} |",
             f"| {a2}~{b2} | {mw(f2['평균'])} | {mw(f2['최대'])}({f2['최대 시각']}) | {mw(f2['최소'])}({f2['최소 시각']}) | {f2['자료 시간']} |",
             "", f"- 평균 차이 {diff:+,}MW({f['평균 차이(%)']:+.1f}%) · 최대 차이 {f['최대 차이']:+,}MW"]
    return f, lines


def weather_relation(data, a, b, **_):
    s = _slice(data.demand, a, b)
    day = s.groupby(s.index.normalize()).agg(["mean", "count"])
    day = day[(day["count"] == 24) & (day.index.dayofweek < 5)]["mean"]
    j = pd.concat([day.rename("수요"), data.weather], axis=1, join="inner").dropna()
    if len(j) < 10:
        return None, [f"{a}~{b}에 수요와 날씨가 다 있는 평일이 {len(j)}일뿐이라 상관을 내지 않았습니다(10일 이상 필요)."]
    f = {"평일 수": int(len(j))}
    lines = [f"**{a}~{b} 평일 {len(j)}일의 하루 평균 수요와 날씨**", ""]
    for c, unit in (("기온", "°C"), ("일조", "시간")):
        r = float(np.corrcoef(j[c], j["수요"])[0, 1])
        slope = float(np.polyfit(j[c], j["수요"], 1)[0])
        f[f"{c} 상관계수"] = round(r, 2)
        f[f"{c} 기울기(MW/{unit})"] = round(slope)
        lines.append(f"- {c}: 상관계수 {r:.2f} · {c} 1{unit} 오를 때 하루 평균 수요 {slope:+,.0f}MW(직선 맞춤)")
    lines.append("- 상관은 함께 움직인 정도일 뿐 원인을 말하지 않습니다. 기온은 여름엔 오를수록, 겨울엔 내릴수록 수요를 늘려 "
                 "1년을 한 번에 보면 상관이 약하게 나올 수 있습니다.")
    return f, lines


RUN = {"요약": summary, "이상": anomalies, "비교": compare, "날씨관계": weather_relation}
