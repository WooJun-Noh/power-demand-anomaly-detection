"""분석으로 가기 전에 답할 것: 인사와 쓰는 법, 낱말 뜻, 지난 날씨. 아니면 None을 돌려준다."""

import re
from datetime import timedelta

import pandas as pd

from . import ahead, sky, spots, words
from .easy import HOME_ASKS, PLACE_ASKS, POWER_ASKS, STOCK_ASKS

HELLO = r"(?:안녕\S*|하이|헬로우?|hi|hello|반가\S*|도움말|사용법|help|처음\s*(?:왔|이|인|뵙|써)\S*|테스트|뭐\s*하는\s*(?:곳|데|사이트|거)\S*|(?:너|넌|너는)?\s*(?:뭐|뭘)\s*(?:할\s*(?:줄|수)\s*(?:알|있)|알)\S*|너\S?\s*(?:누구|뭐)\S*)"
THANKS = r"(?:(?:정말|너무|진짜|아주|잘|덕분에)\s*)*(?:고마\S*|고맙\S*|감사\S*|땡큐|thanks?|수고\S*|최고(?:야|예요|네\S*)|(?:봤|썼|알겠|알았)(?:어|습니다|네)\S*)"
MADE = r"(?:이거|이건|여기|여긴|너|넌|너는|이\s*(?:사이트|화면|앱))?\s*(?:누가|누구가|어디서|언제)\s*(?:만들|만든|운영)\S*(?:\s*(?:거|것)\S*)?"
NAME = r"(?:시리우스\s*넛|siriusnaut)(?:이?라는\s*(?:게|건|것은|곳은))?(?:이|가|은|는|을|를)?"  # 화면에는 Siriusnaut로만 쓰지만 한글로 물어도 알아듣는다
SITE = rf"(?:{NAME}\s*(?:(?:뭐|뭔|무슨|무엇|어떤|알려|설명|소개)\S*(?:\s*(?:하는|뜻|말|곳|데|거|사이트|앱|서비스|줘|해)\S*)*)?|이\s*(?:사이트|화면|앱)\S?\s*(?:뭐|뭔|무슨|무엇|어떤|설명|소개)\S*(?:\s*(?:하는|곳|데|거|사이트|앱|줘|해)\S*)*)"
FROM = r"(?:자료|데이터|숫자|값|출처)\S*\s*(?:어디|뭐|출처|믿)\S*(?:\s*\S+)?"
CAN = r"(?:여기|여긴|여기서|여기선|너|넌|너는|이거|이건)?\s*(?:뭐|뭘|무엇을?|무슨|어떤|어떻게)\s*(?:(?:것|거|걸|질문)을?\s*)?(?:물어|물을|질문|할\s*수|답할|해\s*줄|알려\s*줄|써|쓰는)[^전]*"
TERMS = [  # (낱말, 뜻, 이어서 물을 것)
    (r"SMP|도매\s*가격|계통\s*한계\s*가격", "도매가격(SMP)은 발전소가 전기를 팔 때 받는 값입니다. 시간마다 달라지고, 집에서 내는 전기요금과는 다릅니다. 이곳에서 보여 드리는 값은 제주를 뺀 육지 가격입니다.",
     ["내일 도매가격 예측은?", "작년과 올해 1월 도매가격 비교"]),
    (r"MW|메가\s*와트", "MW(메가와트)는 한순간에 전기를 얼마나 쓰고 있는지 나타내는 단위입니다. 1MW는 1,000W 전열기 1,000대를 한꺼번에 켠 것과 같습니다.", POWER_ASKS[:2]),
    (r"k[Ww]h|킬로와트시", "kWh(킬로와트시)는 쓴 전기의 양을 나타내는 단위입니다. 1,000W 전열기를 한 시간 켜면 1kWh입니다. 전기요금 고지서에 나오는 사용량도 이 단위로 적혀 있습니다.", ["내일 도매가격 예측은?"]),
    (r"전력\s*수요|수요", "전력수요는 그 시각에 전국에서 쓰고 있는 전기를 모두 더한 것입니다. 한국전력거래소가 5분마다 내는 값을 한 시간씩 평균해서 보여 드립니다.", POWER_ASKS[:2]),
    (r"발전원", "발전원은 무엇으로 전기를 만드는지를 가리킵니다. 원자력, 유연탄, 국내탄, 가스, 유류, 수력, 양수, 신재생, 태양광 아홉 가지로 나눕니다.", ["어제 원자력 비중은?"]),
    (r"전세가율", "전세가율은 전세금이 집값의 몇 퍼센트인지를 나타냅니다. 전세가율이 70%라면 1억 원짜리 집의 전세금이 7,000만 원이라는 뜻입니다.", HOME_ASKS),
    (r"코스피\s*200", "코스피 200은 유가증권시장의 대표 종목 200개로 만든 주가지수입니다.", STOCK_ASKS),
    (r"코스피", "코스피는 유가증권시장에 오른 회사들의 주가를 하나로 묶어 나타낸 지수입니다.", STOCK_ASKS),
    (r"코스닥", "코스닥은 코스닥시장에 오른 회사들의 주가를 하나로 묶어 나타낸 지수입니다.", STOCK_ASKS),
]
MEAN = r"\s*(?:이라는\s*게|라는\s*게|이란|란|이|가|은|는|의)?\s*(?:뭐|뭔|무슨\s*(?:뜻|말)|무엇|뜻|의미)(?!\s*때문)[가-힣\s]*[?.!~]*"
PAIR = r"비교|보다|비해|대비|차이"
WEATHER = r"날씨|기온|온도|추[위워운웠울]|춥|더[위워운웠울]|덥|일조|햇[빛볕]"
OTHER = r"전기|전력|수요|사용|소비|쓰|쓴|썼|써|쓸|피크|부하|관계|상관|영향|가격|SMP|smp|발전|예측|태양광"
AHEAD = r"내일|낼|모레|글피|다음|이번\s*주말|앞으로|예보|[추더]울까|올까|(?:추워|더워)질"
NO_FORECAST = "앞으로의 날씨는 기온과 비 올 확률을 엿새 뒤까지 답할 수 있습니다. 예: 「내일 서울 추워?」, 「내일 비 와?」"
ENDS = r"최[저고]\s*(?:기온|온도)?|영하|영상|일교차"


def outlook(question, data, today):
    """오늘부터 엿새 뒤까지의 평균기온. 곳을 말했으면 그곳, 아니면 전국. 앞날을 묻지 않았거나 예상이 없으면 None."""
    if not re.search(rf"{WEATHER}|따뜻|따듯|몇\s*도|영하|일교차", question) or re.search(OTHER, question):
        return None
    t = data.outlook[data.outlook.index >= pd.Timestamp(today)] if len(data.outlook) else data.outlook
    q = words.spell(question)
    than = r"어제\s*(?:보다|대비|에?\s*비해서?)"  # 답이 늘 앞날(어제)과 견준 것을 함께 말한다
    if re.search(than, q) and not re.search(AHEAD, q):
        q = "오늘 " + re.sub(rf"{than}|오늘(?:은|이)?", " ", q)
    q = re.sub(r"이번\s*주말", "오늘", q) if today.weekday() == 6 else q  # 일요일에 말하는 이번 주말은 오늘만 남았다
    if re.search(AHEAD, q) or re.search(r"\d\s*월\s*\d+\s*일", q) and not re.search(r"[웠었였했]", q):
        q = re.sub(r"예보", " ", q) + " 예상"
        q = q if ahead.find(q, today) or re.search(r"오늘|\d\s*월", q) else "앞으로 " + q
    got = ahead.find(q, today)
    a, b, rest = got or (today, today, q)
    if got and re.search(r"오늘", rest) and not re.search(PAIR, rest):
        a = today
    if not got and not (re.search(r"오늘|지금|현재", q) and not re.search(PAIR + ("" if len(data.sky) else "|최저|최고"), q) and len(t) and t.index[0].date() == today):
        return {"됨": False, "답": NO_FORECAST} if re.search(AHEAD, q) else None
    said, rest = spots.find(rest, spots.names(data))
    from .planner import cannot
    here = data.spots_ahead[data.spots_ahead.index >= pd.Timestamp(today)] if len(data.spots_ahead) else data.spots_ahead
    where = len(here) and re.search(spots.WHERE, spots.find(question, spots.names(data))[1]) and re.search(rf"{words.MOST}|{spots.HOT}|{spots.COLD}", rest)
    rest = re.sub(rf"{spots.WHERE}|어느\s*게", " ", rest) if where else rest  # words.spell이 「어디가」를 「어느 게」로 고쳐 둔다
    why = cannot(re.sub(r"예보|따뜻\S*|따듯\S*|몇\s*도\S*|지금|현재|영[하상](?:으?로|권)?\S*(?:\s*(?:떨어|내려)\S*)?|일교차\S*|추울까\S*|더울까\S*|추워\S*|더워\S*", " ", rest))
    if why and said and (small := spots.too_small(rest)):
        return {"됨": False, "답": spots.no_small(small, f"내일 {said[0][0]} 추워?")}
    if why:
        return None if not got else {"됨": False, "답": NO_FORECAST if re.search(rf"{RAIN}|{spots.ALONE}", rest) else why}
    if len(here) and (where and (not said or len(said[0][1]) > 1) or len(said) > 1):
        end = next((k for k in ("최저", "최고") if k in question), "") if len(data.sky) else ""
        return spots.compare_ahead(question, (data.sky[end].unstack() if end else here)[str(a):str(b)], said, today, end)
    place = spots.label(*said[0]) if said and len(here) else "전국"
    if place != "전국":
        t = pd.DataFrame({"기온": here[said[0][1]].mean(axis=1), "폭": data.spots_width.loc[here.index, said[0][1]].mean(axis=1)})
    d = t[str(a):str(b)] if len(t) else t
    if d.empty:
        return {"됨": False, "답": f"그날의 예상 기온은 아직 없습니다. 지금은 {t.index[0]:%Y-%m-%d}부터 {t.index[-1]:%Y-%m-%d}까지 있습니다." if len(t) else "오늘 날씨 예보를 아직 받지 못했습니다. 예보는 하루에 한 번, 자정이 지나 새로 받습니다."}
    lead = f"{said[0][0]} 예보를 아직 받지 못해 전국 평균으로 답합니다. " if said and place == "전국" else ""
    e = data.sky[data.sky.index.get_level_values(0).isin(d.index)] if len(data.sky) else data.sky
    e = e[e.index.isin(said[0][1], level=1)] if said and len(e) else e
    asked = re.search(ENDS, question)
    if asked and len(e):
        return edges(question, asked[0], e.groupby(level=0).mean(), place, lead, a, b)
    lead += "최저 · 최고기온 예상을 아직 받지 못해 하루 평균기온으로 답합니다. " if asked else ""
    lead += "지역별로는 작년 자료가 없어 하루 전과 비교해 답합니다. " if place != "전국" and re.search(r"작년|지난해|평년|예년|평소", q) else ""
    real = (data.weather["기온"] if place == "전국" else data.spots[data.spots.index.isin(said[0][1], level=1)]["기온"].groupby(level=0).mean()).dropna()
    known = pd.concat([real[real.index < t.index[0]].tail(1), t["기온"]])
    if len(d) == 1:
        day, v, wide = d.index[0], d["기온"].iloc[0], d["폭"].iloc[0]
        text = f"{day:%Y-%m-%d} {place} 평균기온은 {v:.1f}°C쯤으로 예상합니다."
        text += " " + sky.ends(e) if len(e) else ""
        if known.index[0] < day:
            base = known[known.index < day].index[-1] if a > today and not re.search(than, q) else known.index[0]
            gap = v - known[base]
            text += f" {base:%Y-%m-%d}({known[base]:.1f}°C)" + ("과 비슷합니다." if abs(gap) < .5 else f"보다 {abs(gap):.1f}°C {'높습니다' if gap > 0 else '낮습니다'}.")
        past = real.get(pd.Timestamp(_last_year(day)))
        text += f" 작년 같은 날은 {past:.1f}°C였습니다." if past is not None else ""
        if len(e) and place != "전국":
            text += f" {sky.ga(sky.what(e) if e['비'].mean() >= 40 or sky.what(e) == '비' else '비나 눈')} 올 확률은 {sky.odds(e['비'].mean())}입니다."
        text += f" 지난해 자료로 시험했을 때 평균기온은 열에 아홉이 {wide:.1f}°C 넘게 빗나가지 않았습니다."
    else:
        low, high = d["기온"].idxmin(), d["기온"].idxmax()
        ends = [f"가장 추울 날은 {low:%Y-%m-%d}({d['기온'].min():.1f}°C)", f"가장 따뜻할 날은 {high:%Y-%m-%d}({d['기온'].max():.1f}°C)"]
        ends = ends[::-1] if re.search(r"더[워운웠울]|덥|따뜻|따듯", question) else ends
        text = (f"{d.index[0]:%Y-%m-%d}~{d.index[-1]:%Y-%m-%d}에 {ends[0]}, {ends[1]}로 예상합니다. {place}의 하루 평균기온이고, 먼 날일수록 잘 맞지 않습니다. "
                f"지난해 자료로 시험했을 때 열에 아홉은 첫날 {d['폭'].iloc[0]:.1f}°C, 마지막 날 {d['폭'].iloc[-1]:.1f}°C 넘게 빗나가지 않았습니다.")
        if b > d.index[-1].date():
            text += " 그 뒤는 아직 예상이 없습니다."
    chart = {"꼴": "선", "제목": f"{place} 평균기온 예상", "단위": "°C", "x": [f"{x:%Y-%m-%d}" for x in t.index], "값": [{"이름": "예상", "점선": True, "y": [round(float(x), 1) for x in t["기온"]]}]}
    return _ok(lead + text, f"기온 예상 {a}" + (f"~{b}" if b != a else ""), ["어제 날씨 어땠어?", "내일 전기 얼마나 쓸까?"], 그래프=[chart] if len(t) > 2 else [],
               메모=["출처: 미국 해양대기청 예보(GFS)를 기상청 관측에 맞춰 고친 값"])


def edges(question, asked, d, place, lead, a, b):
    """앞날의 최저 · 최고기온. d는 날짜마다 한 줄(sky의 칸)."""
    test = lambda r: f" 지난 예보로 시험했을 때 열에 아홉은 최저기온이 {r['최저폭']:.1f}°C, 최고기온이 {r['최고폭']:.1f}°C 넘게 빗나가지 않았습니다."  # noqa: E731
    low, high = d["최저"].idxmin(), d["최고"].idxmax()
    if len(d) == 1:
        r, day = d.iloc[0], f"{d.index[0]:%Y-%m-%d}"
        if asked == "일교차":
            text = f"{day} {place} 일교차는 {r['최고'] - r['최저']:.1f}°C쯤으로 예상합니다. {sky.ends(d)}"
        elif asked in ("영하", "영상"):
            text = (f"{day} {place}{'의 기온은' if place == '전국' else spots.un(place)[len(place):]} {'하루 내내 영하에 머물' if r['최고'] < 0 else '영하로 내려갈' if r['최저'] < 0 else '영하로 내려가지 않을'} 것으로 예상합니다. {sky.ends(d)}")
        else:
            one, two = ("최고", "최저") if "최고" in asked else ("최저", "최고")
            text = f"{day} {place} {one}기온은 {r[one]:.1f}°C쯤으로 예상합니다. {two}기온은 {r[two]:.1f}°C쯤입니다."
        text += test(r) if place != "전국" else ""
    else:
        ends = [f"최저기온이 가장 낮을 날은 {low:%Y-%m-%d}({d['최저'].min():.1f}°C)", f"최고기온이 가장 높을 날은 {high:%Y-%m-%d}({d['최고'].max():.1f}°C)"]
        ends = ends[::-1] if "최고" in asked else ends
        text = f"{d.index[0]:%Y-%m-%d}~{d.index[-1]:%Y-%m-%d} {place}에서 {ends[0]}, {ends[1]}로 예상합니다. 먼 날일수록 잘 맞지 않습니다."
    chart = {"꼴": "선", "제목": f"{place} 최저 · 최고기온 예상", "단위": "°C", "x": [f"{x:%Y-%m-%d}" for x in d.index],
             "값": [{"이름": k, "y": [round(float(v), 1) for v in d[k]]} for k in ("최고", "최저")]}
    return _ok(lead + (text + (" 전국 지점 97곳의 값을 평균한 것입니다." if place == "전국" else "")), f"최저 · 최고기온 예상 {a}" + (f"~{b}" if b != a else ""),
               ["내일 비 와?", "내일 서울 추워?"], 그래프=[chart] if len(d) > 2 else [], 메모=[sky.CREDIT, sky.HOURLY])


def _last_year(day):
    from .planner import _year_back
    return _year_back(day.date())


def _ok(text, read, asks=(), **more):
    return {"됨": True, "답": text, "읽은 뜻": read, "메모": [], "줄": [], "그래프": [], "예시": list(asks)} | more


def latest(a, b, last, today):
    """물은 하루의 자료가 아직 안 들어왔으면(오늘, 오전까지의 어제) 가장 최근 날로 바꾸고 그 사정을 앞에 적는다. (시작, 끝, 앞말)."""
    if a == b and last < a <= today:
        return last, last, f"{a} 자료가 아직 다 들어오지 않아 가장 최근 날로 답합니다. "
    return a, b, ""


RAIN = r"(?<![가-힣])(?:비|눈)(?:가|이|는|은|도)?\s*(?:많이\s*|제일\s*많이\s*)?(?:(?:오|온|올|왔|내리|내린|내렸|쌓)[가-힣]*|와(?:요)?(?=\s*(?:[?.!]|$)))|강수량?|강우량?|적설량?"


def rain(question, data, today):
    """비 · 눈이 온 곳과 양. 전기와 엮은 질문이거나 비를 묻지 않았으면 None."""
    from .planner import _periods, cannot, winters
    if not re.search(RAIN, question) or re.search(OTHER.replace("|쓰|쓴|썼|써|쓸", ""), question):
        return None
    if re.search(rf"{AHEAD}|(?:비|눈)\S*\s*(?:오나|올|와(?:요)?\s*(?:[?.!]|$))", question):
        return {"됨": False, "답": NO_FORECAST}
    w = data.weather.dropna(subset=["강수"]) if "강수" in data.weather else data.weather[:0]
    q = words.plain(re.sub(RAIN, " ", question), today, w["기온"], w["기온"])
    if w.empty or cannot(re.sub(r"며칠\S*|몇\s*일\S*", " ", q)):
        return None
    last = w.index.max().date()
    try:
        ps = winters(_periods(q, today, last), w, today)
    except ValueError:
        return None
    a, b = ps[0] if ps else (last, last) if not re.search(rf"{words.MOST}|날", question) else (w.index.min().date(), last)
    a, b, lead = latest(a, b, last, today)
    d = w[str(a):str(b)]
    if d.empty:
        return {"됨": False, "답": f"그때의 비와 눈 기록은 {'아직 ' if a > last else ''}없습니다. 비와 눈 기록은 {w.index.min():%Y-%m-%d}부터 {last}까지 있습니다."}
    credit = {"메모": ["출처: 기상청 종관기상관측(ASOS), 전국 97개 지점. 눈은 녹인 물의 양으로 재어 함께 더합니다"]}
    if re.search(PAIR, question):
        from .left import lead as left_out
        lead = left_out(["비교"]) + lead
    top = d["비온곳"].idxmax()
    r = d.loc[top]
    snow = lambda r: f" 눈이 쌓여 있던 곳은 {int(r['눈쌓인곳'])}곳입니다." if r["눈쌓인곳"] else " 눈이 쌓인 곳은 없었습니다." if "눈" in question else ""  # noqa: E731
    if len(d) == 1:
        head = ("비나 눈이 온 곳이 없었습니다." if not r["비온곳"] else
                f"전국 {int(r['곳'])}개 지점 가운데 {int(r['비온곳'])}곳에 비나 눈이 왔습니다. 평균 {r['강수']:.1f}mm입니다.")
        return _ok(f"{lead}{top:%Y-%m-%d}에는 {head}{snow(r)}", f"비 · 눈 {top:%Y-%m-%d}", ["어제 날씨 어땠어?"], **credit)
    many = int((d["비온곳"] >= d["곳"] / 2).sum())
    text = (f"{a}~{b}에 비나 눈이 가장 널리 온 날은 {top:%Y-%m-%d}입니다. {int(r['곳'])}개 지점 가운데 {int(r['비온곳'])}곳에 왔고, 평균 {r['강수']:.1f}mm였습니다. "
            f"절반이 넘는 곳에 비나 눈이 온 날은 {many}일입니다.")
    if len(d) < (b - a).days + 1:
        text += f" 이 기간 {(b - a).days + 1}일 가운데 자료가 있는 {len(d)}일로 계산했습니다."
    chart = {"꼴": "막대", "제목": "비나 눈이 온 지점 수", "단위": "곳", "x": [f"{t:%m-%d}" for t in d.index], "값": [{"이름": "지점", "y": [int(v) for v in d["비온곳"]]}]}
    return _ok(text, f"비 · 눈 {a}~{b}", ["어제 날씨 어땠어?"], 그래프=[chart] if len(d) <= 31 else [], **credit)


def weather(question, data, today):
    """지난 날씨. 전기와 엮은 질문이면 None."""
    from .planner import _periods, cannot, winters
    if not re.search(WEATHER, question) or re.search(OTHER, question):
        return None
    if re.search(AHEAD, question):
        return {"됨": False, "답": NO_FORECAST}
    w = data.weather.dropna(subset=["기온"])
    if w.empty:
        return None
    hours = w["기온"].copy()
    q = words.plain(question, today, hours, hours)
    if cannot(q):
        return None
    last = w.index.max().date()
    try:
        ps = winters(_periods(q, today, last), w, today)
    except ValueError:
        return None
    if re.search(r"평소|평년|예년|보통", question):
        return {"됨": False, "답": "평년 기온 자료는 없습니다. 대신 작년 같은 때와는 비교할 수 있습니다. 예: 「이번 겨울 작년보다 추워?」"}
    if re.search(PAIR, question) or len(ps) > 1:
        return colder(q, ps, w, today)
    a, b = ps[0] if ps else (last, last)
    a, b, lead = latest(a, b, last, today)
    d = w[str(a):str(b)]
    if d.empty:
        return {"됨": False, "답": f"그날의 날씨는 아직 없습니다. 가장 최근은 {last.month}월 {last.day}일입니다."}
    read = f"날씨 {a}" + (f"~{b}" if a != b else "")
    credit = {"메모": ["출처: 기상청 종관기상관측(ASOS), 전국 97개 지점 평균"]}
    if len(d) == 1:
        r = d.iloc[0]
        sun = "" if r["일조"] != r["일조"] else f" 햇빛이 난 시간은 {r['일조']:.1f}시간입니다."
        ends = "" if pd.isna(r.get("최저")) else f"최저기온은 {r['최저']:.1f}°C, 최고기온은 {r['최고']:.1f}°C"
        mean = f"전국 평균기온은 {r['기온']:.1f}°C"
        if re.search(r"최저|최고", question) and ends:
            text = f"{d.index[0]:%Y-%m-%d} {ends}였습니다. 전국 지점의 값을 평균한 것입니다. {mean}입니다."
        elif re.search(r"최저|최고", question):
            text = f"{d.index[0]:%Y-%m-%d} 최저 · 최고기온 자료는 없습니다. {mean}였습니다."
        else:
            text = f"{d.index[0]:%Y-%m-%d} {mean}였습니다.{' ' + ends + '입니다.' if ends else ''}{sun}"
            if not pd.isna(r.get("비온곳")):
                text += f" 비나 눈은 {int(r['곳'])}개 지점 가운데 {int(r['비온곳'])}곳에 왔습니다." if r["비온곳"] else " 비나 눈이 온 곳은 없었습니다."
        return _ok(lead + text, read, ["추운 날 전기를 더 써?", *PLACE_ASKS[:1]], **credit)
    cold, hot = d["기온"].idxmin(), d["기온"].idxmax()
    few = f" 이 기간 {(b - a).days + 1}일 가운데 자료가 있는 {len(d)}일로 계산했습니다." if len(d) < (b - a).days + 1 else ""
    ends = [f"가장 추웠던 날은 {cold:%Y-%m-%d}({d['기온'].min():.1f}°C)입니다.", f"가장 {spots.warm(d['기온'].max())} 날은 {hot:%Y-%m-%d}({d['기온'].max():.1f}°C)입니다."]
    mean = f"{a}~{b} 전국 평균기온은 {d['기온'].mean():.1f}°C였습니다."
    if len(d) < .8 * ((b - a).days + 1):  # 보름치 자료로 「2026년 평균」이나 「올해 가장 추웠던 날」이라고 하면 틀린 말이 된다
        got = f"자료가 있는 {len(d)}일"
        ends = [f"{got} 가운데 {x}" if re.search(words.MOST, question) else x for x in ends]
        mean = f"{got}의 전국 평균기온은 {d['기온'].mean():.1f}°C였습니다."
        few = f" {d.index[0]:%Y-%m-%d}~{d.index[-1]:%Y-%m-%d} 가운데 {len(d)}일의 자료만 있어, 빠진 날까지 보면 달라질 수 있습니다."
    if re.search(words.MOST, question):
        if re.search(r"더[워운웠울]|덥|높|최고", question):
            ends.reverse()
        text = f"{ends[0]} {mean.replace('자료가 있는', '그')}"
    else:
        text = f"{mean} {ends[0]} {ends[1]}"
    if re.search(r"최저|최고", question):
        few = " 하루 평균기온으로 비교했습니다." + few
    chart = {"꼴": "선", "제목": "하루 평균기온", "단위": "°C", "x": [f"{t:%Y-%m-%d}" for t in d.index], "값": [{"이름": "기온", "y": [round(float(v), 1) for v in d["기온"]]}]}
    return _ok(text + few, read, ["추운 날 전기를 더 써?"], 그래프=[chart], **credit)


def colder(q, ps, w, today):
    """두 때의 기온을 견준다. 한쪽만 말했으면 한 해 전(지난해를 말했으면 올해)의 같은 날들과 견준다."""
    from .planner import _year_back
    if len(ps) > 2 or not ps and not re.search(r"작년|지난해|20\d\d년", q):
        return {"됨": False, "답": "언제와 언제를 비교할지 알아듣지 못했습니다. 예: 「이번 겨울 작년보다 추워?」"}
    if len(ps) == 2:
        one, two = (w[str(a):str(b)]["기온"] for a, b in ps)
        same = False
    else:
        last = w.index.max().date()
        a, b = ps[0] if ps and (ps[0][1] - ps[0][0]).days < 200 else (last - timedelta(days=13), last)
        if a.year < today.year:
            gap = today.year - a.year if b.year > a.year else 1  # 겨울은 두 해에 걸친다. 지난 어느 겨울이든 올겨울과 견준다
            a, b = (d.replace(year=d.year + gap, day=min(d.day, 28) if d.month == 2 else d.day) for d in (a, b))
        one = w[str(a):str(b)]["기온"]
        before = {t: w["기온"].get(pd.Timestamp(_year_back(t.date()))) for t in one.index}
        one = one[[t for t in one.index if before[t] is not None]]
        two = pd.Series({pd.Timestamp(_year_back(t.date())): before[t] for t in one.index}, dtype=float)
        same = True
    if one.empty or two.empty:
        return {"됨": False, "답": f"두 기간 가운데 날씨 자료가 없는 쪽이 있어 비교하지 못합니다. 올해 날씨는 {(w[w.index.year == today.year].index.min()):%Y-%m-%d}부터 있습니다." if (w.index.year == today.year).any() else "올해 날씨 자료가 아직 없습니다."}
    gap = one.mean() - two.mean()
    if re.search(r"더[위워운웠울]|덥", q):
        word = "더웠" if gap > 0 else "덜 더웠"
    elif re.search(r"추[위워운웠울]|춥", q):
        word = "추웠" if gap < 0 else "덜 추웠"
    else:
        word = "높았" if gap > 0 else "낮았"
    span = lambda s: f"{s.index[0]:%Y-%m-%d}" + (f"~{s.index[-1]:%Y-%m-%d}" if len(s) > 1 else "")  # noqa: E731
    then = "작년 같은 " + ("날들" if len(one) > 1 else "날") if same and one.index[0].year == today.year else span(two)
    how = "과 비슷했" if abs(gap) < .3 else f"보다 평균 {abs(gap):.1f}°C {word}"
    text = f"{span(one)}은 {then}{how}습니다. 전국 평균기온은 각각 {one.mean():.1f}°C와 {two.mean():.1f}°C입니다."
    if same and len(one) > 1:
        text += f" 두 해 모두 자료가 있는 {len(one)}일만 비교했습니다."
    elif not same and max(len(one), len(two)) > 1:
        text += f" 자료가 있는 {len(one)}일과 {len(two)}일의 평균입니다."
    return _ok(text, f"날씨 비교 {span(one)}, {span(two)}", ["추운 날 전기를 더 써?"], 메모=["출처: 기상청 종관기상관측(ASOS), 전국 97개 지점 평균"])


def reply(question, data, today):
    q = question.strip()
    if re.fullmatch(rf"(?:{THANKS})(?:[\s,.!~]+(?:{THANKS}))*[\s.!~]*", q, re.I):
        return _ok("도움이 됐다니 다행입니다. 더 궁금한 것이 있으면 이어서 물어보세요.", "인사", [POWER_ASKS[0], HOME_ASKS[0], STOCK_ASKS[0]])
    if re.fullmatch(rf"(?:{HELLO}|{CAN})(?:[\s,.!~]+(?:{HELLO}|{CAN}))*[\s?.!~]*", q, re.I):
        return _ok("전기, 집값, 동네, 주가, 날씨를 물어보세요. 서울 어디가 붐비는지, 빈 전기차 충전기가 있는지도 지금 값으로 답합니다. 공공데이터로 직접 계산해서 답하고, 자료에 없는 것은 없다고 말씀드립니다. 아래 질문을 눌러 보셔도 됩니다.",
                   "쓰는 법", [POWER_ASKS[0], HOME_ASKS[0], STOCK_ASKS[0]])
    if re.fullmatch(rf"{SITE}[\s?.!~]*", q, re.I):
        return _ok("Siriusnaut은 생활에 쓰이는 공공데이터를 매일 모으고, 물으면 계산해서 답하는 곳입니다. 전기, 집값, 동네, 주가, 날씨를 물어보실 수 있습니다. 자료에 없는 것은 없다고 말씀드립니다.",
                   "이곳 소개", [POWER_ASKS[0], HOME_ASKS[0], STOCK_ASKS[0]])
    if re.fullmatch(rf"(?:{NAME}\s*)?{MADE}[\s?.!~]*", q, re.I):
        return _ok("Siriusnaut은 한 사람이 만들고 있는 개인 프로젝트입니다. 전력거래소, 기상청, 국토교통부, 금융위원회, 행정안전부 등이 공개한 자료를 모아 직접 계산합니다. 코드는 GitHub에서 누구나 볼 수 있습니다.",
                   "만든 곳", [POWER_ASKS[0], HOME_ASKS[0], STOCK_ASKS[0]])
    if re.fullmatch(rf"{FROM}[\s?.!~]*", q):
        return _ok("전기는 한국전력거래소, 날씨는 기상청, 집값은 국토교통부 아파트 실거래가, 주가지수는 금융위원회가 공개한 자료입니다. 동네의 인구는 행정안전부, 가게는 소상공인시장진흥공단, 일하는 사람 수는 국민연금공단 자료입니다. 지금 붐비는 정도는 서울특별시, 충전기 상태는 한국환경공단 자료입니다. 답 아래에 출처와 자료의 날짜를 함께 적습니다. 전력수요와 도매가격 예측은 직접 만든 모델로 냅니다.",
                   "자료의 출처", [POWER_ASKS[0], HOME_ASKS[0], STOCK_ASKS[0]])
    if re.fullmatch(rf"(?:{NAME}\s*)?(?:너는?|넌|네가|니가|AI\S?|인공지능\S?)?\s*(?:예측\s*(?:모델)?\S?\s*)?(?:스스로|혼자|매일|계속|저절로|알아서)?\s*(?:학습|공부|배우)\S*(?:\s*(?:하고|해|있\S*|거야|건가|하니|하나|돼|되니|있어))*[\s?.!~]*", q, re.I):
        return _ok("예측하는 부분은 날마다 스스로 배웁니다. 전력수요와 도매가격은 새 자료까지 넣어 매일 다시 학습하고, 지역별 기온은 요즘 빗나간 만큼을 고칩니다. 여러 방법을 함께 시험해, 더 잘 맞는 것이 충분히 확인되면 그 방법으로 저절로 바꿉니다. 질문을 알아듣는 부분은 아직 스스로 배우지 않습니다. 지금까지의 점수는 「매일 보고」에서 볼 수 있습니다.",
                   "스스로 배우기", [POWER_ASKS[0], HOME_ASKS[0], STOCK_ASKS[0]])
    for name, text, asks in TERMS:
        if re.fullmatch(rf"(?:{name}){MEAN}", q):
            return _ok(text, "낱말 뜻", asks, 풀이=[])
    q = re.sub(r"신정|새해\s*첫\s*날|(?<!년\s)1월\s*첫\s*날", "1월 1일", q)
    return sky.rain(q, data, today) or outlook(q, data, today) or spots.reply(q, data, today) or rain(q, data, today) or weather(q, data, today)
