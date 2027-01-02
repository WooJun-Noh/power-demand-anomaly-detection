"""미세먼지 · 범죄 · 인구밀도 · 응급실 · 전기차 등록 대수 · 환율 · 회사마다의 주가를 묻는 질문에 답한다.

숫자는 facts/build.py가 낸 ask/facts.json, facts/openapi.py가 낸 ask/open.json, part5_money/stocks.py가 낸 dashboard/stocks.json에서만 가져온다. 물을 때 받는다(live.Missing).
맞는 질문이 아니면 None을 돌려준다. 앞으로의 주가와, 어느 동네가 위험한지는 말하지 않는다.
"""

import itertools
import re
from collections import Counter
from datetime import date, timedelta

import numpy as np
import pandas as pd

from .live import CENTER
from .money import _bar, _no, _table, last_year, no_deal, together
from .planner import PART
from .town import CREDIT, eun, when

SHEET, STOCKS, OPEN = "ask/facts.json", "dashboard/stocks.json", "ask/open.json"
WAIT = "자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
SIDO = {"전라남도": "전남광주", "광주광역시": "전남광주", "전남": "전남광주", "광주": "전남광주", "충청북도": "충북", "충청남도": "충남", "전라북도": "전북", "경상북도": "경북", "경상남도": "경남"}
# 2026년 7월에 인천의 구가 바뀌었다. 옛 중구와 동구는 제물포구와 영종구로 섞여 나뉘어 하나로 묶는다
INCHEON = dict.fromkeys(("중구", "동구", "제물포구", "영종구"), "제물포구·영종구") | dict.fromkeys(("서구", "서해구", "검단구"), "서해구·검단구")
WHERE = r"지역|동네|곳|시군구|어디|(?:어느|어떤|무슨)\s*(?:구|시|군|동)|[구시군]별|[은는른한인큰높]\s*[구시군](?=[은는이가을의\s?]|$)"
TOP = r"(?:제일|가장|젤)|순위|상위|1위|많은|높은|심한|적은|낮은|좋은|깨끗"
SPANS = ("한 달", "석 달", "1년", "3년", "5년")  # 회사마다의 주가 변화를 재어 둔 기간
SINCE = r"(?:[6-9]|1\d|20|열|십)\s*년|20(?:1\d|20)\s*년|상장\S*\s*(?:때|후|뒤|이후|부터)|(?:전체|모든)\s*기간|역대|지금까지|그동안"  # 다섯 해보다 긴 때를 물었다
LESS = r"적은|낮은|덜|안전|깨끗|좋은|맑은|적어|낮아"


def place(name):
    """「경기도 수원시 장안구」 「인천 서구」 「전남 목포시」를 「경기 수원시」 「인천 서해구·검단구」 「전남광주 목포시」로. 구가 있는 시는 시까지만 쓴다. 시군구가 아니면 빈 글."""
    w = name.split()
    if not w or w[0].startswith("세종"):
        return "세종 세종시" if w else ""
    side = SIDO.get(w[0]) or SIDO.get(w[0][:2], w[0][:2])  # 「전남광주통합특별시」도 여기서 전남광주가 된다
    if len(w) < 2:
        return ""
    if (side, w[1]) == ("부산", "진구"):  # 경찰청 표의 이름
        return "부산 부산진구"
    return f"{side} {INCHEON.get(w[1], w[1]) if side == '인천' else w[1]}"


def out(text, read, credit, lines=(), charts=(), asks=()):
    return {"됨": True, "답": text.strip(), "읽은 뜻": read, "메모": [f"출처: {credit}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks)}


def year(plate):
    """포털의 파일 이름 끝에 붙은 날짜의 (해, 달)."""
    m = re.search(r"_(20\d\d)(\d\d)\d\d$", plate)
    return int(m[1]), int(m[2])


def show(key):
    return key.replace("세종 세종시", "세종시")


def keys(town):
    """동네 표의 줄마다 이 파일의 곳 이름."""
    return (town.t["시도"] + " " + town.t["시군구"].fillna("")).map(lambda n: place(n) or place(n.strip() + " 세종시"))


def asked(town, q):
    """질문이 말한 곳들 [(부르는 이름, 갈래, 줄들)]. 없으면 빈 목록, 이름만으로 어디인지 모르면 None."""
    got = town.find(q)[0]
    if isinstance(got, str):  # 「인천 서구」처럼 없어진 구. 이 자료에서는 새 구와 묶여 있어 답할 수 있다
        m = re.search(r"인천\S*\s*(중구|동구|서구)", q)
        rows = town.t.index[keys(town) == f"인천 {INCHEON[m[1]]}"] if m else []
        return [(f"인천 {INCHEON[m[1]]}", "시군구", frozenset(rows))] if len(rows) else None
    if any(len(c) > 1 and {x[0] for x in c} == {"시군구"} for c in got):  # 「중구」. 동 이름이 겹치면 사람이 많은 쪽으로 본다
        return None
    pick = [max(c, key=lambda x: town.total(x[1], ["인구"])) for c in got]
    return [(town.label(*p[:2]), p[0], p[1]) for p in pick]


# ── 미세먼지 ──

AIR = r"미세\s*먼지|초미세|대기\s*질|공기\s*(?:질|가|는|좋|나[쁘빠쁜]|깨끗|맑|제일|가장|어디|어느|비교|차이|더\s)|황사"
AIR_CREDIT = "국립환경과학원 대기오염도 확정자료(공공데이터포털)"
AIR_ASKS = ["인천에서 미세먼지가 심한 날이 예전보다 늘었어?", "미세먼지가 가장 심한 시도는?", "부평구 미세먼지 줄었어?"]


SEASON = {"봄": (3, 4, 5), "여름": (6, 7, 8), "가을": (9, 10, 11), "겨울": (12, 1, 2)}
MONTHLY = r"(?:어느|몇|무슨|심한|나쁜|많은|적은|좋은|깨끗한|맑은)\s*(?:달(?!라)|월|계절|철|시기|때)|\d\s*월|봄|여름|가을|겨울|[달월]별|계절"


def _days(v):
    """한 해 평균 일수. 「7일」 「0.3일」."""
    return f"{v:.1f}".removesuffix(".0") + "일"


def air_months(q, town, d, said):
    """「미세먼지 제일 심한 달은?」 「작년 봄 미세먼지 어땠어?」. 달마다의 값은 시도까지만 있다."""
    if not d.get("달"):  # 달마다 나누기 전에 낸 표
        return _no(f"미세먼지는 한 해 단위로만 답할 수 있고, 달이나 계절로는 나눠 보지 못합니다. {d['해'][0]}년부터 {d['해'][-1]}년까지 있습니다.") | {"예시": AIR_ASKS}
    ys, note = d["해"], "초미세먼지가 하루 평균 35㎍/㎥를 넘은 날을 「나쁨」으로 셌습니다."
    span = f"{ys[0]}~{ys[-1]}년"
    if re.search(r"\d\s*월\s*\d+\s*일", q):
        return _no("미세먼지는 달마다 며칠이나 심했는지까지만 답할 수 있고, 하루하루의 값은 없습니다.") | {"예시": ["미세먼지가 가장 심한 달은?", *AIR_ASKS[:2]]}
    where = asked(town, q) if town else []
    if where is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": AIR_ASKS}
    seasons = [s for s in SEASON if s in q]
    months = [m for s in seasons for m in SEASON[s]]
    if m := re.search(r"(\d{1,2})\s*월?\s*(?:~|-|부터|에서)\s*(\d{1,2})\s*월", q):
        months = list(range(int(m[1]), int(m[2]) + 1))
    elif not months:
        months = [int(m) for m in re.findall(r"(?<!\d)(\d{1,2})\s*월", q)]
    if any(not 1 <= m <= 12 for m in months):
        return _no("몇 월인지 알아듣지 못했습니다. 1월부터 12월까지로 적어 주세요.")
    # 겨울은 12월부터 이듬해 2월까지라, 한 해를 말했으면 이듬해 값이 있어야 한다
    turn = seasons == ["겨울"]
    front = ""
    if turn and said and str(int(said[0]) + 1) not in ys:
        return _no(f"{said[0]}년 겨울은 이듬해 2월까지인데, {int(said[0]) + 1}년 미세먼지 값이 아직 확정되지 않았습니다. {int(ys[-1]) - 1}년 겨울까지 답할 수 있습니다.") | {"예시": [f"{int(ys[-1]) - 1}년 겨울 미세먼지 어땠어?", "미세먼지가 가장 심한 달은?"]}

    def total(key, year, ms):
        """그해 그달들의 나쁨 일수. 빠진 달이 있으면 None."""
        got = [d["달"][key][str(int(year) + (turn and bool(said) and m < 3))][m - 1] for m in ms]
        return None if any(x is None for x in got) else sum(x[0] for x in got)

    def usual(key, ms):
        v = [x for x in (None if turn and said and str(int(y) + 1) not in ys else total(key, y, ms) for y in ys) if x is not None]
        return sum(v) / len(v) if v else None

    label = "·".join(seasons) or (f"{months[0]}월" if len(months) == 1 else f"{months[0]}~{months[-1]}월" if months and months == list(range(months[0], months[-1] + 1)) else "·".join(f"{m}월" for m in months))
    if months and re.search(TOP, q) and re.search(r"지역|곳|시도|도시|어디|동네", q) and not where:
        v = {k: total(k, said[0], months) if said else usual(k, months) for k in d["달"]}
        good = bool(re.search(LESS, q)) and not re.search(r"심한|나쁜|많은", q)
        rows = sorted(((k, x) for k, x in v.items() if x is not None), key=lambda r: r[1], reverse=not good)
        when_ = f"{said[0]}년 {label}" if said else label
        text = (f"{when_}에 초미세먼지가 「나쁨」인 날이 가장 {'적은' if good else '많은'} 시도는 {rows[0][0]}입니다. {'' if said else '한 해 평균 '}{_days(rows[0][1])}이고, 그다음은 {', '.join(f'{k}({_days(x)})' for k, x in rows[1:4])}입니다. "
                f"시도 {len(rows)}곳을 비교했습니다{'' if said else f'({span} 평균)'}. {note}")
        return out(text, f"{when_} 시도별 초미세먼지 「나쁨」 일수", AIR_CREDIT, _table(["시도", "나쁨"], [(k, _days(x)) for k, x in rows]), [_bar(f"{when_} 초미세먼지 「나쁨」 일수", "일", [(k, round(x, 1)) for k, x in rows[:12]])], ["미세먼지가 가장 심한 달은?"])
    key = name = "서울"
    if where and where[0][1] != "나라":
        key = town.t.loc[min(where[0][2]), "시도"]
        name = key
        if where[0][1] != "시도":
            front = f"달마다의 미세먼지는 시도까지만 나눠 두어 {key} 전체로 답합니다. "
    elif "서울" not in q:
        front = "지역 이름이 없어 서울 값으로 답합니다. "
    if key not in d["달"]:
        return _no(f"{name}에는 여섯 해를 모두 잰 측정소가 없습니다.") | {"예시": AIR_ASKS}
    if said and not months:
        by = {m: total(key, said[0], [m]) for m in range(1, 13)}
    else:
        by = {m: usual(key, [m]) for m in range(1, 13)}
    by = {m: x for m, x in by.items() if x is not None}
    of = f"{said[0]}년" if said else span
    lines = _table(["달", "나쁨"], [(f"{m}월", _days(x)) for m, x in by.items()])
    if months:
        base = usual(key, months)
        four = {s: usual(key, ms) for s, ms in SEASON.items()} if seasons and not said else {}
        if said and (now := total(key, said[0], months)) is not None:
            gap = now - base
            when_ = f"{said[0]}년 {label}"
            text = (f"{when_} {name}에서 초미세먼지가 「나쁨」인 날은 {now}일입니다. " + (f"{span}의 {label} 평균인 {_days(base)}" + ("과 비슷합니다. " if abs(gap) < 1 else f"보다 {_days(abs(gap))} {'많' if gap > 0 else '적'}습니다. ")))
            each = [(y, total(key, y, months)) for y in ys if not turn or str(int(y) + 1) in ys]
            each = [(y, x) for y, x in each if x is not None]
            lines = _table(["해", "나쁨"], [(f"{y}년", f"{x}일") for y, x in each])
            charts = [_bar(f"{name} 해마다 {label}의 초미세먼지 「나쁨」 일수", "일", [(f"{y}년", x) for y, x in each])]
        elif base is None or said:
            return _no(f"{name}의 {label} 미세먼지 값이 모자라 답하지 못합니다.")
        elif seasons:
            order = sorted(four.items(), key=lambda r: -r[1])
            mine = " ".join(f"{s}에 한 해 평균 {_days(four[s])}," for s in seasons).rstrip(",")
            text = (f"{name}에서 초미세먼지가 「나쁨」인 날은 {mine}입니다. "
                    f"계절로 나누면 {', '.join(f'{s}({_days(x)})' for s, x in order)} 순으로 많습니다. {span}을 평균했습니다. ")
            text += "겨울은 12월과 1~2월입니다. "
            charts = [_bar(f"{name} 계절마다 초미세먼지 「나쁨」 일수", "일", [(s, round(x, 1)) for s, x in four.items()])]
        else:
            top = max(by, key=by.get)
            text = f"{name}에서 {label}에 초미세먼지가 「나쁨」인 날은 한 해 평균 {_days(base)}입니다. " + (f"가장 심한 달은 {top}월({_days(by[top])})입니다. " if [top] != months else "열두 달 가운데 가장 많습니다. ") + f"{span}을 평균했습니다. "
            charts = [_bar(f"{name} 달마다 초미세먼지 「나쁨」 일수", "일", [(f"{m}월", round(x, 1)) for m, x in by.items()])]
    elif re.search(r"계절|철", q):
        four = {s: usual(key, ms) if not said else sum(by.get(m, 0) for m in ms) for s, ms in SEASON.items()}
        good = bool(re.search(rf"{LESS}|좋았|깨끗했|적었", q)) and not re.search(r"심한|나쁜|많은", q)
        order = sorted(four.items(), key=lambda r: r[1], reverse=not good)
        text = (f"{name}에서 초미세먼지가 「나쁨」인 날이 가장 {'적은' if good else '많은'} 계절은 {order[0][0]}입니다. {'' if said else '한 해 평균 '}{_days(order[0][1])}이고, "
                f"그다음은 {', '.join(f'{s}({_days(x)})' for s, x in order[1:])}입니다. {of + ' 값입니다' if said else span + '을 평균했습니다'}. 겨울은 12월과 1~2월입니다. ")
        charts = [_bar(f"{name} 계절마다 초미세먼지 「나쁨」 일수", "일", [(s, round(x, 1)) for s, x in four.items()])]
    else:
        good = bool(re.search(LESS, q)) and not re.search(r"심[한하해했]|나[쁜빠빴]|많[은이았]", q)
        order = sorted(by.items(), key=lambda r: r[1], reverse=not good)
        end, tie = order[-1], [m for m, x in sorted(by.items()) if x == order[-1][1]]
        text = (f"{name}에서 초미세먼지가 「나쁨」인 날이 가장 {'적은' if good else '많은'} 달은 {order[0][0]}월입니다. {'' if said else '한 해 평균 '}{_days(order[0][1])}이고, "
                f"그다음은 {', '.join(f'{m}월({_days(x)})' for m, x in order[1:4])}입니다. 가장 {'많은' if good else '적은'} 달은 {', '.join(f'{m}월' for m in tie)}({_days(end[1])})입니다. {of + ' 값입니다' if said else span + '을 평균했습니다'}. ")
        charts = [_bar(f"{name} 달마다 초미세먼지 「나쁨」 일수", "일", [(f"{m}월", round(x, 1)) for m, x in by.items()])]
    return out(front + text + note, f"{name} 달마다 미세먼지", AIR_CREDIT, lines, charts, ["미세먼지가 가장 심한 시도는?", "봄에 미세먼지가 가장 심한 지역은?"])


def bad_days(v, ys):
    """마지막 세 해의 초미세먼지 「나쁨」 일수 평균. 한 해만 보면 그해 날씨에 크게 흔들린다."""
    return sum(v["해"][t][0] for t in ys[-3:]) / 3


def standing(at, key, name, ys):
    """그곳이 다른 곳보다 심한 편인지 한 문장. 시도는 시도끼리, 구나 시는 같은 시도 안에서. 비교할 곳이 셋이 안 되면 빈 문자열."""
    city = " " not in key
    side = key.split()[0]
    peers = {k: bad_days(v, ys) for k, v in at.items() if (" " not in k) == city and (city or k.startswith(side + " "))}
    if len(peers) < 3 or key not in peers:
        return ""
    mine, n = peers[key], len(peers)
    more, less = sum(round(v, 1) > round(mine, 1) for v in peers.values()), sum(round(v, 1) < round(mine, 1) for v in peers.values())
    where = f"시도 {n}곳" if city else f"{side}에서 잰 {n}곳"
    rank = (f"{more + 1}번째로 많습니다" if more else "가장 많습니다") if more <= less else (f"{less + 1}번째로 적습니다" if less else "가장 적습니다")
    level = "심한 편입니다" if more < n / 3 else "심하지 않은 편입니다" if less < n / 3 else "중간쯤입니다"
    return f"{eun(name)} {'다른 시도와' if city else f'{side}의 다른 곳과'} 비교하면 초미세먼지가 {level}. 「나쁨」인 날이 {ys[-3]}~{ys[-1]}년에 한 해 평균 {mine:.0f}일로, {where} 가운데 {rank}. "


def versus(town, at, where, ys):
    """「미세먼지 인천이 서울보다 심해?」. 두 곳 넘게 말했을 때. 측정소가 없는 곳이 있으면 None."""
    rows = []
    for name, level, idx in where:
        key = town.t.loc[min(idx), "시도"] if level == "시도" else keys(town)[min(idx)] if level != "나라" else ""
        if key not in at:
            return None
        rows.append((show(key), bad_days(at[key], ys), at[key]["해"][ys[-1]][0]))
    rows = sorted(dict.fromkeys(rows), key=lambda r: -r[1])
    if len(rows) < 2:
        return None
    span, close = f"{ys[-3]}~{ys[-1]}년", rows[0][1] - rows[1][1] < 1.5
    text = (f"{rows[0][0]}{'과' if (ord(rows[0][0][-1]) - 0xAC00) % 28 else '와'} {rows[1][0]}의 초미세먼지는 비슷합니다. " if close and len(rows) == 2 else f"초미세먼지는 {rows[0][0]}{'이' if (ord(rows[0][0][-1]) - 0xAC00) % 28 else '가'} {'더' if len(rows) == 2 else '가장'} 심합니다. ")
    text += (f"「나쁨」인 날이 {span}에 한 해 평균 " + ", ".join(f"{n} {v:.0f}일" for n, v, _ in rows) + f"입니다. {ys[-1]}년만 보면 " + ", ".join(f"{n} {x}일" for n, _, x in rows)
             + "입니다. 초미세먼지가 하루 평균 35㎍/㎥를 넘은 날을 「나쁨」으로 셌습니다. 며칠 차이는 그해 날씨만으로도 생깁니다.")
    return out(text, f"{', '.join(r[0] for r in rows)}의 초미세먼지 비교", AIR_CREDIT, _table(["곳", f"{span} 평균", f"{ys[-1]}년"], [(n, f"{v:.0f}일", f"{x}일") for n, v, x in rows]),
               [_bar(f"초미세먼지 「나쁨」 일수, {span} 평균", "일", [(n.split()[-1], round(v, 1)) for n, v, _ in rows])], ["미세먼지가 가장 심한 시도는?", "미세먼지가 가장 심한 달은?"])


def air(q, town, sheet, today):
    d = sheet.get("미세먼지")
    if not d:
        return _no(WAIT)
    ys, at = d["해"], d["곳"]
    last = ys[-1]
    if re.search(r"지금|오늘|내일|모레|이번\s*[주달]|지난\s*[주달]|저번\s*[주달]|실시간|어제|마스크", q):
        return _no(f"그 질문에 맞는 날마다의 미세먼지 값을 찾지 못했습니다. 지금 값과 내일 예보, {last}년까지 해마다 심한 날이 며칠이었는지는 답할 수 있습니다.") | {"예시": AIR_ASKS}
    said = [y for y in re.findall(r"(20\d\d)\s*년", q)] + ([str(today.year - 2)] if "재작년" in q else []) + ([str(today.year - 1)] if re.search(r"(?<!재)작년|지난해", q) else []) + ([str(today.year)] if re.search(r"올해", q) else [])
    if any(y not in ys for y in said):
        bad = next(y for y in said if y not in ys)
        return _no(f"{bad}년 미세먼지 자료는 없습니다. 확정된 값이 {ys[0]}년부터 {last}년까지 있습니다.") | {"예시": AIR_ASKS}
    if re.search(MONTHLY, q) or "언제" in q and not re.search(r"언제\s*(?:부터|까지)|(?:[한은쁜던]|어느|무슨)\s*해(?=[가는은\s?]|$)|년도|연도", q):
        return air_months(q, town, d, said)
    y = said[0] if said else last
    coarse = not re.search(r"초미세", q)
    note = "초미세먼지가 하루 평균 35㎍/㎥를 넘은 날을 「나쁨」으로 셌습니다. "
    where = asked(town, q) if town else []
    if where is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": AIR_ASKS}
    if (re.search(TOP, q) and re.search(WHERE + r"|시도|도시", q)) and (not where or where[0][1] in ("시도", "나라")):
        side = where[0][0] if where and where[0][1] == "시도" else ""
        city = not side and not re.search(r"시군구|(?:어느|어떤|무슨)\s*(?:구|시|군|동네)|동네", q)
        rows = [(k, v["해"][y]) for k, v in at.items() if (" " not in k) == city and (not side or k.startswith(("서울 ", "인천 ", "경기 ") if side == "수도권" else side + " "))]
        if len(rows) < 3:
            return _no(f"{side}에는 비교할 만큼 측정소가 없습니다.") | {"예시": AIR_ASKS}
        good = bool(re.search(LESS, q)) and not re.search(r"심한|나쁜|많은", q)
        rows.sort(key=lambda r: (r[1][0], r[1][2]), reverse=not good)
        name = (lambda k: k.split()[-1]) if side else show
        text = (f"{y}년에 {side + '에서 ' if side else ''}초미세먼지가 「나쁨」인 날이 가장 {'적었던' if good else '많았던'} 곳은 {eun(name(rows[0][0]))[:-1]}{'이고' if eun(name(rows[0][0]))[-1] == '은' else '고'}, {rows[0][1][0]}일입니다. "
                f"그다음은 {', '.join(f'{name(k)}({v[0]}일)' for k, v in rows[1:4])}입니다. {len(rows)}곳을 비교했고, 가장 {'많았던' if good else '적었던'} 곳은 {name(rows[-1][0])}({rows[-1][1][0]}일)입니다. {note}"
                "여러 해에 걸쳐 계속 잰 측정소만 썼습니다.")
        return out(text, f"{y}년 초미세먼지 「나쁨」 일수", AIR_CREDIT, _table(["곳", "초미세먼지 나쁨", "미세먼지 나쁨", "초미세먼지 평균"], [(name(k), f"{v[0]}일", f"{v[1]}일", f"{v[2]}㎍/㎥") for k, v in rows[:40]]),
                   [_bar(f"{y}년 초미세먼지 「나쁨」 일수", "일", [(k.split()[-1], v[0]) for k, v in rows[:12]])], ["인천에서 미세먼지가 심한 날이 예전보다 늘었어?"])
    front, name, key = "", None, None
    if where:
        name, level, rows = where[0]
        key = town.t.loc[min(rows), "시도"] if level == "시도" else keys(town)[min(rows)]
        if level not in ("시도", "나라") and key not in at:
            front, key = f"{eun(name)} 여섯 해를 모두 잰 측정소가 없어 {key.split()[0]} 전체로 답합니다. ", key.split()[0]
            name = key
        elif level not in ("시도", "나라") and show(key) != name:
            front, name = f"측정소가 구마다 몇 곳뿐이라 {key} 값으로 답합니다. ", key
        if level == "나라":
            key = None
    if key is None:
        front, key, name = ("" if re.search("서울", q) else "지역 이름이 없어 서울 값으로 답합니다. "), "서울", "서울"
    v = at.get(key)
    if not v:
        return _no(f"{name}에는 여섯 해를 모두 잰 측정소가 없습니다.") | {"예시": AIR_ASKS}
    v, n = v["해"], v["측정소"]
    two = sorted(set(said))
    if len(two) < 2 and re.search(r"(?:작년|지난해|1\s*년\s*전)\s*(?:보다|대비|에\s*비|이랑|하고|과)", q) and two in ([], [last]) and len(where) < 2:
        a, b = ys[-2:]
        gap = v[b][0] - v[a][0]
        text = (f"{int(last) + 1}년 값은 아직 확정되지 않아 {b}년과 {a}년을 비교합니다. {name}에서 초미세먼지가 「나쁨」인 날은 {b}년에 {v[b][0]}일로, {a}년({v[a][0]}일)" + ("과 같습니다. " if not gap else f"보다 {abs(gap)}일 {'많' if gap > 0 else '적'}습니다. ")
                + f"한 해 평균 농도는 {b}년 {v[b][2]}㎍/㎥, {a}년 {v[a][2]}㎍/㎥입니다. 며칠 차이는 그해 날씨만으로도 생깁니다. ")
        said = True
    elif len(two) > 1:
        a, b = two[0], two[-1]
        gap = v[b][0] - v[a][0]
        text = (f"{name}에서 초미세먼지가 「나쁨」인 날은 {b}년에 {v[b][0]}일로, {a}년({v[a][0]}일)" + ("과 같습니다. " if not gap else f"보다 {abs(gap)}일 {'많' if gap > 0 else '적'}습니다. ")
                + f"미세먼지가 「나쁨」인 날은 {b}년에 {v[b][1]}일, {a}년에 {v[a][1]}일입니다. 며칠 차이는 그해 날씨만으로도 생깁니다. ")
    elif said:
        text = f"{y}년 {name}에서 초미세먼지가 「나쁨」인 날은 {v[y][0]}일이고, 미세먼지가 「나쁨」인 날은 {v[y][1]}일입니다. "
    elif len(where) > 1 and re.search(r"보다|비교|중에?\s|어디|차이|비해", q) and (a := versus(town, at, where, ys)):
        return a
    elif re.search(r"(?:한|쁜|쁘던|은|던|았던|었던)\s*해(?=[가는은\s?.!]|$)|(?:몇\s*년도?|어느\s*해|무슨\s*해)", q) and re.search(TOP, q):
        good = bool(re.search(rf"{LESS}|좋았|깨끗했|적었", q)) and not re.search(r"심한|나쁜|많은", q)
        order = sorted(ys, key=lambda t: v[t][0], reverse=not good)
        text = (f"{name}에서 초미세먼지가 「나쁨」인 날이 가장 {'적었' if good else '많았'}던 해는 {order[0]}년({v[order[0]][0]}일)입니다. 그다음은 {', '.join(f'{t}년({v[t][0]}일)' for t in order[1:3])}이고, 가장 {'많았' if good else '적었'}던 해는 {order[-1]}년({v[order[-1]][0]}일)입니다. "
                f"{ys[0]}년부터 {last}년까지 여섯 해를 비교했습니다. ")
    elif not re.search(r"늘|줄|예전|옛날|갈수록|점점|추세|추이|변화|해마다|나아|좋아|[나심]\S*[빠해]졌|전보다", q) and (first := standing(at, key, name, ys)):  # 「심해?」에는 다른 곳보다 심한지부터 답한다
        a, b = sum(v[t][0] for t in ys[:3]) / 3, sum(v[t][0] for t in ys[-3:]) / 3
        text = (first + f"그 앞 세 해({ys[0]}~{ys[2]}년)의 평균 {a:.0f}일" + ("과 비슷합니다. " if abs(b - a) < 3 else f"보다 {'늘었습니다' if b > a else '줄었습니다'}. ")
                + f"가장 많았던 해는 {max(ys, key=lambda t: v[t][0])}년({max(v[t][0] for t in ys)}일)이고, {last}년은 {v[last][0]}일입니다. ")
        if coarse:
            text += f"알갱이가 더 큰 미세먼지(하루 평균 80㎍/㎥ 초과)가 「나쁨」인 날은 {last}년에 {v[last][1]}일입니다. "
    else:
        a, b = sum(v[t][0] for t in ys[:3]) / 3, sum(v[t][0] for t in ys[-3:]) / 3
        gap = b - a
        text = (f"{name}에서 초미세먼지가 심한 날은 {'늘지 않았습니다' if abs(gap) < 3 else '늘었습니다' if gap > 0 else '줄었습니다'}. 「나쁨」인 날이 {ys[0]}~{ys[2]}년에는 한 해 평균 {a:.0f}일, {ys[-3]}~{last}년에는 {b:.0f}일입니다. "
                + ("해마다 들쭉날쭉해서 며칠 차이로는 늘거나 줄었다고 하기 어렵습니다. " if abs(gap) < 3 else "")
                + f"가장 많았던 해는 {max(ys, key=lambda t: v[t][0])}년({max(v[t][0] for t in ys)}일)이고, {last}년은 {v[last][0]}일입니다. ")
        if coarse:
            text += f"알갱이가 더 큰 미세먼지(하루 평균 80㎍/㎥ 초과)가 「나쁨」인 날은 {last}년에 {v[last][1]}일입니다. "
    text += note + f"{name}에서 여섯 해 동안 계속 잰 측정소 {n}곳의 평균입니다. " + ("" if said else f"{int(last) + 1}년 값은 아직 확정되지 않아 없습니다.")
    return out(front + text.strip(), f"{name} 해마다 미세먼지 「나쁨」 일수", AIR_CREDIT, _table(["해", "초미세먼지 나쁨", "미세먼지 나쁨", "초미세먼지 평균"], [(f"{t}년", f"{v[t][0]}일", f"{v[t][1]}일", f"{v[t][2]}㎍/㎥") for t in ys]),
               [_bar(f"{name} 초미세먼지 「나쁨」 일수", "일", [(f"{t}년", v[t][0]) for t in ys])], ["미세먼지가 가장 심한 시도는?"])


# ── 범죄 · 인구밀도 ──

CRIME = r"어디\S*\s*안전|(?:더|제일|가장)\s*(?:안전|위험)|(?:안전|위험)한\s*(?:동네|곳|지역|[구시군](?=[은는이\s?]))|범죄|치안|절도|도둑|강력\s*사건|폭력\s*(?:사건|범죄)"
DENSE = r"(?:인구\s*)?밀도|면적|넓이|빽빽|(?:제일|가장)\s*(?:넓은|좁은)"
SHOP = r"카페|커피|가게|상가|점포|식당|음식점|편의점|병원|의원|약국|학원|치킨|미용실|빵집|업종|경쟁|직장|일자리|회사|충전|공원|나무"  # 「카페 밀도」는 넓이 자료로 답하지 않는다
CRIME_CREDIT, AREA_CREDIT = "경찰청 범죄 발생 지역별 통계", "국토교통부 지적기본통계집계"
CRIME_ASKS = ["범죄가 인구에 비해 가장 많은 시군구는?", "인구밀도가 가장 높은 시군구는?", "부평구 범죄 얼마나 일어나?"]
MIN = 30_000  # 이보다 적게 사는 곳은 몇 건으로도 비율이 크게 바뀐다


def ground(town, sheet):
    """시군구마다 인구, 넓이(㎢), 범죄 수."""
    d = town.t.groupby(keys(town))["인구"].sum().to_frame()
    d["넓이"] = pd.Series(sheet["면적"]["곳"])
    c = pd.DataFrame.from_dict(sheet["범죄"]["곳"], orient="index", columns=sheet["범죄"]["칸"])
    d = d.join(c).dropna()
    d["밀도"] = d["인구"] / d["넓이"]
    return d


def crime(q, town, sheet):
    if not sheet.get("범죄") or not sheet.get("면적"):
        return _no(WAIT)
    d, y = ground(town, sheet), year(sheet["범죄"]["판"])[0]
    kind, col = next(((n, c) for pat, n, c in ((r"절도|도둑|훔", "절도", "절도범죄"), (r"폭력|폭행", "폭력 범죄", "폭력범죄"), (r"강력|살인|강도|성폭력|성범죄", "강력 범죄", "강력범죄"), (r"사기|횡령", "지능 범죄(사기, 횡령 등)", "지능범죄"), (r"교통", "교통 범죄", "교통범죄")) if re.search(pat, q)), ("범죄", "모두"))
    d["율"] = d[col] / d["인구"] * 1000
    safe = "안전하거나 위험한 곳을 가려 드리지는 못하고, 범죄 통계로만 답합니다. " if re.search(r"안전|위험|치안", q) else ""
    note = (f"범죄 수는 {y}년, 인구는 {when(town.month['인구'])} 말 자료입니다. 범죄가 일어난 곳으로 세므로, 일하거나 놀러 오는 사람이 많은 중심가는 사는 사람에 비해 높게 나옵니다. "
            "그래서 이 숫자만으로 어느 동네가 위험한지는 알 수 없습니다.")
    credit = f"{CRIME_CREDIT}, {CREDIT['인구']}"
    whole = d[col].sum() / d["인구"].sum() * 1000
    where = asked(town, q)
    if where is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": CRIME_ASKS}
    if re.search(DENSE, q) and re.search(r"관계|상관|영향|따라|높을수록|많을수록|관련", q):
        big = d[d["인구"] >= MIN]
        r = big["율"].rank().corr(big["밀도"].rank())
        half = big["밀도"] > big["밀도"].median()
        real = abs(r) * (len(big) - 1) ** .5 > 2
        head = ("인구밀도가 높은 곳과 낮은 곳의 범죄 발생률은 뚜렷하게 다르지 않습니다. " if not real else f"인구밀도가 높은 시군구일수록 인구에 비해 {kind.split('(')[0]}가 {'많은' if r > 0 else '적은'} 편이지만, 관계는 {'약합니다' if abs(r) < .4 else '중간 정도입니다' if abs(r) < .7 else '뚜렷합니다'}. ")
        text = (head + f"시군구 {len(big)}곳에서 두 순위의 상관계수는 {r:.2f}입니다. 밀도로 반씩 나누면 주민 1,000명당 {kind.split('(')[0]}는 높은 쪽이 {big.loc[half, '율'].median():.1f}건, 낮은 쪽이 {big.loc[~half, '율'].median():.1f}건입니다(중간값). "
                f"가장 높은 {', '.join(show(k) for k in big['율'].nlargest(3).index)}처럼 드나드는 사람이 많은 중심가에서 특히 높습니다. 함께 움직인다고 해서 밀도가 범죄의 까닭이라는 뜻은 아닙니다. " + note)
        top = big.sort_values("율", ascending=False)
        return out(text, "인구밀도와 범죄 발생률의 관계", credit + ", " + AREA_CREDIT, _table(["곳", "1,000명당 범죄", "1㎢에 사는 사람"], [(show(k), f"{v['율']:.1f}건", f"{v['밀도']:,.0f}명") for k, v in top.head(30).iterrows()]),
                   [{"꼴": "점", "제목": "인구밀도와 주민 1,000명당 범죄", "단위": "건", "x단위": "명/㎢", "x": [round(x) for x in big["밀도"]], "값": [{"이름": "시군구", "y": [round(x, 1) for x in big["율"]]}], "이름표": [show(k) for k in big.index]}], CRIME_ASKS[:2])
    side = next((w for w in where if w[1] == "시도"), None)
    if not where or side and (re.search(TOP, q) and re.search(WHERE, q) or re.search(r"(?:안전|위험)한\s*(?:동네|곳|지역|데|구)|(?:안전|위험)\S*\s*어디|어디\S*\s*(?:안전|위험)", q)):  # 「서울 안전한 동네」에 서울 전체의 건수만 말하던 것
        v, broad = d[d["인구"] >= MIN], not where and re.search(r"시도|광역|도시", q)
        if broad:
            v = d.groupby(d.index.str.split().str[0])[["인구", col]].sum()
            v["율"] = v[col] / v["인구"] * 1000
        if side:
            v = d[d.index.str.startswith(town.t.loc[min(side[2]), "시도"] + " ")]
        if len(v) < 3:
            return _no("비교할 곳이 모자랍니다. 더 넓은 지역으로 물어보세요.") | {"예시": CRIME_ASKS}
        few = bool(re.search(LESS, q)) and not re.search(r"많은|높은|위험", q)
        v = v.sort_values("율", ascending=few)
        name = (lambda k: k.split()[-1]) if side else show
        text = (f"{side[0] + '에서 ' if side else ''}인구에 비해 {kind.split('(')[0]}가 가장 {'적은' if few else '많은'} 곳은 {name(v.index[0])}입니다. 주민 1,000명에 한 해 {v['율'].iloc[0]:.1f}건꼴입니다. "
                f"그다음은 {', '.join(f'{name(k)}({x:.1f}건)' for k, x in v['율'].iloc[1:4].items())}입니다. 전국 평균은 {whole:.1f}건입니다. " + ("" if side else f"시도 {len(v)}곳을 비교했습니다. " if broad else f"주민이 {MIN:,}명이 넘는 시군구 {len(v)}곳을 비교했습니다. ") + note)
        return out(safe + text, f"{y}년 주민 1,000명당 {kind}", credit, _table(["곳", "1,000명당", f"{y}년 건수"], [(name(k), f"{x['율']:.1f}건", f"{x[col]:,.0f}건") for k, x in v.head(30).iterrows()]),
                   [_bar(f"주민 1,000명당 {kind.split('(')[0]}, {'적은' if few else '많은'} 곳부터", "건", [(k.split()[-1], round(x, 1)) for k, x in v["율"].head(10).items()])], CRIME_ASKS[1:])
    rows, front = [], ""
    for name, level, rs in where[:4]:
        at = set(keys(town)[sorted(rs)])
        if level == "동":
            front = f"범죄 자료는 구와 시까지만 있어 {show(next(iter(at)))} 전체로 답합니다. "
        x = d[d.index.isin(at)]
        if len(x):
            rows.append((show(next(iter(at))) if len(at) == 1 else name, x[col].sum(), x[col].sum() / x["인구"].sum() * 1000, x))
    if not rows:
        return _no(WAIT)
    if len(rows) > 1:
        rows.sort(key=lambda r: -r[2])
        text = f"인구에 비해 {kind.split('(')[0]}가 더 많은 곳은 {rows[0][0]}입니다. 주민 1,000명당 한 해에 " + ", ".join(f"{eun(k)} {r:.1f}건({n:,.0f}건)" for k, n, r, _ in rows) + f"입니다. 전국 평균은 {whole:.1f}건입니다. "
    else:
        k, n, r, x = rows[0]
        text = f"{y}년 {k}에서 일어난 {eun(kind.split('(')[0])} {n:,.0f}건입니다. 주민 1,000명당 {r:.1f}건으로, 전국 평균({whole:.1f}건)보다 {'많습니다' if r > whole * 1.02 else '적습니다' if r < whole * .98 else '많지도 적지도 않습니다'}. "
        if col == "모두":
            text += f"그 가운데 절도는 {x['절도범죄'].sum():,.0f}건, 폭력은 {x['폭력범죄'].sum():,.0f}건, 살인과 강도, 성범죄 같은 강력 범죄는 {x['강력범죄'].sum():,.0f}건입니다. "
    return out(safe + front + text + note, f"{y}년 {', '.join(r[0] for r in rows)} {kind}", credit, _table(["곳", f"{y}년 건수", "1,000명당"], [(k, f"{n:,.0f}건", f"{r:.1f}건") for k, n, r, _ in rows]), [], CRIME_ASKS[:2])


def density(q, town, sheet):
    if not sheet.get("면적"):
        return _no(WAIT)
    d = town.t.groupby(keys(town))["인구"].sum().to_frame()
    d["넓이"] = pd.Series(sheet["면적"]["곳"])
    d = d.dropna()
    d["밀도"] = d["인구"] / d["넓이"]
    wide = not re.search(r"밀도|빽빽", q)
    col, unit = ("넓이", "㎢") if wide else ("밀도", "명")
    credit, note = f"{AREA_CREDIT}, {CREDIT['인구']}", f"넓이는 {year(sheet['면적']['판'])[0]}년 말, 인구는 {when(town.month['인구'])} 말 자료입니다."
    where = asked(town, q)
    if where is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": CRIME_ASKS[1:2]}
    if any(w[1] == "동" for w in where):
        return _no("넓이는 구와 시까지만 있습니다. 구나 시 이름으로 물어보세요.") | {"예시": ["연수구 인구밀도는?", "인구밀도가 가장 높은 시군구는?"]}
    side = next((w for w in where if w[1] == "시도"), None)
    if not where or side and re.search(TOP + r"|넓은|좁은", q) and re.search(WHERE, q):
        v = d[d.index.str.startswith(town.t.loc[min(side[2]), "시도"] + " ")] if side else d
        few = bool(re.search(r"낮은|적은|좁은|작은", q))
        v = v.sort_values(col, ascending=few)
        name = (lambda k: k.split()[-1]) if side else show
        kind = ("좁은" if few else "넓은") if wide else f"인구밀도가 {'낮은' if few else '높은'}"
        say = lambda x: f"{x:,.1f}㎢" if wide else f"1㎢에 {x:,.0f}명"  # noqa: E731
        text = (f"{side[0] + '에서 ' if side else ''}가장 {kind} 곳은 {name(v.index[0])}이고, {say(v[col].iloc[0])}입니다. ".replace("가장 인구밀도가", "인구밀도가 가장")
                + f"그다음은 {', '.join(f'{name(k)}({x:,.0f}{unit})' for k, x in v[col].iloc[1:4].items())}입니다. 시와 군, 구 {len(v)}곳을 비교했습니다. " + note)
        return out(text, f"{'넓이' if wide else '인구밀도'} 순위", credit, _table(["곳", "1㎢에 사는 사람", "넓이", "인구"], [(name(k), f"{x['밀도']:,.0f}명", f"{x['넓이']:,.1f}㎢", f"{x['인구']:,.0f}명") for k, x in v.head(30).iterrows()]),
                   [_bar("넓이" if wide else "1㎢에 사는 사람", unit, [(k.split()[-1], round(x)) for k, x in v[col].head(10).items()])], ["범죄율과 인구밀도 사이에 관계가 있어?"])
    rows = []
    for name, _, rs in where[:4]:
        at = set(keys(town)[sorted(rs)])
        x = d[d.index.isin(at)]
        rows.append((show(next(iter(at))) if len(at) == 1 else name, x["인구"].sum(), x["넓이"].sum()))
    if wide:
        text = " ".join(f"{k}의 넓이는 {a:,.1f}㎢이고, 1㎢에 {p / a:,.0f}명꼴로 삽니다." for k, p, a in rows) + " " + note
    else:
        text = ", ".join(f"{eun(k)} 1㎢에 {p / a:,.0f}명꼴로 {'살고' if i < len(rows) else '삽니다'}(넓이 {a:,.1f}㎢, 인구 {p:,.0f}명)" for i, (k, p, a) in enumerate(rows, 1)) + f". 전국은 1㎢에 {d['인구'].sum() / d['넓이'].sum():,.0f}명입니다. " + note
    return out(text, f"{', '.join(r[0] for r in rows)} {'넓이' if wide else '인구밀도'}", credit, _table(["곳", "1㎢에 사는 사람", "넓이"], [(k, f"{p / a:,.0f}명", f"{a:,.1f}㎢") for k, p, a in rows]), [], ["인구밀도가 가장 높은 시군구는?"])


# ── 응급실 ──

EMERGENCY = r"응급실|응급\s*(?:의료|센터|병원)"
FAR = 10  # km
ER_ASKS = ["인천에서 응급실이 먼 동네는 어디야?", "부평구에 응급실 어디 있어?"]
ISLE = ("옹진군", "신안군", "울릉군")  # 거의 섬으로만 된 군. 곧은 거리로는 뜻이 없어 줄 세울 때 뺀다
METRO = ("서울", "부산", "대구", "인천", "대전", "울산")
SMALL = "응급실운영신고기관"  # 응급의료기관으로 지정받지 않고 응급실을 연다고 신고한 병원


def km(a, b):
    return np.hypot((a[0] - b[0]) * 111.32 * np.cos(np.radians((a[1] + b[1]) / 2)), (a[1] - b[1]) * 110.95)


def dongs(town, rows, spots):
    """동마다 사람이 모여 사는 자리(가게들의 한가운데)."""
    bare = lambda s: re.sub(r"[^가-힣\d]", "", s)  # noqa: E731 — 가운뎃점이 자료마다 다르다
    at = {}
    for k, v in spots.items():
        side, gu, dong = k.split("|")
        side = SIDO.get(side) or SIDO.get(side[:2], side[:2])
        at[side, "" if side == "세종" else bare(gu), bare(dong)] = v
    t = town.t.loc[sorted(rows)]
    t = t[t["동"].fillna("") != ""]
    got = [at.get((r["시도"], bare(r["시군구"] or ""), bare(r["동"]))) for _, r in t.iterrows()]
    return t.assign(경도=[g[0] if g else None for g in got], 위도=[g[1] if g else None for g in got]).dropna(subset=["경도"])


def nearest(town, rows, spots, main):
    """동마다 가장 가까운 응급실까지의 거리(km)와 그 병원."""
    d = dongs(town, rows, spots)
    if d.empty:
        return d
    far = km((d["경도"].to_numpy(float)[:, None], d["위도"].to_numpy(float)[:, None]), (np.array([h[4] for h in main]), np.array([h[5] for h in main])))
    return d.assign(거리=far.min(axis=1), 병원=[main[i][0] for i in far.argmin(axis=1)], 어디=[main[i][2] for i in far.argmin(axis=1)])


def most_rooms(main, name, spots, few, unit, day):
    """「경기도에 응급실이 많은 도시」. 시군구마다 센다. 전국에서 도시를 물으면 특별시와 광역시는 통째로 한 도시다."""
    cities = unit in ("도시", "시")
    whole = name == "전국" and cities

    def label(k):
        side, gu = k.split(" ", 1)
        if whole and (side in METRO or side == "전남광주" and gu.endswith("구")):
            return "광주" if side == "전남광주" else side
        return show(k) if name == "전국" else gu
    spots = {k for k in spots if k and not (cities and k.endswith("군") and k.split()[0] not in METRO)}
    if unit in ("구", "군") and any(k.endswith(unit) for k in spots):
        spots = {k for k in spots if k.endswith(unit)}
    n = Counter({label(k): 0 for k in spots})
    n.update(label(h[2]) for h in main if h[2] in spots)
    rows = sorted(n.items(), key=lambda r: (r[1] if few else -r[1], r[0]))
    top = [k for k, v in rows if v == rows[0][1]]
    rest = rows[len(top):len(top) + 3]
    many = f"{', '.join(top[:5])}{' 등 ' + str(len(top)) + '곳' if len(top) > 5 else ''}"
    day = pd.Timestamp(day)
    text = ((f"{name}에서 응급의료기관이 하나도 없는 곳은 {many}입니다. 지정받지 않고 응급실을 연다고 신고한 병원은 있을 수 있습니다. " if not rows[0][1] else
             f"{name}에서 응급실이 가장 {'적은' if few else '많은'} 곳은 {many}({rows[0][1]}곳{'씩' if len(top) > 1 else ''})입니다. ")
            + (f"그다음은 {', '.join(f'{k}({v}곳)' for k, v in rest)}입니다. " if rest and rows[0][1] else "")
            + ("" if few else "인구에 비해 많은지는 이 수만으로 알 수 없습니다. ")
            + f"{day.year}년 {day.month}월 {day.day}일에 응급의료기관으로 올라 있는 곳만 셌습니다. 급할 때는 119에 전화하시면 갈 수 있는 응급실을 알려 줍니다.")
    return out(text, f"{name}에서 응급실이 {'적은' if few else '많은'} 곳", "국립중앙의료원 전국 응급의료기관 정보", _table(["곳", "응급실"], [(k, f"{v}곳") for k, v in rows[:30]]),
               [_bar("응급실 수", "곳", rows[:10])] if rows[0][1] else [], ER_ASKS[:1])


def emergency(q, town, sheet, opened):
    e, c = (opened or {}).get("응급실"), sheet.get("동")
    if not e or not c:
        return _no(WAIT)
    where = asked(town, q)
    if where is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": ER_ASKS}
    near = re.search(r"가까운\s*(?:동네|동|마을|지역|아파트)(?=[은는이가\s?.!]|$)", q)
    ranked = near or re.search(r"먼|멀|어려운|어렵|부족|없는|취약|이동|거리|얼마나\s*걸", q)
    few = re.search(r"(많은|많이\s*있는|적은)\s*(시군구|도시|시|구|군|곳|지역|동네|데)|(없는)\s*(시군구|도시|시|구|군)(?!\S*[동읍면])", q)
    if not where and not ranked and not few:
        return _no("어느 동네의 응급실인지 알 수 없습니다. 시나 구, 동 이름을 넣어 물어보세요. 급할 때는 119에 전화하시면 갈 수 있는 응급실을 알려 줍니다.") | {"예시": ER_ASKS}
    name, level, rs = where[0] if where else ("전국", "나라", frozenset(town.t.index))
    main = [h for h in e["곳"] if h[1] != SMALL]
    if len(where) > 1 and not ranked and all(w[1] != "동" for w in where):  # 「부산이랑 대구 응급실 어디가 많아」
        many = sorted(((w, sum(h[2] in set(keys(town)[sorted(r)]) for h in main)) for w, _, r in where[:6]), key=lambda x: -x[1])
        day = pd.Timestamp(e["날"])
        first = [w for w, n in many if n == many[0][1]]
        text = (f"응급실은 {first[0]}에 가장 많습니다. " if len(first) == 1 and len(many) > 2 else f"응급실은 {first[0]}에 더 많습니다. " if len(first) == 1 else "응급실은 ") + ", ".join(f"{w} {n}곳" for w, n in many) + ("으로 같습니다. " if len(first) == len(many) else "입니다. ")
        return out(text + f"사람이 많은 곳일수록 많게 나오는 수입니다. {day.year}년 {day.month}월 {day.day}일에 응급의료기관으로 올라 있는 곳만 셌습니다.", f"{', '.join(w for w, _ in many)}의 응급실 수", "국립중앙의료원 전국 응급의료기관 정보", _table(["곳", "응급실"], [(w, f"{n}곳") for w, n in many]), [], ER_ASKS[:1])
    if few and level in ("나라", "시도"):
        return most_rooms(main, name, set(keys(town)[sorted(rs)]), few[1] in ("적은", None), few[2] or few[4], e["날"])
    if near and len(where) > 1:  # 「강남구랑 송파구 응급실 가까운 동네」
        name, rs = ", ".join(w[0] for w in where), frozenset().union(*(w[2] for w in where))
    d = nearest(town, rs, c["곳"], main)
    if d.empty:
        return _no("그 동네의 위치를 찾지 못했습니다. 구 이름으로 물어보세요.") | {"예시": ER_ASKS}
    d = d.sort_values("거리", ascending=False)
    how = "동마다 가게들이 모인 한가운데에서 가장 가까운 응급실까지 지도 위의 곧은 거리로 쟀습니다. 도로로 가는 길은 이보다 멀고, 섬은 배편에 달려 있습니다. "
    day = pd.Timestamp(e["날"])
    note = f"{day.year}년 {day.month}월 {day.day}일에 응급의료기관으로 올라 있는 곳만 셌습니다. "
    call = "급할 때는 119에 전화하시면 갈 수 있는 응급실을 알려 줍니다."
    credit = "국립중앙의료원 전국 응급의료기관 정보, 소상공인시장진흥공단 상가(상권)정보"
    if level == "동" or not ranked:
        spots = set(keys(town)[sorted(rs)])
        gus = set(town.t.loc[sorted(rs), "시군구"].fillna("").str.split().str[0])
        here = lambda h: h[2] in spots and (level != "시군구" or "·" not in h[2] or h[3] in gus)  # noqa: E731 — 인천의 묶은 구는 주소에 적힌 구로 다시 가른다
        inside, minor = [h for h in main if here(h)], [h for h in e["곳"] if h[1] == SMALL and here(h)]
        big = [h[0] for h in inside if h[1].startswith("권역응급")]
        lines = _table(["병원", "등급", "곳"], [(h[0], h[1], h[3]) for h in inside + minor])
        if level == "동":
            r, most = d.iloc[-1], d["거리"].max()  # 송도처럼 동이 여럿이면 가장 가까운 동에서 가장 먼 동까지(living.where와 같은 말)
            text = f"{name}에서 가장 가까운 응급실은 {r['병원']}이고, 곧은 거리로 {r['거리']:.1f}km" + (f"에서 {most:.1f}km 떨어져 있습니다. " if most - r["거리"] > .3 else "입니다. ") + how
        elif not inside:
            r = d.iloc[-1]
            text = f"{name} 안에는 응급의료기관이 없습니다. 가장 가까운 곳은 {show(r['어디'])}에 있는 {r['병원']}입니다. "
        elif len(inside) > 6:
            text = f"{name}의 응급실은 {len(inside)}곳입니다. " + (f"가장 큰 권역응급의료센터는 {', '.join(big[:8])}{' 등 ' + str(len(big)) + '곳' if len(big) > 8 else ''}입니다. " if big else "")
        else:
            text = f"{name}에 있는 응급실은 {len(inside)}곳입니다. {', '.join(f'{h[0]}({h[1]})' for h in inside)}입니다. "
        if minor and level != "동":
            text += f"응급의료기관으로 지정받지 않고 응급실을 연다고 신고한 병원도 {len(minor)}곳 있습니다. "
        if re.search(r"자리|병상|빈|지금|여유|붐|기다|대기", q):
            text, call = f"응급실에 지금 빈자리가 있는지는 답하지 않습니다. 119에 전화하시면 바로 갈 수 있는 응급실을 알려 줍니다. {text}", ""
        return out(text + note + call, f"{name} 응급실", credit, lines if level != "동" else [], [], ER_ASKS[:1])
    v = d[~d["시군구"].isin(ISLE)]
    skip = len(v) and len(v) < len(d)
    v = v if len(v) else d
    label = lambda r: f"{show(r['시도'] + ' ' + (r['시군구'] or '세종시')) if level == '나라' else r['시군구']} {r['동']}".strip()  # noqa: E731
    if near:
        v = v[v["인구"] > 0].sort_values("거리")
        close = v[v["거리"] <= 1]
        far = lambda k: f"{k:.1f}km" if k >= .1 else "100m 안"  # noqa: E731
        text = (f"{name}에서 응급실이 가장 가까운 동네는 {label(v.iloc[0])}입니다. {v.iloc[0]['병원']}까지 곧은 거리로 {far(v.iloc[0]['거리'])}입니다. "
                + (f"그다음은 {', '.join(f'{label(r)}({far(r.거리)})' for _, r in v.iloc[1:4].iterrows())}입니다. " if len(v) > 1 else "")
                + (f"응급실이 1km 안에 있는 동네는 {len(close):,}곳입니다. " if len(close) > 1 else ""))
        return out(text + how + note, f"{name}에서 응급실이 가까운 동네", credit, _table(["동네", "가장 가까운 응급실", "거리", "주민"], [(label(r), r["병원"], far(r["거리"]), f"{int(r['인구']):,}명") for _, r in v.head(30).iterrows()]), [], ER_ASKS)
    away = v[v["거리"] >= FAR]
    first = v.iloc[0]
    text = (f"{name}에서 {'섬으로 된 군을 빼면 ' if skip else ''}응급실이 가장 먼 동네는 {label(first)}입니다. 가장 가까운 {first['병원']}까지 곧은 거리로 {first['거리']:.1f}km입니다. "
            + (f"그다음은 {', '.join(f'{label(r)}({k:.1f}km)' for (_, r), k in zip(v.iloc[1:4].iterrows(), v['거리'].iloc[1:4]))}입니다. " if len(v) > 1 else "")
            + (f"응급실에서 {FAR}km가 넘게 떨어진 동네는 {len(away):,}곳이고, {int(away['인구'].sum()):,}명이 삽니다. " if len(away) else f"모든 동네가 {FAR}km 안에 있습니다. "))
    if skip:
        text += f"{', '.join(sorted(set(d['시군구']) & set(ISLE)))}은 배나 헬기로 옮겨야 하는 섬이 많아 순위에서 뺐습니다. "
    return out(text + how + note, f"{name}에서 응급실이 먼 동네", credit, _table(["동네", "가장 가까운 응급실", "거리", "주민"], [(label(r), r["병원"], f"{r['거리']:.1f}km", f"{int(r['인구']):,}명") for _, r in v.head(30).iterrows()]),
               [_bar("가장 가까운 응급실까지의 거리", "km", [(r["동"], round(float(r["거리"]), 1)) for _, r in v.head(10).iterrows()])], ER_ASKS[1:])


# ── 전기차 ──

CAR = r"전기\s*차(?![^?]*충전)[^?]*(?:몇\s*대|얼마나\s*(?:있|등록|많))|전기\s*차\s+[가-힣]+보다\s*(?:더\s*)?(?:많|적)|전기\s*차\S*\s*(?:제일|가장|등록|몇\s*대|대수|보급|비율|비중|많|수\b|어디\S*\s*(?:더\s*)?많)|등록\s*대수|전기차\s*대비|전기차에\s*비해"
CAR_CREDIT = "한국교통안전공단 시군구별 전기차 등록대수"


CAR_SHARE = r"비율|비중|보급률|(?:인구|주민)\s*(?:수)?(?:에|당|와|랑)?\s*(?:대비|비해|비하|비교|견)|\d+\s*명(?:당|에)"
ISLANDS = {"제주 제주시", "제주 서귀포시", "경북 울릉군"}


def borrowed(share, whole):
    """다른 곳에서 타는 차가 몰려 등록된 것으로 보이는 시군구. 주민 수에 비한 대수가 전국 평균의 두 배를 넘는 곳이다(부산 중구, 경북 성주군 등).
    제주와 울릉도는 실제로 전기차를 많이 타는 섬이라 뺄 까닭이 없다. 제주는 2025년 8월에 전국에서 처음으로 전체 차의 10%를 넘었다."""
    return [k for k, v in share.items() if v > whole * 2 and k not in ISLANDS]


def car_share(q, town, n, side, only, note, lead):
    """주민 수에 비해 전기차가 많은 곳."""
    people = town.t.groupby(keys(town))["인구"].sum()
    whole = n.sum() / people.sum() * 100
    if side == "시도":
        d = pd.DataFrame({"차": n.groupby(lambda k: k.split()[0]).sum(), "인구": people.groupby(lambda k: k.split()[0]).sum()}).dropna()
        gone, name = [], lambda k: "전남과 광주" if k == "전남광주" else k
    else:
        d = pd.DataFrame({"차": n, "인구": people}).dropna()
        d = d[d.index.str.startswith(only)]
        gone, name = borrowed(d["차"] / d["인구"] * 100, whole), show
        d = d.drop(gone)
    if len(d) < 2:
        return _no("비교할 곳이 모자랍니다. 시도 이름이나 전국으로 물어보세요.")
    few = bool(re.search(r"적은|적어|낮은|낮아", q)) and not re.search(r"많|높", q)
    d["몫"] = d["차"] / d["인구"] * 100
    d = d.sort_values("몫", ascending=few)
    say = lambda k: f"{name(k)}({d.at[k, '몫']:.1f}대)"  # noqa: E731
    text = (f"{lead or '전국에서 '}주민 수에 비해 전기차가 가장 {'적은' if few else '많은'} 곳은 {name(d.index[0])}입니다. 주민 100명에 {d['몫'].iloc[0]:.1f}대꼴입니다({d['차'].iloc[0]:,.0f}대). "
            f"그다음은 {', '.join(say(k) for k in d.index[1:4])}입니다. 전국은 100명에 {whole:.1f}대입니다. {'시도' if side == '시도' else '시와 군, 구'} {len(d)}곳을 비교했습니다. "
            + (f"{', '.join(show(k) for k in gone[:3])}{f' 등 {len(gone)}곳' if len(gone) > 3 else ''}은 주민 수에 비한 대수가 전국 평균의 두 배를 넘어 뺐습니다. 다른 곳에서 타는 차가 그곳에 등록되었을 수 있습니다. ".replace("구은", "구는") if gone else "") + note)
    return out(text, "주민 100명에 전기차 몇 대", f"{CAR_CREDIT}, 행정안전부 주민등록 인구", _table(["곳", "100명에", "전기차"], [(name(k), f"{x['몫']:.1f}대", f"{x['차']:,.0f}대") for k, x in d.head(30).iterrows()]),
               [_bar(f"주민 100명에 전기차, {'적은' if few else '많은'} 곳부터", "대", [(k.split()[-1], round(x, 1)) for k, x in d["몫"].head(10).items()])], ["전기차가 가장 많은 도시는?"])


def cars(q, town, sheet, files):
    e = sheet.get("전기차")
    if not e:
        return _no(WAIT)
    y, m = year(e["판"])
    note = f"전기차는 {y}년 {m}월에 등록된 자가용만 셌습니다. 빌려주는 차는 회사가 등록한 곳에 몰려 있어 뺐습니다. "
    n = pd.Series(e["곳"], dtype=float)
    where = asked(town, q) or []
    side = town.t.loc[min(where[0][2]), "시도"] if where and where[0][1] == "시도" else ""
    pick = n[n.index.str.startswith(side + " ")] if side else n
    name = (lambda k: k.split()[-1]) if side else show
    lead = f"{where[0][0]}에서 " if side else ""
    if re.search(r"충전", q):
        st, names = files.get("ev/state.json"), files.get("ev/places.json")
        if not st or not names:
            return _no("충전기 " + WAIT)
        full = {"11": "서울", "26": "부산", "27": "대구", "28": "인천", "30": "대전", "31": "울산", "36": "세종", "41": "경기", "43": "충북", "44": "충남", "47": "경북", "48": "경남", "50": "제주", "51": "강원", "52": "전북"}
        count = {}
        for z, s in st["상태"].items():
            if z in names and s:
                k = place(f"{full.get(z[:2], '전남광주')} {names[z][0]}")
                count[k] = count.get(k, 0) + len(s)
        d = pd.DataFrame({"차": pick, "충전기": pd.Series(count, dtype=float)}).dropna()
        d["대"] = d["차"] / d["충전기"]
        people = town.t.groupby(keys(town))["인구"].sum()
        odd = pd.Index(borrowed(d["차"] / people.reindex(d.index), n.sum() / people.sum()))  # 부산 중구는 열세 명에 한 대꼴로 등록되어 있다
        if where and not side:
            at = [k for w in where for k in dict.fromkeys(keys(town)[sorted(w[2])]) if k in d.index]
            if not at:
                return _no("그곳의 충전기 수를 알 수 없습니다. 시도 이름이나 전국으로 물어보세요.")
            text = " ".join(f"{show(k)}에는 전기차가 {d.at[k, '차']:,.0f}대, 충전기가 {d.at[k, '충전기']:,.0f}대 있어 충전기 한 대에 전기차 {d.at[k, '대']:.1f}대꼴입니다." for k in at[:4]) + f" 전국 평균은 {n.sum() / sum(count.values()):.1f}대입니다. "
            return out(text + note + "아파트 안과 직원 전용 충전기는 뺐습니다.", "충전기 한 대에 전기차 수", f"{CAR_CREDIT}, {CENTER}")
        if len(d) < 3:
            return _no("비교할 곳이 모자랍니다. 시도 이름이나 전국으로 물어보세요.")
        mean = d["차"].sum() / d["충전기"].sum()
        d = d.drop(odd).sort_values("대", ascending=False)
        if len(d) < 3:
            return _no("비교할 곳이 모자랍니다. 시도 이름이나 전국으로 물어보세요.")
        text = (f"{lead}전기차 등록 대수에 비해 충전기가 가장 적은 곳은 {name(d.index[0])}입니다. 충전기 한 대에 전기차 {d['대'].iloc[0]:.1f}대꼴입니다({d['차'].iloc[0]:,.0f}대, 충전기 {d['충전기'].iloc[0]:,.0f}대). "
                f"그다음은 {', '.join(f'{name(k)}({x:.1f}대)' for k, x in d['대'].iloc[1:4].items())}입니다. {where[0][0] if side else '전국'} 평균은 {mean:.1f}대입니다. 시와 군, 구 {len(d)}곳을 비교했습니다. "
                + (f"인구에 비해 등록된 전기차가 전국 평균의 두 배가 넘는 {len(odd)}곳({', '.join(name(k) for k in odd[:3])}{' 등' if len(odd) > 3 else ''})은 뺐습니다. 다른 곳에서 타는 차가 그곳에 등록되었을 수 있습니다. " if len(odd) else "") + note
                + "그 뒤로 전기차가 늘어 지금은 충전기 한 대에 달린 차가 더 많을 수 있습니다. 누구나 쓸 수 있는 충전기만 셌고 아파트 안과 직원 전용은 뺐습니다. 그래서 아파트가 많은 곳은 실제보다 모자라 보일 수 있습니다.")
        return out(text, "충전기 한 대에 전기차 수", f"{CAR_CREDIT}, {CENTER}", _table(["곳", "한 대에 전기차", "전기차", "충전기"], [(name(k), f"{x['대']:.1f}대", f"{x['차']:,.0f}대", f"{x['충전기']:,.0f}대") for k, x in d.head(30).iterrows()]),
                   [_bar("충전기 한 대에 전기차 수, 많은 곳부터", "대", [(k.split()[-1], round(x, 1)) for k, x in d["대"].head(10).items()])], ["인구에 비해 충전기가 부족한 지역은?"])
    if re.search(CAR_SHARE, q) and len(where) < 2 and (side or not where):
        wide = not side and re.search(r"시도|광역시|(?:어느|어떤|무슨|[은는한])\s*도(?=[은는이가을의\s?.!]|$)", q)
        return car_share(q, town, n, "시도" if wide else "", side and side + " ", note, lead)
    if where and (not side or len(where) > 1):  # 「서울이랑 제주 전기차 어디가 많아」
        at = [(w[0], w[1], list(dict.fromkeys(keys(town)[sorted(w[2])]))) for w in where[:4]]
        front = "전기차 등록 대수는 구와 시까지만 있어 그곳 전체로 답합니다. " if any(a[1] == "동" for a in at) else ""
        rows = [(show(k[0]) if len(k) == 1 else w, sum(n.get(x, 0) for x in k)) for w, _, k in at]
        return out(front + "전기차는 " + ", ".join(f"{k}에 {v:,.0f}대" for k, v in rows) + " 등록되어 있습니다. " + f"전국은 {n.sum():,.0f}대입니다. " + note, "전기차 등록 대수", CAR_CREDIT, [], [], ["전기차 등록 대수에 비해 충전기가 부족한 시군구는?"])
    wide = not side and re.search(r"시도|광역시|(?:어느|어떤|무슨|[은는한])\s*도(?=[은는이가을의\s?.!]|$)", q)
    if wide:  # 「제일 많은 시도」에 시군구를 답하지 않는다
        pick = pick.groupby(lambda k: k.split()[0]).sum()
        pick = pick[pick.index.isin(["부산", "대구", "인천", "대전", "울산"])] if wide[0] == "광역시" else pick
        name, lead = (lambda k: "전남과 광주" if k == "전남광주" else k), f"전국의 {'광역시' if wide[0] == '광역시' else '시도'} 가운데 "
    town_ = not side and not wide and re.search(r"도시(?=[은는이가을의\s?.!]|$)", q)
    if town_:  # 서울이나 인천은 구가 아니라 도시 하나로 센다
        whole = lambda k: k.split()[0] if k.split()[0] in ("서울", "부산", "대구", "인천", "대전", "울산", "세종") else "광주" if k.startswith(("전남광주 ", "광주 ")) and k.endswith("구") else k if k.endswith("시") else ""  # noqa: E731
        pick = pick.groupby(whole).sum().drop("", errors="ignore")
        lead = "전국의 도시 가운데 "
    unit = re.search(r"(?:어느|어떤|무슨|[은는한])\s*([구군])(?=[은는이가을의\s?.!]|$)", q)
    if unit and re.search(TOP, q) and (few := pick[pick.index.str.endswith(unit[1])]).size > 2:  # 「제일 많은 구」에 시를 답하지 않는다
        pick, lead = few, lead or f"전국의 {unit[1]} 가운데 "
    v = pick.sort_values(ascending=False)
    text = (f"{lead or '전국에서 '}전기차가 가장 많은 곳은 {name(v.index[0])}이고, {v.iloc[0]:,.0f}대입니다. " if wide or town_ or re.search(WHERE, q) else f"{where[0][0] if side else '전국'}에 등록된 전기차는 {v.sum():,.0f}대입니다. 가장 많은 곳은 {name(v.index[0])}({v.iloc[0]:,.0f}대)입니다. ")
    text += f"그다음은 {', '.join(f'{name(k)}({x:,.0f}대)' for k, x in v.iloc[1:4].items())}입니다. " + note
    return out(text, "전기차 등록 대수", CAR_CREDIT, _table(["곳", "전기차"], [(name(k), f"{x:,.0f}대") for k, x in v.head(30).items()]), [_bar("전기차 등록 대수", "대", [(k.split()[-1], int(x)) for k, x in v.head(10).items()])], ["전기차 등록 대수에 비해 충전기가 부족한 시군구는?"])


# ── 환율 ──

WON = r"환율|(?<![가-힣])(?:엔화|유로화?|위안화?)(?=[\s은는이가값환]|$)|(?<![가-힣])엔(?:이|은)?\s*(?:값|얼마|시세|환전)|달러(?:가|는)?\s*\d[\d,]*\s*원|원\s*[/·]?\s*달러|달러(?:가|는|은|이)?\s*(?:(?:지금|오늘|현재|요즘|요새)\s*)?(?:값|가격|얼마|시세|환전|어때|몇\s*원)|(?:달러|엔화?|유로화?|위안화?)(?:가|는|은|이|를|을)?\s*(?:지금\s*|요즘\s*)*(?:(?:살|팔)\s*때|사도|팔아도|살까|팔까|사야|팔아야|사\s*(?:두|둘|둬|놓|놔)|사는\s*(?:게|것)|바꾸|바꿔|바꿀|환전|사면|팔면)|달러[^?]*(?:비쌌|비싸|비싼|쌌|싸|싼|올랐|올라|오르|오른|내렸|내려|떨어|높|낮|최고|최저)"
WON_CREDIT, EXIM_CREDIT = "한국무역보험공사 시장평균환율(공공데이터포털)", "한국수출입은행 환율정보(매매기준율)"
COINS = [(r"엔화|(?<![가-힣])엔(?![가-힣]*[지진터트])|일본\s*(?:돈|환율)|JPY", "엔", 100), (r"유로|EUR", "유로", 1), (r"위안|중국\s*(?:돈|환율)|CNY|CNH", "위안", 1), (r"", "달러", 1)]
OTHER = r"파운드|프랑|바트|페소|루피|루블|동화|홍콩|대만|캐나다|호주|싱가포르|베트남|태국|영국"


def won_months(d, coin, more=None):
    """달마다 마지막 날의 값. 이번 달은 지금까지의 마지막 날. more는 아직 못 받은 달에 쓸 값(달러만, 출처가 달라도 같은 값이다).
    사이에 빈 달이 있으면 그 뒤만 쓴다."""
    s = (more or {}) | {k: v[coin] for k, v in d["달"].items() if coin in v}
    if d.get("날"):
        day = max(d["날"])
        s[day[:7]] = d["날"][day][coin]
    s = pd.Series(s).sort_index()
    s.index = pd.PeriodIndex(s.index, freq="M")
    gap = [k for k in s.index[1:] if k - 1 not in s.index]
    return s[gap[-1]:] if gap else s


def won_now(q, days, s, coin, unit, today):
    """「오늘 환율 얼마야?」. 최근 날마다의 값(쉬는 날은 없다)."""
    d = pd.Series({pd.Timestamp(k): v[coin] for k, v in days.items() if coin in v}).sort_index()
    t, x = d.index[-1], d.iloc[-1]
    if m := re.search(r"(?<!\d)(\d{1,2})\s*월\s*(\d{1,2})\s*일", q):
        hit = [k for k in d.index if (k.month, k.day) == (int(m[1]), int(m[2]))]
        if not hit and re.search(rf"작년|지난해|{today.year - 1}\s*년", q) and (k := pd.Period(f"{today.year - 1}-{int(m[1]):02d}", "M")) in s.index and int(m[2]) == k.days_in_month:
            return out(f"{k.year}년 {k.month}월 마지막 날의 환율은 {f'{unit}{coin}' if unit > 1 else f'1{coin}'}에 {s[k]:,.1f}원입니다. 지금({t.month}월 {t.day}일)은 {x:,.1f}원입니다. 마지막 날이 쉬는 날이면 그 앞 값입니다.",
                       f"{k.year}년 {k.month}월 마지막 날의 {coin} 환율", WON_CREDIT, [], [], [f"{k.year}년 환율은 어땠어?"])
        if not hit:
            return _no(f"날마다의 환율은 {d.index[0].month}월 {d.index[0].day}일부터 {t.month}월 {t.day}일까지 있고, 토요일과 일요일, 공휴일에는 값이 없습니다. 그 앞은 달마다 마지막 날의 값으로 답할 수 있습니다.") | {"예시": ["오늘 환율 얼마야?", f"{today.year - 1}년 환율은 어땠어?"]}
        t, x = hit[-1], d[hit[-1]]
    n = f"{unit}{coin}" if unit > 1 else f"1{coin}"
    front = "" if t.date() == pd.Timestamp(today).date() or m else f"{'오늘 값은 아직 나오지 않아 ' if re.search('오늘|지금|현재', q) and pd.Timestamp(today).weekday() < 5 else ''}가장 최근인 {t.month}월 {t.day}일 값으로 답합니다. "
    text = f"{t.month}월 {t.day}일 환율은 {n}에 {x:,.1f}원입니다. "
    gap = lambda y: f"{abs(x - y):,.1f}원 {'올랐습니다' if x > y else '내렸습니다'}" if abs(x - y) >= .05 else "그대로입니다"  # noqa: E731
    before = d[:t].iloc[:-1]
    if len(before):
        text += f"바로 앞 날({before.index[-1].month}월 {before.index[-1].day}일)보다 {gap(before.iloc[-1])}. ".replace("보다 그대로", "과 비교하면 그대로")
    year = [p for p in s.index if p.year == t.year - 1 and p.month == 12]
    if year:
        text += f"{'지난해' if t.year == today.year else f'{t.year - 1}년'} 마지막 날({s[year[0]]:,.1f}원)보다는 {gap(s[year[0]])}. "
    if re.search(rf"사도|살까|팔까|환전\S*\s*(?:할까|해도|언제)|{CHEAP}", q):
        text += "앞으로 오를지 내릴지는 이 자료로 알 수 없습니다. "
    line = {"꼴": "선", "제목": f"최근 {coin} 환율({n})", "단위": "원", "x": [str(k.date()) for k in d.index], "값": [{"이름": coin, "y": [float(v) for v in d]}]}
    return out(front + text + "은행에서 바꿀 때는 수수료가 붙어 이 값과 다릅니다.", f"{t.month}월 {t.day}일 {coin} 환율", EXIM_CREDIT, _table(["날", n], [(f"{k.month}월 {k.day}일", f"{v:,.1f}원") for k, v in d[::-1].items()]), [line], [f"{d.index[-1].year}년 환율은 어땠어?", "코스피가 급락했을 때 환율은 어땠어?"])


def won_level(days, s, coin, unit):
    """「엔화 지금 쌀 때야?」 「유로 비싼 편이야?」. 지금 값이 지난 달마다의 값 가운데 어디쯤인지. 살 때라고 권하지 않는다."""
    d = pd.Series({pd.Timestamp(k): v[coin] for k, v in days.items() if coin in v}).sort_index()
    t, x, past = d.index[-1], d.iloc[-1], s.iloc[:-1]
    if len(past) < 36:
        return None
    name = {"엔": "엔화는", "위안": "위안화는"}.get(coin, f"{coin}는")
    n, below = f"{unit}{coin}" if unit > 1 else f"1{coin}", int((past < x).sum())
    share = below / len(past)
    since = f"{past.index[0].year}년 {past.index[0].month}월"
    if below == 0:
        head = f"{name} 지금 싼 편입니다. {since}부터 달마다 마지막 날의 값과 비교하면 지금이 가장 쌉니다. "
    elif below == len(past):
        head = f"{name} 지금 비싼 편입니다. {since}부터 달마다 마지막 날의 값과 비교하면 지금이 가장 비쌉니다. "
    else:
        word = "비싼 편" if share >= 2 / 3 else "싼 편" if share <= 1 / 3 else "비싸지도 싸지도 않은 편"
        many = below if share >= .5 else len(past) - below - int((past == x).sum())
        head = f"{name} 지금 {word}입니다. {since}부터 달마다 마지막 날의 값 {len(past)}개 가운데 {many}개가 지금보다 {'쌉니다' if share >= .5 else '비쌉니다'}. "
    text = (f"{head}{t.month}월 {t.day}일 환율은 {n}에 {x:,.1f}원이고, 그동안의 중간값은 {past.median():,.1f}원입니다. {'그전까지 ' if below == len(past) else ''}가장 비쌌던 때는 {past.idxmax().year}년 {past.idxmax().month}월({past.max():,.1f}원), "
            f"{'그전까지 ' if below == 0 else ''}가장 쌌던 때는 {past.idxmin().year}년 {past.idxmin().month}월({past.min():,.1f}원)입니다. 앞으로 더 오를지 내릴지는 이 자료로 알 수 없습니다. 은행에서 바꿀 때는 수수료가 붙어 이 값과 다릅니다.")
    line = {"꼴": "선", "제목": f"달마다 마지막 날의 {coin} 환율({n})", "단위": "원", "x": [f"{m}-01" for m in s.index], "값": [{"이름": coin, "y": [float(v) for v in s]}]}
    return out(text, f"지금 {coin} 환율이 비싼 편인지", f"{WON_CREDIT}, {EXIM_CREDIT}" if coin == "달러" else EXIM_CREDIT, [], [line], [f"{t.year}년 환율은 어땠어?", "오늘 환율 얼마야?"])


CHEAP = r"(?:비싸|비싼|(?<!비)싸|(?<!비)싼)(?:가|지|나|니|요|냐)?(?:요)?[?]*$|(?:비[싸싼]|(?<!비)[싸싼쌀]|높|낮)\S*\s*(?:편|때|거야|건가|축|시기)|[살팔]\s*때|(?:사|팔아)도\s*(?:돼|될|되|괜찮)|살까|팔까|사야|팔아야|환전할까|(?:바꾸|환전하|사)면\s*(?:싸|좋|이득|유리)|(?:바꾸|환전하)기\s*(?:좋|괜찮)|바꿀\s*때|환전할\s*때|바꿔도\s*(?:돼|될|되|괜찮)|(?:사|팔|바꾸|환전하)(?:\s*두|\s*놓)?는\s*(?:게|것이|편이)\s*(?:더\s*)?(?:나[을은아]|낫|좋|이득|유리)|사\s*(?:둘|놓을)까|바꿀까|사\s*(?:둬|놔|놓아)(?:야|도)"


HOW_MANY = {"한": 1, "일": 1, "두": 2, "이": 2, "세": 3, "석": 3, "삼": 3, "네": 4, "넉": 4, "다섯": 5, "여섯": 6}
AGO = rf"(?<![\d가-힣])(\d{{1,2}}|{'|'.join(HOW_MANY)})\s*(년|해|달|개월)"


def won(q, sheet, market, today, fresh=None):
    """fresh는 ask/open.json의 「환율」(한국수출입은행, 날마다). 없으면 2025년까지의 달러 값(sheet)으로만 답한다."""
    if re.search(OTHER, q):
        return _no("환율은 달러와 엔, 유로, 위안만 있습니다.") | {"예시": ["오늘 환율 얼마야?", "엔화 환율은?"]}
    coin, unit = next((n, u) for pat, n, u in COINS if re.search(pat, q) or not pat) if not re.search(r"코스피|코스닥|증시", q) else ("달러", 1)
    more = (sheet.get("환율") or {}).get("달") if coin == "달러" else None
    if fresh and not re.search(r"코스피|코스닥|증시|주가|주식|내일|앞으로", q):
        this = pd.Timestamp(today).to_period("M")
        if re.search(CHEAP, q) and not re.search(r"작년|지난|저번|\d|올해|언제|제일|가장", q) and (a := won_level(fresh["날"], won_months(fresh, coin, more), coin, unit)):
            return a
        if than := re.search(r"(작년|지난해|전년|(?:1|일)\s*년\s*전|지난\s*달|저번\s*달|(?:한|1)\s*달\s*전)\s*(?:이맘때|이때|같은\s*(?:달|때))?\s*(?:보다|대비|에\s*비해|이랑|하고|과|와)", q):
            s = won_months(fresh, coin, more)
            t = this - 1 if "달" in than[1] else s.index[-1] - 12  # 이번 달 값이 아직 없는 1월 1일에 「작년보다」를 열한 달 전과 비교하지 않는다
            if t in s.index and s.index[-1] > t:
                a = won_now("환율", fresh["날"], s, coin, unit, today)
                gap = s.iloc[-1] - s[t]
                if re.search(CHEAP, q) and (b := won_level(fresh["날"], s, coin, unit)):  # 「지금 사도 돼? 작년보다 싸?」. 둘 다 답한다
                    a = b
                rest = a["답"] if t.month != 12 else re.sub(r"(?:지난해|\d{4}년) 마지막 날\([\d,.]+원\)보다는 .*?습니다\. ", "", a["답"])  # 같은 비교를 두 번 말하지 않는다
                return a | {"답": f"{coin} 환율은 {t.year}년 {t.month}월 마지막 날({s[t]:,.1f}원)보다 {abs(gap):,.1f}원({abs(gap / s[t]) * 100:.1f}%) {'올랐' if gap > 0 else '내렸'}습니다. " + rest}
        if (ago := re.search(rf"{AGO}\s*전\s*(?:이맘때|이때)?\s*(?:보다|대비|에\s*비해|이랑|하고|과|와)|{AGO}\s*(?:사이|동안|새|만에|전부터)", q)) and not re.search(r"최고|최저|제일|가장|언제|평균", q):
            s = won_months(fresh, coin, more)  # 「3년 전보다 달러 올랐어?」에 자료의 첫 달부터의 변화로 답하던 것
            n, unit_ = (ago[1], ago[2]) if ago[1] else (ago[3], ago[4])
            n = int(n) if n.isdigit() else HOW_MANY[n]
            t = s.index[-1] - n * (12 if unit_ in ("년", "해") else 1)
            front = ""
            if t < s.index[0]:
                front, t = f"{coin} 환율은 {s.index[0].year}년 {s.index[0].month}월 값부터 있어, 그때와 비교해 답합니다. ", s.index[0]
            if n and t in s.index:
                gap, a = s.iloc[-1] - s[t], won_now("환율", fresh["날"], s, coin, unit, today)
                how = "과 거의 같습니다" if abs(gap) < .1 else f"보다 {abs(gap):,.1f}원({abs(gap / s[t]) * 100:.1f}%) {'올랐' if gap > 0 else '내렸'}습니다"
                part = s[t:]
                text = f"{front}{coin} 환율은 {t.year}년 {t.month}월 마지막 날({s[t]:,.1f}원){how}. "
                if len(part) > 6:
                    hi, lo = part.idxmax(), part.idxmin()
                    text += f"그사이 달마다 마지막 날로 보면 가장 높았던 때는 {hi.year}년 {hi.month}월({part[hi]:,.1f}원), 가장 낮았던 때는 {lo.year}년 {lo.month}월({part[lo]:,.1f}원)입니다. "
                name = f"{unit}{coin}" if unit > 1 else f"1{coin}"
                line = {"꼴": "선", "제목": f"달마다 마지막 날의 {coin} 환율({name})", "단위": "원", "x": [f"{k}-01" for k in part.index], "값": [{"이름": coin, "y": [float(v) for v in part]}]}
                return a | {"답": text + a["답"], "읽은 뜻": f"{t.year}년 {t.month}월부터의 {coin} 환율", "그래프": [line]}
        q = re.sub(r"(?:지난|저번)\s*주\s*(?:보다|대비|에\s*비해)", "이번주", q)
        if re.search(r"(?:지난|저번)\s*주(?!말)", q) and not re.search(r"\d|년|월|왜", q):  # 「지난주 달러 올랐어?」. 그 앞 주의 마지막 날과 비교한다
            monday = today - timedelta(days=today.weekday())
            ends = [max((d for d in fresh["날"] if d < (monday - timedelta(days=n)).isoformat() and fresh["날"][d].get(coin)), default=None) for n in (7, 0)]
            if all(ends) and ends[0] != ends[1]:
                old, new = (fresh["날"][d][coin] for d in ends)
                gap = new - old
                how = "과 거의 같습니다" if abs(gap) < .1 else f"보다 {abs(gap):,.1f}원({abs(gap / old) * 100:.1f}%) {'올랐' if gap > 0 else '내렸'}습니다"
                a = won_now("환율", fresh["날"], won_months(fresh, coin, more), coin, unit, today)
                return a | {"답": f"지난주 마지막 날({ends[1]})의 {coin} 환율은 {new:,.1f}원으로, 그 앞 주 마지막 날({old:,.1f}원){how}. " + a["답"]}
        if re.search(r"올랐|올라|오른|내렸|내려|내린|떨어[졌진]|뛰었|뛴|[싸높낮]아?졌", q) and not re.search(r"\d|년|월|달(?!러)|(?<!이번)(?<!이번\s)(?<![가-힣])주|저번\s*주|언제|때|제일|가장|최고|최저|올해|금년|작년|지난|어제|오늘|추이|흐름|그동안|계속|해마다|[을를오내릴]까", q):
            s = won_months(fresh, coin, more)  # 언제보다인지 말하지 않으면 요즘을 물은 것이다. 2019년부터의 변화를 내밀지 않는다
            start, now = today - timedelta(days=today.weekday()), max(fresh["날"])
            before = max((d for d in fresh["날"] if d < start.isoformat() and fresh["날"][d].get(coin)), default=None)
            week = re.search(r"이번\s*주", q) and before and now >= start.isoformat()
            end = s.index[-1]  # 매달 1일이나 새해 연휴에는 이번 달 값이 아직 없다. 그때는 지난달을 그 앞 달과 견준다
            if end - 1 in s.index and end in (this, this - 1) and (week or not re.search(r"이번\s*주", q)):
                was, base = (fresh["날"][before][coin], f"지난주 마지막 날({fresh['날'][before][coin]:,.1f}원)") if week else (s[end - 1], f"{'지난달' if end == this else f'{(end - 1).month}월'} 마지막 날({s[end - 1]:,.1f}원)")
                gap, a = s[end] - was, won_now("환율", fresh["날"], s, coin, unit, today)
                how = "과 거의 같습니다" if abs(gap) < .1 else f"보다 {abs(gap):,.1f}원({abs(gap / was) * 100:.1f}%) {'올랐' if gap > 0 else '내렸'}습니다"
                why = bool(re.search(r"왜|이유|때문", q))
                return a | {"됨": not why, "답": ("환율이 왜 움직였는지는 이 자료로 알 수 없습니다. " if why else "") + f"{coin} 환율은 {base}{how}. " + a["답"]}
        q = re.sub(r"(?:지난|저번)\s*달", f"{(this - 1).year}년 {(this - 1).month}월", q)
    if fresh and not re.search(r"코스피|코스닥|증시|주가|주식|내일|앞으로|전망|예측|[을를오내릴]까|\d[\d,]{2,}\s*원", q) and (re.search(r"지금|오늘|현재|어제|\d\s*일(?![가-힣])", q) or not re.search(r"년|월|올해|요즘|최근|언제|때|제일|가장|최고|최저|[랐렸올내]|추이|추세|변화|흐름|높|낮|비[싸쌌]|(?:이번\s*달|이달)(?=.*평균)|평균(?=.*(?:이번\s*달|이달))", q)):
        return won_now(q, fresh["날"], won_months(fresh, coin, more), coin, unit, today)
    if not fresh and coin != "달러":
        return _no("환율은 원/달러만 있습니다.") | {"예시": ["2025년 환율은 어땠어?"]}
    if not fresh and not sheet.get("환율"):
        return _no(WAIT)
    s = won_months(fresh, coin, more) if fresh else won_months({"달": {}}, coin, more)
    credit = EXIM_CREDIT if fresh else WON_CREDIT
    n1, pair = (f"{unit}{coin}" if unit > 1 else f"1{coin}"), f"원/{coin}"
    last = s.index[-1]
    till = pd.Timestamp(max(fresh["날"])) if fresh else None
    end = f"마지막 값은 {till.year}년 {till.month}월 {till.day}일 것입니다. " if fresh else f"환율은 {last.year}년 {last.month}월까지만 있습니다. "
    line = {"꼴": "선", "제목": f"달마다 마지막 날의 {pair} 환율", "단위": "원", "x": [f"{m}-01" for m in s.index], "값": [{"이름": pair, "y": [float(x) for x in s]}]}
    if re.search(r"코스피|코스닥|증시|주가|주식", q):
        name = "코스닥" if "코스닥" in q else "코스피"
        k = (market or {}).get("지수", {}).get(name, {}).get("달마다")
        if not k:
            return _no(WAIT)
        k = pd.Series(k)
        k.index = pd.PeriodIndex(k.index, freq="M")
        if pd.Timestamp(today).to_period("M") == k.index[-1]:
            k = k[:-1]  # 덜 끝난 달
        if fresh:
            s = s[s.index < pd.Timestamp(today).to_period("M")]
            last, end = s.index[-1], ""
        d = pd.DataFrame({"주": (k / k.shift() - 1) * 100, "돈": (s / s.shift() - 1) * 100}).loc[k.index[1]:]
        both = d.dropna()
        r = both["주"].corr(both["돈"])
        bad = both.nsmallest(5, "주")
        up = int((bad["돈"] > 0).sum())
        text = (f"{eun(name)} 크게 떨어진 달에 원/달러 환율은 {'대체로 올랐습니다' if up >= 4 else '오른 때가 조금 더 많았습니다' if up == 3 else '늘 오르지는 않았습니다'}. {both.index[0].year}년부터 {last.year}년까지 {name}가 가장 많이 떨어진 다섯 달 가운데 {up}번은 환율이 올랐습니다(원화 값이 내렸습니다). ".replace("코스닥가", "코스닥이").replace("코스피는 크게", "코스피가 크게").replace("코스닥은 크게", "코스닥이 크게")
                + "가장 크게 떨어진 때는 " + ", ".join(f"{t.year}년 {t.month}월({name} {x['주']:.1f}%, 환율 {x['돈']:+.1f}%)" for t, x in bad.head(3).iterrows()) + "입니다. "
                + f"두 값이 달마다 바뀐 폭의 상관계수는 {r:.2f}이고, {'반대로 움직이는 편입니다' if r < -.3 else '뚜렷한 관계가 없습니다' if abs(r) <= .3 else '함께 움직이는 편입니다'}. ")
        late = d.loc[last + 1:, "주"]
        if len(late) and late.min() < bad["주"].max():
            text += f"{end}{name}가 {abs(late.min()):.1f}% 떨어진 {late.idxmin().year}년 {late.idxmin().month}월의 환율은 넣지 못했습니다. ".replace("코스닥가", "코스닥이")
        else:
            text += end
        text += "달마다 마지막 날의 값으로 계산했습니다."
        return out(text, f"{name}가 급락한 달의 원/달러 환율".replace("코스닥가", "코스닥이"), f"{credit}, 금융위원회 지수시세정보(한국거래소)", _table(["달", name, "환율"], [(f"{t.year}년 {t.month}월", f"{x['주']:+.1f}%", f"{x['돈']:+.1f}%") for t, x in both.nsmallest(10, "주").iterrows()]), [line], [f"{name} 요즘 어때?"])
    y = re.search(r"(20\d\d)\s*년", q)
    y = int(y[1]) if y else today.year - 2 if "재작년" in q else today.year - 1 if re.search(r"작년|지난해", q) and "올해" not in q else today.year if fresh and re.search(r"올해|금년", q) else None
    m = re.search(r"(\d[\d,]{2,})\s*원?(?:대|선)?(?:을|를|까지|보다|위로|에|으로)?\s*(넘|돌파|찍|이상|위|아래|밑|이하|깨|떨어)", q)
    v = s[s.index.year == y] if y else s
    if fresh and re.search(r"내일|내년|앞으로|전망|예측|[을를]까|오르겠|내리겠", q):
        return _no("앞으로의 환율은 답하지 못합니다. 지금까지 어떻게 변했는지는 답할 수 있습니다.") | {"예시": ["오늘 환율 얼마야?", f"{s.index[-1].year}년 환율은 어땠어?"]}
    if m and fresh and y is None and re.search(r"지금|오늘|현재|요즘|요새", q) and not re.search(r"적|언제|내일|[을를]까", q):  # 「요즘 환율 1500원 넘었어?」는 지금 넘어 있는지를 물은 것이다
        n, low = float(m[1].replace(",", "")), bool(re.search(r"아래|밑|이하|깨|떨어", m[2]))
        a = won_now(q, fresh["날"], s, coin, unit, today)
        x = [v[coin] for _, v in sorted(fresh["날"].items()) if coin in v][-1]
        hit = x < n if low else x > n
        return a | {"답": f"{'네' if hit else '아니요'}, 지금은 {n:,.0f}원{'보다 낮습니다' if x < n else '을 넘습니다' if x > n else '과 같습니다'}. {a['답']}"}
    if m and len(v) and not re.search(r"내일|앞으로|넘을|[을를]까|전망|예측", q):  # 「환율 1500원 넘은 적 있어?」
        n, low = int(m[1].replace(",", "")), bool(re.search(r"아래|밑|이하|깨|떨어", m[2]))
        hit, top = v[v < n] if low else v[v > n], v.idxmin() if low else v.idxmax()
        what, word = f"{y}년에" if y else f"{s.index[0].year}년부터 {last.year}년까지", "아래로 내려간" if low else "넘은"
        peak = f"가장 {'낮' if low else '높'}았던 때는 {top.year}년 {top.month}월({v[top]:,.1f}원)입니다. "
        text = (f"{what} 달마다 마지막 날의 환율로 보면 {n1}{'이' if coin in ('엔', '위안') else '가'} {n:,}원{'' if low else '을'} {word} 적은 " + (f"{len(hit)}번 있습니다. " + (f"처음은 {hit.index[0].year}년 {hit.index[0].month}월, 마지막은 {hit.index[-1].year}년 {hit.index[-1].month}월입니다. " if len(hit) > 1 else "") if len(hit) else "없습니다. ")
                + peak + f"달 중간의 값은 자료에 없어, 그사이에 {word} 날이 있었는지는 알 수 없습니다. {end}")
        if fresh and y is None and not re.search(r"적|언제|처음|번|최고|최저", q):  # 「1500원 넘었어?」는 지금을 물은 말일 수 있다
            x = [v_[coin] for _, v_ in sorted(fresh["날"].items()) if coin in v_][-1]
            hit = x < n if low else x > n
            text = f"지금은 {n1}에 {x:,.1f}원으로, {n:,}원{'보다 낮습니다' if x < n else '을 넘습니다' if x > n else '과 같습니다'}. " + text
        return out(text.strip(), f"{pair} 환율이 {n:,}원{'' if low else '을'} {word} 때", credit, [], [line], ["코스피가 급락했을 때 환율은 어땠어?"])
    mon = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월(?!\s*\d)", q)
    if fresh and re.search(r"평균", q) and not re.search(r"보다|비교|대비", q):
        this = re.search(r"이번\s*달|이달", q)
        by_day = {d: x[coin] for d, x in sorted(fresh["날"].items()) if coin in x}
        t = last if this else pd.Period(year=y or (last.year if int(mon[1]) <= last.month else last.year - 1), month=int(mon[1]), freq="M") if mon else None
        days_ = [x for d, x in by_day.items() if t is not None and d.startswith(str(t))]
        if days_ and (this or min(by_day) <= f"{t}-05"):  # 하루하루의 값은 최근 한 달쯤만 있다
            a, b = (f([d for d in by_day if d.startswith(str(t))]) for f in (min, max))
            text = f"{t.year}년 {t.month}월 {int(a[8:])}일부터 {int(b[8:])}일까지 {pair} 환율은 평균 {sum(days_) / len(days_):,.1f}원입니다({n1} 기준). 은행이 문을 연 {len(days_)}일의 매매기준율을 평균했습니다. 가장 높았던 날은 {max(days_):,.1f}원, 가장 낮았던 날은 {min(days_):,.1f}원입니다."
            return out(text, f"{t.year}년 {t.month}월 {pair} 환율 평균", credit, [], [line], [f"{t.year}년 환율은 어땠어?"])
        if t is None and y and len(v):
            text = (f"{y}년 {pair} 환율은 평균 {v.mean():,.1f}원쯤입니다({n1} 기준). 달마다 마지막 날의 값 {len(v)}개를 평균한 것이라, 하루하루를 평균한 값과는 조금 다를 수 있습니다. "
                    f"가장 높았던 때는 {v.idxmax().month}월({v.max():,.1f}원), 가장 낮았던 때는 {v.idxmin().month}월({v.min():,.1f}원)입니다. ")
            before = s[s.index.year == y - 1]
            if len(before) == 12:
                gap = v.mean() - before.mean()
                text += f"{y - 1}년 평균({before.mean():,.1f}원)보다 {abs(gap):,.1f}원 {'높습니다' if gap > 0 else '낮습니다'}. "
            return out((text + end).strip(), f"{y}년 {pair} 환율 평균", credit, [], [line | {"x": [f"{m}-01" for m in v.index], "값": [{"이름": pair, "y": [float(x) for x in v]}]}], [f"{y}년 환율은 어땠어?"])
    if mon and len(v):
        t = pd.Period(year=y or (last.year if int(mon[1]) <= last.month else last.year - 1), month=int(mon[1]), freq="M")
        if t in s.index:
            text = f"{t.year}년 {t.month}월 {'지금까지의 ' if fresh and t == last else ''}마지막 날의 환율은 {n1}에 {s[t]:,.1f}원입니다. " + (f"한 달 앞보다 {abs(s[t] - s[t - 1]):,.1f}원 {'높' if s[t] > s[t - 1] else '낮'}습니다. " if t - 1 in s.index else "")
            return out(text + "달마다 마지막 날의 값만 있습니다.", f"{t.year}년 {t.month}월 {pair} 환율", credit, [], [line], [f"{t.year}년 환율은 어땠어?"])
    if fresh and y is None and re.search(r"요즘|최근", q):
        return won_now(q, fresh["날"], s, coin, unit, today)
    if y is None and re.search(r"지금|오늘|요즘|현재|올해|내일|최근", q) or y and (y > last.year or y < s.index[0].year):
        if y is None and not re.search(r"내일", q):  # 지금 값은 없지만 마지막 값은 있다
            return _no(f"지금 환율은 자료에 없습니다. {end}마지막 값은 {last.year}년 {last.month}월 마지막 날의 {n1}에 {s.iloc[-1]:,.1f}원입니다.") | {"예시": [f"{last.year}년 환율은 어땠어?", "코스피가 급락했을 때 환율은 어땠어?"]}
        return _no(f"{end}{'그 뒤의 환율은' if not y or y > last.year else '그해의 환율은'} 자료에 없어 답하지 못합니다.") | {"예시": [f"{last.year}년 환율은 어땠어?", "코스피가 급락했을 때 환율은 어땠어?"]}
    v = s[s.index.year == y] if y else s
    what = f"{y}년" if y else f"{s.index[0].year}년부터 {last.year}년까지"
    move = v.iloc[-1] - (s[v.index[0] - 1] if v.index[0] - 1 in s.index else v.iloc[0])
    text = (f"{what} {pair} 환율은 {abs(move):,.0f}원 {'올랐습니다' if move > 0 else '내렸습니다'}. {f"{f'{till.year}년 ' if till.year != today.year else ''}{till.month}월 {till.day}일에는" if fresh and v.index[-1] == last else '그해 마지막 날은' if y else f'{last.year}년 마지막 날은'} {n1}에 {v.iloc[-1]:,.1f}원입니다. 달마다 마지막 날로 보면 가장 높았던 때는 {v.idxmax().year}년 {v.idxmax().month}월({v.max():,.1f}원), "
            f"가장 낮았던 때는 {v.idxmin().year}년 {v.idxmin().month}월({v.min():,.1f}원)입니다. {end}")
    if re.search(TOP + r"|최고|최저", q) and re.search(r"비[싸쌌싼]|높|최고|(?<!비)[싸쌌싼]|낮|최저", q):  # 언제였는지를 물었다
        low = bool(re.search(r"(?<!비)[싸쌌싼]|낮|최저", q))
        t, x = (v.idxmin(), v.idxmax()) if low else (v.idxmax(), v.idxmin())
        text = (f"{what} {coin}{'이' if coin in ('엔', '위안') else '가'} 가장 {'쌌던' if low else '비쌌던'} 때는 {t.year}년 {t.month}월입니다. {n1}에 {v[t]:,.1f}원이었습니다. 달마다 마지막 날의 값만 비교했습니다. "
                f"가장 {'비쌌던' if low else '쌌던'} 때는 {x.year}년 {x.month}월({v[x]:,.1f}원)입니다. {end}")
    return out(text.strip(), f"{what} {pair} 환율", credit, [], [line | {"x": [f"{m}-01" for m in v.index], "값": [{"이름": pair, "y": [float(x) for x in v]}]}], ["코스피가 급락했을 때 환율은 어땠어?"])


# ── 회사마다의 주가 ──

BIG = r"삼성전자|삼전|(?<![가-힣])삼성(?!동|역|서비스|병원|페이|카드|헬스|라이온즈|노트북|폰)|하닉|(?:SK\s*)?하이닉스|현대차|네이버|카카오|LG\S*|포스코|셀트리온|한국전력|한전"
STOCK = r"주가(?!\s*지수)|주식|종목|급등\s*주|급락\s*주|(?:오른|떨어진|내린)\s*(?:회사|기업)|수익률|시가\s*총액|시총|상장"
SAMSUNG = r"전자|SDI|SDS|바이오로직스|생명|화재|물산|중공업|전기(?=\s*(?:주가|주식|배당|실적|영업|시총|시가))|증권|카드|E&A"  # 띄어 쓴 이름
NICK = {"삼전": "삼성전자", "삼성": "삼성전자", "하닉": "SK하이닉스", "현차": "현대차", "엔솔": "LG에너지솔루션", "엘지엔솔": "LG에너지솔루션", "LG엔솔": "LG에너지솔루션", "두산에너빌": "두산에너빌리티", "한화에어로": "한화에어로스페이스", "삼바": "삼성바이오로직스", "하이닉스": "SK하이닉스", "네이버": "NAVER", "한전": "한국전력", "카뱅": "카카오뱅크", "포스코": "POSCO홀딩스", "포스코홀딩스": "POSCO홀딩스", "포스코지주": "POSCO홀딩스", "현대자동차": "현대차", "기아차": "기아", "엘지전자": "LG전자", "엘지에너지솔루션": "LG에너지솔루션", "에스케이하이닉스": "SK하이닉스", "한국전력공사": "한국전력",
        "LS일렉트릭": "LS ELECTRIC", "LS일렉": "LS ELECTRIC", "LS전기": "LS ELECTRIC", "엘에스일렉트릭": "LS ELECTRIC", "SM": "에스엠", "SM엔터": "에스엠", "SM엔터테인먼트": "에스엠", "에스엠엔터테인먼트": "에스엠", "JYP": "JYP Ent.", "JYP엔터": "JYP Ent.", "JYP엔터테인먼트": "JYP Ent.", "YG": "와이지엔터테인먼트", "YG엔터": "와이지엔터테인먼트", "YG엔터테인먼트": "와이지엔터테인먼트"}
SPACE = r"\s*"
STOCK_ASKS = ["삼성전자랑 SK하이닉스 중에 1년 수익률이 더 높은 건?", "한국전력 주가 어때?", "코스피 요즘 어때?"]
NO_TIP = "배당은 넣지 않은 값이고, 앞으로 오를지는 이 자료로 알 수 없습니다."


def named(q, stocks):
    """질문이 말한 종목들. 낱말에서 조사를 뗀 것이 이름과 똑같을 때만."""
    q = re.sub(r"(?i)\bSK\s+(?=하이닉스)", "SK", re.sub(rf"(?i)(?<![가-힣])삼성\s+(?={SAMSUNG})", "삼성", q))
    for k in sorted((k for k in stocks if " " in k), key=len, reverse=True):  # 「LS ELECTRIC」을 LS로, 「CJ ENM」을 CJ로 읽지 않게 이름의 띄어쓰기를 먼저 붙인다
        q = re.sub(rf"(?i)(?<![가-힣A-Z&]){SPACE.join(map(re.escape, k.rstrip('.').split()))}[.]?(?=(?:주가|주식|{PART})*(?:[\s,?!/·]|$))", lambda _, k=k: k.replace(" ", ""), q)
    got, up = [], {n.upper(): k for k in stocks for n in (k, k.replace(" ", ""))}
    for w in re.findall(r"[^\s,?!/·]+", q):
        for n in range(len(w), 1, -1):
            k = up.get(NICK.get(w[:n].upper(), w[:n]).upper())
            if k and re.fullmatch(rf"(?:주가|주식|{PART})*[.]?", w[n:]):
                got.append(k)
                break
    return list(dict.fromkeys(got))


def worth_a_look(q):
    """회사 이름만 대고 값을 물었을 수 있는 말인지. 주가 자료를 받기 전에 본다."""
    return bool(re.search(r"올랐|오른|올라|떨어|내렸|내린|얼마|어때|뛰었|빠졌", q)) and not re.search(rf"{STOCK}|주가|요금|사용|수요|발전|채용|취업|연봉|월급|매출|영업|이익|실적|배당|집값|전세|아파트|날씨", q)


def as_share(q, stocks, sure=False):
    """「삼성전기 1년 새 얼마나 올랐어?」처럼 주가라고 하지 않고 회사의 값을 물은 말에 「주가」를 더한다. sure가 아니면 이름에 전기가 든 회사만(그냥 두면 전기 사용량으로 읽는다)."""
    if not worth_a_look(q):
        return q
    for k in (names := named(q, stocks)):
        if k.endswith("전기") if not sure else len(k) > 3 or not re.search(r"어때", q):
            w = next((w for w in re.findall(r"[^\s,?!/·]+", q) if named(w, stocks) == [k]), None)
            return q.replace(w, f"{k} 주가", 1) if w and len(names) == 1 else f"주가 {q}"
    return q


def josa(name, a, b):
    """받침이 있으면 a. 영어 이름은 마지막 글자를 읽는 소리로 가른다."""
    c = name[-1]
    return name + (a if "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 or c.upper() in "LMN" or c == "R" and len(name) < 4 else b)


WEEK = r"(?P<last>지난|저번)\s*주(?!\s*식)|(?:이번|금)\s*주(?!\s*식)|일주일|한\s*주(?!\s*식)"
TOP_LOW = r"최고가|최저가|신고가|신저가|최고점|최저점|고점|저점|바닥|천장|최고치|최저치|(?:제일|가장|젤)\s*(?:높|낮|비쌌|쌌)|최고|최저"


def month_day(text):
    y, m, d = map(int, text.split("-"))
    return f"{m}월 {d}일"


def week_of(k, x, d, q):
    """「네이버 이번 주에 올랐어?」의 첫 문장. 이번 주와 지난주의 변화를 거래일 끝 값으로 말한다. 자료가 없으면 빈 글."""
    m, w = re.search(WEEK, q), d.get("주") or {}
    now, last = (w.get("변화") or {}).get(k) or (None, None)
    if not m or now is None and last is None:
        return ""
    say = lambda v: "그대로입니다" if not v else f"{abs(v):.1f}% {'올랐' if v > 0 else '떨어졌'}습니다"  # noqa: E731
    this = f"이번 주에는 {month_day(d['날'])}까지 {say(now)}. " if now is not None else ""
    if m["last"]:
        return (f"{josa(k, '은', '는')} 지난주({month_day(w['지난주 끝'])}까지)에 {say(last)}. " + this) if last is not None else ""
    if now is None:
        return ""
    start = f"{josa(k, '은', '는')} 이번 주 들어 {month_day(d['날'])}까지 {say(now)}. " if w["시작"] > w["지난주 끝"] else ""
    return start + (f"지난주에는 {say(last)}. " if last is not None else "")


def day_move(k, x, d, q):
    """「SK하이닉스 오늘 올랐어?」의 첫 문장. 가장 새 거래일이 그 앞 거래일보다 얼마나 움직였는지. 그 값이 없으면 이번 주의 변화, 그것도 없으면 빈 글."""
    if not re.search(r"오늘|어제|하루(?!에\s*(?:제일|가장))|전날", q) or re.search(r"오를까|내릴까|왜|이유|\d\s*(?:년|달|개월)|[한두석세]\s*달", q):
        return ""
    late, one = f"자료는 {month_day(d['날'])}까지 있고, 그 뒤의 값은 하루나 이틀 뒤에 들어옵니다. ", d.get("하루") or {}
    v = (one.get("변화") or {}).get(k)
    if v is None:
        week = week_of(k, x, d, "이번 주")
        return week and week.split("지난주에는")[0] + late
    return f"{josa(k, '은', '는')} {month_day(d['날'])}에 그 앞 거래일보다 " + (f"{abs(v):.1f}% {'올라' if v > 0 else '떨어져'} {x[1]:,}원으로 마쳤습니다. " if v else f"움직이지 않아 {x[1]:,}원으로 마쳤습니다. ") + late


def won_big(v):
    """1,811만 원, 1억 8,110만 원처럼. 만 원보다 작은 자리는 적은 돈일 때만 쓴다."""
    if v < 1_000_000:
        return f"{v:,}원"
    man = round(v / 10_000)
    return " ".join(p for p in (f"{man // 10_000:,}억" if man >= 10_000 else "", f"{man % 10_000:,}만" if man % 10_000 else "") if p) + " 원"


def year_ends(k, x, d, q):
    """「삼성전자 1년 최고가」의 첫 문장. 자료가 없으면 빈 글."""
    v = (d.get("1년") or {}).get(k)
    if not v or not re.search(TOP_LOW, q):
        return ""
    hi, on, lo, at = v
    day = lambda t: ("" if t[:4] == d["날"][:4] else f"{t[:4]}년 ") + month_day(t)  # 한 해 전 12월 29일이 어제로 읽히지 않게  # noqa: E731
    high = f"{hi:,}원({day(on)})"
    low = f"{lo:,}원({day(at)})"
    if re.search(r"최저|신저|저점|바닥|낮|쌌", q) and not re.search(r"최고|신고|고점|천장|높|비쌌", q):
        return f"{k}의 지난 1년 최저가는 {low}입니다. " + ("지금이 그 값입니다. " if x[1] <= lo else f"지금은 그보다 {(x[1] / lo - 1) * 100:.1f}% 높습니다. ") + f"최고가는 {high}이었습니다. 날마다의 마지막 값(종가)으로 찾았습니다. "
    return f"{k}의 지난 1년 최고가는 {high}입니다. " + ("지금이 그 값입니다. " if x[1] >= hi else f"지금은 그보다 {(1 - x[1] / hi) * 100:.1f}% 낮습니다. ") + f"최저가는 {low}이었습니다. 날마다의 마지막 값(종가)으로 찾았습니다. "


RANK = (r"(?:제일|가장|젤)\s*(?:많이\s*|크게\s*)?(?:오[른르]|올랐|올라|뛴|뛰었|떨어[진졌지]|내[린리렸]|빠[진졌]|하락|상승|높은|큰|비싼|거래)|(?:많이|크게)\s*(?:오[른르]|뛴|떨어[진지]|내[린리]|빠진|하락한|상승한|거래)|(?:뭐가?|어떤|어느|무슨)(?:\s*\S+){0,3}\s*(?:많이|크게)\s*(?:올랐|뛰었|떨어졌|내렸|빠졌)|(?:수익률|시가\s*총액|시총|거래\s*(?:대금|량)|상승률|하락률|등락률)\S*\s*(?:상위|하위|순|제일|가장|많은|높은|낮은|큰|1위)"
        r"|(?:오른|떨어진|내린|큰|많은)\s*순|급등\s*(?:주|종목|한)|급락\s*(?:주|종목|한)|(?:제일|가장|젤)\s*(?:많이\s*)?거래|(?:주식|주가|종목)\s*순위")
WHICH_DAY = r"언제|며칠|날\s*(?:은|이|[?.]|$)"  # 회사가 아니라 날을 물었다
FROM_BIG = 1000  # 줄 세울 회사의 크기(시가총액, 억 원). 화면의 순위(site/trend.js의 SMALL)와 같다


def eok(v):
    """억 원 → 「1,059조 원」 「2.6조 원」 「5,364억 원」."""
    return f"{v / 1e4:,.0f}조 원" if v >= 1e5 else f"{v / 1e4:,.1f}조 원" if v >= 1e4 else f"{v:,.0f}억 원"


NOT_HELD = [(r"(?<!\d)(?:6|7|8|9|10)\s*년|육\s*년|칠\s*년|십\s*년", "5년"), (r"(?<!\d)4\s*년|사\s*년", "3년"), (r"(?<!\d)2\s*년(?!\s*전?부터)|이\s*년|두\s*해", "1년"), (r"(?<!\d)(?:2|4|5|6|7|8|9)\s*(?:달|개월)|(?:두|네|다섯|여섯)\s*달|반\s*년", "3개월")]


def held(q, day):
    """줄 세울 수 있는 기간은 정해져 있다. 「10년 동안 가장 많이 오른」은 5년으로 바꿔 답하고 밝힌다. (바꾼 질문, 밝히는 말)"""
    for pat, near in NOT_HELD:
        if m := re.search(rf"(?:{pat})(?=\s*(?:동안|간|사이|전|내내|수익률|새|제일|가장|많이|상승|하락|누적))", q):
            return q.replace(m[0], near), f"{m[0]} 사이의 변화는 줄 세워 두지 않아 {near} 사이로 답합니다. "
    if m := re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월\s*(3[01]|[12]\d|[1-9])\s*일", q):
        same = (int(m[1]), int(m[2])) == (int(day[5:7]), int(day[8:]))
        return q.replace(m[0], "하루"), "" if same else f"{m[0]}의 순위는 남겨 두지 않아 자료가 있는 마지막 날로 답합니다. "
    for pat, near in ((r"(20\d\d)\s*년(?:도)?", "1년"), (r"작년|지난해", "1년"), (r"(?<!\d)(?:1[0-2]|[1-9])\s*월|(?:이번|지난)\s*달", "한 달")):
        if m := re.search(pat, q):
            if m.re.groups and m[1] == day[:4]:
                return q.replace(m[0], "올해"), ""
            return q.replace(m[0], near), f"{m[0]}만 따로 줄 세워 두지 않아 {near} 사이로 답합니다. "
    return q, ""


def ranking(q, d):
    """「오늘 제일 많이 오른 주식」. 화면의 순위와 같은 기준이다: 코스피와 코스닥에서 그날 거래된, 시가총액 1,000억 원 이상인 회사."""
    q, swapped = held(q, d["날"])
    side = "KOSDAQ" if "코스닥" in q and "코스피" not in q else "KOSPI" if "코스피" in q and "코스닥" not in q else None
    fit = [(k, x) for k, x in d["종목"].items() if (x[0] == side if side else x[0] != "KONEX") and x[2] >= FROM_BIG and (len(x) < 9 or x[8])]
    fit.sort(key=lambda r: -r[1][2])
    first = re.search(r"(?:상위|시총|시가\s*총액|큰\s*회사)\D{0,4}(\d{2,3}|\d(?=\s*(?:위|등|개)\s*(?:안|중|가운데|이내)))\s*(?:위|개|등|종목|곳)", q)
    if first:
        fit = fit[:int(first[1])]
    one, new = (d.get("하루") or {}).get("변화") or {}, d.get("올해") or {}
    down = bool(re.search(r"떨어|내[린리렸]|빠[진졌]|하락|급락|낮은", q)) and not re.search(r"오른|올랐|상승", q)
    paid = bool(re.search(r"거래", q)) and not re.search(r"오른|올랐|상승|급등|떨어|내[린렸]|하락|급락", q)
    size = not paid and not re.search(r"오[른르]|올랐|올라|뛴|뛰었|상승|급등|수익률|등락률|떨어|내[린리렸]|빠[진졌]|하락|급락", q)
    past = re.search(r"오를까|내릴까|오를\s|사도|살까|사야|팔까|팔아야|전망|추천|유망|될까|좋을까", q)
    front = "앞으로 오를지는 알 수 없어 지난 기록으로만 답합니다. " if past else ""
    get = lambda i: (lambda k, x: x[i] if len(x) > i else None)  # noqa: E731
    spans = [(r"(?<!\d)5\s*년|오\s*년|다섯\s*해", "5년 사이", get(7)), (r"(?<!\d)3\s*년|삼\s*년", "3년 사이", get(6)), (r"올해|금년|연초", "올해 들어", lambda k, x: new.get(k)), (r"(?<!\d)1\s*년|일\s*년|한\s*해|작년|지난해|전년", "1년 사이", get(5)),
             (r"(?<!\d)3\s*(?:달|개월)|석\s*달|세\s*달", "석 달 사이", get(4)), (r"이번\s*주|(?<!\d)1\s*주일|일주일|한\s*주", "이번 주 들어", lambda k, x: (((d.get("주") or {}).get("변화") or {}).get(k) or [None])[0]), (r"(?<!\d)1\s*(?:달|개월)|한\s*달|요즘|요새|최근|이번\s*달", "한 달 사이", get(3)), (r"수익률", "1년 사이", get(5)), ("", "하루 사이", lambda k, x: one.get(k))]
    word, of = next(((w, f) for pat, w, f in spans if re.search(pat, q) and any(f(k, x) is not None for k, x in fit)), ("1년 사이", get(5)))
    front += "" if size or paid else swapped
    if paid:
        v, say = sorted((r for r in fit if len(r[1]) > 8), key=lambda r: -r[1][8]), lambda k, x: eok(x[8])
        if not v:
            return _no("회사마다의 거래대금은 아직 자료에 없습니다. 많이 오른 순서와 시가총액 순서는 답할 수 있습니다.") | {"예시": STOCK_ASKS}
    elif size:
        v, say = fit, lambda k, x: eok(x[2])
    else:
        v, say = sorted((r for r in fit if of(*r) is not None), key=lambda r: of(*r), reverse=not down), lambda k, x: f"{of(k, x):+,.1f}%"
    if not v:
        return _no("그 기준으로 줄 세울 회사가 자료에 없습니다.") | {"예시": STOCK_ASKS}
    at, where = month_day(d["날"]), {"KOSDAQ": "코스닥에서 ", "KOSPI": "코스피에서 "}.get(side, "")
    head = f"{at}에 {where}가장 많이 거래된 종목은" if paid else f"{where}시가총액이 가장 큰 회사는" if size else f"{where}{word} 가장 많이 {'떨어진' if down else '오른'} 종목은"
    if not size and not paid and (of(*v[0]) >= 0) == down and of(*v[0]):
        head = f"{where}{word} {'떨어진' if down else '오른'} 종목은 없습니다. 가장 적게 {'오른' if down else '떨어진'} 종목은"
    text = f"{head} {v[0][0]}입니다({say(*v[0])}). " + (f"그다음은 {', '.join(f'{k}({say(k, x)})' for k, x in v[1:5])}입니다. " if len(v) > 1 else "")
    text += ("거래된 금액의 순서입니다. " if paid else "") + f"{at} 종가 기준입니다. "
    if not size:
        text += (f"시가총액이 큰 {len(v):,}곳을 비교했습니다. " if first else f"시가총액이 1,000억 원 이상이고 그날 거래된 {len(v):,}곳을 비교했습니다. ") + "지난 기록을 줄 세운 것이고, 사라는 뜻이 아닙니다. " + ("" if paid else NO_TIP)
    sign = lambda p: f"{p:+,.1f}%" if p is not None else "-"  # noqa: E731
    cols = [("하루", lambda k, x: one.get(k)), ("1달", get(3)), ("1년", get(5))]
    if not size and not paid and word not in ("하루 사이", "한 달 사이", "1년 사이"):
        cols.insert(0, (word.replace(" 사이", ""), of))
    rows = [(k, f"{x[1]:,}원", *(sign(f(k, x)) for _, f in cols), eok(x[8]) if paid else eok(x[2])) for k, x in v[:20]]
    bar = _bar("거래대금", "억 원", [(k, round(x[8])) for k, x in v[:10]]) if paid else _bar("시가총액", "조 원", [(k, round(x[2] / 1e4)) for k, x in v[:10]]) if size else _bar(f"{word.replace(' 사이', '')} 변화", "%", [(k, of(k, x)) for k, x in v[:10]])
    return out(front + text, "거래대금 순위" if paid else "시가총액 순위" if size else f"{word} 많이 {'떨어진' if down else '오른'} 순위", d["출처"], _table(["종목", "종가", *(c for c, _ in cols), "거래대금" if paid else "시가총액"], rows), [bar], STOCK_ASKS[:2])


def asked_day(k, x, d, q, today):
    """「작년 마지막 거래일 삼성전자 얼마였어」 「12월 30일 삼성전자 주가」의 첫 문장. 그날의 종가가 아직 없으면 없다고 말한다. 다른 날은 모아 두지 않으므로 빈 글."""
    from .closed import no_trade
    m = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월\s*(3[01]|[12]\d|[1-9])\s*일", q)
    close = re.search(r"(?:작년|지난해)\S*\s*(?:증시\s*|주식\s*(?:시장\s*)?|12월\s*)?(?:마지막\s*(?:거래일|날|종가|장)|폐장|연말)", q) or m and m[0].replace(" ", "") == "12월31일"
    if not close and not m or re.search(r"재작년|최고|최저|보다|대비|부터|이후", q) or re.search(rf"(?!{today.year - 1})20\d\d\s*년", q):
        return ""
    last, on = date.fromisoformat(d["날"]), date(today.year - 1, 12, 31)
    if not close:
        try:
            on = date(today.year, int(m[1]), int(m[2]))
            on = on if on <= today else on.replace(year=today.year - 1)
        except ValueError:
            return ""
    rest = no_trade(on)
    while no_trade(on):
        on -= timedelta(days=1)
    if on == last:
        return f"{josa(k, '은', '는')} {'지난해 마지막 거래일인 ' if close else ''}{on}에 {x[1]:,}원으로 마쳤습니다. "
    if on > last:
        return (f"지난해 마지막 거래일은 {on}이고, 그날의 {k} 종가는" if close else f"{f'그날은 주식시장이 쉬었고, 그 앞 거래일인 {on}의 {k} 종가는' if rest else f'{k}의 {on} 종가는'}") + f" 아직 들어오지 않았습니다. 가장 최근 값은 {last}의 {x[1]:,}원입니다. 자료는 영업일 기준으로 하루 늦게 들어옵니다. "
    v = (d.get("올해") or {}).get(k)
    if not close or v is None or last.year != today.year:
        return ""
    return f"{josa(k, '은', '는')} 지난해 마지막 거래일인 {on}에 {float(f'{x[1] / (1 + v / 100):.3g}'):,.0f}원쯤으로 마쳤습니다. 그 뒤 {last}까지 " + (f"{abs(v):.1f}% {'올랐' if v > 0 else '떨어졌'}습니다. " if v else "그대로입니다. ")


CHART = "dashboard/chart/"  # part5_money/charts.py가 회사마다 내는 흐름. 석 달은 날마다, 한 해는 주마다, 그 앞은 달마다
SPAN_OF = r"(?<![\d년])\s*(\d+|한|두|네|넉|반)\s*(년|해|달|개월)(?:\s*(?:(\d+)\s*(?:개월|달)|(반)))?\s*(?:전|사이|동안|만에|새)"


def months_back(k, x, d, q, live):
    """「삼성전자 6개월 전보다」 「2년 사이」. 재어 둔 기간(한 달 · 석 달 · 1년 · 3년 · 5년)이 아니면 그 회사의 흐름에서 그때의 값을 찾는다. 없으면 빈 글."""
    m = re.search(SPAN_OF, q)
    if not m or live is None:
        return ""
    number = {"한": 1, "두": 2, "네": 4, "넉": 4}.get(m[1]) or (.5 if m[1] == "반" else int(m[1]))
    months = int(number * (12 if m[2] in "년해" else 1) + int(m[3] or 0) + (6 if m[4] else 0))
    if not months or months in (1, 3, 12, 36, 60) or months > 120:
        return ""
    code = dict((live.get(CHART + "names.json") or {}).get("회사") or []).get(k)
    n = 0
    for c in code or "":
        n = (n * 7 + ord(c)) % 64  # charts.part와 같은 규칙
    sheet = live.get(f"{CHART}s{n}.json") if code else None
    one = (sheet or {}).get("종목", {}).get(code)
    if not one:
        return ""
    last = date.fromisoformat(sheet["날짜"])
    at = last.year * 12 + last.month - 1 - months
    if months < 12:
        want = date(at // 12, at % 12 + 1, min(last.day, 28)).isoformat()
        rows = [(t, v) for key in ("주", "날") for t, v in zip(sheet["축"][key], one[key]) if v is not None and t <= want]
        then = max(rows, default=None)
        when = then and f"{then[0][:4]}년 {month_day(then[0])}"
        if then and (date.fromisoformat(want) - date.fromisoformat(then[0])).days > 10:
            return ""
    else:
        key = f"{at // 12}-{at % 12 + 1:02d}"
        then = next(((t, v) for t, v in zip(sheet["축"]["달"], one["달"]) if t == key and v), None)
        when = f"{at // 12}년 {at % 12 + 1}월의 마지막"
    if not then:
        return ""
    year, month = divmod(months, 12)
    said = " ".join(filter(None, [f"{year}년" if year else "", f"{month}개월" if month else ""]))
    g = (one["값"] / then[1] - 1) * 100
    return f"{josa(k, '은', '는')} {said} 사이 {abs(g):.1f}% {'올랐' if g > 0 else '떨어졌'}습니다. {when} 종가는 {then[1]:,.0f}원이었고, {sheet['날짜'][:4]}년 {month_day(sheet['날짜'])} 종가는 {one['값']:,}원입니다. "


def stock(q, d, power=None, today=None, live=None):
    if re.fullmatch(r"(?:한전|한국\s*전력(?:\s*공사)?)\s*(?:이라는\s*게|이란|란|이|은)?\s*(?:뭐|무엇|무슨\s*(?:회사|뜻))(?!\s*때문)[가-힣\s]*[?.!]*", q.strip()):
        return None  # 주가가 아니라 무엇을 하는 곳인지를 물었다. talk.py의 낱말 뜻이 답한다
    names, all_ = named(q, d["종목"]), d["종목"]
    fell = bool(re.search(r"떨어|내린|내렸|하락|빠졌|빠진", q)) and not re.search(r"오른|올랐|상승", q)
    n, word = next(((i, w) for pat, i, w in ((r"(?<!\d)5\s*년|오\s*년|다섯\s*해", 7, "5년"), (r"(?<!\d)3\s*년|삼\s*년", 6, "3년"), (r"(?<!\d)1\s*(?:달|개월)|한\s*달|최근\s*한달", 3, "한 달"), (r"(?<!\d)3\s*(?:달|개월)|석\s*달|세\s*달", 4, "석 달")) if re.search(pat, q)), (5, "1년"))
    if n == 7 and not any(len(v) > 7 and v[7] is not None for v in all_.values()):  # 다섯 해의 변화가 아직 없는 자료
        n, word = 5, "1년"
    said = bool(re.search(r"(?<!\d)1\s*년|일\s*년|한\s*해|전년|작년|지난해|올해|(?:2|4|5|6|10|두|열)\s*(?:년|달|개월)|20\d\d\s*년", q)) or (n, word) != (5, "1년")
    front = f"정해진 기간의 변화만 있어 {word} 사이로 답합니다. " if re.search(r"올해|작년|지난해|(?:2|4|6|10|두|열)\s*(?:년|달|개월)|20\d\d\s*년|어제|오늘|이번\s*(?:주|달)", q) or word != "5년" and re.search(r"(?:5|다섯)\s*(?:년|달|개월)", q) else ""
    if re.search(r"최고가|최저가|신고가|신저가|고점|저점|바닥|천장|(?:제일|가장|젤)\s*(?:높|낮|비쌌|쌌)", q) and names:
        front = f"날마다의 주가는 모아 두지 않아, 가장 높거나 낮았던 때가 아니라 {word} 사이의 변화로 답합니다. "
    past = re.search(r"오를까|내릴까|사도|살까|사야|팔까|팔아야|전망|추천|유망|될까|좋을까", q)
    front = ("앞으로 오를지는 알 수 없어 지난 기록으로만 답합니다. " if past else "") + front
    cause = "주가가 왜 움직였는지는 알 수 없어 얼마나 움직였는지로만 답합니다. " if re.search(r"(?<![가-힣])왜(?=\s|이)|이유|까닭", q) else ""
    date, credit = f"{d['날']} 종가", d["출처"]
    blank = "주식 수가 크게 바뀌었거나 그때 상장하지 않아 비교하지 못합니다"
    if not names:
        if re.search(RANK, q) and not re.search(WHICH_DAY, q):
            a = ranking(q, d)
            return a | {"답": no_deal(q, today) + a["답"]} if today and a and a["됨"] else a
        if re.search(BIG, q) or re.search(r"회사|기업|종목", q) and re.search(r"주가|수익률", q):
            return _no("그 회사의 주가를 찾지 못했습니다. 상장된 이름을 그대로 적어 주세요.") | {"예시": STOCK_ASKS}
        return None
    day = (d.get("하루") or {}).get("변화") or {}
    if len(names) == 1 and not said and day.get(names[0]) is not None and re.search(r"어제|오늘", q):  # 하루의 변화를 아래에서 그대로 말한다
        front = front.replace(f"정해진 기간의 변화만 있어 {word} 사이로 답합니다. ", "")
    sign = lambda v: f"{v:+.1f}%" if v is not None else "-"  # noqa: E731
    span_of = lambda k: [*all_[k][3:8], None][:5]  # 한 달 · 석 달 · 1년 · 3년 · 5년  # noqa: E731
    table = _table(["종목", "종가", "하루", "1달", "1년", "3년", "5년"], [(k, f"{all_[k][1]:,}원", sign(day.get(k)), *(sign(span_of(k)[i]) for i in (0, 2, 3, 4))) for k in names])
    if len(names) > 1:
        v = sorted((k for k in names if all_[k][n] is not None), key=lambda k: all_[k][n] if fell else -all_[k][n])
        lost = [k for k in names if all_[k][n] is None]
        if not v:
            return _no(f"{', '.join(names)}: {word} 사이에 {blank}.")
        head = (f"{word} 사이 더 많이 떨어진 종목은 {v[0]}입니다. " if fell and all_[v[0]][n] < 0 else f"{'둘' if len(v) == 2 else '모두'} 다 내렸고, {word} 사이 덜 내린 종목은 {v[0]}입니다. ".replace("모두 다", "모두") if not fell and all_[v[0]][n] < 0 else f"{word} 수익률이 더 {'낮은' if fell else '높은'} 종목은 {v[0]}입니다. ") if len(v) > 1 else ""
        text = head + f"{date}를 {word} 전과 비교하면 " + ", ".join(f"{josa(k, '은', '는')} {all_[k][n]:+.1f}%" for k in v) + "입니다. " + (f"{josa(', '.join(lost), '은', '는')} {blank}. " if lost else "")
        return out(front + text + NO_TIP, f"{', '.join(names)}의 {word} 수익률", credit, table, [_bar(f"{word} 사이 변화", "%", [(k, all_[k][n]) for k in v])], STOCK_ASKS[1:])
    k = names[0]
    x = all_[k]
    if first := today and asked_day(k, x, d, q, today) or months_back(k, x, d, q, live) or year_ends(k, x, d, q) or week_of(k, x, d, q) or day_move(k, x, d, q):  # 물은 것을 맨 앞에 말하고, 그 때문에 붙인 알림은 뺀다
        front = "앞으로 오를지는 알 수 없어 지난 기록으로만 답합니다. " if past else ""
        if "최고가" in first and re.search(r"역대|통틀어|사상|상장|(?:[2-9]|두|세|삼|오|십)\s*년|20\d\d", q):
            if len(all_time := (d.get("길게") or {}).get(k) or []) > 2:  # 2020년부터 이어 붙인 값
                whole = lambda t: f"{t[:4]}년 {month_day(t)}"  # noqa: E731
                _, begun, hi, at, lo, off = all_time
                low = bool(re.search(r"최저|신저|저점|바닥|낮|쌌", q)) and not re.search(r"최고|신고|고점|천장|높|비쌌", q)
                a, b = (lo, off) if low else (hi, at)
                front += f"주가 자료는 {whole(begun)}부터 있어 그 안에서 찾아 답합니다. "
                first = (f"{josa(k, '이', '가')} 가장 {'낮' if low else '높'}았던 종가는 {whole(b)}의 {a:,}원입니다. " + ("지금이 그 값입니다. " if a == x[1] else f"지금은 그보다 {abs(x[1] / a - 1) * 100:.1f}% {'높' if x[1] > a else '낮'}습니다. ")
                         + f"가장 {'높' if low else '낮'}았던 종가는 {whole(at if low else off)}의 {hi if low else lo:,}원이었습니다. 주식을 쪼개거나 새로 찍은 때의 앞 값은 지금 기준으로 고쳤습니다. ")
            else:
                front += "날마다의 값은 지난 1년 치만 있어 그 안에서 찾아 답합니다. "
    if not first and (m := re.search(r"(?<![\d.,])(\d[\d,]*)\s*(만)?\s*주(?=\s|[?.!]|$|면|를|이면|있|사|를)(?!\s*(?:전|후|뒤|동안|사이|째|간))", q)) and 0 < (many := int(m[1].replace(",", "")) * (10_000 if m[2] else 1)) <= 10**8 and re.search(r"얼마|몇\s*원|가치|값|필요|들", q):
        first = f"{k} {many:,}주는 {won_big(many * x[1])}입니다. 세금과 수수료는 넣지 않았습니다. "  # 「삼성전자 100주 있으면 얼마야」
    span = [(w, v) for w, v in zip(SPANS, span_of(k)) if v is not None]
    long, on = (d.get("길게") or {}).get(k), month_day(d["날"])
    if long and re.search(SINCE, q) and not first:  # 10년을 물었는데 자료는 2020년부터다
        begun = f"{long[1][:4]}년 {month_day(long[1])}"
        front = ("앞으로 오를지는 알 수 없어 지난 기록으로만 답합니다. " if past else "") + ("" if long[1] > "2020-01-10" else "회사마다의 주가 자료는 2020년부터만 있어 그때부터의 변화로 답합니다. ")
        text = f"{josa(k, '은', '는')} {'비교할 수 있는 첫날인 ' if long[1] > '2020-01-10' else ''}{begun}부터 {on}까지 {abs(long[0]):,.1f}% {'올랐습니다' if long[0] > 0 else '떨어졌습니다' if long[0] < 0 else '그대로입니다'}. {on} 종가는 {x[1]:,}원입니다. " + together([r for r in span if r[0] != "석 달"])
    elif re.search(r"올해|금년|연초", q) and not first and (v := (d.get("올해") or {}).get(k)) is not None:
        front = "앞으로 오를지는 알 수 없어 지난 기록으로만 답합니다. " if past else ""
        text = f"{josa(k, '은', '는')} 올해 들어 {abs(v):.1f}% {'올랐습니다' if v > 0 else '떨어졌습니다' if v < 0 else '그대로입니다'}. {on} 종가는 {x[1]:,}원입니다. " + together([r for r in span if r[0] != "석 달"])
    elif not said and x[n] is not None:  # 기간을 말하지 않았으면 하루의 변화를 먼저, 그다음 짧은 기간부터
        v = day.get(k)
        text = f"{k}의 {on} 종가는 {x[1]:,}원" + ("입니다. " if v is None else "이고, 하루 전과 같습니다. " if not v else f"이고, 하루 전보다 {abs(v):.1f}% {'올랐' if v > 0 else '떨어졌'}습니다. ") + together([r for r in span if r[0] not in ("석 달", "3년")])
    elif x[n] is not None:
        text = f"{josa(k, '은', '는')} {word} 사이 {abs(x[n]):.1f}% {'올랐습니다' if x[n] > 0 else '떨어졌습니다' if x[n] < 0 else '그대로입니다'}. {date}는 {x[1]:,}원입니다. " + together([r for r in span if r[0] != word])
    else:
        text = f"{k}의 {date}는 {x[1]:,}원입니다. {word} 사이의 변화는 {blank}. " + together(span)
    front = (no_deal(q, today) if today else "") + front
    cap = f"{x[2] / 1e4:,.1f}조 원입니다" if x[2] >= 1e4 else f"{x[2]:,}억 원입니다"
    if re.search(r"시가\s*총액|시총", q):
        text = f"{k}의 시가총액은 {cap}. {date} {x[1]:,}원에 주식 수를 곱한 값입니다. " + re.sub(rf"^{re.escape(k)}의 \S+ \S+ 종가는 {x[1]:,}원(?:이고, |입니다\. )", f"{josa(k, '은', '는')} ", text.replace(f" {date}는 {x[1]:,}원입니다.", ""))
    else:
        text += f"시가총액은 {cap}. "
    return out(cause + front + (first + ("" if said or f"{x[1]:,}원" in first else f"{on} 종가는 {x[1]:,}원입니다. ") + (together([r for r in span if r[0] not in ("석 달", "3년")]) if not said else re.sub(rf"^{re.escape(josa(k, '은', '는'))} (?={word} 사이)", "", text.replace(f"{date}는 {x[1]:,}원입니다. ", "") if f"종가는 {x[1]:,}원" in first or "가장 최근 값은" in first else text)) if first else text) + NO_TIP, f"{k} 주가", credit, table, [], STOCK_ASKS[:1] + STOCK_ASKS[2:])


def beside_index(q, d, market):
    """「삼성전자랑 코스피 중에 뭐가 더 많이 올랐어?」. 회사와 지수를 같은 기간의 변화로 비교한다. 물은 것이 아니면 None."""
    side = next((k for k in ("코스닥", "코스피") if k in q), None)
    names, x = named(q, d["종목"]), ((market or {}).get("지수") or {}).get(side)
    if not side or not names or not x or not re.search(r"보다|비교|중에?\s|어느|뭐가|뭐\s|대비|차이|[이하]?랑\s|하고\s|[와과]\s", q):
        return None
    span = [("한 달", 3, "1달(%)"), ("석 달", 4, "3달(%)"), ("1년", 5, "1년(%)"), ("3년", 6, "3년(%)")]
    if x.get("5년(%)") is not None and all(len(d["종목"][k]) > 7 for k in names):
        span.append(("5년", 7, "5년(%)"))
    word, n, key = next((s for s in span[:2] + span[3:] if re.search({"한 달": r"한\s*달|(?<!\d)1\s*(?:달|개월)", "석 달": r"석\s*달|세\s*달|(?<!\d)3\s*(?:달|개월)", "3년": r"(?:3|삼)\s*년", "5년": r"(?<!\d)5\s*년|오\s*년"}[s[0]], q)), span[2])
    v = [(k, d["종목"][k][n]) for k in names if d["종목"][k][n] is not None] + ([(side, x[key])] if x.get(key) is not None else [])
    if len(v) < 2 or v[-1][0] != side:
        return None
    fell = bool(re.search(r"떨어|내린|내렸|하락|빠졌|빠진", q))
    v.sort(key=lambda r: r[1], reverse=not fell)
    front = f"정해진 기간의 변화만 있어 {word} 사이로 답합니다. " if re.search(r"올해|작년|지난해|(?:2|4|6|10|두|열)\s*(?:년|달|개월)|20\d\d\s*년|어제|오늘|이번\s*(?:주|달)", q) else ""
    most = "더" if len(v) == 2 else "가장"
    text = (f"{word} 사이 {josa(v[0][0], '이', '가')} {most} {'많이 떨어졌습니다' if fell and v[0][1] < 0 else '적게 올랐습니다' if fell else '많이 올랐습니다' if v[0][1] > 0 else '적게 떨어졌습니다'}. "
            + ", ".join(f"{josa(k, '은', '는')} {p:+.1f}%" for k, p in v) + "입니다. " + (f"회사는 {d['날']}, {josa(side, '은', '는')} {x['날']} 종가를 {word} 전과 비교했습니다. " if d["날"] != x["날"] else f"{d['날']} 종가를 {word} 전과 비교했습니다. ")
            + "".join(f"{josa(k, '은', '는')} 코스피에서 차지하는 몫이 커서, 지수도 이 회사의 주가를 따라 움직입니다. " for k in names[:1] if side == "코스피" and d["종목"][k][2] >= 3e6))  # 시가총액 300조 원
    rows = [(k, *(f"{d['종목'][k][i]:+.1f}%" if d["종목"][k][i] is not None else "-" for _, i, _ in span)) for k in names] + [(side, *(f"{x[c]:+.1f}%" if x.get(c) is not None else "-" for *_, c in span))]
    return out(front + text + NO_TIP, f"{', '.join(names)}, {side}의 {word} 변화", d["출처"], _table(["이름", *("1달", "3달", "1년", "3년", "5년")[:len(span)]], rows), [_bar(f"{word} 사이 변화", "%", [(k, round(p, 1)) for k, p in v])], STOCK_ASKS[:2])


def power_stock(data, d):
    """전력수요가 늘 때 한국전력의 주가. 증시 전체가 오르내린 몫은 뺀다."""
    k = pd.Series(((data.money or {}).get("market") or {}).get("지수", {}).get("코스피", {}).get("달마다") or {}, dtype=float)
    got = {n: pd.Series(v, dtype=float) for n, v in d.get("발전", {}).items() if len(v) > 24}
    if len(k) < 24 or "한국전력" not in got:
        return _no(WAIT)
    for s in (k, *got.values()):
        s.index = pd.PeriodIndex(s.index, freq="M")
    kospi = (k / k.shift() - 1) * 100
    x = data.demand.dropna()
    m = x.groupby(x.index.to_period("M")).agg(["mean", "count"])
    m = m.loc[m["count"] > .95 * m.index.days_in_month * 24, "mean"]
    grow = pd.Series({t: (m[t] / m[t - 12] - 1) * 100 for t in m.index if t - 12 in m.index})
    rows, d2 = [], None
    for n, s in got.items():
        j = pd.DataFrame({"수요": grow, "주가": s - kospi}).dropna()
        if len(j) >= 24:
            rows.append((n, j["수요"].corr(j["주가"]), len(j)))
            d2 = j if n == "한국전력" else d2
    if d2 is None:
        return _no(WAIT)
    r, n = rows[0][1], rows[0][2]
    real = abs(r) * (n - 1) ** .5 > 2
    half = d2["수요"] > d2["수요"].median()
    text = ("전력수요가 늘어난 달이라고 한국전력 주가가 더 오르지는 않았습니다. " if not real or r < 0 else "전력수요가 늘어난 달에 한국전력 주가도 더 오르는 편이었습니다. ") + (
        f"{d2.index[0].year}년 {d2.index[0].month}월부터 {n}달을 보면, 한 해 전보다 수요가 많이 는 달의 한국전력은 코스피보다 {d2.loc[half, '주가'].mean():+.1f}%p, 적게 늘거나 준 달은 {d2.loc[~half, '주가'].mean():+.1f}%p 움직였습니다(한 달 평균). 두 값의 상관계수는 {r:.2f}이고, "
        f"{'우연히 나올 수 있는 크기입니다' if not real else '우연으로 보기는 어려운 크기입니다'}. "
        + "".join(f"{josa(k, '은', '는')} {v:.2f}입니다. " for k, v, _ in rows[1:])
        + "발전 공기업 여섯 곳은 상장하지 않은 한국전력의 자회사라 한국전력으로 봤습니다. 한국전력의 이익은 수요보다 전기요금과 연료비에 크게 달려 있다고 알려져 있습니다. 이 설명은 여기 자료로 확인한 것은 아닙니다. 투자 판단의 근거로 쓰기에는 모자란 분석입니다.")
    return out(text, "전력수요가 는 폭과 한국전력 주가", f"한국전력거래소, {d['출처']}", _table(["회사", "상관계수", "달 수"], [(k, f"{v:.2f}", f"{c}달") for k, v, c in rows]),
               [{"꼴": "점", "제목": "전력수요가 는 폭과 한국전력 주가(코스피와의 차이)", "단위": "%p", "x단위": "%", "x": [round(v, 1) for v in d2["수요"]], "값": [{"이름": "한 달", "y": [round(v, 1) for v in d2["주가"]]}], "이름표": [f"{t.year}년 {t.month}월" for t in d2.index]}], ["한국전력 주가 어때?", "전력수요가 늘면 도매가격도 올라?"])


SPELL = r"(?<![가-힣\d.])(?<!\d\s)((?:[일이삼사오육칠팔구]?[십백천만])+[일이삼사오육칠팔구]?)\s*(?=(?:달러|불|엔|유로|위안)(?![가-힣]*[지진터트]))"
spelled = lambda q: re.sub(SPELL, lambda m: str(digits(m[1])), q)  # noqa: E731 — 「십만엔」
CASH = r"(?<![\d.,])(\d[\d,]*)\s*(만|천|백)?\s*(달러|불|엔|유로|위안)(?!\s*(?:이상|넘|짜리\s*집))"


def digits(word):
    """「십」 「이십오만」 「삼백」을 숫자로."""
    total = part = one = 0
    for c in word:
        if c in "일이삼사오육칠팔구":
            one = "일이삼사오육칠팔구".index(c) + 1
        elif c == "만":
            total, part, one = total + (part + one or 1) * 10_000, 0, 0
        else:
            part, one = part + (one or 1) * {"십": 10, "백": 100, "천": 1000}[c], 0
    return total + part + one


def cash(q, fresh):
    """「100달러면 한국 돈으로 얼마」. 가장 최근 매매기준율을 곱한다."""
    q = spelled(q)
    m = re.search(CASH, q)
    if not m or not fresh or not re.search(r"얼마|몇\s*원|원화|한국\s*돈|우리\s*돈|한화|환전", q) or re.search(r"\d\s*원|주가|주식|유가|배럴|요금|월급|연봉", q):
        return None
    coin, unit = {"불": "달러"}.get(m[3], m[3]), 100 if m[3] == "엔" else 1
    days = [d for d in sorted(fresh["날"]) if coin in fresh["날"][d]]
    if not days:
        return None
    n, x, t = int(m[1].replace(",", "")) * {"만": 10_000, "천": 1000, "백": 100}.get(m[2], 1), fresh["날"][days[-1]][coin], pd.Timestamp(days[-1])
    won_, rate = n * x / unit, f"{x:,.2f}".rstrip("0").rstrip(".")
    return out(f"{n:,}{coin}{'은' if coin in ('엔', '위안') else '는'} {won_:,.{0 if won_ >= 1000 else 1}f}원입니다. {t.month}월 {t.day}일 환율({unit}{coin}에 {rate}원)로 계산했습니다. 은행에서 바꿀 때는 수수료가 붙어 이 값과 다릅니다.",
               f"{n:,}{coin}을 원화로".replace("달러을", "달러를").replace("유로을", "유로를"), EXIM_CREDIT, [], [], ["오늘 환율 얼마야?", "엔화 환율은?"])


def reply(q, data, today):
    if data.live is None:
        return None
    if re.search(CASH, spelled(q)) and (a := cash(q, (data.live.get(OPEN) or {}).get("환율"))):
        return a
    town, power = data.town, re.search(r"전력\s*수요|전력|전기\s*(?:수요|사용)|SMP|smp|도매", re.sub(r"한국전력(?:공사)?", "", q))
    home = re.search(r"집값|아파트|전세|월세|부동산|매매", q)
    if re.search(r"(?:발전|전력|에너지)\s*(?:회사|기업|주|사)|전력주|한국전력|한전", q) and re.search(r"주가|주식|수익", q) and power and re.search(r"수요|사용", q):
        d = data.live.get(STOCKS)
        return power_stock(data, d) if d else _no(WAIT)
    if re.search(WON, q) and not power and not home:
        s = data.live.get(SHEET)
        return won(q, s, (data.money or {}).get("market"), today, (data.live.get(OPEN) or {}).get("환율")) if s else _no(WAIT)
    if re.search(r"코스피|코스닥", q) and not power and not home and (re.search(BIG, q) or re.search(r"보다|비교|중에|[이하]?랑\s", q)):
        d = data.live.get(STOCKS)
        if d and (a := beside_index(q, d, (data.money or {}).get("market"))):
            return a
    if re.search(r"코스피|코스닥", q) and re.search(RANK, q) and re.search(r"종목|주식|회사|기업|급등\s*주|급락\s*주|시가\s*총액|시총", q) and not power and not home and not re.search(WHICH_DAY, q) and (d := data.live.get(STOCKS)):
        return last_year(ranking(q, d), d["날"], today)
    if (re.search(BIG, q) and not re.search(r"매장|지점|근처|맵|지도|몇\s*곳|전기|요금|채용|취업|면접|연봉|본사|서비스|제품|고객", q) or re.search(STOCK, q)) and not re.search(r"코스피|코스닥|증시|주가\s*지수", q) and not power and not home:
        d = data.live.get(STOCKS)
        return last_year(stock(q, d, today=today, live=data.live), d["날"], today) if d else _no(WAIT) if re.search(BIG, q) else None
    if town is None or home or power or re.search(r"수요", q) or re.search(r"투자|재테크", q):
        return None
    for pat, f in ((AIR, lambda s: air(q, town, s, today)), (CRIME, lambda s: crime(q, town, s)), (DENSE, lambda s: density(q, town, s)), (EMERGENCY, lambda s: emergency(q, town, s, data.live.get(OPEN))), (CAR, lambda s: cars(q, town, s, data.live))):
        if re.search(pat, q) and not (pat == DENSE and re.search(SHOP, q)) and not (pat == CRIME and re.search(r"전기", q)):
            s = data.live.get(SHEET)
            return f(s) if s else _no(WAIT)
    return None
