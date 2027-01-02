"""「내일 맑아?」 「주말에 날씨 좋아?」 「이번 주에 제일 맑은 날은?」 「어제 해 많이 났어?」 — 맑고 흐림.

값은 part4_forecast/clear_ahead.py가 자정 뒤에 내고 아침에 실제 값을 더하는 ask/clear.json의 것이고, 물을 때 받는다(live.Missing).
지난 해들은 past.write_air()의 ask/air_<해>.json에 있는 「해」(하루에 해가 난 시간)로 답한다.
구름을 눈으로 재는 곳은 몇 안 되어, 해가 떠 있는 동안 실제로 볕이 난 시간의 비율로 맑고 흐림을 가른다.
"""

import re
from datetime import date, timedelta

import pandas as pd

from . import old_air, sky, spots, sun, words
from .spots import short, un
from .wind import FILL, _values, when_of

SHEET = "ask/clear.json"
SUNNY, DARK = 55, 15  # 해가 떠 있는 동안 볕이 난 비율(%). part4_forecast/clear_ahead.py와 같은 선
GOOD = r"날씨\s*(?:가|는|도|이)?\s*(?:제일|가장|더|좀)?\s*(?:좋|괜찮|화창|나쁘|나쁠|나빠|궂)\S*|좋은\s*날씨\S*|날\s*(?:이|은)?\s*(?:좋을|좋아|궂)\S*"
ASK = (rf"(?<![가-힣])(?:맑|흐[린릴려림리])\S*|화창\S*|쨍쨍\S*|하늘(?:은|이|도)?\s*(?=어때|어떨|어떻|상태|파랗|맑|흐|보|예보|좋|$|\?)|구름\S*|일조\S*|햇[빛볕살]\S*|"
       rf"(?<![가-힣])해(?:가|는|도)?\s*(?:많이\s*|안\s*|잘\s*|오래\s*)*(?:나(?=[와올오요\s?]|$)|날까|났|난|비[치쳐칠]|볼\s*수|쨍)\S*|{GOOD}")
OTHER = (r"태양광|발전|전기|전력|수요(?!일)|요금|미세|먼지|황사|공기|오존|집값|아파트|전세|월세|주가|주식|경기\s*(?:는|가)|물|피부|눈이\s*맑|정신|머리|자외선|선크림|일출|일몰|해돋이|몇\s*시에?\s*(?:떠|뜨|지|져)|"
         r"인구|가게|카페|식당|충전|붐비|때문|이유|왜|관계|상관|체감|바람|습도|건조|기온\S*\s*(?:몇|얼마)|우산(?!동)|빨래|세차|(?<![가-힣])(?:비|눈)(?:가|이|는|랑|나)?\s*(?:와|오|올|온|왔)|흐[름르]")
STAR = r"(?<![가-힣])(?:별똥별|유성우|별자리|별|보름달|달)(?:이|을|은|도)?\s*(?:잘\s*|많이\s*)?(?:보[이일]|보여|볼\s*수|볼까)\S*(?:\s*있\S*)?"
PAST_YEAR = r"작년|지난해|재작년|지난\s*달|지난달|이번\s*달|올해|해마다|\d{4}\s*년|평년|예년|역대|보통|평소|몇\s*월|(?:어느|무슨)\s*달|(?:봄|여름|가을|겨울)(?=\s|에|의|$)|\d+\s*월(?!\s*\d)"
MORE = r"좋\S*|괜찮\S*|시간\S*|상태\S*|파랗\S*|보여\S*|보일\S*|볼\S*|끼\S*|껴\S*|낄\S*|나와\S*|나올\S*|날까\S*|났\S*|나들이\S*|소풍\S*|놀러\S*|산책\S*|여행\S*|가기\S*|비율\S*|확률\S*|며칠\S*|편\S*|동안"
CREDIT = "출처: 기상청 종관기상관측(ASOS), 미국 해양대기청 예보(GFS · GEFS)와 유럽중기예보센터 예보(ECMWF, CC BY 4.0)를 섞고 기상청 관측에 맞춰 고친 값"
HOW = f"해가 떠 있는 동안 볕이 난 시간이 {SUNNY}% 이상이면 맑음, {DARK}%보다 적으면 흐림, 그 사이는 구름이 끼었다 갰다 하는 날로 불렀습니다(이 프로그램이 정한 선). 기상청의 맑음 · 흐림은 구름의 양으로 정해 조금 다를 수 있습니다."
FOGGY = "안개는 앞이 1km도 보이지 않고 습도가 90% 이상이던 시각이 하루에 한 번이라도 있으면 낀 날로 셉니다. 자동으로 재는 값이라 관측 지점에서 떨어진 곳의 안개는 알 수 없습니다."
ASKS = ["내일 맑아?", "이번 주에 제일 맑은 날은?", "내일 가장 맑은 곳은?"]


def _no(text):
    return {"됨": False, "답": text, "예시": ASKS}


def light(day, lat):
    """그날 해가 떠 있는 시간."""
    a, b = sun.times(pd.Timestamp(day).date(), lat, 127.5)
    return (b - a) / 60


def call(v, past=False):
    """볕이 난 비율을 말로."""
    if past:
        return "맑았습니다" if v >= SUNNY else "흐렸습니다" if v < DARK else "구름이 끼었다 갰다 했습니다"
    return "맑" if v >= SUNNY else "흐리" if v < DARK else "구름이 끼었다 갰다 하"


BOTH = "낮에 볕이 나는 시간이 길겠지만, 비나 눈이 오는 때도 있을 수 있습니다."


def verdict(fair, dark, wet=None):
    """맑을 확률과 흐릴 확률 → 한마디. 볕은 낮만 보고 비나 눈은 밤까지 보므로, 둘 다 높으면 맑다고만 하지 않는다(「맑을 것으로 예상합니다. 눈이 올 확률은 55%입니다」)."""
    if wet is not None and wet >= 50 and fair >= 40 and fair >= dark:
        return BOTH
    if fair >= 60:
        return "맑을 것으로 예상합니다."
    if dark >= 60:
        return "흐릴 것으로 예상합니다."
    if fair >= 40 and fair >= dark:
        return "대체로 맑겠지만 구름이 낄 수 있습니다."
    if dark >= 40:
        return "흐릴 가능성이 높습니다."
    return "구름이 끼었다 갰다 할 것으로 예상합니다."


def hours(h):
    return "1시간이 안 되게" if h < 1 else f"{h:.0f}시간쯤"


def _mean(rows, at, stations, day):
    v = [rows[day][s] for s in stations if s in rows.get(day, {})]
    return sum(v) / len(v) if v else None


def _wet(data, day, stations):
    """그날 비나 눈이 올 확률. 없으면 None."""
    t = data.sky
    if not len(t):
        return None
    t = t[(t.index.get_level_values(0) == pd.Timestamp(day)) & t.index.isin(stations, level=1)]
    return float(t["비"].mean()) if len(t) else None


def reply(question, data, today):
    q = re.sub(r"(?<![가-힣])날씨\s*맑", "맑", words.spell(question))
    star = re.search(STAR, q)
    q = re.sub(STAR, "하늘 맑아", q) if star else q
    if data.live is None or not re.search(ASK, q) or re.search(OTHER, q):
        return None
    if re.search(rf"{PAST_YEAR}|{old_air.MONTH}", q):
        return years(q, data, today)
    d = data.live.get(SHEET)
    if not d or not d.get("날"):
        return _no("맑고 흐림의 예상을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    got = when_of(q, today, d["날"][0], d["날"][-1])
    if not got:
        return years(q, data, today)
    a, b, past, rest = got
    if not past and a == today + timedelta(days=1) and re.search(r"(?:이번\s*주|금주)(?!\s*말|\s*[월화수목금토일]요일)", q):
        a = today
    at = {s: i for i, s in enumerate(d["지점"])}
    said, rest = spots.find(rest, list(at))
    where = bool(re.search(spots.WHERE, rest))
    from .planner import cannot
    bare = re.sub("|".join([ASK, spots.WHERE, words.MOST, FILL, MORE]), " ", rest)
    if re.search(r"[가-힣]{2}", bare) and (small := spots.too_small(bare)):
        return _no(spots.no_small(small, "내일 서울 맑아?"))
    if re.search(r"[가-힣]{2}", bare) and (why := cannot(bare)):
        return _no(why)
    days = [f"{a + timedelta(days=i)}" for i in range((b - a).days + 1)]
    side = "실제" if past else "예상"
    v = _values(d, side, "해", days, at)
    if not v:
        if past:
            return years(q, data, today) if a < today - timedelta(days=2) else _no("그날 볕이 난 시간은 아직 없습니다. 어제 값은 오전 10시쯤 들어옵니다.")
        return _no(f"그날의 예상은 아직 없습니다. 지금은 {d['날'][-1]}까지 있습니다. 엿새 뒤까지만 답할 수 있습니다.")
    fair, dark = (_values(d, side, k, days, at) for k in ("맑음", "흐림")) if not past else ({}, {})
    have = sorted(v)
    when = have[0] if len(have) == 1 else f"{have[0]}~{have[-1]}"
    gloomy = bool(re.search(r"흐[린릴려림리]|구름|나쁘|나쁠|나빠|궂", q))
    nice = bool(re.search(GOOD, q))
    i = 0 if past else d["날"].index(have[0])
    how = [HOW] if past else [HOW, "맑을 확률은 볕이 그만큼 날 가능성입니다. " + d["성적"][i]]
    front = "낮 시간을 나눈 값은 없어 하루 전체로 답합니다. " if re.search(r"아침|오전|오후|저녁|(?<![가-힣])밤|새벽|출근|퇴근", q) else ""
    front += "밤하늘은 따로 맞히지 않아 낮의 맑고 흐림으로 답합니다. " if star else ""
    long = bool(re.search(r"일조|몇\s*시간|시간", q)) and not past
    unit = "해가 떠 있는 동안 볕이 난 비율"
    bar = lambda pairs, t=unit, end="%": {"꼴": "막대", "제목": f"{when} {t}" if len(have) == 1 else t, "단위": end, "x": [k for k, _ in pairs], "값": [{"이름": side, "y": [round(x) for _, x in pairs]}]}  # noqa: E731
    out = lambda text, chart=None: {"됨": True, "답": front + " ".join(text.split()), "읽은 뜻": f"{when} 맑고 흐림 {side}", "메모": ["출처: 기상청 종관기상관측(ASOS)" if past else CREDIT, *how], "줄": [], "그래프": [chart] if chart else [], "예시": [x for x in ASKS if x != question]}  # noqa: E731
    word = "흐" if gloomy else "맑"
    lead = {"맑": ("맑을", "맑았던"), "흐": ("흐릴", "흐렸던")}[word][past]
    chance, name_ = (dark, "흐릴") if gloomy else (fair, "맑을")
    order_by = v if past else chance
    flip = -1 if gloomy and past else 1
    say = lambda x: f"볕이 난 비율 {x:.0f}%" if past else sky.odds(x)  # noqa: E731
    rain = lambda day, at_: "" if past or (p := _wet(data, day, at_)) is None else f" 비나 눈이 올 확률은 {sky.odds(p)}입니다."  # noqa: E731
    which = len(have) > 1 and not where and (len(said) <= 1)
    if len(said) > 1:
        pairs = sorted(((k, m) for k, s in said if (n := [x for t in have if (x := _mean(order_by, at, s, t)) is not None]) and (m := sum(n) / len(n)) is not None), key=lambda p: -p[1] * flip)
        gap = abs(pairs[0][1] - pairs[-1][1])
        head = "거의 같습니다." if gap < 5 else f"{sky.ga(pairs[0][0])} {'가장' if len(pairs) > 2 else '더'} {'흐렸습니다' if past and gloomy else '맑았습니다' if past else ('흐릴' if gloomy else '맑을') + ' 것으로 예상합니다'}."
        return out(f"{when}에는 {head} {'해가 떠 있는 동안 볕이 난 비율은' if past else f'{name_} 확률은'} " + ", ".join(f"{k} {f'{x:.0f}%' if past else sky.odds(x)}" for k, x in pairs) + "입니다.", bar(pairs, unit if past else f"{name_} 확률"))
    name, stations = said[0] if said else ("전국", list(at))
    if which:
        line = [(x, m) for x in have if (m := _mean(order_by, at, stations, x)) is not None]
        pick = max(line, key=lambda p: p[1] * flip)
        text = f"{when} {name}에서 가장 {lead} 날은 {pick[0]}({say(pick[1]) if past else f'{name_} 확률 {sky.odds(pick[1])}'})입니다."
        if nice and not past and not gloomy:  # 날씨가 좋다는 말에는 비도 함께 본다
            both = [(x, m * (1 - (_wet(data, x, stations) or 0) / 100)) for x, m in line]
            pick = max(both, key=lambda p: p[1])
            text = f"{when} {name}에서 날씨가 가장 좋을 날은 {pick[0]}입니다. 맑을 확률은 {sky.odds(dict(line)[pick[0]])}입니다."
        text += rain(pick[0], stations) + " 나머지 " + ", ".join(f"{int(x[8:])}일 {f'{m:.0f}%' if past else sky.odds(m)}" for x, m in line if x != pick[0]) + "입니다."
        text += " 먼 날일수록 잘 맞지 않습니다." if not past and len(line) > 3 else ""
        return out(text, bar([(x[5:], m) for x, m in line], f"{name} {unit if past else f'{name_} 확률'}"))
    if where or not said or len(stations) > 1 and where:
        whole = {s: sum(m) / len(m) for s in stations if (m := [order_by[t][s] for t in have if s in order_by.get(t, {})])}
        order = sorted(whole.items(), key=lambda p: -p[1] * flip)
        if where:
            return out(f"{when}{f' {name}에서' if said else '에'} 가장 {lead} 곳은 {short(order[0][0])}({say(order[0][1])})입니다. 그다음은 " + ", ".join(f"{short(k)}({f'{x:.0f}%' if past else sky.odds(x)})" for k, x in order[1:5])
                       + f" 순입니다. {'' if past else f'괄호 안은 {name_} 확률이고, '}기상청 지점 {len(order)}곳을 비교했습니다.", bar([(short(k), x) for k, x in order[:10]], unit if past else f"{name_} 확률"))
        day = have[0]
        if past:
            sunny, grey = (sum(f(x) for x in v[day].values()) for f in (lambda x: x >= SUNNY, lambda x: x < DARK))
            n = len(v[day])
            head = "대부분 지역이 맑았습니다" if sunny >= .7 * n else "대부분 지역이 흐렸습니다" if grey >= .7 * n else "곳에 따라 달랐습니다"
            text = f"{day} 전국은 {head}. 기상청 지점 {n}곳 가운데 {sunny}곳이 맑고 {grey}곳이 흐렸습니다. 볕이 난 비율은 "
        else:
            n = len(fair[day])
            p, g = sum(fair[day].values()) / n, sum(dark[day].values()) / n
            head = "전국 대부분 지역이 맑을 것으로 예상합니다." if p >= 60 else "전국 대부분 지역이 흐릴 것으로 예상합니다." if g >= 60 else "전국이 대체로 흐릴 것으로 예상합니다." if g > 40 else "곳에 따라 맑거나 구름이 낄 것으로 예상합니다."
            text = f"{day} {head} {name_} 확률은 "
        if long:
            cities = [(c, v[day][c] / 100 * light(day, d["위도"][at[c]])) for c in spots.CITIES if c in v[day]]
            whole = sum(x / 100 * light(day, d["위도"][at[c]]) for c, x in v[day].items()) / len(v[day])
            return out(f"{day} 볕이 날 시간은 전국 평균 {whole:.1f}시간으로 예상합니다. 해가 떠 있는 시간은 {sun.span(light(day, 36.5) * 60)}입니다. " + ", ".join(f"{c} {x:.1f}시간" for c, x in cities) + "입니다.", bar(cities, "볕이 날 시간", "시간"))
        cities = [(c, order_by[day][c]) for c in spots.CITIES if c in order_by[day]]
        same = {sky.odds(x) for _, x in cities}
        tell = f"주요 도시 {len(cities)}곳이 모두 {same.pop()}" if not past and len(same) == 1 and len(cities) > 2 else ", ".join(f"{c} {f'{x:.0f}%' if past else sky.odds(x)}" for c, x in cities)
        return out(text + tell + "입니다." + rain(day, stations).replace("비나", "전국 평균으로 비나"), bar(cities, unit if past else f"{name_} 확률"))
    day = have[0]
    s = _mean(v, at, stations, day)
    lat = sum(d["위도"][at[x]] for x in stations) / len(stations)
    sunlit = s / 100 * light(day, lat)
    if past:
        return out(f"{day} {un(name)} {call(s, True)}. 볕이 난 시간은 {sunlit:.1f}시간으로, 해가 떠 있던 {sun.span(light(day, lat) * 60)}의 {s:.0f}%입니다." + (" 지점들을 평균한 값입니다." if len(stations) > 1 else ""))
    f, g = (_mean(x, at, stations, day) for x in (fair, dark))
    wet = _wet(data, day, stations)
    head = f"{day} {un(name)} {verdict(f, g, wet)}"
    if nice and wet is not None and wet >= 50:
        head = f"{day} {un(name)} 날씨가 좋지 않을 것으로 예상합니다."
    return out(f"{head} 맑을 확률은 {sky.odds(f)}, 흐릴 확률은 {sky.odds(g)}입니다. 볕은 {hours(sunlit)} 날 것으로 봅니다(해가 떠 있는 시간 {sun.span(light(day, lat) * 60)})." + rain(day, stations))


SEEN = {"정동진": "강릉", "간절곶": "울산", "호미곶": "포항", "해운대": "부산", "광안리": "부산", "성산일출봉": "성산", "향일암": "여수", "왜목마을": "서산", "정서진": "인천", "땅끝마을": "해남", "당진": "서산", "태안": "서산", "삼척": "동해", "독도": "울릉도"}  # 이름난 자리 → 하늘을 잰 지점
SEASIDE = ["정동진", "속초", "동해", "울진", "호미곶", "간절곶", "해운대", "향일암", "성산일출봉", "왜목마을", "땅끝마을", "울릉도"]
UNKNOWN = "구름이 낄지는 자료에 없어 해가 뜨고 지는 시각만 답합니다. "


FOG = r"(?<![가-힣])(?:짙은\s*)?안개\S*"
WORDS = {"맑음": "맑은", "흐림": "흐린", "안개": "안개 낀"}


def _percent(t, lat):
    """볕이 난 시간 → 해가 떠 있는 동안의 비율(%)."""
    long = {x: [light(day, x) for day in t.index] for x in {lat[s] for s in t}}
    return (t / pd.DataFrame({s: long[lat[s]] for s in t}, index=t.index) * 100).clip(0, 100)


def glance(data, day, stations=None):
    """날씨를 두루 물었을 때 붙이는 하늘 한 문장. 예상이 없으면 빈 글."""
    d = data.live.get(SHEET) if data.live is not None else None
    if not d or str(day) not in d.get("날", []):
        return ""
    at = {s: i for i, s in enumerate(d["지점"])}
    f, g = (_mean(_values(d, "예상", k, [str(day)], at), at, stations or list(at), str(day)) for k in ("맑음", "흐림"))
    wet = _wet(data, str(day), stations or list(at))
    said = "" if f is None else verdict(f, g, wet)
    return said and (f" {said}" if said == BOTH else f" 하늘은 {said}")


def sunrise(question, r, data, today):
    """해돋이를 볼 수 있을지 물으면 해 뜨는 시각의 답(r) 앞에 그날의 하늘 예상을 붙인다."""
    if not r or not r["됨"] or data.live is None or not re.search(rf"{sun.RISE}|{sun.SET}|(?<![가-힣])해", question) or not re.search(r"볼\s*수|보[일이]|보여|볼까|맑|구름|흐[릴려리]|갈\s*만", question):
        return r
    m = re.match(r"(\d{4}-\d\d-\d\d) (\S+?) *의 해 뜨고 지는 때|(\d{4}-\d\d-\d\d) (\S+?)의", r["읽은 뜻"])
    if not m:
        return best(r, data, today)
    day, name = m[1] or m[3], m[2] or m[4]
    place = SEEN.get(name, name)
    s = reply(f"{int(day[5:7])}월 {int(day[8:])}일 {place} 맑아?", data, today) if day >= str(today) else None
    text = r["답"].replace(UNKNOWN, "")
    if not s or not s["됨"]:
        return r
    head = s["답"].split(" 볕은 ")[0].replace(place, name, 1)
    return {**r, "답": f"{head} 하루 전체의 예상이라, 해가 뜨거나 질 때 지평선 가까이에 구름이 있을지는 알 수 없습니다. {text}", "메모": s["메모"] + r["메모"]}


def best(r, data, today):
    """「새해 첫날 해돋이 어디가 맑아」. 이름난 해돋이 자리마다 가장 가까운 관측 지점의 맑을 확률로 줄 세운다."""
    m, d = re.match(r"(\d{4}-\d\d-\d\d) 해 뜨는 때", r["읽은 뜻"]), data.live.get(SHEET)
    if not m or UNKNOWN not in r["답"] or not d or m[1] not in d.get("날", []) or m[1] < str(today):
        return r
    fair = _values(d, "예상", "맑음", [m[1]], {s: i for i, s in enumerate(d["지점"])}).get(m[1], {})
    order = sorted(((k, fair[s]) for k in SEASIDE if (s := SEEN.get(k, k)) in fair), key=lambda p: -p[1])
    if len(order) < 3:
        return r
    groups = {}
    for k, x in order:
        groups.setdefault(sky.odds(x), []).append(k)
    (top, names), *more = groups.items()
    text = f"{m[1]} 이름난 해돋이 자리 가운데 맑을 확률이 가장 높은 곳은 {', '.join(names)}입니다({top}). " if more else f"{m[1]} 이름난 해돋이 자리 {len(order)}곳의 맑을 확률은 모두 {top}입니다. "
    text += "그다음은 " + ", ".join(f"{', '.join(v)}({k})" for k, v in more[:3]) + "입니다. " if more else ""
    return {**r, "답": f"{text}하루 전체의 예상이라, 해가 뜰 때 지평선 가까이에 구름이 있을지는 알 수 없습니다. {r['답'].replace(UNKNOWN, '')}", "메모": [CREDIT, HOW, *r["메모"]]}


def years(q, data, today, fog=False):
    """지난 해들. 하루에 볕이 난 시간(「해」)과 안개가 낀 시간(「안개」)으로 맑은 날, 흐린 날, 안개 낀 날을 센다."""
    from .planner import _periods, cannot
    if not data.spot_years or not len(data.spots):
        return None
    if re.search(r"평년|예년|평소|보통", q):
        return _no(f"평년값(지난 서른 해의 평균)은 자료에 없습니다. {min(old_air.since(data))}년부터의 값은 답할 수 있습니다.")
    first, last = date(min(old_air.since(data)), 1, 1), data.spots.index.get_level_values(0).max().date()
    said, rest = spots.find(q, spots.names(data))
    where, month = bool(re.search(spots.WHERE, rest)), re.search(old_air.MONTH, rest)
    bare = re.sub(rf"{FOG if fog else ASK}|{old_air.MONTH}|{old_air.EVER}|며칠\S*|몇\s*(?:번|일)\S*|(?<![가-힣])날\S*", " ", rest)
    zero = pd.Series(0.0, index=pd.date_range(first, last))
    bare = words.plain("날씨 " + bare, today, zero, zero)
    try:
        ps = old_air.both_years(bare, _periods(bare, today, last), today, last)
    except ValueError:
        return None
    left = re.sub("|".join([spots.WHERE, words.MOST, FILL, MORE, r"중에?서?|사이|이랑|비교|차이|나요|이었\S*|였\S*|많\S*|적\S*|낀|꼈\S*|끼\S*"]), " ", bare)
    if small := spots.too_small(left):
        return _no(spots.no_small(small, "작년 서울 맑은 날 며칠이야?"))
    if why := cannot("날씨 " + left):
        return _no(why)
    if not ps and not (month or re.search(old_air.EVER, q)):
        return None
    ps = [(max(a, first), min(b, last)) for a, b in ps] or [(first, last)]
    if any(a > b for a, b in ps):
        return _no(f"그때의 값은 자료에 없습니다. {first}부터 {last}까지 있습니다.")
    try:
        ts = [old_air.table(data, "안개" if fog else "해", *p) for p in ps]
    except KeyError:  # 새 칸이 아직 안 실린 파일
        ts = [pd.DataFrame()]
    if any(t.empty for t in ts):
        return _no(f"그때의 값은 자료에 없습니다. {first}부터 {last}까지 있습니다.")
    here = [(k, s) for k, v in said if (s := [x for x in v if x in ts[0]])]
    if len(here) < len(said):
        return _no(f"{' · '.join(k for k, _ in said if k not in dict(here))}에는 그 값을 재는 곳이 없습니다.")
    total = not fog and re.search(r"일조|몇\s*시간|시간", q)
    kind = "안개" if fog else "흐림" if re.search(r"흐[린릴려림리]|구름|나쁘|나빴|궂", q) else "맑음"
    lat = {} if fog else {s: x for y in old_air.since(data) if (d := data.live.get(f"ask/air_{y}.json")) for s, x in zip(d["지점"], d.get("위도", []))}
    share = ts if fog else [_percent(t, lat) for t in ts]
    hit = [(t > 0 if kind == "안개" else t >= SUNNY if kind == "맑음" else t < DARK).astype(float).where(t.notna()) for t in share]
    word = WORDS[kind]
    place, cols = here[0] if here else ("전국", list(ts[0].columns))
    when, one = old_air.span(*ps[0]), len(hit[0]) == 1
    low = bool(re.search(r"적[은게]|덜", rest))
    credit = ["출처: 기상청 종관기상관측(ASOS)", FOGGY if fog else HOW]
    out = lambda text, chart=None: {"됨": True, "답": " ".join(text.split()), "읽은 뜻": f"{when} {word} 날", "메모": credit, "줄": [], "그래프": [chart] if chart else [], "예시": ASKS}  # noqa: E731
    bar = lambda title, pairs: {"꼴": "막대", "제목": title, "단위": "일", "x": [k for k, _ in pairs], "값": [{"이름": f"{word} 날", "y": [round(float(x), 1) for _, x in pairs]}]}  # noqa: E731
    count = lambda t, s: float(t[s].mean(axis=1).sum())  # noqa: E731
    say = lambda x: f"{x:.0f}일"  # noqa: E731
    mean = "" if len(cols) == 1 else f" 관측 지점 {len(cols)}곳의 평균입니다."
    if month:
        by = hit[0][cols].mean(axis=1).resample("MS").sum()
        by = by.groupby(by.index.month).mean().sort_values(ascending=low)
        return out(f"{when} {place}에서 {word} 날이 가장 {'적은' if low else '많은'} 달은 {by.index[0]}월({say(by.iloc[0])})입니다. 그다음은 " + ", ".join(f"{m}월({say(x)})" for m, x in by.iloc[1:4].items()) + " 순입니다." + mean, bar(f"{place} 달마다 {word} 날", [(f"{m}월", x) for m, x in by.sort_index().items()]))
    if len(ps) == 2:
        n = [count(h, [c for c in cols if c in h]) for h in hit]
        k = 0 if n[0] >= n[1] else 1
        head = f"{word} 날은 두 때가 비슷합니다." if abs(n[0] - n[1]) < .5 else f"{word} 날은 {old_air.span(*ps[k])}에 더 많았습니다."
        return out(f"{place}에서 {head} " + ", ".join(f"{old_air.span(*p)} {say(x)}" for p, x in zip(ps, n)) + "입니다." + mean, bar(f"{place} {word} 날", [(old_air.span(*p), x) for p, x in zip(ps, n)]))
    if len(here) > 1 and not one:
        v = sorted(((k, count(hit[0], s)) for k, s in here), key=lambda p: -p[1])
        return out(f"{when}에 {word} 날은 " + ", ".join(f"{k} {say(x)}" for k, x in v) + "입니다. " + ("거의 같습니다." if v[0][1] - v[-1][1] < 1 else f"{sky.ga(v[0][0])} {'가장' if len(v) > 2 else '더'} 많습니다."), bar(f"{when} {word} 날", v))
    if one:
        day, x = ps[0][0], ts[0].iloc[0]
        if fog:
            n = int((x[cols] > 0).sum())
            return out(f"{day} {place}에는 안개가 " + (("끼었습니다." if len(cols) == 1 else f"관측 지점 {len(cols)}곳 가운데 {n}곳에 끼었습니다.") if n else "끼지 않았습니다.") + (f" 안개가 낀 시간은 {x[cols].iloc[0]:.0f}시간입니다." if n and len(cols) == 1 else ""))
        v = float(share[0].iloc[0][cols].mean())
        return out(f"{day} {un(place)} {call(v, True)}. 볕이 난 시간은 {x[cols].mean():.1f}시간으로, 해가 떠 있던 동안의 {v:.0f}%입니다." + mean)
    if where:
        v = hit[0][cols].sum()[hit[0][cols].count() >= .9 * len(hit[0])].sort_values(ascending=low)
        return out(f"{when}{f' {place}에서' if here else '에'} {word} 날이 가장 {'적었던' if low else '많았던'} 곳은 {short(v.index[0])}({say(v.iloc[0])})입니다. 그다음은 " + ", ".join(f"{short(k)}({say(x)})" for k, x in v.iloc[1:5].items()) + f" 순입니다. 관측 지점 {len(v)}곳을 비교했습니다.",
                   bar(f"{when} {word} 날", [(short(k), x) for k, x in v.iloc[:10].items()]))
    n, whole = count(hit[0], cols), len(hit[0])
    text = f"{when} {place}에서 {word} 날은 {whole}일 가운데 {say(n)}입니다."
    if not fog:
        rest_ = {"맑음": ("흐린", share[0] < DARK), "흐림": ("맑은", share[0] >= SUNNY)}[kind]
        text += f" {rest_[0]} 날은 {say(count(rest_[1].astype(float), cols))}이고, 볕이 난 시간을 모두 더하면 {ts[0][cols].mean(axis=1).sum():,.0f}시간입니다."
    by = hit[0][cols].mean(axis=1).resample("MS").sum()
    if total:
        h = ts[0][cols].mean(axis=1)
        text = f"{when} {place}에서 볕이 난 시간은 모두 {h.sum():,.0f}시간이고, 하루 평균 {h.mean():.1f}시간입니다. 맑은 날은 {whole}일 가운데 {say(count(hit[0], cols))}입니다."
    if len(by) > 2 and not total:
        text += f" 가장 많았던 달은 {by.idxmax().year}년 {by.idxmax().month}월({say(by.max())})입니다."
    return out(text + mean, bar(f"{place} 달마다 {word} 날", [(f"{x:%Y-%m}", v) for x, v in by.items()]) if len(by) > 2 else None)
