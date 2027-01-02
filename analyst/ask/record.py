"""「예측 얼마나 맞아?」에 답하고, 앞날의 답 끝에 실제로 낸 예상의 성적을 붙인다. 지난 자료로 시험한 점수만 말하면 지금 그만큼 맞는 것처럼 읽힌다.

기온과 비의 성적은 part4_forecast/spots_score.py가 날마다 재어 pack.json의 「성적」으로 온다. 전력과 도매가격은 pack.json에 함께 있는 예측과 실제 값으로 여기서 센다.
"""

import re

import pandas as pd

LEAST, EARLY = 3, 14  # 이보다 적은 날은 말하지 않는다 · 이보다 적으면 이르다고 밝힌다
MADE = r"예측|예보|예상|모델|인공\s*지능|AI"
SURE = r"오차|정확|맞|빗나|틀|적중|믿을|신뢰|성적"
SKY = r"기온|온도|날씨|(?<![가-힣])(?:비|눈|강수)(?=[가는도를\s]|$)"
ELSE = (r"전기|전력|수요|도매|SMP|가격|값|태양광|발전|원전|석탄|미세\s*먼지|먼지|공기|집|아파트|전세|주가|주식|코스피|코스닥|나스닥|환율|달러|금리|실적|이익|출생|아기|인구|폐업|물가|실업|고용|바람|습도|체감|안개|맑|해돋이|"
        r"태풍|상관|평소|이상|기름|휘발유|경유|금값|충전")
TOO_FEW = " 아직 며칠뿐이라 잘 맞는지 판단하기는 이릅니다."


def _pair(said, real):
    """예측과 실제가 24시간 다 있는 날만."""
    j = pd.concat([said.rename("예측"), real.rename("실제")], axis=1, join="inner").dropna() if len(said) and len(real) else pd.DataFrame(columns=["예측", "실제"])
    return j[j.groupby(j.index.normalize())["예측"].transform("size") == 24] if len(j) else j


def power(data):
    """(날 수, 시간마다 빗나간 %). 그날 0시에 낸 예측."""
    j = _pair(data.model, data.demand)
    return (len(j) // 24, float(((j["예측"] - j["실제"]).abs() / j["실제"]).mean() * 100)) if len(j) >= LEAST * 24 else None


def price(data):
    """(날 수, 시간마다 빗나간 원). 전날 오전에 낸 예측."""
    j = _pair(data.price_model, data.smp["SMP"])
    return (len(j) // 24, float((j["예측"] - j["실제"]).abs().mean())) if len(j) >= LEAST * 24 else None


def sky(data, key):
    """하루 앞서 낸 지역 날씨 예상의 성적. key는 평균 · 최저 · 최고 · 비."""
    r = ((data.marks or {}).get("값", {}).get(key) or {}).get("1")
    return r if r and r["날 수"] >= LEAST else None


def after(data, kind, tested=99):
    """앞날의 답 끝에 붙일 한 문장. 셀 날이 모자라면 빈 문자열. tested는 그 답이 말한 시험 때의 점수."""
    if kind == "기온":
        r = sky(data, "평균")
        return f" 실제로 하루 앞서 낸 지역별 예상은 최근 {r['날 수']}일 동안 평균 {r['빗나감']:.1f}°C 빗나갔습니다." if r else ""
    if kind == "최저최고":
        a, b = sky(data, "최저"), sky(data, "최고")
        return f" 실제로 하루 앞서 낸 예상은 최근 {a['날 수']}일 동안 최저기온이 평균 {a['빗나감']:.1f}°C, 최고기온이 {b['빗나감']:.1f}°C 빗나갔습니다." if a and b else ""
    got = power(data) if kind == "수요" else price(data)
    if not got:
        return ""
    more = " 빗나가, 시험 때보다 많이 빗나가고 있습니다." if got[1] > tested * 1.4 else " 빗나갔습니다."
    if kind == "수요":
        return f" 실제로 그날 0시에 낸 예측은 최근 {got[0]}일 동안 시간마다 평균 {got[1]:.1f}%{more}"
    return f" 실제로 내놓은 예측은 최근 {got[0]}일 동안 평균 {got[1]:.1f}원/kWh{more}"


def _rain(r):
    better = r["맞힌 비율"] - r["한쪽만 말했다면"]
    return (f"비나 눈이 올지는 지점 97곳의 {r['맞힌 비율']:.0f}%에서 맞혔습니다. 어디나 {'온다' if r['온 곳'] > r['날 수'] * 97 / 2 else '안 온다'}고만 말했다면 {r['한쪽만 말했다면']:.0f}%입니다."
            + (" 그보다 나은 것이 거의 없습니다." if better < 2 else ""))


def _table(data):
    rows = []
    for k, name in (("평균", "평균기온"), ("최저", "최저기온"), ("최고", "최고기온")):
        if r := sky(data, k):
            rows.append(f"| {name} | {r['빗나감']:.1f}°C | {r['그맘때라면']:.1f}°C | {r['전날 그대로라면']:.1f}°C |")
    return ["| 하루 앞서 낸 예상 | 평균 빗나감 | 그맘때 값으로 짐작하면 | 전날 값 그대로면 |", "| --- | --- | --- | --- |", *rows] if rows else []


def _weather(data, wet):
    t, low, high, rain = (sky(data, k) for k in ("평균", "최저", "최고", "비"))
    if not (t and low and high and rain):
        return None
    warm = f"하루 앞서 낸 평균기온 예상은 최근 {t['날 수']}일 동안 평균 {t['빗나감']:.1f}°C 빗나갔습니다. 최저기온은 {low['빗나감']:.1f}°C, 최고기온은 {high['빗나감']:.1f}°C입니다."
    worse = [n for n, r in (("평균기온", t), ("최저기온", low), ("최고기온", high)) if r["빗나감"] > r["그맘때라면"]]
    warm += f" {', '.join(worse)}은 그맘때 값으로 짐작하는 것보다 더 빗나갔습니다." if worse else " 그맘때 값으로 짐작하는 것보다 덜 빗나갔습니다."
    parts = [f"하루 앞서 낸 예상으로 최근 {rain['날 수']}일을 세면 {_rain(rain)}", warm] if wet else [warm, _rain(rain)]
    return " ".join(parts) + (TOO_FEW if t["날 수"] < EARLY else "")


SINCE, BEGAN = "ask/since.json", r"(?:맞|맞추|맞히|들어맞)기\s*시작|언제(?:부터|쯤|쯤부터)?\s*(?:잘\s*)?(?:맞(?:아|을|는|춰|혀|히|추)|들어맞)"


def began(q, data):
    """「예측이 언제부터 맞기 시작했어?」. 기준과 판정은 part6_ahead/since.py가 날마다 잰 것을 그대로 옮긴다."""
    if not re.search(BEGAN, q) or not re.search(MADE + "|" + ELSE, q) or data.live is None:
        return None
    from .live import eun  # live가 이 파일을 먼저 부르므로 여기서 가져온다
    got = (data.live.get(SINCE) or {}).get("갈래")
    if not got:
        return None
    word = next((w for w in ("주가", "ETF", "집값", "출생", "기온", "달러", "금리", "물가") if w in q or w == "집값" and re.search(r"아파트|집", q) or w == "달러" and "환율" in q), None)
    some = {k: v for k, v in got.items() if word and word in k} or got
    hit = {k: v for k, v in some.items() if v["판정"] == "맞기 시작함"}
    near = {k: v for k, v in some.items() if v["판정"] == "조짐"}
    some_seen = sum(1 for v in some.values() if v["겨룸"])
    day = lambda s: f"{s[:4]}년 {int(s[5:7])}월 {int(s[8:10])}일"
    what = f"{word} 예측 {len(some)}가지" if len(some) < len(got) else f"모든 예측 {len(got)}가지"
    if hit:
        k, v = max(hit.items(), key=lambda x: x[1]["밑천"])
        text = f"{what} 가운데 {len(hit)}가지가 맞기 시작했습니다. {eun(k)} {day(v['시작한 때'])}쯤부터로 봅니다."
    elif near:
        text = f"아직 맞기 시작했다고 할 것은 없고, {what} 가운데 {len(near)}가지가 조짐을 보입니다({', '.join(list(near)[:3])})."
    elif some_seen:
        text = f"아직 맞기 시작했다고 말할 수 없습니다. {what} 가운데 결과가 나온 것은 {some_seen}가지입니다."
    else:
        text = f"아직 모릅니다. {what} 모두 미리 낸 예측의 결과가 나오지 않았습니다."
    rows = [f"| {k} | {v['겨룸']} | {v.get('이긴 수', 0)} | {v['판정']} |" for k, v in sorted(some.items(), key=lambda x: -x[1].get("밑천", 0)) if v["겨룸"]][:15]
    return {"됨": True, "답": text + " 지금 값 그대로라고 짐작하는 것보다 꾸준히 나은지를 봅니다.", "읽은 뜻": "예측이 맞기 시작한 때", "줄": ["| 예측 | 견준 횟수 | 나았던 횟수 | 판정 |", "| --- | --- | --- | --- |", *rows] if rows else [],
            "메모": ["미리 내고 고치지 않은 예측만 셉니다. 우연히 몇 번 맞은 것을 가리려고, 결과가 나오기 전인 2027년 1월 2일에 기준을 정했습니다."], "그래프": [], "예시": ["기온 예측 얼마나 맞아?", "전기 예측은 얼마나 맞아?"]}


def reply(q, data):
    """「기온 예측 얼마나 맞아?」 「예측 정확도 알려줘」. 전기처럼 따로 답하는 갈래가 있으면 None."""
    if r := began(q, data):
        return r
    if not re.search(MADE, q) or not re.search(SURE, q) or re.search(ELSE, q) or re.search(r"내일|모레|글피|다음|이번\s*주|주말", q):
        return None
    about = re.search(SKY, q)
    if about:
        text, day = _weather(data, re.search(r"비|눈|강수", about[0])), re.search(r"어제|그제|지난", q)
        if not text:
            return {"됨": False, "답": "날씨 예상이 얼마나 맞았는지는 아직 셀 만큼 쌓이지 않았습니다."}
        text = ("하루만 따로 세지 않고 최근 며칠을 묶어 답합니다. " if day else "") + text
    elif re.search(r"어제|오늘|그제", q):  # 전력의 그날 성적을 답하는 갈래가 있다
        return None
    else:
        p, w, t, rain = power(data), price(data), sky(data, "평균"), sky(data, "비")
        said = [f"전력 사용은 시간마다 평균 {p[1]:.1f}%" if p else "", f"전기 도매가격은 {w[1]:.1f}원/kWh" if w else "", f"지역의 평균기온은 {t['빗나감']:.1f}°C" if t else ""]
        if not any(said):
            return None
        n = min(x for x in (p and p[0], w and w[0], t and t["날 수"]) if x)
        text = f"실제로 내놓은 예상은 최근에 {', '.join(filter(None, said))} 빗나갔습니다. " + (_rain(rain) if rain else "") + (TOO_FEW if n < EARLY else "")
    chart = [{"꼴": "막대", "제목": "하루 앞서 낸 평균기온 예상이 빗나간 크기", "단위": "°C", "x": [f"{int(d[0][5:7])}/{int(d[0][8:])}" for d in data.marks["날"]], "값": [{"이름": "빗나감", "y": [d[1] for d in data.marks["날"]]}]}] if (data.marks or {}).get("날") else []
    return {"됨": True, "답": text, "읽은 뜻": "예상이 맞은 정도", "메모": ["출처: 직접 만든 모델, 기상청 종관기상관측(ASOS)" + ("" if about else ", 한국전력거래소"), "하루가 시작되기 전이나 시작될 때 낸 예상을 고치지 않고 두었다가 실제 값과 비교했습니다."],
            "줄": _table(data), "그래프": chart, "예시": ["전기 예측은 얼마나 맞아?", "도매가격 예측은 얼마나 맞아?", "태양광 예측 얼마나 맞아?"]}
