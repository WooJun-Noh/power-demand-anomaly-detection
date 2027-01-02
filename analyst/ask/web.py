"""질문 화면(site/ask.html)이 브라우저 안 파이썬에서 부르는 곳. 명령줄(python -m analyst.ask)과 같은 계획 · 분석 · 문장을 쓴다.

다른 점은 둘이다. 빠진 날을 그 자리에서 받지 못한다(인증키를 공개 화면에 둘 수 없음). 답마다 그래프 하나를 붙인다.
"""

import json
import re
from calendar import monthrange
from datetime import date, timedelta

import pandas as pd

from ..sources.base import now_kst
from . import aside, home as home_mod, landmark, words
from . import data as data_mod
from .analyses import _slice, coming_days, pair, run, workdays
from .easy import finish
from .ever import reply as ever_reply, will_break
from .fuel import attach, reply as fuel_reply
from .fuel_hours import reply as fuel_hours_reply
from .margin import reply as margin_reply
from .homes_ahead import reply as homes_ahead_reply
from .left import lead
from . import firm_ahead, firm_news, follow, heed, lines_ahead, price_week, record, season, together, zones
from .live import Files, Missing, reply as live_reply
from .match import reply as match_reply
from .money import reply as money_reply, side_rank
from .narrator import template
from .planner import RulePlanner, check, no_data
from .talk import reply as talk_reply
from .topic import reply as topic_reply
from .town import GWANGJU, Town, exact, named, reply as town_reply
from .by_day import reply as by_day_reply
from .around import exact as around_exact
from .company import exact as firm_exact
from .versus import reply as versus_reply
from .hours import reply as hours_reply
from .whatif import reply as whatif_reply
from .months import reply as months_reply
from .years import reply as years_reply

# 답 하나에 정규식을 2천 개쯤 쓴다. 파이썬은 512개까지만 기억해 질문마다 모두 다시 만들었고, 답 하나에 걸리는 시간의 열에 아홉이 그 일이었다
re._MAXCACHE = max(4096, getattr(re, "_MAXCACHE", 0))


def _vals(s, nd=0):
    return [None if pd.isna(v) else round(float(v), nd) for v in s]


FORECAST = {"예측", "우리 모델", "고친 예측", "자정 예측", "전력거래소"}


def _line(title, unit, series, nd=0):
    """series: {이름: 시각 색인 시리즈}. 45일이 넘으면 하루 평균으로 줄인다. 실제가 아니라 예측인 선은 점선으로 그리게 표시한다."""
    t = pd.concat(series, axis=1)
    if len(t) > 45 * 24:
        t, title = t.resample("D").mean(), title + " · 하루 평균"
    daily = (t.index == t.index.normalize()).all()
    return {"꼴": "선", "제목": title, "단위": unit, "x": [f"{i:%Y-%m-%d}" if daily else f"{i:%Y-%m-%d %H}시" for i in t.index],
            "값": [{"이름": k, "y": _vals(t[k], nd)} | ({"점선": True} if k in FORECAST else {}) for k in t]}


def chart(st, f, data):
    """분석 하나의 그래프 재료. 그릴 것이 없으면 None."""
    if not f:
        return None
    k, a, b = st["종류"], st["시작"], st["끝"]
    if len(f.get("갈래", {}).get("값", [])) > 1:
        g, price = f["갈래"], k == "가격"
        return {"꼴": "막대", "제목": f"{g['이름']}별 평균 {'SMP' if price else '수요'}", "단위": "원/kWh" if price else "MW", "x": [r[0] for r in g["값"]],
                "값": [{"이름": "평균", "y": [round(r[1], 2 if price else None) for r in g["값"]]}]}
    if k == "요약":
        return _line("전국 전력수요", "MW", {"수요": _slice(data.demand, a, b)})
    if k == "이상":
        g = _line("전국 전력수요", "MW", {"수요": _slice(data.demand, a, b)})
        fmt = "%Y-%m-%d" if g["제목"].endswith("하루 평균") else "%Y-%m-%d %H시"
        hit = {f"{t:{fmt}}" for p, q in f.get("그래프 구간", []) for t in pd.date_range(p, q, freq="h")}
        g["점"] = [i for i, x in enumerate(g["x"]) if x in hit]
        return g
    if k == "비교":
        name = {n: f"{x}~{y}" for n, (x, y) in enumerate([(a, b), (st["비교_시작"], st["비교_끝"])])}
        by = pair(data.demand, a, b, st["비교_시작"], st["비교_끝"])[:2]
        by = [s.groupby(s.index.hour).mean().reindex(range(24)) for s in by]
        return {"꼴": "선", "제목": "하루 시간대별 평균 수요", "단위": "MW", "x": [f"{h}시" for h in range(24)],
                "값": [{"이름": name[n], "y": _vals(s)} for n, s in enumerate(by)]}
    if k == "날씨관계":
        s = _slice(data.demand, a, b)
        d = s.groupby(s.index.normalize()).agg(["mean", "count"])
        d = d[(d["count"] == 24) & workdays(d.index)]["mean"].rename("수요")
        j = pd.concat([d, data.weather[["일조", "기온"]]], axis=1, join="inner").dropna(subset=["수요", "기온"])
        c = "일조" if abs(f.get("일조 상관계수", 0)) > abs(f["기온 상관계수"]) else "기온"
        return {"꼴": "점", "제목": f"평일(공휴일 제외) 하루 평균 수요와 {'일조시간' if c == '일조' else '평균기온'}", "단위": "MW",
                "x단위": "시간" if c == "일조" else "°C", "x": _vals(j[c], 1), "값": [{"이름": "하루", "y": _vals(j["수요"])}],
                "이름표": [f"{t:%Y-%m-%d}" for t in j.index]}
    if k == "가격":
        if "비교" in f:
            name = [f"{a}~{b}", f"{st['비교_시작']}~{st['비교_끝']}"]
            by = pair(data.smp["SMP"], a, b, st["비교_시작"], st["비교_끝"])[:2]
            return {"꼴": "선", "제목": "하루 시간대별 평균 SMP", "단위": "원/kWh", "x": [f"{h}시" for h in range(24)],
                    "값": [{"이름": n, "y": _vals(s.groupby(s.index.hour).mean().reindex(range(24)), 2)} for n, s in zip(name, by)]}
        return _line("SMP(육지)", "원/kWh", {"SMP": _slice(data.smp["SMP"], a, b)}, 2)
    if k == "가격예측":
        d = f["예측한 날"]
        s = {"실제": _slice(data.smp["SMP"], d, d), "우리 모델": _slice(data.price_model, d, d)}
        return _line(f"{d} SMP 예측", "원/kWh", {n: v for n, v in s.items() if v.notna().any()}, 1)
    if k == "며칠예측":
        return _line("앞으로의 전력수요 예측", "MW", {"예측": _slice(data.week, a, b)["예측"]})
    if k == "예측":
        day = f.get("우리 모델", {}).get("예측한 날")
        a, b = (day, day) if day else (a, b)
        s = {"실제": _slice(data.demand, a, b)}
        if day:
            s["우리 모델"] = _slice(data.model, day, day)
        if day and "고친 예측" in f["우리 모델"]:  # 선이 넷이면 알아보기 어려워 전력거래소 예측은 뺀다
            s = {"실제": s["실제"], "고친 예측": data.fixed["예측"], "자정 예측": s["우리 모델"]}
        elif len(data.smp):
            s["전력거래소"] = _slice(data.smp["예측수요"], a, b)
        return _line(f"{a} 예측과 실제" if day else "하루 전 예측과 실제", "MW", s)
    if k == "연도별":
        return {"꼴": "막대", "제목": "연평균 수요", "단위": "MW", "x": [f"{r['해']}년" for r in f["해"]],
                "값": [{"이름": "평균", "y": [r["평균"] for r in f["해"]]}]}
    if k == "발전원":
        return {"꼴": "막대", "제목": "발전원별 평균 출력", "단위": "MW", "x": [r["이름"] for r in f["발전원"]],
                "값": [{"이름": "평균", "y": [r["평균"] for r in f["발전원"]]}]}
    return None


def human(text, today, near=False):
    """2026-12-25 08시 → 12월 25일 8시. 올해가 아니면 해도 적고, 두 해에 걸친 기간은 양쪽에 다 적는다.
    온전한 해나 달은 「2025년」 「2025년 6~8월」로 줄인다. near면 어제 · 오늘 · 내일을 그 말로 적는다."""
    def span(m):
        y, mo, d, y2, mo2, d2 = map(int, m.groups())
        if y == y2 and d == 1 and d2 == monthrange(y2, mo2)[1]:
            return f"{y}년" if (mo, mo2) == (1, 12) else f"{y}년 {mo}월" if mo == mo2 else f"{y}년 {mo}~{mo2}월"
        if d == 1 and d2 == monthrange(y2, mo2)[1]:
            return f"{y}년 {mo}월~{y2}년 {mo2}월"
        if m[1] == m[4]:
            return m[0] if m[1] == str(today.year) else f"{m[1]}년 {int(m[2])}월 {int(m[3])}일~{int(m[5])}월 {int(m[6])}일"
        return "~".join(f"{y}년 {int(mo)}월 {int(d)}일" for y, mo, d in (m.groups()[:3], m.groups()[3:]))

    text = re.sub(r"(\d{4}-\d\d-\d\d)~\1(?!\d| \d\d시)", r"\1", text)
    text = re.sub(r"(\d{4})-(\d\d)-(\d\d)~(\d{4})-(\d\d)-(\d\d)(?! \d\d시)", span, text)

    names = {today + timedelta(days=n): w for n, w in ((-1, "어제"), (0, "오늘"), (1, "내일"))} if near else {}

    def day(m):
        name = names.get(date(int(m[1]), int(m[2]), int(m[3])))
        if name and text[m.end():m.end() + 1] != "~" and text[m.start() - 1:m.start()] != "~":
            return name + (f" {int(m[4])}시" if m[4] else "")
        y = "" if int(m[1]) == today.year else f"{m[1]}년 "
        return f"{y}{int(m[2])}월 {int(m[3])}일" + (f" {int(m[4])}시" if m[4] else "")
    text = re.sub(r"(\d{4})-(\d\d)-(\d\d)(?: (\d\d)시)?", day, text)
    text = re.sub(r"(?<![가-힣])(어제|오늘|내일)에(?=\s)", r"\1", text)
    text = re.sub(r"(20\d\d년 \d+월 \d+일부터) (?=\d+월 \d+일까지)", r"\1 올해 ", text)
    text = text.replace(" -0.0°C", " 0.0°C")
    text = re.sub(r"(?<![가-힣])내일에는(?=\s)", "내일은", text)
    text = re.sub(r"(?<![가-힣])(어제|오늘)(?:에는|은)(?=\s)", r"\1는", text).replace("오늘는", "오늘은")
    text = re.sub(r"(?<![가-힣])어제(\([^)]*\))과(?=\s)", r"어제\1와", text)
    return _this_year(_which_year(_once(text), today), today)


def _which_year(text, today):
    """여러 해를 본 답에서는 해를 적지 않은 날짜가 어느 해인지 헷갈린다. 올해 날짜에도 해를 적는다. 지난 기간의 답이므로 오늘보다 뒤인 날짜는 지난해의 것이다."""
    if not re.search(rf"(?!{today.year})20\d\d년 \d+월 \d+일~{today.year}년", text):
        return text
    return re.sub(r"(?<!년 )(?<!~)(?<!올해 )(?<![\d(])((\d+)월 (\d+)일)(?!\s*\d*시?~)", lambda m: f"{today.year - ((int(m[2]), int(m[3])) > (today.month, today.day))}년 {m[1]}", text)


def _this_year(text, today):
    """지난해의 같은 날짜와 나란히 나온 올해 날짜에 「올해」를 붙인다. 「2025년 12월 1일~12월 27일에는 12월 1일~12월 27일보다」는 읽을 수 없다."""
    past = {d for y, d in re.findall(r"(20\d\d)년 (\d+월 \d+일)", text) if int(y) < today.year}
    return re.sub(r"(?<!년 )(?<!~)(?<!올해 )(?<![\d(])(\d+월 \d+일)(?! ?\d+(?:~\d+)?시)", lambda m: ("올해 " if m[1] in past else "") + m[0], text)


def _once(text):
    """바로 앞에서 말한 해는 시각에 되풀이하지 않는다. 「2025년 3월 … 2025년 3월 4일 10시」 → 「2025년 3월 … 3월 4일 10시」."""
    if re.search(r"(20\d\d)년 \d+월 \d+일~(?!\1)20\d\d년", text):  # 여러 해에 걸친 답에서는 어느 해인지 헷갈린다
        return text
    said = ""

    def one(m):
        nonlocal said
        before, year = said, m["해"]
        if year:
            said = year
            return m["날"] if year == before and m["시"] else m[0]
        if not m["앞"]:  # 해를 적지 않은 날짜는 올해다. 그 뒤로는 다시 해를 적는다
            said = ""
        return m[0]
    return re.sub(r"(?P<앞>~)?(?:(?P<해>20\d\d년) ?)?(?P<날>(?:\d+월 \d+일(?P<시> \d+(?:~\d+)?시)?)?)", lambda m: one(m) if m["해"] or m["날"] else m[0], text)


ALIAS = {"전기": "오늘 전기 얼마나 쓰고 있어?", "전력": "오늘 전기 얼마나 쓰고 있어?", "도매가격": "내일 도매가격 예측은?", "전력가격": "내일 도매가격 예측은?"}


def reply(question, data, today, now=None, home="", before=""):
    """답 하나. 내보내기 전에 질문과 대조해, 물었는데 쓰지 않은 것을 앞에 밝힌다(heed.py). before는 바로 앞에 물은 것(follow.py)."""
    one = lambda q: heed.add(words.wordy(" ".join(q.split())[:200]), _whole(q, data, today, now, home))  # noqa: E731
    return follow.reply(before, question, one, data.town) or one(question)


def _whole(question, data, today, now=None, home=""):
    """답 하나. home은 설정에서 고른 시군구이고, 지역을 말하지 않은 질문에만 쓴다(home.py). 답 전체는 「답」에, 화면이 차례로 보일 조각은 「알림 · 한줄 · 본문 · 풀이 · 출처 · 예시」에 담는다(easy.py)."""
    question, now = " ".join(question.split())[:200], now or now_kst()
    question, late = words.this_year(question, today), now.date() == today and words.coming_hour(question, now) != question
    question = words.which_fuel(words.typo(ALIAS.get(question.rstrip("?!. "), words.twice_ago(question, today))))
    if late:  # typo가 「출근할 때」를 「오늘 아침에」로 고쳐 쓴 것은 그 오늘을 내일로
        question = question.replace("오늘", "내일", 1) if "오늘" in question else words.coming_hour(question, now)
    question = words.young_month(words.other_season(question, today), today)
    question = words.past_weekend(words.past_break(words.since_new_year(words.vacation(question), today), today), today)
    question = words.this_new_year(words.new_week(words.this_break(words.year_round(words.new_day(words.year_close(question, today), today)), today), today))
    question = words.weather_soon(question, today)
    question = words.coming_day(words.today_said(words.bare_day(words.last_day(question), today), today), today)
    ask_ = lambda q: _whole(q, data, today, now)  # noqa: E731
    if home and (r := home_mod.reply(question, home, data.town, ask_)):
        return r
    if r := will_break(question, data, today) or season.reply(question, data, today) or price_week.reply(question, data, today):
        return finish(r | {"답": human(r["답"], today, True)}, question)
    if re.search(YEAR_YET, question) and re.search(r"(?:전기|전력)(?!\s*(?:요금|세|값|가격|차|생산|부족|회사))|수요", question) and re.search(r"쓸|(?:늘|줄|늘어날|줄어들|될|어떨)까|늘어날|줄어들|예상|전망|예측", question) and not re.search(NO_YEAR, question):
        old = ask_("작년 전기 사용량")  # 「올해 전기 사용량 늘까?」에 오늘 값으로 답하던 것
        if old.get("됨"):
            tell = "올해 한 해 동안 쓸 전기는 예측하지 않습니다. 날마다의 예측은 두 주 뒤까지, 달마다의 예측은 여덟 달 뒤까지입니다. 지난해 값으로 답합니다."
            return old | {"답": f"{tell} {old['답']}", "알림": tell, "예시": ["다음 주 전기 사용량 예상", "내일 전기 얼마나 쓸까?"]}
    r = _told(question, data, today, now, ask_)
    few = today.day <= 14 and re.search(r"제일|가장|젤|며칠|몇\s*(?:번|일)|평균|비중|비율|(?:어느|무슨|몇)\s*[달월]|많이|얼마나|[줄늘](?:었|어|고)", question) and re.match(rf"(?:어제|오늘|1월 \d+일|{today.year}년 1월)", r.get("답", ""))  # 며칠 가운데 「가장 추웠던 날」은 물은 것이 아니다
    if today.month == 1 and (few or not r.get("됨")) and re.search(YEAR_YET, question) and not re.search(NOT_YET, question):  # 새해 초에는 올해 자료가 며칠뿐이라 셀 것이 없다
        old = ask_(re.sub(YEAR_YET, "작년", question))
        if old.get("됨"):
            tell = "올해는 이제 막 시작해 아직 자료가 모자랍니다. 지난해로 답합니다."
            return old | {"답": f"{tell} {old['답']}", "알림": " ".join(filter(None, (tell, old.get("알림"))))}
    if today.month == 1 and r.get("됨") and re.search(YEAR_YET, question) and re.search(r"(?:작년|지난해)\s*(?:보다|대비|에?\s*비해)", question) and r["답"].startswith(f"{today.year - 1}년 12월"):  # words._than_last_year가 최근 네 주를 견준 것
        tell = "올해는 이제 막 시작해, 최근 4주를 한 해 전의 같은 요일들과 비교했습니다."
        when = r"20\d\d년 \d+월 \d+일~20\d\d년 \d+월 \d+일"
        if m := re.match(rf"({when})에는 ({when})보다 (.+)$", r.get("한줄", "")):  # 날짜 범위 둘이 큰 글씨로 나오지 않게 뒤로 옮긴다
            short, spans = f"최근 4주에는 한 해 전 같은 때보다 {m[3]}", f"{m[1]}과 {m[2]}을 비교한 값입니다."
            r = r | {"답": r["답"].replace(r["한줄"], f"{short} {spans}", 1), "한줄": short, "본문": [spans, *r["본문"]]}
        return r | {"답": f"{tell} {r['답']}", "알림": " ".join(filter(None, (tell, r.get("알림"))))}
    return r


NO_YEAR = r"요금|가격|도매|SMP|발전|태양광|원전|석탄|가스|충전|봄|여름|가을|겨울|\d\s*월|달|피크|최대|최고|까지|보다|작년|지난|주말|평일|주(?=[\s에]|$)|오늘|내일|모레|시간|우리\s*집|회사|주가|부족|맞|틀|오차"
YEAR_YET = r"(?:올해|금년|올\s*한\s*해)(?:에는|에|엔|는|은)?(?:\s*들어(?:서)?)?"
NOT_YET = r"작년|지난해|재작년|\d{4}|보다|까지|남|앞으로|예측|예상|전망|[ㄹ을를]까|오를|내릴|설|추석|공휴일|연휴|언제\s*(?:까지|부터)"


def _told(question, data, today, now, ask_):
    if r := exact(question, data.town) or around_exact(question, data) or firm_exact(question, data, today):  # 동이나 회사의 이름을 그대로 적은 질문
        return firm_news.attach(question, data, _said_once(finish(r | {"답": human(r["답"], today, True), "읽은 뜻": human(r.get("읽은 뜻", ""), today)}, question)))
    return firm_news.attach(question, data, _said_once(landmark.reply(question, data, ask_) or aside.answer(question, data, ask_, lambda q: _topic(q, data, today, now), today)))


def _said_once(r):
    """「…답에 넣지 못했습니다. 나머지만 답합니다.」가 두 번 이어지면 하나로 묶는다. 앞말과 뒷말을 따로 떼어 냈을 때 그렇게 된다."""
    r = _old_names(r)
    one = lambda t: re.sub(r"(?<=」)[은는] 답에 넣지 못했습니다\. 나머지만 답합니다\. (?=「[^.]*답에 넣지 못했습니다)", ", ", re.sub(r"(?<![\d.])-(0(?:\.0+)?)(?=°C|%)", r"\1", t))  # noqa: E731 — 「-0.0°C」는 0.0°C로
    return r | {k: one(r[k]) for k in ("답", "알림") if isinstance(r.get(k), str)}


def _old_names(x):
    """2026년 7월에 합쳐진 전남광주는 자료마다 이름이 다르다. 시와 군, 구는 사람들이 부르는 대로 「광주 북구」 「전남 여수시」로 맞춘다."""
    if isinstance(x, str):
        return re.sub(r"전남광주 (?!시군구)(?=([가-힣]+?[시군구]))", lambda m: "광주 " if m[1] in GWANGJU else "전남 ", x)
    return {k: _old_names(v) for k, v in x.items()} if isinstance(x, dict) else [_old_names(v) for v in x] if isinstance(x, list) else x


def _topic(question, data, today, now):
    if r := zones.reply(question, data):
        return finish(r, question)
    if r := record.reply(question, data):
        return finish(r, question)
    if r := firm_ahead.reply(question, data) or firm_news.reply(question, data):
        return finish(r, question)
    if r := lines_ahead.reply(question, data, today) or together.reply(question, data):
        return finish(r, question)
    r = whatif_reply(question, data, today) or months_reply(question, data, today) or years_reply(question, data, today) or hours_reply(question, data, today) or versus_reply(question, data, today) or by_day_reply(question, data, today) or topic_reply(question, data, today, now, lambda q: _reply(q, data, today, now))
    r = r if r is None or "한줄" in r else named(r, question)
    if r is None or "한줄" in r:
        r = r or _reply(question, data, today, now)
        if not r["됨"] and (firm := firm_ahead.reply(question, data, last=True)):
            return finish(firm, question)
        return r
    return finish(r | {"답": human(r["답"], today, True), "읽은 뜻": human(r.get("읽은 뜻", ""), today)}, question)


def _reply(question, data, today, now):
    r = live_reply(question, data.live, now)
    if not r:
        attach(question, data)  # 옛 발전원 자료는 물을 때만 받는다
    r = r or margin_reply(question, data, today, now) or ever_reply(question, data, today) or talk_reply(question, data, today) or fuel_hours_reply(question, data, today) or fuel_reply(question, data, today) or homes_ahead_reply(question, data) or side_rank(question, data.money) or named(match_reply(question, data.town), question) or town_reply(question, data.town) or money_reply(question, data.money, today, data.town)
    if r:
        return finish(r | {"답": human(r["답"], today, True), "읽은 뜻": human(r.get("읽은 뜻", ""), today)}, question)
    r, kinds = _power(question, data, today)
    r = finish(r, question, kinds, data.demand)
    return r | {"풀이": [human(x, today) for x in r["풀이"]]} if r["됨"] else r


def rest_of_week(question, steps, data, today):
    """「이번 주 전기 피크 언제야」. 지난 며칠의 최대만 말하면 남은 날에 더 쓸지 알 수 없으므로, 일요일까지의 예측을 잇는다. 아니면 빈 문자열."""
    left = 6 - today.weekday()
    if not left or len(steps) > 2 or steps[0]["종류"] != "요약" or steps[0]["끝"] != today or not re.search(r"(?:이번\s*주|금주)(?!\s*말|\s*[월화수목금토일]요일)", question):
        return ""
    if not re.search(r"피크|최대|가장|제일", question) or re.search(r"[썼왔았었였]|(?<![가-힣])쓴|지금까지|적게|최소|보다|비교", question) or not len(data.week):
        return ""
    f = coming_days(data, today + timedelta(days=1), today + timedelta(days=left))[0]
    if not f:
        return ""
    top, past = max(f["날마다"], key=lambda r: r["최대"]), _slice(data.demand, steps[0]["시작"], today).max()
    more = " 지금까지의 최대는 넘지 않을 것으로 봅니다." if top["위"] < past else ""
    end = f["날마다"][-1]["날"]
    span = "이번 주 남은 날에는" if end[:10] == str(today + timedelta(days=left)) else f"{end}까지의 예측으로는"
    return f" {span} {top['날']} {top['가장 많이 쓸 시각']}시에 약 {top['최대']:,}MW로 가장 많이 쓸 것으로 예측합니다. 대개 {top['아래']:,}MW~{top['위']:,}MW 사이에 듭니다.{more}"


def short_of(plan, steps):
    """「다음 주 피크 언제야」. 예측이 그 가운데 하루까지만 나와 있으면 그 말을 먼저 한다. 아니면 빈 문자열."""
    if len(steps) != 1 or steps[0]["종류"] != "며칠예측" or steps[0]["시작"] != steps[0]["끝"]:
        return ""
    st = plan["분석"][0]
    return "" if st["시작"] == st["끝"] else f"예측은 {steps[0]['끝']}까지만 나와 있어 그날만 답합니다. "


def waiting(plan, data, today):
    """오늘의 실제 수요를 물었는데 아직 한 시간도 안 들어왔으면(자정 직후) 그 말. 아니면 빈 문자열."""
    s = data.demand.dropna()
    if not any(st["종류"] in ("요약", "비교", "이상") and st["시작"] == str(today) for st in plan["분석"]) or s.empty or s.index[-1].date() >= today:
        return ""
    return f"오늘 자료는 아직 들어오지 않았습니다. 가장 최근 값은 {s.index[-1]:%Y-%m-%d %H}시의 {s.iloc[-1]:,.0f}MW입니다. "


COMING = r"[쓸쌀질를릴높낮많적클]을?까(?:요)?\s*\??$|(?:오르|내리|비싸지|싸지|늘|줄)(?:려나|겠지)\S*\s*\??$|[쓸질를릴높낮많적클]\s*(?:것|거)\s*같\S*\s*\??$"


def coming_month(q, steps, today):
    """「1월에 도매가격 오를까」. 그 달의 앞날은 예측하지 않으므로, 답하는 값이 지난 그 달의 것임을 먼저 말한다."""
    m = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월", q)
    ends = [pd.Timestamp(st["끝"]) for st in steps if st["종류"] in ("요약", "가격", "비교")]
    if not m or not re.search(COMING, q) or re.search(r"[썼왔았었였겼쳤렸웠했]|작년|지난|저번|20\d\d|\d\s*일", q) or not ends or max(ends) >= pd.Timestamp(today) or max(ends).month != int(m[1]):
        return ""
    return f"그때를 미리 예측한 값은 없습니다. 예측은 전력수요가 날마다 두 주 뒤까지와 달마다 여덟 달 뒤까지, 도매가격이 엿새 뒤까지입니다. 가장 최근의 {m[1]}월 값으로 답합니다. "


def early(steps, today):
    """1월에 「올해랑 작년 비교」를 물으면 며칠을 지난해 전체가 아니라 지난해의 같은 때와 비교한다. steps를 그 자리에서 고친다."""
    new, old = str(date(today.year, 1, 1)), (str(date(today.year - 1, 1, 1)), str(date(today.year - 1, 12, 31)))
    if today.month > 1:
        return
    for st in steps:
        for a, b in ((("시작", "끝"), ("비교_시작", "비교_끝")), (("비교_시작", "비교_끝"), ("시작", "끝"))):
            if st.get(a[0]) and st.get(b[0]) and str(st[a[0]]) == new and (str(st[b[0]]), str(st[b[1]])) == old:
                end = min(date.fromisoformat(str(st[a[1]])), today)
                then = (words.year_ago(today),) * 2 if end == date(today.year, 1, 1) else (date(today.year - 1, 1, 1), date(today.year - 1, 1, end.day))
                st[b[0]], st[b[1]], st[a[1]] = str(then[0]), str(then[1]), str(end)


def _power(question, data, today):
    """전력 질문의 (답, 쓴 분석들)."""
    plan = RulePlanner().plan(question, data, today)
    if not plan["답할_수_있음"]:
        return {"됨": False, "답": plan["못_하는_이유"]}, []
    early(plan["분석"], today)
    steps, notes = check(plan, data)
    wait = waiting(plan, data, today)
    if not steps:
        return {"됨": False, "답": human(wait.strip() or no_data(plan, data), today, bool(wait))}, []
    asked, question = question, words.spell(question)
    week = "" if today.weekday() or not re.search(r"(?:이번\s*주|금주)(?!\s*말|\s*[월화수목금토일]요일)", asked) or not any(st["시작"] == st["끝"] == today and st.get("비교_시작") == today - timedelta(days=7) for st in steps) else "이번 주는 오늘 시작해서 지난주 월요일과 비교해 답합니다. "
    sections = run(question, steps, data)
    read = []
    for st in steps:
        s = f"{st['종류']} {st['시작']}" + (f"~{st['끝']}" if st["끝"] != st["시작"] else "")
        read.append(s + (f", {st['비교_시작']}~{st['비교_끝']}" if st["비교_시작"] else ""))
    # 오늘을 물으면 요약과 예측이 함께 나온다. 예측 그래프에 실제 값도 있으므로 하나만 그린다
    drawn = sections[1:] if [st["종류"] for st in steps] == ["요약", "예측"] and sections[1][1] else sections
    charts = [c | {"제목": human(c["제목"], today), "값": [v | {"이름": human(v["이름"], today)} for v in c["값"]]} for c in (chart(st, f, data) for st, f, _ in drawn) if c]
    return {"됨": any(f for _, f, _ in sections), "답": human(week + coming_month(question, steps, today) + lead(plan.get("뺀_말")) + wait + plan.get("앞말", "") + short_of(plan, steps) + template(question, sections) + rest_of_week(asked, steps, data, today), today, True), "읽은 뜻": human(" · ".join(read), today),
            "메모": notes, "줄": [x for _, _, lines in sections for x in lines + [""]], "그래프": charts}, [st["종류"] for st in steps]


DATA = None


def start(text, nation="", market="", places=""):
    """화면이 받은 pack.json · nation.json · market.json · places.json 글자를 읽어 둔다. 못 받은 것은 빈 글자. 자료 범위 글을 돌려준다."""
    global DATA
    DATA = data_mod.load(json.loads(text) if text else None)
    DATA.money = {k: json.loads(v) for k, v in (("nation", nation), ("market", market)) if v}
    DATA.town = Town(json.loads(places)) if places else None
    DATA.live = Files()
    return DATA.coverage_text()


def ask(question, home="", before=""):
    """답. 지금 값(live.py)이 더 필요하면 답 대신 {"받을 것": 경로}를 내고, 화면이 give로 넣은 뒤 again으로 다시 묻는다."""
    DATA.live.renew()
    return again(question, home, before)


def give(path, text):
    DATA.live.put(path, text)


def again(question, home="", before=""):
    try:
        return json.dumps(reply(question, DATA, now_kst().date(), home=home, before=before), ensure_ascii=False)
    except Missing as need:
        return json.dumps({"받을 것": need.args[0], "함께": list(need.args[1:])}, ensure_ascii=False)
