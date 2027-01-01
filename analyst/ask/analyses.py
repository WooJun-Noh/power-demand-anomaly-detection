"""질문용 분석. 숫자는 모두 여기서 나오고, 각 분석은 (사실 dict, 마크다운 줄 목록)을 돌려준다.

요약     기간의 평균 · 최대 · 최소 · 평일/주말 평균
이상     detect.py 방법 A(앞뒤 4주 같은 요일·같은 시각)로 기간의 이상 구간
비교     두 기간의 평균 · 최대 차이
날씨관계  날마다 평균 수요와 기온 · 일조의 상관(평일만)
가격     기간의 SMP(육지) 평균 · 최고 · 최저와 하루 중 시간대별 평균
예측     하루 전 예측수요와 실제 수요의 차이(평균 절대 오차 · 가장 크게 빗나간 시각)
연도별   해마다의 평균 · 최대 · 최소와 앞 해 대비 증감
발전원   발전원 9가지의 평균 출력과 비중, 태양광이 가장 많았던 시각
"""

import re
from dataclasses import replace

import holidays
import numpy as np
import pandas as pd

from ..analyses import anomaly
from . import days as calendar, record

KINDS = {
    "요약": "기간의 시간별 수요 평균 · 최대(시각) · 최소(시각) · 평일 평균 · 주말 평균",
    "이상": "기간 안에서 앞뒤 4주 같은 요일·같은 시각보다 2.5표준편차 넘게 벗어난 구간(공휴일은 따로)과 날씨로 본 이유",
    "비교": "기간(시작~끝)과 비교 기간(비교_시작~비교_끝)의 평균 · 최대 수요와 차이",
    "날씨관계": "기간의 평일마다 평균 수요와 평균기온 · 일조시간의 상관계수와 기울기",
    "가격": "기간의 계통한계가격(SMP, 육지) 평균 · 최고(시각) · 최저(시각) · 평일/주말 평균 · 가장 비싼/싼 시간대",
    "가격예측": "우리 모델이 전날 오전에 낸 하루치 SMP(육지) 예측(가장 비쌀 · 쌀 시각)과, 실제 가격이 나온 시간의 오차",
    "며칠예측": "내일부터 두 주 뒤까지 날마다 가장 많이 쓸 시각과 그때 수요, 범위(우리 모델이 자정 뒤에 내고, 엿새 뒤까지는 낮 12시와 밤 9시 뒤에 고친 것)",
    "예측": "우리 모델이 자정에 낸 그날 수요 예측(가장 많이 쓸 시각)과, 기간의 하루 전 예측수요(전력거래소) · 우리 모델이 실제와 얼마나 달랐는지",
    "연도별": "기간에 걸친 해마다의 평균 · 최대(시각) · 최소와 앞 해 대비 평균 증감(여러 해의 추세)",
    "발전원": "기간의 발전원별(원자력 · 유연탄 · 국내탄 · 가스 · 유류 · 수력 · 양수 · 신재생 · 태양광) 평균 출력과 비중, 태양광 최대 시각",
}

WD = "월화수목금토일"


def mw(v):
    return f"{v:,.0f}MW"


def _slice(x, a, b):
    return x[pd.Timestamp(a):pd.Timestamp(b) + pd.Timedelta(hours=23)]


def workdays(index):
    """토 · 일요일도 공휴일도 아닌 날이면 True. 설 연휴는 평일이라도 공장이 쉬어, 섞으면 추운 날 전기를 덜 쓴 것처럼 보인다."""
    off = holidays.country_holidays("KR", years=sorted(set(index.year)))
    red = {d: d.date() in off for d in index.normalize().unique()}
    return (index.dayofweek < 5) & ~np.array([red[d] for d in index.normalize()], dtype=bool)


def _red(s):
    """시각별 값에 든, 평일인 공휴일의 날짜들."""
    off = holidays.country_holidays("KR", years=sorted(set(s.index.year)))
    return [f"{d.month}월 {d.day}일" for d in s.index.normalize().unique() if d.dayofweek < 5 and d.date() in off]


def _week_and_end(s):
    """공휴일을 뺀 평일과, 토 · 일요일의 값. 기간에 평일인 공휴일이 있었는지도."""
    work, end = workdays(s.index), s.index.dayofweek >= 5
    return s[work], s[end], bool((~work & ~end).any())


def _stats(s):
    s = s.dropna()
    return {"평균": round(s.mean()), "최대": round(s.max()), "최대 시각": f"{s.idxmax():%Y-%m-%d %H}시",
            "최소": round(s.min()), "최소 시각": f"{s.idxmin():%Y-%m-%d %H}시", "자료 시간": int(len(s))}


def summary(data, a, b, **_):
    s = _slice(data.demand, a, b).dropna()
    if s.empty:
        return None, ["물으신 때의 수요 자료는 아직 들어오지 않았습니다." if pd.Timestamp(b) >= data.demand.dropna().index[-1].normalize() else f"{a}~{b}에는 수요 자료가 없습니다."]
    f = _stats(s) | {"마지막 시각": f"{s.index[-1]:%Y-%m-%d %H}시", "마지막 값": round(s.iloc[-1])}
    if a == b and s.index[-1].hour < data.demand.index.hour.max():  # 하루의 한때만 남긴 자료(only_part)면 그때까지가 다 찬 것이다. 아직 다 지나지 않은 날은 지금까지가 많은 편인지 한 주 전 같은 시각들과 견준다
        before = data.demand.reindex(s.index - pd.Timedelta(days=7)).to_numpy()
        both = ~np.isnan(before)
        if s.index[-1] == data.demand.last_valid_index():  # 하루가 덜 지난 것이지 자료가 빈 것이 아니다
            f["지난 시간"] = len(s)
        if both.sum() >= 6 or both.any() and "지난 시간" in f:
            f["한 주 전보다(%)"] = round((s[both].sum() / before[both].sum() - 1) * 100, 1)
    else:  # 「많이 썼어?」에 답하려면 견줄 것이 있어야 한다. 짧으면 한 주 전, 길면 요일을 맞춘 한 해 전(364일)
        days = (pd.Timestamp(b) - pd.Timestamp(a)).days + 1
        shift = 7 if days <= 7 else 364 if days <= 100 else 0
        before = data.demand.reindex(s.index - pd.Timedelta(days=shift)).to_numpy() if shift else np.array([np.nan])
        both = ~np.isnan(before)
        if both.sum() >= min(8, data.demand.index.hour.nunique()) * days:  # 하루에 여덟 시간꼴은 겹쳐야 견준다. 「저녁」처럼 네 시간뿐인 때는 그 시간이 다 있어야 한다
            f["견줌"] = {"때": "일주일 전 같은 요일" if shift == 7 else "1년 전 같은 때", "차이(%)": round((s[both].sum() / before[both].sum() - 1) * 100, 1)}
    wk, we, red = _week_and_end(s)
    if len(wk):
        f["평일 평균"] = round(wk.mean())
        f |= {"공휴일 뺌": True} if red else {}
    if len(we):
        f["주말 평균"] = round(we.mean())
    if a != b:
        hour = s.groupby(s.index.hour).mean()
        f |= {"많이 쓰는 시간대": int(hour.idxmax()), "그때 평균": round(hour.max()),
              "적게 쓰는 시간대": int(hour.idxmin()), "그때 최소 평균": round(hour.min())}
    lines = [f"**{a}~{b} 요약** (자료 {f['자료 시간']}시간)", "",
             f"- 평균 {mw(f['평균'])} · 최대 {mw(f['최대'])}({f['최대 시각']}) · 최소 {mw(f['최소'])}({f['최소 시각']})"]
    if "평일 평균" in f and "주말 평균" in f:
        lines.append(f"- 평일 평균 {mw(f['평일 평균'])} · 주말 평균 {mw(f['주말 평균'])}")
    if "견줌" in f:
        lines.append(f"- {f['견줌']['때']}보다 평균 {f['견줌']['차이(%)']:+.1f}%")
    if "한 주 전보다(%)" in f:
        lines.append(f"- 마지막 값 {mw(f['마지막 값'])}({f['마지막 시각']}) · 지금까지 일주일 전 같은 시각보다 평균 {f['한 주 전보다(%)']:+.1f}%")
    if a != b:
        lines.append(f"- 시간대별 평균은 {f['많이 쓰는 시간대']}시가 가장 많고({mw(f['그때 평균'])}) {f['적게 쓰는 시간대']}시가 가장 적음({mw(f['그때 최소 평균'])})")
    return f, lines


def _years(x, a, b):
    """판정에 쓸 자료: 기간이 걸친 해 전체. z의 분모가 다른 해의 흔들림에 끌려가지 않게 한다.
    그해 자료가 300일이 안 되면(올해처럼 쌓는 중) 앞 해를 함께 쓴다."""
    first = pd.Timestamp(a).year
    y = x[f"{first}":f"{pd.Timestamp(b).year}"]
    if y.notna().sum() < 300 * 24:
        y = x[f"{first - 1}":f"{pd.Timestamp(b).year}"]
    return y


def yearly(data, a, b, **_):
    s = _slice(data.demand, a, b).dropna()
    # 며칠만 있는 해는 계절이 치우쳐 평균을 견줄 수 없으므로 뺀다
    years = [(y, v) for y, v in s.groupby(s.index.year) if len(v) >= 300 * 24]
    if len(years) < 2:
        return None, [f"{a}~{b}에 거의 온전한 해(300일 이상)가 둘이 안 되어 비교하지 않았습니다."]
    f = {"해": []}
    lines = [f"**{years[0][0]}~{years[-1][0]}년 연도별 수요**", "", "| 해 | 평균 | 앞 해 대비 | 최대(시각) | 최소(시각) |",
             "| --- | --- | --- | --- | --- |"]
    prev = None
    for y, v in years:
        r = _stats(v)
        r["해"] = int(y)
        r["증감(%)"] = round((r["평균"] / prev - 1) * 100, 1) if prev else None
        prev = r["평균"]
        f["해"].append(r)
        up = "-" if r["증감(%)"] is None else f"{r['증감(%)']:+.1f}%"
        lines.append(f"| {y} | {mw(r['평균'])} | {up} | {mw(r['최대'])}({r['최대 시각']}) | {mw(r['최소'])}({r['최소 시각']}) |")
    top = max(f["해"], key=lambda r: r["최대"])
    f["최대가 가장 큰 해"] = {"해": top["해"], "최대": top["최대"], "최대 시각": top["최대 시각"]}
    f["처음과 끝 평균 차이(%)"] = round((f["해"][-1]["평균"] / f["해"][0]["평균"] - 1) * 100, 1)
    lines += ["", f"- {f['해'][0]['해']}년에서 {f['해'][-1]['해']}년까지 평균 {f['처음과 끝 평균 차이(%)']:+.1f}% · "
              f"가장 컸던 순간 {top['최대 시각']} {mw(top['최대'])}"]
    return f, lines


def anomalies(data, a, b, **_):
    x = data.demand
    if _slice(x, a, b).dropna().empty:
        return None, [f"{a}~{b}에는 수요 자료가 없습니다."]
    d = anomaly.detect.classify(_years(x, a, b))
    d = anomaly.detect.add_weather(d, day=data.weather.dropna(subset=["일조"]))
    d = _slice(d, a, b)
    n = d["분류"].value_counts().to_dict()
    seg = anomaly.segments(d)
    f = {"이상 시간": int(n.get("이상", 0)), "공휴일(정상) 시간": int(n.get("공휴일(정상)", 0)),
         "판정 불가 시간": int(n.get("판정 불가", 0)), "전체 시간": int(len(d)), "구간 수": int(len(seg)),
         "이상 구간 수": int((seg["분류"] == "이상").sum()) if len(seg) else 0}
    lines = [f"**{a}~{b} 이상 판정** (전체 {f['전체 시간']}시간)", "",
             f"- 이상 {f['이상 시간']}시간 · 공휴일(정상) {f['공휴일(정상) 시간']}시간 · 판정 불가 {f['판정 불가 시간']}시간"]
    if f["이상 구간 수"]:
        # 표에는 |z| 상위 10개만 싣는다. 공휴일 구간이 그 10개를 다 채워도 답 문장이 가장 큰 「이상」을 쓸 수 있게 따로 둔다
        odd = seg[seg["분류"] == "이상"]
        f["그래프 구간"] = list(zip(odd["시작"], odd["끝"]))
        r = odd.sort_values("최대 |z|", ascending=False).iloc[0]
        f["가장 큰 이상 구간"] = {"시작": f"{r['시작']:%Y-%m-%d %H}시", "끝": f"{r['끝']:%Y-%m-%d %H}시",
                             "분류": r["분류"], "방향": r["방향"], "최대 z": float(r["최대 |z|"])}
    ok = d.dropna(subset=["값", "기준선"])
    if len(ok) >= .8 * len(d) and len(ok) >= 6 and not f["공휴일(정상) 시간"]:
        f["평균"] = round(float(ok["값"].mean()))
        f["평소보다(%)"] = round((ok["값"].mean() / ok["기준선"].mean() - 1) * 100, 1)
        lines.append(f"- 평소(앞뒤 4주의 같은 요일, 같은 시각)보다 평균 {f['평소보다(%)']:+.1f}%")
    if a == b:  # 판정할 자료가 모자란 날에는 한 주 전 같은 시각과라도 견준다
        s = _slice(x, a, b).dropna()
        week = x.reindex(s.index - pd.Timedelta(days=7)).dropna()
        s = s[(s.index - pd.Timedelta(days=7)).isin(week.index)]
        if len(s) >= 12:
            f["지난주보다(%)"] = round((s.mean() / week.mean() - 1) * 100, 1)
            lines.append(f"- 일주일 전 같은 시각({len(s)}시간)보다 평균 {f['지난주보다(%)']:+.1f}%")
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


def _month_end(d):
    return pd.Timestamp(d).is_month_end


def pair(x, a, b, a2, b2):
    """견줄 두 기간의 값과, 일부만 견주었으면 그 사실을 적은 말. x는 시각 → 값.

    올해처럼 자료가 군데군데 빈 기간을 온전한 해와 그대로 견주면 계절이 다른 때끼리 견주게 된다(12월 며칠과 지난해 전체).
    그래서 해만 다른 같은 때이거나 한 주 차이이고 어느 한쪽이 덜 찼으면, 요일을 맞춘 같은 시각에 두 쪽 자료가 다 있는 것만 남긴다."""
    s1, s2 = _slice(x, a, b).dropna(), _slice(x, a2, b2).dropna()
    if s1.empty or s2.empty:
        return s1, s2, ""
    if a == b and a2 == b2:
        both = set(s1.index.hour) & set(s2.index.hour)
        if len(s1) == len(s2) or not both:
            return s1, s2, ""
        return (s1[s1.index.hour.isin(both)], s2[s2.index.hour.isin(both)], f"두 날 모두 자료가 있는 {min(both)}~{max(both)}시만")
    size = [((pd.Timestamp(q) - pd.Timestamp(p)).days + 1) * x.index.hour.nunique() for p, q in ((a, b), (a2, b2))]
    gap = (pd.Timestamp(a) - pd.Timestamp(a2)).days
    if len(s1) >= .97 * size[0] and len(s2) >= .97 * size[1] and abs(size[0] - size[1]) <= 3 * 24 and not (abs(gap) >= 300 and size[0] != size[1] and not (_month_end(b) and _month_end(b2))):  # 30일까지인 12월을 31일까지인 지난해 12월과 그대로 견주지 않는다
        return s1, s2, ""
    if gap == 7 and size[0] == size[1] or abs(gap) >= 300 and min(abs(gap) % 365.25, 365.25 - abs(gap) % 365.25) <= 7:
        moved = s2.copy()
        moved.index = moved.index + pd.Timedelta(days=round(gap / 7) * 7)
        at = s1.index.intersection(moved.index)
        if len(at) >= 24 or a == b and len(at) >= 6:  # 1월 1일에 물은 「올해랑 작년 비교」는 하루뿐이다
            return s1[at], moved[at].set_axis(at - pd.Timedelta(days=round(gap / 7) * 7)), (
                f"요일과 시각을 맞춰, 두 기간 모두 자료가 있는 {at[0]:%Y-%m-%d}~{at[-1]:%Y-%m-%d}의 {len(at):,}시간만")
    if len(s1) < .9 * size[0] or len(s2) < .9 * size[1]:
        return s1, s2, f"자료가 있는 {len(s1):,}시간과 {len(s2):,}시간만"
    return s1, s2, ""


def compare(data, a, b, a2=None, b2=None, **_):
    if not (a2 and b2):
        return None, ["비교할 두 번째 기간이 없습니다."]
    s1, s2, same = pair(data.demand, a, b, a2, b2)
    if s1.empty or s2.empty:
        return None, [" ".join(f"{p}~{q}에는 수요 자료가 없어 비교하지 못했습니다." for s, p, q in ((s1, a, b), (s2, a2, b2)) if s.empty)]
    f1, f2 = _stats(s1), _stats(s2)
    diff = f1["평균"] - f2["평균"]
    rests = [_red(s) for s in (s1, s2)]  # 열흘에 하루꼴로 다를 때만 말한다. 한 달에 하루는 평균을 거의 바꾸지 않는다
    f = ({"쉰 날": rests} if abs(len(rests[0]) - len(rests[1])) * 240 >= max(len(s1), len(s2)) else {}) | {"기간": f1, "비교 기간": f2, "평균 차이": diff, "평균 차이(%)": round(diff / f2["평균"] * 100, 1),
         "최대 차이": f1["최대"] - f2["최대"]} | ({"견준 시각": same} if same else {})
    lines = [f"**{a}~{b} 와 {a2}~{b2} 비교**", "",
             "| 기간 | 평균 | 최대(시각) | 최소(시각) | 자료 시간 |", "| --- | --- | --- | --- | --- |",
             f"| {a}~{b} | {mw(f1['평균'])} | {mw(f1['최대'])}({f1['최대 시각']}) | {mw(f1['최소'])}({f1['최소 시각']}) | {f1['자료 시간']} |",
             f"| {a2}~{b2} | {mw(f2['평균'])} | {mw(f2['최대'])}({f2['최대 시각']}) | {mw(f2['최소'])}({f2['최소 시각']}) | {f2['자료 시간']} |",
             "", f"- 평균 차이 {diff:+,}MW({f['평균 차이(%)']:+.1f}%) · 최대 차이 {f['최대 차이']:+,}MW"]
    lines += [f"- {same} 비교함"] if same else []
    return f, lines


def weather_relation(data, a, b, **_):
    s = _slice(data.demand, a, b)
    day = s.groupby(s.index.normalize()).agg(["mean", "count"])
    day = day[(day["count"] == 24) & workdays(day.index)]["mean"]
    j = pd.concat([day.rename("수요"), data.weather[["일조", "기온"]]], axis=1, join="inner").dropna(subset=["수요", "기온"])
    seen = [("기온", "°C")] + ([("일조", "시간")] if j["일조"].notna().all() else [])  # 2024년은 기온만 있다
    if len(j) < 10:
        return None, [f"{a}~{b}에 수요와 날씨가 다 있는 평일(공휴일 제외)이 {len(j)}일뿐이라 상관계수를 계산하지 않았습니다(10일 이상 있어야 합니다)."]
    whole = int(workdays(pd.date_range(a, b)).sum())
    f = {"평일 수": int(len(j))} | ({"빠진 날": whole - len(j)} if len(j) < .9 * whole else {})
    lines = [f"**{a}~{b} 평일 {len(j)}일(공휴일 제외)의 하루 평균 수요와 날씨**", ""]
    for c, unit in seen:
        r = float(np.corrcoef(j[c], j["수요"])[0, 1])
        slope = float(np.polyfit(j[c], j["수요"], 1)[0])
        f[f"{c} 상관계수"] = round(r, 2)
        f[f"{c} 기울기(MW/{unit})"] = round(slope)
        lines.append(f"- {c}: 상관계수 {r:.2f} · {c} 1{unit} 오를 때 하루 평균 수요 {slope:+,.0f}MW(직선 맞춤)")
    lines.append("- 상관은 함께 움직인 정도일 뿐 원인을 말하지 않습니다. 기온은 여름엔 오를수록, 겨울엔 내릴수록 수요를 늘려 "
                 "1년을 한 번에 보면 상관이 약하게 나올 수 있습니다.")
    return f, lines


def won(v):
    return f"{v:,.2f}원/kWh"


def _part(v):
    """덜 찬 해라는 말. 「(12월 27일까지)」, 그사이 빠진 날이 많으면 「(12월 27일까지, 자료가 있는 306일)」."""
    last, days = v.index.max(), v.index.normalize().nunique()
    end = "" if last.dayofyear >= 365 else f"{last:%m월 %d일}까지"
    if days >= last.dayofyear * .97:
        return f"({end})" if end else ""
    return f"({end + ', ' if end else ''}자료가 있는 {days}일)"


def price(data, a, b, a2=None, b2=None, **_):
    s = _slice(data.smp["SMP"], a, b).dropna()
    if s.empty:
        return None, [f"{a}~{b}에는 SMP 자료가 없습니다."]
    f = {"평균": round(float(s.mean()), 2), "최고": round(float(s.max()), 2), "최고 시각": f"{s.idxmax():%Y-%m-%d %H}시",
         "최저": round(float(s.min()), 2), "최저 시각": f"{s.idxmin():%Y-%m-%d %H}시", "자료 시간": int(len(s))}
    wk, we, red = _week_and_end(s)
    if len(wk):
        f |= {"공휴일 뺌": True} if red else {}
        f["평일 평균"] = round(float(wk.mean()), 2)
    if len(we):
        f["주말 평균"] = round(float(we.mean()), 2)
    now = data.demand.dropna()
    if a == b and len(now) and now.index[-1].normalize() == s.index[-1].normalize() and s.index[-1] > now.index[-1] + pd.Timedelta(hours=1):  # 도매가격은 하루 전에 정해져, 아직 오지 않은 시각의 값도 있다
        f["정해진 값"] = True
    if a == b:  # 「왜 이렇게 싸」에는 정말 싼지부터 말해야 한다
        day = pd.Timestamp(a)
        past = data.smp["SMP"][day - pd.Timedelta(days=28):day - pd.Timedelta(hours=1)].dropna()
        if len(past) >= 20 * 24:
            f["지난 네 주 평균"] = round(float(past.mean()), 2)
        if rest := calendar.name(day.date()) if day.dayofweek < 5 else "주말" if day.dayofweek >= 5 else "":
            old = data.smp["SMP"][day - pd.Timedelta(days=365):day - pd.Timedelta(hours=1)].dropna()
            work = workdays(old.index)
            if len(old) >= 300 * 24:
                f["쉬는 날"] = {"이름": rest, "평일보다(%)": round(float(old[~work].mean() / old[work].mean() - 1) * 100, 1)}
    if 13 <= (pd.Timestamp(b) - pd.Timestamp(a)).days <= 62 and pd.Timestamp(b) >= data.smp["SMP"].dropna().index[-1].normalize() - pd.Timedelta(days=3):  # 「요즘 싼 편이야」. 지난 달을 물은 것은 요즘이 아니다
        old = data.smp["SMP"][pd.Timestamp(b) - pd.Timedelta(days=364):pd.Timestamp(b) + pd.Timedelta(hours=23)].dropna()
        then = data.smp["SMP"][pd.Timestamp(a) - pd.Timedelta(days=364):pd.Timestamp(b) - pd.Timedelta(days=364) + pd.Timedelta(hours=23)].dropna()
        if len(old) >= 300 * 24 and len(then) >= .8 * len(s):
            f["지난 1년과"] = {"1년 평균": round(float(old.mean()), 2), "1년 전 같은 때": round(float(then.mean()), 2)}
    by_h = s.groupby(s.index.hour).mean()
    f["가장 비싼 시간대"], f["가장 비싼 시간대 평균"] = int(by_h.idxmax()), round(float(by_h.max()), 2)
    f["가장 싼 시간대"], f["가장 싼 시간대 평균"] = int(by_h.idxmin()), round(float(by_h.min()), 2)
    lines = [f"**{a}~{b} SMP(육지)** (자료 {f['자료 시간']}시간)", "",
             f"- 평균 {won(f['평균'])} · 최고 {won(f['최고'])}({f['최고 시각']}) · 최저 {won(f['최저'])}({f['최저 시각']})"]
    if "평일 평균" in f and "주말 평균" in f:
        lines.append(f"- 평일 평균 {won(f['평일 평균'])} · 주말 평균 {won(f['주말 평균'])}")
    years = [(y, v) for y, v in s.groupby(s.index.year) if len(v) >= 300 * 24]
    if len(years) >= 2:
        f["해"] = [{"해": int(y), "평균": round(float(v.mean()), 2),
                    "까지": _part(v)} for y, v in years]
        lines += ["- 해마다 평균(300일 넘게 있는 해만): " + " · ".join(f"{r['해']}년{r['까지']} {won(r['평균'])}" for r in f["해"])]
    if a2 and b2:
        s1, s2, same = pair(data.smp["SMP"], a, b, a2, b2)
        if s2.empty:
            return None, [f"{a2}~{b2}에는 SMP 자료가 없어 비교하지 못했습니다."]
        m0, m = round(float(s1.mean()), 2), round(float(s2.mean()), 2)
        f["비교"] = {"앞 평균": m0, "평균": m, "차이": round(m0 - m, 2), "자료 시간": int(len(s2))} | ({"견준 시각": same} if same else {})
        lines.append(f"- {a2}~{b2} 평균 {won(m)}(자료 {len(s2)}시간) · 앞 기간과의 차이 {f['비교']['차이']:+,.2f}원/kWh" + (f" · {same} 비교함(앞 기간 평균 {won(m0)})" if same else ""))
    lines.append(f"- 하루 중 가장 비싼 때 {f['가장 비싼 시간대']}시({won(f['가장 비싼 시간대 평균'])}) · "
                 f"가장 싼 때 {f['가장 싼 시간대']}시({won(f['가장 싼 시간대 평균'])}) — 시간대별 평균")
    return f, lines


def price_forecast(data, a, b, **_):
    p = _slice(data.price_model, a, b).dropna() if len(data.price_model) else data.price_model
    if p.empty:
        return None, [f"{a}~{b}의 SMP 예측이 없습니다."]
    day = p.index.max().normalize()
    d = p[day:]
    f = {"예측한 날": f"{day:%Y-%m-%d}", "평균": round(float(d.mean()), 1), "가장 비쌀 시각": int(d.idxmax().hour), "그때 예측": round(float(d.max()), 1),
         "가장 쌀 시각": int(d.idxmin().hour), "그때 최소 예측": round(float(d.min()), 1)}
    wide = data.price_range.reindex(d.index).dropna() if len(data.price_range) else data.price_range
    if len(wide) == len(d):
        f["범위"] = {k: [round(float(v), 1) for v in wide.loc[at]] for k, at in (("비쌀 때", d.idxmax()), ("쌀 때", d.idxmin()))}
    lines = [f"**{f['예측한 날']}({WD[day.dayofweek]}) SMP 예측**", "",
             f"- 평균 {f['평균']:,}원/kWh · 가장 비쌀 때 {f['가장 비쌀 시각']}시 {f['그때 예측']:,}원/kWh · 가장 쌀 때 {f['가장 쌀 시각']}시 {f['그때 최소 예측']:,}원/kWh"]
    if "범위" in f:
        lines.append("- 열에 아홉이 드는 범위: " + " · ".join(f"{k} {a:,}~{b:,}원/kWh" for k, (a, b) in f["범위"].items()))
    j = pd.concat([p.rename("예측"), data.smp["SMP"].rename("실제")], axis=1, join="inner").dropna()
    if len(j):
        f["채점"] = {"시간": int(len(j)), "평균 절대 오차": round(float((j["실제"] - j["예측"]).abs().mean()), 1)}
        lines.append(f"- 실제 가격이 나온 {len(j)}시간의 평균 절대 오차 {f['채점']['평균 절대 오차']:,}원/kWh")
    else:
        f["실제 성적"] = record.after(data, "가격", 8.0)
    lines.append("- 지난 1년으로 시험한 평균 오차는 8.0원/kWh(평균 가격의 7.5%)입니다. 0원 가까이 갑자기 떨어지는 시간과 가장 비싼 시각은 잘 못 맞힙니다.")
    return f, lines


def coming_days(data, a, b, **_):
    """내일부터의 날마다: 가장 많이 · 적게 쓸 때와 범위. 믿을 수 있는 만큼만 100MW 단위로 낸다."""
    w = _slice(data.week, a, b).dropna()
    if w.empty:
        return None, [f"{a}~{b}의 수요 예측이 없습니다."]
    round100 = lambda v: int(round(v / 100) * 100)  # noqa: E731
    days = []
    for d, g in w.groupby(w.index.normalize()):
        p, wide = g["예측"], g["최대 폭(%)"].iloc[0] / 100
        days.append({"날": f"{d:%Y-%m-%d}({WD[d.dayofweek]})", "평균": round100(p.mean()), "가장 많이 쓸 시각": int(p.idxmax().hour), "최대": round100(p.max()),
                     "아래": round100(p.max() * (1 - wide)), "위": round100(p.max() * (1 + wide)),
                     "가장 적게 쓸 시각": int(p.idxmin().hour), "최소": round100(p.min()), "시험 오차(%)": round(float(g["오차율(%)"].iloc[0]), 1)})
    lines = ["**내일부터의 전력수요 예측**", ""] + [
        f"- {r['날']} 가장 많이 쓸 때 {r['가장 많이 쓸 시각']}시 {mw(r['최대'])}(범위 {mw(r['아래'])} ~ {mw(r['위'])}) · 하루 평균 {mw(r['평균'])}" for r in days]
    if len(days) == 1:  # 「많이 쓸까 적게 쓸까」는 견줄 것이 있어야 답이 된다
        day, rest = w.index[0].date(), calendar.name(w.index[0].date())
        if rest:
            days[0]["공휴일"] = rest
        # 공휴일은 바로 앞의 평일과, 다른 날은 공휴일이 아니었던 지난 같은 요일과 견준다. 2027년 1월 1일을 크리스마스와 견주면 거의 줄지 않는 것으로 나온다
        for back in range(1, 15) if rest else (7, 14, 21):
            d = day - pd.Timedelta(days=back)
            week = _slice(data.demand, d, d).dropna()
            if len(week) == 24 and not calendar.name(d) and not (rest and d.weekday() > 4):
                days[0] |= {"지난주 최대": round100(week.max()), "견준 날": "일주일 전 같은 요일" if back == 7 and not rest else f"{'평일인' if rest else f'공휴일이 아니었던'} {d.month}월 {d.day}일({WD[d.weekday()]})"}
                break
    days[0]["실제 성적"] = record.after(data, "수요", days[0]["시험 오차(%)"])
    return {"날마다": days}, lines + ["- 범위는 지난 자료로 시험했을 때 열에 아홉이 들어온 폭입니다."]


def forecast(data, a, b, **_):
    """전력거래소 예측 채점과, 우리 모델의 예측(가장 최근 날) · 채점. 한쪽만 있으면 있는 쪽만 싣는다."""
    f, lines = {}, []
    ours = _slice(data.model, a, b).dropna() if len(data.model) else data.model
    if len(ours):
        day = ours.index.max().normalize()
        p = ours[day:]
        f["우리 모델"] = {"예측한 날": f"{day:%Y-%m-%d}", "가장 많이 쓸 시각": f"{p.idxmax():%H}시", "그때 예측": round(float(p.max())),
                      "가장 적게 쓸 시각": f"{p.idxmin():%H}시", "그때 최소 예측": round(float(p.min()))}
        g = f["우리 모델"]
        lines += [f"**{g['예측한 날']}({WD[day.dayofweek]}) 우리 모델의 예측**", "",
                  f"- 가장 많이 쓸 때 {g['가장 많이 쓸 시각']} {mw(g['그때 예측'])} · 가장 적게 쓸 때 {g['가장 적게 쓸 시각']} {mw(g['그때 최소 예측'])}"]
        if len(data.fixed) and data.fixed.index[0].normalize() == day:
            x = data.fixed
            top = x["예측"].idxmax()
            seen = data.demand.reindex(p.index).dropna()
            g["고친 예측"] = {"부터": x.index[0].hour, "더 씀(%)": round(float((seen.mean() / p.reindex(seen.index).mean() - 1) * 100), 1) if len(seen) else None,
                          "가장 많이 쓸 시각": f"{top:%H}시", "예측": round(float(x.at[top, "예측"])),
                          "아래": round(float(x.at[top, "범위 아래"])), "위": round(float(x.at[top, "범위 위"])),
                          "가장 적게 쓸 시각": f"{x['예측'].idxmin():%H}시", "가장 적은 예측": round(float(x["예측"].min()))}
            lines.append(f"- 지금까지의 실제 값으로 고친 {g['고친 예측']['부터']}시 뒤의 예측: 가장 많이 쓸 때 {top:%H}시 {mw(x.at[top, '예측'])}"
                         f"(범위 {mw(x.at[top, '범위 아래'])} ~ {mw(x.at[top, '범위 위'])})")
        j = pd.concat([ours.rename("예측"), data.demand.rename("실제")], axis=1, join="inner").dropna()
        if len(j):
            e = (j["실제"] - j["예측"]).abs()
            g |= {"채점 시간": int(len(j)), "평균 절대 오차": round(float(e.mean())),
                  "평균 절대 오차(%)": round(float((e / j["실제"]).mean() * 100), 1)}
            lines.append(f"- 실제 값이 들어온 {g['채점 시간']}시간의 평균 절대 오차 {mw(g['평균 절대 오차'])}({g['평균 절대 오차(%)']:.1f}%)")
        lines.append("")
    official = _slice(data.smp["예측수요"], a, b) if len(data.smp) else pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    j = pd.concat([official.rename("예측"), data.demand.rename("실제")],
                  axis=1, join="inner").dropna()
    if j.empty:
        if f:
            return f, lines
        return None, [f"{a}~{b}에는 예측수요와 실제 수요가 함께 있는 시간이 없습니다."]
    if f and "채점 시간" in f["우리 모델"]:  # 두 예측은 같은 시간끼리 비교한다. 거래소의 한 달과 우리의 엿새를 나란히 적으면 어느 쪽이 나은지 잘못 읽힌다(2026-12-31)
        same = j[j.index.isin(ours.index)]
        if len(same) and len(same) < len(j):
            e = (same["실제"] - same["예측"]).abs()
            f["같은 시간"] = {"시간": int(len(same)), "모두": len(same) == f["우리 모델"]["채점 시간"], "평균 절대 오차": round(float(e.mean())), "평균 절대 오차(%)": round(float((e / same["실제"]).mean() * 100), 1)}
            lines += [f"- 그 가운데 {len(same)}시간을 전력거래소의 하루 전 예측은 평균 {mw(f['같은 시간']['평균 절대 오차'])}({f['같은 시간']['평균 절대 오차(%)']:.1f}%) 빗나감", ""]
    err = j["실제"] - j["예측"]
    ape = (err.abs() / j["실제"] * 100)
    worst = err.abs().idxmax()
    f |= {"자료 시간": int(len(j)), "평균 절대 오차": round(float(err.abs().mean())),
          "평균 절대 오차(%)": round(float(ape.mean()), 1), "평균 오차": round(float(err.mean())),
          "최대 오차 시각": f"{worst:%Y-%m-%d %H}시", "최대 오차": round(float(err[worst])),
          "그때 예측": round(float(j.loc[worst, "예측"])), "그때 실제": round(float(j.loc[worst, "실제"]))}
    side = "실제가 예측보다 많았던" if f["평균 오차"] > 0 else "실제가 예측보다 적었던"
    lines += [f"**{a}~{b} 전력거래소의 하루 전 예측수요와 실제 수요** (둘 다 있는 {f['자료 시간']}시간)", "",
              f"- 평균 절대 오차 {mw(f['평균 절대 오차'])}({f['평균 절대 오차(%)']:.1f}%) · "
              f"평균 오차 {f['평균 오차']:+,}MW({side} 쪽)",
              f"- 가장 크게 빗나간 때 {f['최대 오차 시각']}: 예측 {mw(f['그때 예측'])} · 실제 {mw(f['그때 실제'])} "
              f"(차이 {f['최대 오차']:+,}MW)",
              "- 예측은 육지+제주 합(slfd), 실제는 현재수급 API의 전국 값이라 정의가 조금 다를 수 있습니다."]
    return f, lines


def generation(data, a, b, **_):
    g = _slice(data.gen, a, b).dropna(how="all")
    if g.empty:
        return None, [f"{a}~{b}에는 발전원별 발전량 자료가 없습니다."]
    avg = g.mean().fillna(0)
    total = float(avg.sum())
    share = (avg / total * 100) if total else avg * 0
    order = avg.sort_values(ascending=False)
    f = {"자료 시간": int(len(g)), "합계 평균": round(total),
         "발전원": [{"이름": k, "평균": round(float(v)), "비중": round(float(share[k]), 1)} for k, v in order.items()]}
    f["1위"] = f["발전원"][0]
    if g["태양광"].notna().any():
        t = g["태양광"].idxmax()
        f["태양광 최대 시각"], f["태양광 최대"] = f"{t:%Y-%m-%d %H}시", round(float(g.loc[t, "태양광"]))
    lines = [f"**{a}~{b} 발전원별 발전량** (자료 {f['자료 시간']}시간, 시간 평균 출력)", "",
             "| 발전원 | 평균 | 비중 |", "| --- | --- | --- |"]
    lines += [f"| {r['이름']} | {mw(r['평균'])} | {r['비중']:.1f}% |" for r in f["발전원"]]
    lines += ["", f"- 합계 평균 {mw(f['합계 평균'])}"]
    if "태양광 최대" in f:
        lines.append(f"- 태양광이 가장 많았던 때 {f['태양광 최대 시각']}({mw(f['태양광 최대'])})")
    lines.append("- 계통기준(전력시장에 들어온 발전)이라 자가소비 태양광은 빠집니다. 단위는 응답 그대로(MW로 가정)입니다.")
    return f, lines


HOUR = re.compile(r"(?:(오전|아침|새벽|오후|저녁|밤|낮)\s*)?(?<!\d)(\d{1,2})시(?!간)")


def asked_hour(question):
    """질문이 말한 시각(0~23) 하나. 없거나 여럿이면 None."""
    found = HOUR.findall(question)
    if len(found) != 1:
        return None
    part, h = found[0][0], int(found[0][1])
    if h < 12 and (part in ("오후", "저녁") or (part == "낮" and h < 6) or (part == "밤" and h > 5)):
        h += 12
    elif h == 12 and part in ("오전", "새벽", "밤"):
        h = 0
    return h % 24 if h <= 24 else None


# 때를 가리키는 말 → 시각. 「낮은」 「낮았」 「아침」의 활용이 아닌 것만 읽는다
PARTS = {"출근 시간": (7, 9), "퇴근 시간": (17, 19), "새벽": (0, 5), "아침": (6, 8), "오전": (6, 11), "점심": (11, 13), "낮": (9, 17), "오후": (12, 17), "저녁": (18, 21), "밤": (20, 23)}
PART = re.compile(r"((?<!출)(?:출근|퇴근)(?=\s|길|때)|새벽|아침|오전|점심|(?:한|대)?낮|오후|저녁|밤)(?=에|엔|의|과|와|이랑|랑|은|이|하고|보다|때|시간|까지|\s|\?|$)(?!은\s*(?:날|때|시간)|\s*\d)")


def asked_part(question):
    """「새벽」처럼 하루의 한때만 물었으면 (이름, 첫 시각, 끝 시각). 없거나 여럿이면 None."""
    found = {m[1][-1] if m[1].endswith("낮") else m[1] + " 시간" * m[1].endswith("근") for m in PART.finditer(question)}
    if len(found) != 1 or HOUR.search(question):
        return None
    name = found.pop()
    return name, *PARTS[name]


GROUPS = {"요일": r"(?<![월화수목금토일])요일", "계절": r"계절",
          "달": r"(?:무슨|어느|어떤|쓰는|쓴|썼던|싼|쌌던|비싼|비쌌던|높은|낮은|적은|많은)\s*달(?=[은이\s?.!]|$)|몇\s*월|월별|달마다|달별|매달"}
SEASONS = ["봄", "여름", "가을", "겨울"]


def asked_group(question):
    """「무슨 요일」 「월별」 「어느 계절」처럼 갈래끼리 견주는 물음이면 그 갈래 이름, 아니면 빈 문자열."""
    return next((k for k, p in GROUPS.items() if re.search(p, question)), "")


def by_group(s, name):
    """갈래마다의 하루 평균 [[이름, 평균], …]. 스무 시간 넘게 있는 날만 쓰고, 날이 모자란 갈래는 뺀다."""
    day = s.groupby(s.index.normalize()).agg(["mean", "count"])
    day = day[day["count"] >= 20]["mean"]
    if day.empty:
        return []
    key, least = {"요일": (day.index.dayofweek, 4), "달": (day.index.month, 20), "계절": ((day.index.month % 12) // 3, 60)}[name]
    label = {"요일": lambda k: f"{WD[k]}요일", "달": lambda k: f"{k}월", "계절": lambda k: SEASONS[(k - 1) % 4]}[name]
    g = day.groupby(key).agg(["mean", "count"])
    return [[label(int(k)), round(float(r["mean"]), 2)] for k, r in g.iterrows() if r["count"] >= least]


def best_guess(data):
    """자정 예측에서 고친 시간은 고친 값으로 바꾼 것."""
    return data.fixed["예측"].combine_first(data.model) if len(data.fixed) else data.model


def only_part(data, part):
    """수요와 가격을 그 시각들만 남긴 자료."""
    keep = lambda x: x[(x.index.hour >= part[1]) & (x.index.hour <= part[2])] if len(x) else x  # noqa: E731
    return replace(data, demand=keep(data.demand), smp=keep(data.smp), model=keep(data.model), fixed=keep(data.fixed), week=keep(data.week), price_model=keep(data.price_model))


def run(question, steps, data):
    """계획한 분석을 차례로 돌려 [(계획, 사실, 줄들), …]을 낸다."""
    out = []
    part = asked_part(question)
    for st in steps:
        try:
            use = part if st["종류"] in ("요약", "비교", "가격", "가격예측", "예측", "며칠예측") else None
            f, lines = RUN[st["종류"]](only_part(data, use) if use else data, st["시작"], st["끝"], a2=st["비교_시작"], b2=st["비교_끝"])
            if f and use:
                f["하루의 한때"] = f"{use[0]}({use[1]}~{use[2]}시)"
                lines = [f"{f['하루의 한때']}만 본 값입니다.", ""] + lines
                if st["종류"] == "요약" and st["시작"] != st["끝"]:  # 「저녁에 전기 많이 써?」는 하루의 다른 때와 견주어야 답이 된다
                    s = _slice(data.demand, st["시작"], st["끝"]).dropna()
                    s = s[s.groupby(s.index.normalize()).transform("count") >= 20]
                    now = s[(s.index.hour >= use[1]) & (s.index.hour <= use[2])]
                    if len(now):
                        f["하루 평균보다(%)"] = round((now.mean() / s.mean() - 1) * 100, 1)
                        lines.append(f"- 하루 전체 평균보다 {f['하루 평균보다(%)']:+.1f}%")
            if f and st["종류"] == "이상":
                f["물은 말"] = question
            group = asked_group(question) if st["종류"] in ("요약", "가격") and not st["비교_시작"] else ""
            if f and group:
                price_ = st["종류"] == "가격"
                f["갈래"] = {"이름": group, "값": by_group(_slice(data.smp["SMP"] if price_ else data.demand, st["시작"], st["끝"]).dropna(), group)}
                lines += ["", f"| {group} | 평균 |", "| --- | --- |"] + [f"| {k} | {won(v) if price_ else mw(v)} |" for k, v in f["갈래"]["값"]]
            h = asked_hour(question)
            src = {"요약": data.demand, "가격": data.smp["SMP"], "예측": best_guess(data), "가격예측": data.price_model,
                   "며칠예측": data.week["예측"] if len(data.week) else None}.get(st["종류"])
            if f and h is not None and src is not None and len(src):
                s = _slice(src, st["시작"], st["끝"]).dropna()
                s = s[s.index.hour == h]
                if len(s):
                    v = float(s.mean())
                    f["물은 시각"] = {"시": h, "값": round(v, 2) if st["종류"].startswith("가격") else round(v), "날 수": int(len(s))}
        except Exception as err:  # noqa: BLE001 — 한 분석이 실패해도 나머지 분석과 보고서는 낸다
            f, lines = None, [f"{st['종류']} 분석({st['시작']}~{st['끝']})이 실패했습니다: "
                              f"{type(err).__name__}: {' '.join(str(err).split())[:160]}"]
        out.append((st, f, lines))
    return out


RUN = {"요약": summary, "이상": anomalies, "비교": compare, "날씨관계": weather_relation,
       "가격": price, "가격예측": price_forecast, "예측": forecast, "며칠예측": coming_days, "연도별": yearly, "발전원": generation}
