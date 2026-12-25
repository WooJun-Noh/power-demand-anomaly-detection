"""① 계획기 — 질문을 {분석 종류, 기간} 목록으로 바꾼다.

RulePlanner(본 경로)는 키 없이 낱말과 날짜 꼴 규칙으로, ClaudePlanner는 Claude API(구조화 출력)로 고른다(키를 넣을 때만).
어느 쪽이든 결과는 check()를 거쳐 자료가 있는 기간으로 맞춘다.
"""

import re
from datetime import date, timedelta

import pandas as pd

from . import llm
from .analyses import KINDS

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
「월」만 말하면 그 달 1일~말일, 「계절」은 여름 6~8월 · 겨울 12~2월(같은 해 1~2월과 12월) · 봄 3~5월 · 가을 9~11월.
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

SEASON = {"봄": (3, 5), "여름": (6, 8), "가을": (9, 11), "겨울": (12, 12)}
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
    ("rel_day", r"(?P<rd>그저께|그제|어제|오늘)"),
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
    return [(a, b) for a, b, _ in _periods_marked(q, today, last)]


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
            out.append((_month_range(y, a)[0], _month_range(y, b)[1]))
        elif kind == "rel_day":
            d = today - timedelta(days={"오늘": 0, "어제": 1, "그제": 2, "그저께": 2}[g["rd"]])
            out.append((d, d))
        elif kind == "rel_week":
            mon = today - timedelta(days=today.weekday())
            if g["rw"].startswith(("지난", "저번")):
                out.append((mon - timedelta(days=7), mon - timedelta(days=1)))
            else:
                out.append((mon, today))
        elif kind == "rel_month":
            t = last.replace(day=1) - timedelta(days=1) if g["rm"].startswith("지난") else last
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


def _has(s, a, b):
    return len(s) > 0 and not s[str(a):str(b)].empty


def _iso(s):
    y, m, d = s.split("-")
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


YEARLY = r"해마다|연도별|해별|매년|연간\s*추|여러\s*해|몇\s*년간|\d+년간|20\d\d년?\s*(?:~|부터|에서)\s*20\d\d년?(?!\s*\d*월)"
GEN = r"발전원|원자력|원전|석탄|유연탄|국내탄|가스|LNG|유류|수력|양수|신재생|재생에너지|태양광|발전량|비중"
DOMAIN = r"수요|전력|전기|사용|쓴|썼|쓰|피크|부하|MW|날씨|기온|일조|이상|SMP|smp|가격|단가|요금|예측|" + GEN


class RulePlanner:
    """키 없이 도는 계획기 — 낱말로 분석을 고르고 날짜 꼴로 기간을 뽑는다. 지금 프로그램의 본 경로."""
    name = "규칙"

    def plan(self, question, data, today):
        q = question
        last = data.demand.dropna().index.max().date()
        if re.search(r"SMP|smp|가격|단가|요금|예측", q) and not data.smp["SMP"].dropna().empty:
            last = max(last, data.smp["SMP"].dropna().index.max().date())
        if re.search(r"예측|전망", q) and len(data.model):
            last = max(last, data.model.index.max().date())
        if re.search(GEN, q) and not data.gen.dropna(how="all").empty:
            last = max(last, data.gen.dropna(how="all").index.max().date())
        marked = _periods_marked(q, today, last)
        found = [(a, b) for a, b, _ in marked]
        if not found and not re.search(DOMAIN, q):
            return {"이해": q, "답할_수_있음": False, "분석": [],
                    "못_하는_이유": "전력수요 · 날씨에 대한 질문으로 읽지 못했습니다. 지금 답할 수 있는 것: " + ", ".join(KINDS) + "."}
        ps = found or [(last - timedelta(days=27), last)]
        if re.search(r"예측|전망", q):
            kind = "예측"
        elif re.search(YEARLY, q):
            kind = "연도별"
            said = [int(y) for y in re.findall(r"(20\d\d)년?", q)]
            if len(set(said)) < 2:  # 범위를 말하지 않으면 있는 해 전부
                said = [data.demand.dropna().index.min().year, last.year]
            ps, marked = [(date(min(said), 1, 1), date(max(said), 12, 31))], []
        elif re.search(GEN, q):
            kind = "발전원"
        elif re.search(r"SMP|smp|가격|단가|요금|비쌌|비싼|쌌", q):
            kind = "가격"
        elif len(ps) >= 2 and re.search(r"비교|대비|차이|보다|어느|어떤|와\s|과\s", q):
            kind = "비교"
        elif re.search(r"날씨|기온|온도|일조|햇빛|햇볕|더위|추위|더울|추울", q):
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
        (a, b) = ps[0]
        a2, b2 = ps[1] if kind == "비교" else ("", "")
        return {"이해": question, "답할_수_있음": True, "못_하는_이유": "",
                "분석": [{"종류": kind, "시작": str(a), "끝": str(b), "비교_시작": str(a2), "비교_끝": str(b2)}]}


StubPlanner = RulePlanner  # 예전 이름


def _series(data, kind):
    """그 분석에 쓰는 자료(시각 색인, 빈 값 뺌)."""
    if kind == "가격":
        return data.smp["SMP"].dropna()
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
        what = {"가격": "SMP", "예측": "예측·실제 수요", "발전원": "발전원별 발전량"}.get(st["종류"], "수요")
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
