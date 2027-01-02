"""「다음 주말 비 와?」 「열흘 뒤 서울 추워?」 — 엿새보다 먼 날의 기온과 비. 만든 날에서 두 주 뒤까지.

값은 part4_forecast/spots_far.py가 자정 뒤에 남기는 ask/far.json의 것이고, 물을 때 받는다(live.Missing). 물은 기간이 엿새 안에서 시작하면 앞쪽은
spots_sky.py의 예상(data.sky)을 잇는다. 이렇게 먼 날은 많이 빗나가므로 그맘때 값과 견주어 말하고, 얼마나 빗나가는지를 꼭 함께 말한다.
"""

import re
from datetime import timedelta

import pandas as pd

from . import hours, sky, spots, words

SHEET = "ask/far.json"
WARM = r"날씨|기온|온도|추[위워운웠울]|춥|더[위워운웠울]|덥|따뜻\S*|따듯\S*|몇\s*도|영[하상](?:으?로|권)?|최[저고]|일교차|한파|포근\S*|쌀쌀\S*|시원\S*"
NOT = r"전기|전력|수요|사용|소비|피크|부하|관계|상관|영향|가격|SMP|smp|발전|태양광|바람|풍속|태풍|습도|습하|체감|미세\s*먼지|안개|맑|흐[린릴려림리]|구름|일조|햇[빛볕]|자외선|일출|해돋이|열대야"
PAST = r"[왔았었렸웠였했]|작년|지난|재작년|어제|평년|비교|보다|이번\s*주(?!\s*말|\s*[월화수목금토일]요일)"
FILL = r"예보|예상|어떨까\S*|어때\S*|어떤\S*|어떻\S*|알려\S*|궁금\S*|여행\S*|놀러\S*|가려고\S*|가는데|갈\s*건데|나들이\S*|캠핑\S*|등산\S*|괜찮\S*|좋\S*|[추더]울까\S*|[추더]워\S*|춥\S*|덥\S*|내려\S*|떨어\S*|언제|(?:무슨|어느)\s*(?:날|요일)|날(?=\s|[?.!]|$)|하루|(?:날씨|기온|온도)(?:는|은|가|이|도)?|전국\S*|우리나라\S*|혹시|정도|쯤|에는|에(?=\s)"
RAINY = 10  # 비 확률은 만든 날에서 이만큼 뒤까지 있다
CREDIT = "출처: 미국 해양대기청의 31개 예보 평균(GEFS), 유럽중기예보센터의 51개 예보 평균과 AI 날씨 모델 AIFS(ECMWF, CC BY 4.0)를 기상청 관측에 맞춰 고친 값"
HOW = "이레보다 먼 날의 예상은 먼 날일수록 그맘때 값에 가까워지게 만듭니다. 그맘때 값은 2024년부터의 관측으로 셈했습니다. 2024~2026년으로 시험했을 때 평균기온이 빗나간 정도는 그맘때 값으로 짐작할 때보다 이레 뒤 33%, 열흘 뒤 20%, 두 주 뒤 11% 작았습니다."
ASKS = ["다음 주말 서울 비 와?", "열흘 뒤 추워?", "내일 비 와?"]
PART = "|".join(hours.PART.values())
NOON = r"(?:한|대)?(?<![가-힣])(?:한|대)?낮(?=에|엔|은|\s|기)"
COUNT = {7: "이레", 8: "여드레", 9: "아흐레", 10: "열흘", 11: "열하루", 12: "열이틀", 13: "열사흘", 14: "열나흘"}


def _no(text):
    return {"됨": False, "답": text}


def table(d, data):
    """(날짜, 지점) × 평균 · 최저 · 최고 · 비 · 그맘때. 엿새 뒤까지의 예상에 그 뒤를 잇는다."""
    at = pd.MultiIndex.from_product([pd.to_datetime(d["날"]), d["지점"]])
    far = pd.DataFrame({k: [v for row in rows for v in row] for k, rows in d["값"].items()}, index=at, dtype=float)
    near = data.sky[["최저", "최고", "비"]].copy()
    near["평균"] = data.spots_ahead.stack().reindex(near.index) if len(data.spots_ahead) else float("nan")
    near["평균"] = near["평균"].fillna(near[["최저", "최고"]].mean(axis=1))
    return pd.concat([near, far[~far.index.get_level_values(0).isin(near.index.get_level_values(0))]])


def width(d, ahead, stations, key="평균"):
    """열에 여덟이 드는 폭. 지점과 철마다 다르다. 지점을 대지 않으면 전국 지점의 평균."""
    at = min(max(ahead - 7, 0), len(d["날"]) - 1)
    each = d.get("그날 폭") if key == "평균" else d.get("끝의 폭", {}).get(key)
    if not each:  # 2027-01-01까지 만든 것
        return d["폭"][key][at]
    got = [w for s, w in zip(d["지점"], each[at]) if stations is None or s in stations]
    return sum(got) / len(got)


def whole(q, wet):
    """(하루의 때를 뺀 질문, 앞에 붙일 말). 이렇게 먼 날은 때마다의 예상이 없어 아침은 최저로, 낮은 최고로, 나머지는 하루로 답한다."""
    m = re.search(hours.OCLOCK, q) or re.search(PART, q) or re.search(NOON, q)
    if not m:
        return q, ""
    h, word = hours.clock(m) if "시" in m.re.groupindex else None, re.sub(r"(?:\s*(?:때|에))+$", "", m[0]).strip()
    early = 3 <= h <= 9 if h is not None else re.match(rf"{hours.PART['새벽']}|아침|{hours.GO}", word)
    noon = 12 <= h <= 17 if h is not None else re.match(r"점심|오후|[한대]?낮", word)
    end = re.search(r"최[저고]", q)
    key = "" if wet or end else "최저" if early else "최고" if noon else ""
    q = f"{q[:m.start()]} {key} {q[m.end():]}"
    return q, "" if end else f"이레 뒤부터는 {word}만 따로 예상하지 않아 {f'하루 {key}기온으로' if key else '하루 전체로'} 답합니다. "


def reply(question, data, today):
    q = words.spell(question)
    wet, warm = bool(re.search(rf"{sky.SKY}|{sky.UMBRELLA}|{sky.WASH}|{sky.LAUNDRY}", q)), bool(re.search(WARM, q))
    if data.live is None or not len(data.sky) or not (wet or warm) or re.search(rf"{NOT}|{PAST}|{sky.PILE}", q):
        return None
    q, front = whole(q, wet)
    got = sky.days(q, today)
    end = data.sky.index.get_level_values(0).max().date()
    if not got or got[1] <= end or not re.search(r"[가-힣\d]", q) or re.search(r"언제|며칠\s*(?:동안|간)", q) and got[0] <= today + timedelta(days=1):
        return None
    a, b, rest = got
    if a <= end and q != words.spell(question):  # 엿새 안은 때마다의 예상이 있다(hours.py · sky.py)
        return None
    said, rest = spots.find(rest, spots.names(data))
    where = bool(re.search(rf"{spots.WHERE}|어느\s*게", rest))
    if re.search(r"더\s*(?:추|더|따)", q) and not where and len(said) < 2:  # 「다음 주 더 추워져?」는 이번 주와 견주는 말이다(talk.outlook)
        return None
    from .planner import cannot
    bare = re.sub("|".join([sky.UMBRELLA, sky.LAUNDRY, sky.WASH, sky.SKY, WARM, spots.WHERE, r"어느\s*게", words.MOST, sky.FOLLOW, FILL]), " ", rest)
    if re.search(r"[가-힣]{2}", bare) and (small := spots.too_small(bare)):
        return _no(spots.no_small(small, "다음 주말 서울 비 와?"))
    if re.search(r"[가-힣]{2}", bare) and cannot(bare):
        return None
    d = data.live.get(SHEET)
    if not d or not d.get("날") or pd.Timestamp(d["날"][-1]).date() <= end:
        return None
    t, last, made = table(d, data), pd.Timestamp(d["날"][-1]).date(), pd.Timestamp(d["만든 날"]).date()
    if a > last:
        return _no(f"그날의 날씨 예상은 아직 없습니다. 지금은 {last}까지 있습니다. 날씨는 두 주 뒤까지만 답할 수 있습니다.")
    t = t[(t.index.get_level_values(0) >= pd.Timestamp(a)) & (t.index.get_level_values(0) <= pd.Timestamp(b))]
    days = [x.date() for x in t.index.get_level_values(0).unique()]
    when = f"{days[0]}" if len(days) == 1 else f"{days[0]}~{days[-1]}"
    ahead = (days[-1] - made).days
    key = m[0] if (m := re.search(r"최[저고]", q)) else "평균"
    wide = width(d, ahead, said[0][1] if len(said) == 1 else None, key)
    warn = f"{'마지막 날은 ' if len(days) > 1 else ''}아직 {COUNT.get(ahead, f'{ahead}일')} 남아 많이 바뀔 수 있습니다. 지난 예보로 시험했을 때 {key}기온은 열에 여덟이 {wide:.1f}°C 넘게 빗나가지 않았습니다."
    late = "" if b <= last else f" {last} 뒤는 아직 예상이 없습니다."
    out = lambda text, chart: {"됨": True, "답": " ".join(f"{front}{text} {warn}{late}".split()), "읽은 뜻": f"{when} 날씨 예상", "메모": [CREDIT, HOW], "줄": [], "그래프": [chart] if chart else [], "예시": [x for x in ASKS if x != question]}  # noqa: E731
    if where or len(said) > 1:
        return out(*rank(t, said, when, q, wet and not warm, days, made))
    name, stations = said[0] if said else ("전국", None)
    by = (t[t.index.isin(stations, level=1)] if stations else t).groupby(level=0).mean()
    text = f"{rain(by, name, when, made, q)} {heat(by, name, when, q, True)}" if wet else heat(by, name, when, q) + (" " + rain(by, name, when, made, q, True) if "날씨" in q else "")
    x = [f"{v:%m-%d}" for v in by.index]
    line = lambda k: {"이름": k, "점선": True, "y": [round(float(v), 1) for v in by[k]]}  # noqa: E731
    chart = None if len(by) < 3 else {"꼴": "선", "제목": f"{name} 최저 · 최고기온 예상", "단위": "°C", "x": x, "값": [line("최고"), line("최저")]}
    return out(text, chart)


TURN = r"풀[려리릴]\S*|누그러\S*|꺾[이여일]\S*|(?:추|더)워[지질져]\S*|(?:따뜻|따듯|포근|시원|쌀쌀)해[지질져]\S*"
LAST = r"(?:추위|더위|한파|폭염)\S*\s*(?:언제\s*까지\S*|며칠\s*(?:이나\s*)?|언제\s*끝\S*)(?:\s*(?:가|갈까|이어\S*|계속\S*)(?=\s|[?.!]|$))?"
STEP = 2.  # 사흘 평균이 이만큼(°C) 달라지면 추위나 더위가 꺾인 것으로 본다


def change(question, data, today):
    """「다음 주 더 추워져?」 「다음 주말이 이번 주말보다 추워?」 「추위 언제 풀려?」 — 지금과 견주는 말. 이번 주의 지난 날은 관측으로 잇는다."""
    q = words.spell(question)
    if data.live is None or not len(data.sky) or not len(data.spots) or re.search(rf"{NOT}|{sky.SKY}|작년|지난|어제|평년|제일|가장|요일|(?:어느|무슨)\s*날", q):
        return None
    when = re.search(r"언제|며칠", q) and (re.search(TURN, q) and re.search(r"추위|더위|날씨|기온|날[이은]?\s|한파|폭염", q) or re.search(LAST, q))
    weekend = re.search(r"다음\s*주말", q) and re.search(r"이번\s*주말", q)
    week = not weekend and re.search(r"다음\s*주(?!\s*말)", q) and re.search(rf"이번\s*주|[더덜]\s|{TURN}", q)
    if not when and not ((week or weekend) and re.search(rf"{WARM}|{TURN}", q)):
        return None
    said, rest = spots.find(q, spots.names(data))
    from .planner import cannot
    bare = re.sub("|".join([LAST, TURN, WARM, r"추위\S*|더위\S*|폭염\S*", r"(?:이번|다음)\s*주(?:말|에는|에|는|가|보다)*", r"(?:보다|더|덜|좀|이제|요즘|이번|이랑|랑|하고|와|과|비교\S*|비해\S*|대비|쯤)(?=\s|[?.!]|$)", FILL]), " ", rest)
    if len(said) > 1 or re.search(rf"{spots.WHERE}|어느\s*게", rest) or re.search(r"[가-힣]{2}", bare) and cannot(bare):
        return None
    d = data.live.get(SHEET)
    if not d or not d.get("날") or pd.Timestamp(d["날"][-1]) <= data.sky.index.get_level_values(0).max():
        return None
    name, stations = said[0] if said else ("전국", d["지점"])
    of = lambda t: t[t.index.isin(stations, level=1)].groupby(level=0).mean(numeric_only=True)  # noqa: E731
    t, real, made = of(table(d, data)), of(data.spots[["기온"]])["기온"], pd.Timestamp(d["만든 날"])
    t = t[t.index >= pd.Timestamp(today)]
    v = pd.concat([real[real.index < pd.Timestamp(today)], t["평균"]]).dropna()
    chart = {"꼴": "선", "제목": f"{name} 하루 평균기온", "단위": "°C"}
    if when:
        text, x, read = thaw(v[v.index >= pd.Timestamp(today)], name, bool(re.search(r"더위|폭염|더워|시원|쌀쌀", q)), today), v[v.index >= pd.Timestamp(today)], f"{today}~{v.index[-1]:%Y-%m-%d} 기온 변화 예상"
    else:
        monday, word = pd.Timestamp(today) - pd.Timedelta(days=today.weekday()), "주말" if weekend else "주"
        first, n = monday + pd.Timedelta(days=5 if weekend else 0), 2 if weekend else 7
        now, soon = (v[(v.index >= m) & (v.index < m + pd.Timedelta(days=n))] for m in (first, first + pd.Timedelta(days=7)))
        if len(now) < n - (0 if weekend else 2) or len(soon) < n:
            return None
        gap = round(soon.mean(), 1) - round(now.mean(), 1)
        span = lambda x: f"{on(x.index[0])}~{on(x.index[-1])}"  # noqa: E731
        text = f"다음 {word} {name} 기온은 이번 {word}" + ("와" if word == "주" else "과") + " 비슷할 것으로 예상합니다." if abs(gap) < .5 else f"다음 {word} {name} 기온은 이번 {word}보다 평균 {abs(gap):.1f}°C {'높을' if gap > 0 else '낮을'} 것으로 예상합니다."
        text += f" 하루 평균기온이 이번 {word}({span(now)})에는 {now.mean():.1f}°C, 다음 {word}({span(soon)})에는 {soon.mean():.1f}°C쯤입니다."
        text += "" if weekend else f" 다음 주에 가장 추울 날은 {on(soon.idxmin())}({soon.min():.1f}°C), 가장 따뜻할 날은 {on(soon.idxmax())}({soon.max():.1f}°C)입니다."
        x, read = v[(v.index >= first) & (v.index <= soon.index[-1])], f"다음 {word}와 이번 {word}의 기온 비교".replace("말와", "말과")
    ahead = (x.index[-1] - made).days
    wide = width(d, ahead, stations)
    text += f" 먼 날일수록 많이 바뀔 수 있습니다. 지난 예보로 시험했을 때 이만큼 먼 날({on(x.index[-1])})의 평균기온은 열에 여덟이 {wide:.1f}°C 넘게 빗나가지 않았습니다."
    return {"됨": True, "답": text, "읽은 뜻": read, "메모": [CREDIT, HOW], "줄": [], "예시": [k for k in ASKS if k != question],
            "그래프": [chart | {"x": [f"{k:%m-%d}" for k in x.index], "값": [{"이름": "평균기온", "점선": True, "y": [round(float(k), 1) for k in x]}]}]}


def thaw(v, name, cool, today):
    """추위가 풀리는(cool이면 더위가 꺾이는) 때. 앞으로 사흘의 평균에서 STEP 넘게 달라져 사흘 이어지는 첫날."""
    three, base = v.rolling(3).mean().shift(-2).dropna(), v.iloc[:3].mean()
    move = (base - three if cool else three - base)[1:]
    verb = "더위가 누그러질" if cool else "기온이 오를"
    start = f"앞으로 사흘 {name} 평균기온은 {base:.1f}°C쯤입니다."
    if cool and base < 22 or not cool and base > 15:
        return f"{start} 지금은 {'더위' if cool else '추위'}를 말할 때가 아닙니다."
    if move.max() < STEP:
        return f"{on(v.index[-1])}까지는 {name}에서 {verb} 때가 뚜렷이 보이지 않습니다. {start} 그 뒤로도 사흘 평균이 {STEP:.0f}°C 넘게 {'내려가는' if cool else '올라가는'} 때가 없습니다."
    day = move[move >= STEP].index[0]
    after = v[v.index > day + pd.Timedelta(days=2)]
    again = after[(after >= base) if cool else (after <= base)]
    text = f"{name}에서는 {on(day)}쯤부터 {verb} 것으로 예상합니다. {start} {on(day)}부터 사흘은 {three[day]:.1f}°C쯤입니다."
    return text + (f" 다만 {on(again.index[0])}쯤({again.iloc[0]:.1f}°C)에는 다시 {'더워질' if cool else '추워질'} 수 있습니다." if len(again) else "")


def on(x):
    return f"{x.month}월 {x.day}일"


def usual_gap(by):
    """그맘때 값이 있는 날들의 평균 차이. 없으면 None."""
    v = by.dropna(subset=["그맘때"])
    return float((v["평균"] - v["그맘때"]).mean()) if len(v) else None


def heat(by, name, when, q, short=False):
    """기온 한두 문장."""
    gap = usual_gap(by)
    frost = "" if "영하" not in q else f" {'최저기온이 가장 낮은 날은 ' + on(by['최저'].idxmin()) + '로, ' if len(by) > 1 else ''}{name} 평균으로 {'영하로 내려갈' if by['최저'].min() < 0 else '영하로 내려가지 않을'} 것으로 예상합니다."
    than = "" if gap is None else " 그맘때와 비슷합니다." if abs(gap) < .5 else f" 그맘때보다 {abs(gap):.1f}°C {'높습니다' if gap > 0 else '낮습니다'}."
    than += frost + (f" {'하루 ' if len(by) > 1 else ''}일교차는 {'평균 ' if len(by) > 1 else ''}{(by['최고'] - by['최저']).mean():.1f}°C쯤입니다." if "일교차" in q else "")
    if len(by) == 1:
        r = by.iloc[0]
        lead = "그날" if short else when
        if m := re.search(r"최[저고]", q):
            other = "최고" if m[0] == "최저" else "최저"
            return f"{lead} {name} {m[0]}기온은 {r[m[0]]:.1f}°C, {other}기온은 {r[other]:.1f}°C쯤으로 예상합니다. 평균기온은 {r['평균']:.1f}°C쯤입니다.{than}"
        return f"{lead} {name} 평균기온은 {r['평균']:.1f}°C쯤으로 예상합니다.{than} 최저 {r['최저']:.1f}°C, 최고 {r['최고']:.1f}°C쯤입니다."
    if m := re.search(r"최[저고]", q):
        v, near = by[m[0]], "" if short else when + "에 "
        if len(by) == 2:
            return f"{name} {m[0]}기온은 {on(v.index[0])} {v.iloc[0]:.1f}°C, {on(v.index[1])} {v.iloc[1]:.1f}°C쯤으로 예상합니다.{frost}"
        return f"{near}{name} {m[0]}기온이 가장 낮을 날은 {on(v.idxmin())}({v.min():.1f}°C), 가장 높을 날은 {on(v.idxmax())}({v.max():.1f}°C)로 예상합니다.{frost}"
    if len(by) == 2:
        return f"{'' if short else when + ' '}{name} 평균기온은 {on(by.index[0])} {by['평균'].iloc[0]:.1f}°C, {on(by.index[1])} {by['평균'].iloc[1]:.1f}°C쯤으로 예상합니다.{than} 이틀 가운데 가장 낮을 때가 {by['최저'].min():.1f}°C, 가장 높을 때가 {by['최고'].max():.1f}°C쯤입니다."
    cold, hot = by["평균"].idxmin(), by["평균"].idxmax()
    than = than.replace(" 그맘때", " 이레 뒤부터의 평균은 그맘때", 1) if by["그맘때"].isna().any() else than.replace(" 그맘때", " 이 기간의 평균은 그맘때", 1)
    return f"{'' if short else when + '에 '}{name}에서 가장 추울 날은 {on(cold)}(평균 {by['평균'].min():.1f}°C), 가장 따뜻할 날은 {on(hot)}({by['평균'].max():.1f}°C)로 예상합니다.{than}"


def rain(by, name, when, made, q, short=False):
    """비나 눈 한두 문장. 열흘 뒤보다 먼 날은 모른다고 하고 그맘때의 잦기를 말한다."""
    known = by.dropna(subset=["비"])
    often = lambda v: f"그맘때 {name}에는 열흘 가운데 {max(v / 10, 1):.0f}일꼴로 비나 눈이 왔습니다."  # noqa: E731
    if known.empty:
        return f"{'그날' if len(by) == 1 else '그 기간에'} 비나 눈이 올지는 아직 알 수 없습니다. 비는 열흘 뒤까지만 미리 짐작할 수 있습니다. {often(by['그맘때 비'].mean())}"
    kind = sky.what(known)
    kind = kind if len(known) == 1 and re.search(r"(?<![가-힣])[비눈]", q) and known["비"].max() >= 40 else "비나 눈" if known["최저"].min() < 4 else "비"
    if len(known) == 1:
        text = sky.will(known["비"].iloc[0], f"{'그날' if short else f'{known.index[0]:%Y-%m-%d}'} {name}에", kind)
    else:
        top = known["비"].sort_values(ascending=False)
        place = f"{'' if short else f'{known.index[0]:%Y-%m-%d}~{known.index[-1]:%Y-%m-%d} '}{name}에 {sky.ga(kind)}"
        text = (f"{place} 올 확률이 가장 높은 날은 {on(top.index[0])}({sky.odds(top.iloc[0])})입니다." if top.iloc[0] >= 30 else f"{place} 올 확률은 어느 날도 {sky.odds(max(top.iloc[0], 5))}를 넘지 않습니다.")
    return text + ("" if len(known) == len(by) else f" {on(known.index[-1])} 뒤에 비가 올지는 아직 알 수 없습니다.")


def rank(t, said, when, q, wet, days, made):
    """곳끼리 견주기 → (글, 그림)."""
    key = "비" if wet and t["비"].notna().any() else "최저" if "최저" in q else "최고" if "최고" in q else "평균"
    v = t[key].unstack().mean()
    v = pd.Series({k: v[s].mean() for k, s in said}) if len(said) > 1 else v[said[0][1]] if said and len(said[0][1]) > 1 else v
    low = key != "비" and (bool(re.search(spots.COLD, q)) or not re.search(spots.HOT, q)) or key == "비" and bool(re.search(sky.DRY, q))
    v = v.dropna().sort_values(ascending=low)
    say = (lambda x: sky.odds(x)) if key == "비" else (lambda x: f"{x:.1f}°C")
    word = "비나 눈이 올 확률이 가장 " + ("낮은" if low else "높은") if key == "비" else f"{key}기온이 가장 " + ("낮을" if low else "높을")
    text = (f"{when}에 {word} 곳은 {spots.short(v.index[0])}({say(v.iloc[0])})로 예상합니다. 그다음은 " + ", ".join(f"{spots.short(k)}({say(x)})" for k, x in v.iloc[1:5].items()) + " 순입니다.")
    if len(v) == 2:
        text = f"{when}에 {word.replace('가장', '더')} 곳은 {v.index[0]}({say(v.iloc[0])})로 예상합니다. {v.index[1]}{'은' if (ord(v.index[1][-1]) - 0xAC00) % 28 else '는'} {say(v.iloc[1])}입니다."
    text += " 비는 열흘 뒤까지의 날로만 견주었습니다." if key == "비" and (days[-1] - made).days > RAINY else " 비가 올지는 아직 알 수 없어 기온으로 견주었습니다." if wet and key != "비" else ""
    top = v.iloc[:10]
    return text, {"꼴": "막대", "제목": "비나 눈이 올 확률" if key == "비" else f"{key}기온 예상", "단위": "%" if key == "비" else "°C", "x": [spots.short(k) for k in top.index], "값": [{"이름": "예상", "y": [round(float(x), 1) for x in top]}]}
