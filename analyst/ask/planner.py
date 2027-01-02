"""① 계획기 — 질문을 {분석 종류, 기간} 목록으로 바꾼다.

RulePlanner(본 경로)는 키 없이 낱말과 날짜 꼴 규칙으로, ClaudePlanner는 Claude API(구조화 출력)로 고른다(키를 넣을 때만).
어느 쪽이든 결과는 check()를 거쳐 자료가 있는 기간으로 맞춘다.
"""

import re
from datetime import date, timedelta

import pandas as pd

from . import ahead, llm, words
from .analyses import KINDS, workdays

SCHEMA = {
    "type": "object",
    "properties": {
        "이해": {"type": "string", "description": "질문을 한 문장으로 다시 쓴 것"},
        "답할_수_있음": {"type": "boolean"},
        "못_하는_이유": {"type": "string", "description": "답할 수 없으면 그 이유, 아니면 빈 문자열"},
        "분석": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "종류": {"type": "string", "enum": list(KINDS)},
                    "시작": {"type": "string", "description": "YYYY-MM-DD"},
                    "끝": {"type": "string", "description": "YYYY-MM-DD"},
                    "비교_시작": {"type": "string", "description": "비교일 때만 YYYY-MM-DD, 아니면 빈 문자열"},
                    "비교_끝": {"type": "string", "description": "비교일 때만 YYYY-MM-DD, 아니면 빈 문자열"},
                },
                "required": ["종류", "시작", "끝", "비교_시작", "비교_끝"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["이해", "답할_수_있음", "못_하는_이유", "분석"],
    "additionalProperties": False,
}

SYSTEM = """너는 전력 데이터 분석 프로그램의 계획기다. 사용자의 질문을 읽고, 아래 분석 중 무엇을 어느 기간에 돌릴지 JSON으로만 정한다.
숫자를 계산하거나 답을 쓰지 않는다. 분석은 1~3개. 기간은 반드시 「있는 자료」 안에서 고른다.
질문이 기간을 말하지 않으면 있는 자료의 가장 최근 4주를 쓴다. 「작년」「지난달」 같은 말은 오늘 날짜로 푼다.
「월」만 말하면 그 달 1일~말일, 「계절」은 여름 6~8월 · 겨울 12월~이듬해 2월 · 봄 3~5월 · 가을 9~11월.
있는 자료로 답할 수 없는 질문(다른 원천이 필요하거나 기간에 자료가 없음)은 답할_수_있음=false와 이유를 적는다."""


def prompt(question, data, today):
    kinds = "\n".join(f"- {k}: {v}" for k, v in KINDS.items())
    return f"오늘: {today}\n\n있는 자료:\n{data.coverage_text()}\n\n분석:\n{kinds}\n\n질문: {question}"


class ClaudePlanner:
    name = "Claude"

    def __init__(self, cl, usage):
        self.cl, self.usage = cl, usage

    def plan(self, question, data, today):
        return llm.ask_json(self.cl, self.usage, SYSTEM, prompt(question, data, today), SCHEMA)


# ---------- 규칙 계획기(키 없이 도는 본 경로) ----------

SEASON = {"봄": (3, 5), "여름": (6, 8), "가을": (9, 11), "겨울": (12, 2)}  # 겨울은 12월부터 이듬해 2월까지(기상청과 같은 뜻). 「2025년 겨울」은 2025년 12월에 시작한다
ORD = {"첫째": 1, "첫": 1, "둘째": 2, "셋째": 3, "넷째": 4, "다섯째": 5, "마지막": -1}
Y = r"(?:(?P<{n}>\d{{4}})년\s*|(?P<{n}r>작년|올해|지난해|금년)\s*)?"

PATTERNS = [  # 앞의 것이 먼저. 이름 있는 묶음으로 어떤 꼴인지 가른다
    ("iso_range", r"(?P<a>\d{4}-\d{1,2}-\d{1,2})\s*(?:~|부터|-|에서)\s*(?P<b>\d{4}-\d{1,2}-\d{1,2})"),
    ("iso", r"(?P<a>\d{4}-\d{1,2}-\d{1,2})"),
    ("day_range", Y.format(n="y") + r"(?P<m>\d{1,2})월\s*(?P<d>\d{1,2})일\s*(?:~|부터|-|에서)\s*(?:(?P<m2>\d{1,2})월\s*)?(?P<d2>\d{1,2})일"),
    ("day", Y.format(n="y") + r"(?P<m>\d{1,2})월\s*(?P<d>\d{1,2})일"),
    ("week", Y.format(n="y") + r"(?P<m>\d{1,2})월\s*(?P<o>첫째|첫|둘째|셋째|넷째|다섯째|마지막)\s*주"),
    ("month_range", Y.format(n="y") + r"(?P<m>\d{1,2})(?:월)?\s*(?:~|-|부터)\s*(?P<m2>\d{1,2})월"),
    ("quarter", Y.format(n="y") + r"(?P<q>[1-4])\s*분기"),
    ("half", Y.format(n="y") + r"(?P<h>상반기|하반기)"),
    ("month", Y.format(n="y") + r"(?P<m>\d{1,2})월"),
    ("season", Y.format(n="y") + r"(?P<s>봄|여름|가을|겨울)(?!\s*\(\s*\d)"),  # 「겨울(1~2월)」은 괄호 속 달을 따름
    ("rel_day", r"(?P<rd>그저께|그제|어제|오늘|내일)"),
    ("rel_week", r"(?P<rw>지난\s*주|저번\s*주|이번\s*주|금주)(?!\s*말)"),
    ("rel_month", r"(?P<rm>지난\s*달|지난달|이번\s*달|이달)"),
    ("recent", r"최근\s*(?P<n>\d+)\s*(?P<u>일|주|개월|달)"),
    ("year", r"(?P<y>\d{4})년|(?P<yr>작년|올해|지난해|금년)"),
]
SCAN = re.compile("|".join(f"(?P<_{k}>{p.replace('(?P<', '(?P<' + k + '_')})" for k, p in PATTERNS))


def _month_range(y, m):
    a = date(y, m, 1)
    return a, (pd.Timestamp(a) + pd.offsets.MonthEnd(0)).date()


def _periods(q, today, last):
    """질문에서 기간을 나온 순서대로 뽑는다. 해를 말하지 않으면 앞에서 말한 해, 그것도 없으면 자료의 마지막 해."""
    out = []
    for a, b, guess in _periods_marked(q, today, last):
        if guess and a > max(today, last) + timedelta(days=16) and not re.search(LATER, q):  # 1월에 물은 「12월」 「여름」은 다가올 것이 아니라 지난 것이다. 두 주 안의 날은 예보가 답한다
            b = b.replace(day=28) if (b.month, b.day) == (2, 29) else b
            a, b = a.replace(year=a.year - 1), b.replace(year=b.year - 1)
        out.append((a, b))
    return out


LATER = r"내년|다음|앞으로|예보|예상|예측|전망|미래|[가-힣]까(?:요)?\s*[?.!]*\s*$"  # 앞날을 묻는 말


IMPLIED = {"day_range", "day", "week", "month_range", "quarter", "half", "month", "season"}  # 해를 안 말하면 해를 짐작하는 꼴


def _periods_marked(q, today, last):
    """_periods와 같되, 해를 짐작한 기간에는 True를 붙인다(plan()이 자료가 없으면 한 해 앞으로 옮김)."""
    out, year, said, whole = [], last.year, False, None
    for m in SCAN.finditer(q):
        kind = m.lastgroup[1:]
        g = {k[len(kind) + 1:]: v for k, v in m.groupdict().items() if k.startswith(kind + "_") and v}
        if g.get("y"):
            year, said = int(g["y"]), True
        elif g.get("yr"):
            year, said = (today.year - 1 if g["yr"] in ("작년", "지난해") else today.year), True
        y = year
        n0 = len(out)
        if kind == "iso_range":
            out.append((date.fromisoformat(_iso(g["a"])), date.fromisoformat(_iso(g["b"]))))
        elif kind == "iso":
            d = date.fromisoformat(_iso(g["a"]))
            out.append((d, d))
            year, said = d.year, True
        elif kind == "day_range":
            out.append((date(y, int(g["m"]), int(g["d"])), date(y, int(g.get("m2", g["m"])), int(g["d2"]))))
        elif kind == "day":
            d = date(y, int(g["m"]), int(g["d"]))
            out.append((d, d))
        elif kind == "week":
            a, b = _month_range(y, int(g["m"]))
            k = ORD[g["o"]]
            if k == -1:
                out.append((b - timedelta(days=6), b))
            else:
                s = a + timedelta(days=7 * (k - 1))
                out.append((s, min(s + timedelta(days=6), b)))
        elif kind == "month_range":
            out.append((_month_range(y, int(g["m"]))[0], _month_range(y, int(g["m2"]))[1]))
        elif kind == "quarter":
            qn = int(g["q"])
            out.append((_month_range(y, 3 * qn - 2)[0], _month_range(y, 3 * qn)[1]))
        elif kind == "half":
            out.append((date(y, 1, 1), date(y, 6, 30)) if g["h"] == "상반기" else (date(y, 7, 1), date(y, 12, 31)))
        elif kind == "month":
            out.append(_month_range(y, int(g["m"])))
        elif kind == "season":
            a, b = SEASON[g["s"]]
            out.append((_month_range(y, a)[0], _month_range(y + (b < a), b)[1]))
        elif kind == "rel_day":
            d = today - timedelta(days={"내일": -1, "오늘": 0, "어제": 1, "그제": 2, "그저께": 2}[g["rd"]])
            out.append((d, d))
        elif kind == "rel_week":
            mon = today - timedelta(days=today.weekday())
            if g["rw"].startswith(("지난", "저번")):
                out.append((mon - timedelta(days=7), mon - timedelta(days=1)))
            else:
                out.append((mon, today))
        elif kind == "rel_month":
            t = today.replace(day=1) - timedelta(days=1) if g["rm"].startswith("지난") else today  # 자료의 마지막 날로 세면 매달 1일에 「지난달」이 두 달 전이 된다
            out.append(_month_range(t.year, t.month))
        elif kind == "recent":
            n = int(g["n"]) * {"일": 1, "주": 7, "개월": 30, "달": 30}[g["u"]]
            out.append((last - timedelta(days=n - 1), last))
        elif kind == "year":
            whole = whole or (date(year, 1, 1), date(year, 12, 31))
        if len(out) > n0:
            a, b = out[-1]
            out[-1] = (a, b, kind in IMPLIED and not said)
    return out or ([(*whole, False)] if whole else [])  # 해만 말하고 다른 기간이 없으면 그해 전체


def _year_back(d):
    try:
        return d.replace(year=d.year - 1)
    except ValueError:  # 2월 29일
        return d.replace(year=d.year - 1, day=28)


def _winter(y):
    return date(y, 12, 1), _month_range(y + 1, 2)[1]


def winters(ps, s, today):
    """기간 가운데 겨울(12월~이듬해 2월)을 자료가 있는 겨울로 맞춘다. s는 그 분석에 쓰는 자료(시각 색인).

    「작년 겨울」은 작년 12월에 시작한 겨울로도, 작년 1~2월이 든 겨울로도 읽힌다. 앞의 것에 자료가 모자라면 뒤의 것을 쓴다.
    그래서 두 겨울이 같아지면(재작년 겨울과 작년 겨울) 둘 다 12월만 견준다. 아직 안 끝난 올겨울은 오늘까지로 줄이고,
    함께 견주는 지난겨울도 같은 날까지만 본다.
    """
    cold = [(a.month, a.day, b.month, b.year) == (12, 1, 2, a.year + 1) and b.day >= 28 for a, b in ps]
    years = [a.year - (a > today) if c else None for (a, _), c in zip(ps, cold)]
    if today.year in years:  # 올해 12월에 시작한 겨울이 들어 있다
        return [(date(y, 12, 1), date(y, today.month, today.day)) if c else p for p, c, y in zip(ps, cold, years)]
    days = lambda y: s[str(_winter(y)[0]):str(_winter(y)[1])].index.normalize().nunique() if len(s) else 0  # noqa: E731
    pick = [y and y - (days(y) < 60 and days(y - 1) > days(y)) for y in years]
    if len({y for y in pick if y}) < len({y for y in years if y}):
        return [_month_range(y, 12) if c else p for p, c, y in zip(ps, cold, years)]
    return [_winter(y) if c else p for p, c, y in zip(ps, cold, pick)]


def _has(s, a, b):
    return len(s) > 0 and not s[str(a):str(b)].empty


def _weekdays(data, a, b):
    """수요와 기온이 다 있는 평일(공휴일 뺌)."""
    days = data.weather["기온"].dropna()[str(a):str(b)].index
    return [d for d in days[workdays(days)] if _has(data.demand.dropna(), d.date(), d.date())]


def _iso(s):
    y, m, d = s.split("-")
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


YEARLY = r"해마다|연도별|해별|매년|연간\s*추|여러\s*해|몇\s*년간|\d+년간|20\d\d년?\s*(?:~|부터|에서)\s*20\d\d년?(?!\s*\d*월)"
SCORE = r"오차|정확|맞|빗나|틀"  # 예측이 얼마나 맞았는지 묻는 말
PRICE = r"SMP|smp|가격|단가|요금|비쌌|비싼|비쌀|비싸|쌌|싼|쌀"
GEN = r"발전원|원자력|원전|석탄|유연탄|국내탄|가스|LNG|유류|수력|양수|신재생|재생에너지|태양광|발전량|비중"
DOMAIN = r"평일|주말|수요|평소|덥|더운|추운|추웠|전력|전기|사용|쓴|썼|쓰|써|쓸|피크|부하|MW|날씨|기온|일조|이상|SMP|smp|가격|단가|요금|예측|" + GEN


# 낱말 하나만 맞아도 전국 수요로 답해 버리면, 묻지 않은 것에 자신 있게 답하는 꼴이 된다. 자료에 없는 것을 먼저 거른다.
CANNOT = [  # (꼴, 못 하는 까닭). 새 분석을 KINDS · RUN에 더하면 여기서 그 낱말을 빼고 NOUN에 넣는다
    (r"(?:관련|테마|수혜|대장)\s*주(?![가-힣]{2})", "업종이나 테마로 묶은 주가 자료는 없습니다. 「삼성전자 주가」처럼 회사 이름을 적거나 코스피와 코스닥을 물어보시면 답합니다."),
    (r"집값|전세|월세|매매|부동산|아파트\s*(?:값|가격|시세)|코스피|코스닥|증시|주가|주식", "집값이나 주식을 전력 자료와 엮어서 답하지는 못합니다. 하나씩 따로 물어보세요."),
    (r"내년|내후년|다음\s*(?:주|달|해|분기|계절)|모레|글피|앞으로|미래|\d+\s*(?:년|달|개월|주|일)\s*(?:뒤|후)",
     "예측은 전력수요가 날마다 두 주 뒤까지와 달마다 여덟 달 뒤까지, 도매가격(SMP)이 엿새 뒤까지입니다. 예: 「모레 전기 얼마나 쓸까」"),
    (r"태풍", "지나간 태풍의 기록은 자료에 없습니다. 지금 있는 태풍은 「태풍 와?」라고 물어보시면 답합니다."),
    (r"바람|풍속|습도|미세\s*먼지", "바람과 습도는 「내일 바람 세?」처럼 그것만 물어보시면 지난 두 주와 엿새 뒤까지 답할 수 있습니다."),
    (r"(?:원전|원자력\s*발전소|발전소)\S*\s*(?:\S+\s+)?(?:몇\s*(?:개|기|곳|군데|대)|개수)", "발전소가 몇 곳인지, 몇 기가 돌고 있는지는 자료에 없습니다. 발전원마다 전기를 얼마나 만드는지는 물어보실 수 있습니다. 예: 「어제 원자력 비중은?」"),
    (r"풍력", "풍력 발전은 「신재생」에 들어 있고, 풍력만 따로 나온 자료는 없습니다. 예: 「어제 신재생 비중은?」"),
    (r"서울|부산|(?<!해운)대구|인천|광주|(?<!최)대전|울산|세종|경기도|강원|충청|충북|충남|전라|전북|전남|경상|경북|경남|제주|수도권|지역별|시도별|도시별",
     "전기 자료는 전국을 합친 값뿐이라 지역별로 나눠 볼 수 없습니다. 날씨와 집값, 인구는 지역별로 물어보실 수 있습니다."),
    (r"(?:(?:문\s*)?닫[은는을았]|망[한하했]|파산|도산|폐업|부도)\S*\s*(?:\S+\s+)?(?:회사|기업|업체)|(?:회사|기업|업체)\S*\s*(?:\S+\s+)?(?:(?:문\s*)?닫[은는을았]|망[한하했]|파산|도산|폐업|부도)", "회사가 얼마나 문을 닫았는지는 자료에 없습니다. 상장한 회사의 주가와 실적, 실업률은 답할 수 있습니다. 예: 「삼성전자 실적 어때?」, 「요즘 실업률은?」"),
    (r"(?:우리|내|저희)\s*(?:집|공장|회사|건물|가게|사무실)|아파트|가정용|주택용|일반용|산업용|농사용|업종별|용도별|가구당|1인당|(?:공장|건물|병원|학교|회사)(?:의|은|는|이|가)?\s",
     "전국을 합친 자료뿐이라 집이나 건물, 업종별로 나눠 볼 수 없습니다. 사용량 파일이 있다면 「내 전기요금 진단」 화면에서 살펴보실 수 있습니다."),
    (r"전기\s*(?:요금|세|료)|누진|고지서|요금제",
     "집에서 쓴 전기의 요금은 한 달 사용량을 적어 주시면 계산합니다. 가게와 공장은 어느 시간의 요금이 비싼지만 답할 수 있습니다. 집에서 쓰는 전기의 요금이 얼마나 올랐는지도 답할 수 있습니다. 예: 「이번 달 전기 300kWh 썼는데 요금 얼마야?」"),
    (r"전기\s*(?:자동)?차(?!이)|데이터\s*센터|반도체|지하철|철도|냉장고|히트\s*펌프|가전|ESS|배터리|수소",
     "전기 자료는 전체를 합친 값과 발전원 9가지뿐이라 그것만 따로 볼 수 없습니다."),
    (r"에어컨|난방", "전기 자료는 전체를 합친 값과 발전원 9가지뿐이라 냉난방에 쓴 만큼만 따로 볼 수 없습니다. 예: 「어느 달에 전기를 가장 많이 써?」"),
    (r"예비율|예비력|부족|모자라|모자랄|블랙아웃|공급\s*능력|설비\s*용량|정전|송전|배전", "설비와 송배전, 정전 자료는 모으지 않습니다. 전국에 전기가 얼마나 남아 있는지는 답할 수 있습니다. 예: 「지금 전력 예비율 얼마야?」"),
    (r"탄소|온실|배출|강수|강우|장마|(?<![가-힣])(?:비|눈)(?:가|이)?\s*(?:오|온|올|왔|내|많)\w*",
     "전기와 함께 볼 수 있는 날씨는 기온과 일조시간뿐입니다. 비와 눈은 「어제 비 왔어?」처럼 따로 물어보세요. 배출량 자료는 없습니다."),
    (r"환율|(?<!이)유가|원유|금리|물가|GDP|(?:가스|LNG|석탄|석유)\s*(?:가격|값|요금)", "금리와 물가, 경제성장률은 전기와 엮지 않고 따로 물으시면 답할 수 있습니다. 원유나 가스를 사 오는 값은 자료에 없습니다. 원/달러 환율은 따로 물으시면 지난 기록으로 답합니다. 예: 「2025년 환율은 어땠어?」"),
    (r"미국|일본|중국|북한(?!산)|유럽|독일|영국|프랑스|대만|세계|해외|외국", "우리나라 자료만 있습니다."),
]
# 알아듣는 말. 질문에 이 밖의 낱말이 남으면(비트코인 · 설치 비용) 답하지 않는다. 남은 낱말을 무시하고 전국 수요로 답하면 틀린 답이 된다.
NOUN = (r"전국|우리\s*나라|한국|국내|전력\s*거래소|거래소|전력량|전력|전기|수요량|수요|사용량|사용|소비량|소비|피크|부하|최대|최소|최고|최저|평균|합계|총|전체|"
        r"날씨|기온|온도|일조시간|일조|햇빛|햇볕|더위|추위|이상|평소|특이|SMP|smp|MW|LNG|도매|계통|한계|가격|단가|예측|전망|예상|모델|오차율|오차|정확도|정확|"
        r"발전량|발전원|발전|원자력|원전|석탄|유연탄|국내탄|가스|유류|수력|양수|신재생|재생에너지|에너지|태양광|비중|비율|비교|대비|차이|순위|순서|추세|추이|변화|증가율|감소율|증감|증가|감소|"
        r"관계|상관|영향|관련|이유|원인|때문|요약|정리|그래프|수치|숫자|자료|데이터|시간대|시간|시각|기간|동안|사이|무렵|요일|월요일|화요일|수요일|목요일|금요일|토요일|일요일|"
        r"평일|주말|공휴일|휴일|연휴|명절|하루|매일|매년|해마다|연도별|해별|월별|날마다|연간|아침|점심때|낮|저녁|밤|새벽|오전|오후|출근길|퇴근길|출근|퇴근|지금|현재|최근|요즘|요새|정도|기준|보통|제일|가장|각각|모두|"
        r"설날|구정|추석|한가위|크리스마스|성탄절|어린이날|광복절|개천절|한글날|현충일|삼일절|부처님오신날|석가탄신일|신정|새해|첫날|여러|년간|"
        r"봄|여름|가을|겨울|날|달|주|해|때|시|월|일|년|쯤|점|중|더|덜|좀|왜|뭐|몇|것|거|게|수|한|두|번|순|값|설|첫|그|이|저|전|후|안")
VERB = (r"(?:쓰|쓴|썼|써|쓸|쓰이|벗어|달랐|달라|다르|다른|튀|튄|비싸|비싼|비쌌|비쌀|싸|싼|쌌|맞|틀리|틀렸|틀린|빗나|많|적(?!자|금)|높|낮|크|큰|컸|작|늘|줄|덥|더운|더웠|더울|춥|추운|추웠|추울|"
        r"어느|어떤|어떻|어땠|어때|무엇|무슨|얼마|언제|알려|알고|보여|말해|궁금|있|없|했|되|돼|됐|된|될|나오|나왔|나온|나올|나는|차지|비슷|심했|심한|오르|올랐|내리|내렸|떨어|만들|만든|줘|줬|주었|주나|주는|주세|이상한|이상하|하는|하나|하면|하고|하지|해줘|해봐|해서|해요|해주|할까|할지|한가|한지|부탁|변하|변한|변했|바뀌|바뀐|바뀌었|미치|미쳤|생기|생겼|생긴|움직|나뉘|보이|봐|보면|본)\w*")
PART = (r"에서는|에서|에는|엔|에도|에|으로는|으로|로는|로|부터|까지|이랑|랑|하고|보다|처럼|마다|만|도|은|는|이|가|을|를|의|과|와|야|나|요|이야|이에요|예요|인가요|인가|인지|입니까|이었어|였어|였나|이었나|였지|별|대|들|간|째|때")
KNOWN = re.compile(f"(?:{NOUN}|{VERB}|{PART}|{words.MORE}|\\d+)+")


CAN_ASK = "전국의 전기 사용량과 도매가격, 날씨와 미세먼지, 집값과 월세, 주가와 회사 실적, 환율과 기름값, 실업률과 물가, 대출 금리, 동네의 인구와 가게, 예산을 물어보실 수 있습니다."


def unknown_words(q):
    """질문에서 날짜와 알아듣는 말을 뺀 나머지 낱말."""
    return [w for w in re.findall(r"\w+", SCAN.sub(" ", q)) if not KNOWN.fullmatch(w)]


LEFT_NUMBER = re.compile(r"(?<![\d~])(?!20\d\d)\d[\d./]*(?!\d)(?!\s*(?:시|분|개|위|번|등|도|%|퍼센트|대|가지|곳|군데|년간|MW|원|~|부터|월\)))")


def _un(word):
    return "은" if 0 <= (code := ord(word[-1]) - 0xAC00) < 11172 and code % 28 else "는"


def cannot(q):
    """자료에 없는 것을 물으면 그 까닭, 아니면 빈 문자열."""
    if words.not_ours(q):
        return "지금 시각이나 날짜는 답하지 않습니다. " + CAN_ASK
    for pat, why in CANNOT:
        m = re.search(pat, q)
        if m:
            word = " ".join(m[0].split())
            if pat.startswith("서울") and re.search(r"날씨|기온|온도|몇\s*도|추[워운웠울]|춥|더[워운웠울]|덥|따뜻", q) and not re.search(r"전기|전력|수요|발전|가격|SMP", q):
                return f"{word} 날씨를 물으신 것 같은데, 질문을 다 알아듣지 못했습니다. 「어제 {word} 날씨 어땠어?」나 「내일 {word} 추워?」처럼 적어 주세요."
            if pat.startswith("서울") and not word.endswith("별") and not re.search(DOMAIN, q):  # 전기를 묻지 않은 질문에 전기 자료의 사정을 말하지 않는다
                return f"질문을 다 알아듣지 못했습니다. {word}에 대한 것은 날씨와 미세먼지, 집값과 월세, 인구와 가게 수를 물어보실 수 있습니다. 예: 「내일 {word} 추워?」, 「{word} 인구 몇 명이야?」"
            return f"「{word}」 때문에 이 질문에는 답하지 못합니다. {why}"
    number = LEFT_NUMBER.search(SCAN.sub(" ", q))
    if number:  # 못 읽은 날짜를 무시하고 최근 4주로 답하면 틀린 답이 된다
        return f"「{number[0]}」이 무슨 뜻인지 알아듣지 못했습니다. 날짜라면 「2025년 8월 25일」처럼 적어 주세요."
    left = unknown_words(q)
    if left:
        return ", ".join(f"「{w}」" for w in left[:3]) + f"{_un(left[:3][-1])} 자료에 없거나 제가 모르는 말이라 답하지 못합니다. {CAN_ASK}"
    return ""


class RulePlanner:
    """키 없이 도는 계획기 — 낱말로 분석을 고르고 날짜 꼴로 기간을 뽑는다. 지금 프로그램의 본 경로."""
    name = "규칙"

    def coming(self, question, data, today):
        """내일부터의 수요를 물으면 그 계획, 아니면 None."""
        got = len(data.week) and ahead.find(words.spell(question), today)
        if not got:
            return None
        a, b, rest = got
        rest = words.plain(rest, today, data.demand.dropna(), data.smp["SMP"].dropna())
        if re.search(f"{PRICE}|{GEN}|(?:전기|전력)\\s*(?:값|세|료)|날씨|기온|온도|일조|햇|더위|추위|덥|더[운울워]|춥|추[운울워]|이상|평소|특이", rest):
            return None
        why = cannot(rest)
        if why:
            return {"못_하는_이유": why}
        steps = [("며칠예측", a, b)]
        if "오늘" in rest and len(data.model) and data.model.index.max().date() == today:
            steps.insert(0, ("예측", today, today))
        from .left import power_left
        return {"답할_수_있음": True, "못_하는_이유": "", "뺀_말": power_left(rest, [k for k, _, _ in steps]),
                "분석": [{"종류": k, "시작": str(x), "끝": str(y), "비교_시작": "", "비교_끝": ""} for k, x, y in steps]}

    def plan(self, question, data, today):
        if today.weekday() >= 5 and re.search(ahead.SOON, question) and not re.search(SCORE, question):  # 주말에 말하는 이번 주말의 예상은 남은 날의 것이다
            question = re.sub(r"이번\s*주말", "오늘과 내일" if today.weekday() == 5 else "오늘", question)
        q = words.plain(question, today, data.demand.dropna(), data.smp["SMP"].dropna())
        no = {"이해": question, "답할_수_있음": False, "분석": []}
        coming = self.coming(question, data, today)
        if coming:
            return no | coming
        why = cannot(question if words.not_ours(question) else q)
        if why:
            return no | {"못_하는_이유": why}
        last = data.demand.dropna().index.max().date()
        if re.search(r"SMP|smp|가격|단가|요금|예측", q) and not data.smp["SMP"].dropna().empty:
            last = max(last, data.smp["SMP"].dropna().index.max().date())
        priced = bool(re.search(PRICE, q))
        if not priced and re.search(r"예측|전망", q) and len(data.model):
            last = max(last, data.model.index.max().date())
        if re.search(GEN, q) and not data.gen.dropna(how="all").empty:
            last = max(last, data.gen.dropna(how="all").index.max().date())
        try:
            marked = _periods_marked(q, today, last)
        except ValueError:  # 13월, 2월 30일
            return no | {"못_하는_이유": "달력에 없는 날짜가 들어 있습니다. 날짜를 다시 적어 주세요."}
        marked = [m for i, m in enumerate(marked) if m[:2] not in [x[:2] for x in marked[:i]]]  # 「12월 25일 크리스마스」는 한 날
        if "평소" in q and len(marked) == 2:  # 같은 때를 두 번 말한 것은 하나로. 「2025년 추석 연휴 무렵(10월 첫째 주)」
            (a, b, _), (a2, b2, implied) = marked
            if implied and a2.year == a.year + 1:  # 해를 말하지 않은 쪽은 앞에서 말한 해로 읽는다
                a2, b2 = _year_back(a2), _year_back(b2)
            if a2 <= b and a <= b2:
                marked = [(min(a, a2), max(b, b2), False)]
        said = {today.year - 1 if y in ("작년", "지난해") else int(y[:4]) for y in re.findall(r"20\d\d년|작년|지난해", q)}
        if len(said) == 1 and marked and all(m[2] for m in marked) and not re.search(r"(?:작년|지난해|20\d\d년)\s*(?:보다|대비|이랑|과|와|하고)", q):
            y = said.pop()  # 해를 맨 뒤에 말했다. 「7월보다 8월에 더 많이 썼나 작년에」
            while marked[0][0].year > y:
                marked = [(_year_back(a), _year_back(b), False) for a, b, _ in marked]
        found = [(a, b) for a, b, _ in marked]
        if not found and not re.search(DOMAIN, q):
            return no | {"못_하는_이유": "무엇을 볼지, 언제를 볼지 읽지 못했습니다. 예: 「작년 7월 수요 요약」"}
        ps = found or [(last - timedelta(days=27), last)]
        if priced and re.search(r"예측|전망|예상|내일", q) and len(data.price_model):
            kind = "가격예측"
            if not found:
                a, b = data.price_model.index.min().date(), data.price_model.index.max().date()
                ps = [(a if re.search(SCORE, q) else b, b)]
        elif re.search(r"예측|전망", q) and not priced:
            kind = "예측"
        elif re.search(YEARLY, q) and priced:
            kind = "가격"
            said = [int(y) for y in re.findall(r"(20\d\d)년?", q)]
            if len(set(said)) < 2:
                said = [data.smp["SMP"].dropna().index.min().year, last.year]
            ps, marked = [(date(min(said), 1, 1), date(max(said), 12, 31))], []
        elif re.search(YEARLY, q):
            kind = "연도별"
            said = [int(y) for y in re.findall(r"(20\d\d)년?", q)]
            if len(set(said)) < 2:  # 범위를 말하지 않으면 있는 해 전부
                said = [data.demand.dropna().index.min().year, last.year]
            ps, marked = [(date(min(said), 1, 1), date(max(said), 12, 31))], []
        elif re.search(GEN, q):
            kind = "발전원"
        elif priced:
            kind = "가격"
        elif len(ps) >= 2 and not re.search(r"평소|이상한|특이|튀|(?:날씨|기온|온도|일조).*(?:영향|관계)", q) and re.search(r"비교|대비|차이|보다|어느|어떤|와\s|과\s|랑\s|하고\s|중에?\s", q):
            kind = "비교"
        elif re.search(r"날씨|기온|온도|일조|햇빛|햇볕|더위|추위|더울|추울|더운|추운|덥|춥", q):
            kind = "날씨관계"
        elif re.search(r"이상|평소|특이|튀|벗어|달랐|다르", q):
            kind = "이상"
        else:
            kind = "요약"
        # 「봄」「3월」처럼 해를 말하지 않았는데 그해(자료의 마지막 해)에 자료가 없으면 한 해 앞의 같은 때를 본다.
        # 예: 2026-12에 「봄과 가을 비교」 → 2026년 봄 · 가을은 수요 자료가 없으므로 2025년 봄 · 가을.
        s = _series(data, kind)
        ps = [(_year_back(a), _year_back(b)) if implied and not _has(s, a, b) and _has(s, _year_back(a), _year_back(b))
              else (a, b) for (a, b), (_, _, implied) in zip(ps, marked)] + ps[len(marked):]
        if len(ps) == 2 == len(marked) and all(m[2] for m in marked):  # 「11월이랑 12월」 가운데 하나만 한 해 앞으로 갔으면 같은 해의 것끼리 견준다
            moved = [p != m[:2] for p, m in zip(ps, marked)]
            back = [p if gone else (_year_back(p[0]), _year_back(p[1])) for p, gone in zip(ps, moved)]
            if any(moved) and all(_has(s, *p) for p in back):
                ps = back
        ago = {"작년": 1, "지난해": 1, "올해": 0, "금년": 0}
        years = list(dict.fromkeys(today.year - ago[y] if y in ago else int(y[:4]) for y in re.findall(r"20\d\d년|작년|지난해|올해|금년", q)))
        if kind in ("요약", "가격", "발전원") and len(ps) == 1 and len(years) == 2 and not re.search(YEARLY, q):  # 「2022년이랑 2024년 여름」 → 두 해의 같은 때
            (a, b) = ps[0]
            kind = "비교" if kind == "요약" else kind
            gap = b.year - a.year
            ps = [(a.replace(year=y), b.replace(year=y + gap, day=min(b.day, 28) if b.month == 2 else b.day)) for y in years]
        ps = winters(ps, s, today)
        if kind == "날씨관계" and not found and len(_weekdays(data, *ps[0])) < 10:  # 최근 자료가 모자라면 견줄 만한 지난 철을 본다
            for y in range(today.year, today.year - 3, -1):
                season = (date(y, 6, 1), date(y, 8, 31)) if re.search(r"더[워운웠울]|덥", q) else (date(y, 1, 1), _month_range(y, 2)[1])
                if len(_weekdays(data, *season)) >= 10:
                    ps = [season]
                    break
        elif kind == "날씨관계" and (ps[0][1] - ps[0][0]).days >= 300 and (m := re.search(r"(더[워운웠울]|덥)|추[워운웠울]|춥", q)):  # 한 해를 통째로 보면 여름과 겨울이 서로 지운다
            y = ps[0][0].year
            season = (date(y, 6, 1), date(y, 8, 31)) if m[1] else (date(y, 1, 1), _month_range(y, 2)[1])
            ps = [season] if len(_weekdays(data, *season)) >= 10 else ps
        (a, b) = ps[0]
        if kind == "요약" and a == b == today and re.search(r"쓸(?!모)|예상", q) and len(data.model) and data.model.index.max().date() == today:
            kind = "예측"
        if kind == "요약" and "내일" in q:
            kind = "예측"
        if kind == "예측" and "내일" in q and len(data.model):  # 내일 예측은 아직 없으니 가장 최근 예측(오늘)을 보인다
            a = b = data.model.index.max().date()
        elif kind == "예측" and not found and len(data.model) and not re.search(SCORE, q):
            a = b = data.model.index.max().date()
        early = "전기요금 자료는 없어 발전소가 전기를 파는 도매가격으로 답합니다. " if re.search(words.WHEN_GOOD, question) else ""
        if kind == "발전원" and a == b and today - timedelta(days=1) <= a <= today and not _has(s, a, b) and len(s):  # 발전원은 다음 날 아침에 들어온다
            near, a = "오늘" if a == today else "어제", s.index.max().date()
            b = a
            early += f"{near} 발전량은 아직 들어오지 않아 가장 최근 날로 답합니다. "
        if kind == "가격" and len(ps) == 1 and a == b == today and not _has(s, a, b) and _has(data.price_model.dropna(), a, b):  # 오늘 가격은 날이 밝아야 들어온다
            kind = "가격예측"
            early += "오늘 가격은 아직 들어오지 않아 우리 모델의 예측으로 답합니다. "
        if kind == "가격예측" and "내일" in q and a == b == today + timedelta(days=1) and data.price_model.index.max().date() == today:
            a = b = today  # 내일 가격 예측은 오늘 오전에 나온다. 그 전에는 오늘 것을 보인다
            early = "내일 가격 예측은 아직 없습니다. 하루 전 오전에 나오니, 그때까지는 오늘 예측을 보여 드립니다. "
        steps_of = [(a, b)]
        if kind in ("발전원", "이상", "날씨관계") and len(ps) > 1:  # 견주는 분석이 없으니 기간마다 따로 낸다
            steps_of = list(dict.fromkeys(ps))[:3]
        a2, b2 = ps[1] if kind == "비교" or (kind == "가격" and len(ps) == 2) else ("", "")
        m = SCAN.search(q)
        if a2 and m and steps_of == [(a, b)] and re.match(r"(?:에|의)?\s*(?:보다|대비|비해)", q[m.end():]):  # 「작년보다 이번 겨울」은 이번 겨울이 어땠는지를 묻는다
            steps_of, a2, b2 = [(a2, b2)], a, b
        steps = [{"종류": kind, "시작": str(x), "끝": str(y), "비교_시작": str(a2), "비교_끝": str(b2)} for x, y in steps_of]
        done = steps_of + ([(a2, b2)] if a2 else [])
        missed = [f"{x}~{y}" if x != y else str(x) for x, y in dict.fromkeys(ps) if len(ps) > len(done) and (x, y) not in done]
        if kind == "요약" and a == b == today and len(data.model) and data.model.index.max().date() == today:
            steps.append({"종류": "예측", "시작": str(a), "끝": str(b), "비교_시작": "", "비교_끝": ""})  # 남은 시간은 예측으로
        from .left import power_left  # left가 이 파일의 낱말 목록을 쓴다
        return {"이해": question, "답할_수_있음": True, "못_하는_이유": "", "분석": steps, "앞말": early,
                "뺀_말": missed + (["비교"] if kind == "요약" and len(ps) == 1 and re.search(r"비교|대비", q) and not re.search(r"평일|주말", q) else []) + power_left(q, [st["종류"] for st in steps])}


StubPlanner = RulePlanner  # 예전 이름


def _series(data, kind):
    """그 분석에 쓰는 자료(시각 색인, 빈 값 뺌)."""
    if kind == "가격":
        return data.smp["SMP"].dropna()
    if kind == "가격예측":
        return data.price_model.dropna()
    if kind == "며칠예측":
        return data.week["예측"].dropna() if len(data.week) else pd.Series(dtype=float)
    if kind == "발전원":
        return data.gen.sum(axis=1, min_count=1).dropna()
    if kind == "예측":
        both = pd.concat([data.smp["예측수요"], data.demand], axis=1, join="inner").dropna().iloc[:, 0]
        return pd.concat([both, data.model[~data.model.index.isin(both.index)]]).sort_index() if len(data.model) else both
    return data.demand.dropna()


def span(data, kind):
    """그 분석에 쓰는 자료의 (처음, 끝) 날짜. 없으면 None."""
    s = _series(data, kind)
    return (s.index.min().date(), s.index.max().date()) if len(s) else None


WHAT = {"가격": "SMP", "가격예측": "SMP 예측", "예측": "예측 · 실제 수요", "며칠예측": "앞으로의 수요 예측", "발전원": "발전원별 발전량"}


def no_data(plan, data):
    """계획한 기간이 모두 자료 밖일 때의 답."""
    out = []
    for k in dict.fromkeys(st.get("종류") for st in plan.get("분석", [])):
        rng = span(data, k) if k in KINDS else None
        if rng:
            out.append(f"{WHAT.get(k, '수요')} 자료는 {rng[0]}부터 {rng[1]}까지 있습니다.")
    return "물어보신 기간의 자료가 없습니다. " + " ".join(out)


def check(plan, data):
    """날짜를 읽고, 자료가 있는 범위로 줄이고, 고친 것을 메모로 남긴다."""
    out, notes = [], []
    for st in plan.get("분석", [])[:3]:
        try:
            a, b = date.fromisoformat(st["시작"]), date.fromisoformat(st["끝"])
            a2 = date.fromisoformat(st["비교_시작"]) if st.get("비교_시작") else None
            b2 = date.fromisoformat(st["비교_끝"]) if st.get("비교_끝") else None
        except (ValueError, TypeError, KeyError):
            notes.append(f"날짜를 읽지 못해 뺀 분석: {st}")
            continue
        if st.get("종류") not in KINDS:
            notes.append(f"모르는 분석 종류라 뺌: {st.get('종류')}")
            continue
        if a > b:
            a, b = b, a
        rng = span(data, st["종류"])
        what = WHAT.get(st["종류"], "수요")
        if rng is None:
            notes.append(f"{st['종류']} {a}~{b}: {what} 자료가 아직 없어 뺌")
            continue
        first, last = rng
        if b < first or a > last:
            notes.append(f"{st['종류']} {a}~{b}: {what} 자료({first}~{last}) 밖이라 뺌")
            continue
        if a < first or b > last:
            notes.append(f"{st['종류']} {a}~{b} → 자료가 있는 {max(a, first)}~{min(b, last)}로 줄임")
            a, b = max(a, first), min(b, last)
        out.append({"종류": st["종류"], "시작": a, "끝": b, "비교_시작": a2, "비교_끝": b2})
    return out, notes
