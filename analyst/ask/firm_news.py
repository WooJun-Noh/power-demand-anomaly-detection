"""「삼성전자 뉴스 있어?」 「현대차 공시 알려줘」에 최근 기사의 제목과 공시로 답하고, 한 회사의 주가나 실적을 물은 답 아래에도 붙인다.

값은 part5_money/articles.py가 낸 ask/firm_news.json이고, 물을 때 받는다(live.Missing). 제목과 언론사, 날짜, 원문 주소만 있다.
기사와 주가가 같은 때에 움직였어도 그 기사가 까닭이라고 말하지 않는다.
"""

import re

from .facts import josa, month_day, named
from .money import _no

SHEET = "ask/firm_news.json"
ASKS = ["삼성전자 뉴스 알려줘", "현대차 공시 있어?", "SK하이닉스 주가 어때?"]
NEWS = r"뉴스|기사|소식|보도|무슨\s*일|이슈|호재|악재"
FILED = r"공시(?!\s*지가|\s*가격)"
WHY = r"(?<![가-힣])왜(?=\s|이)|이유|까닭"
PRICE = r"주식시세정보|전자공시"  # 이 자료로 답한 것이면 회사를 물은 것이다
DART = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo="


def of(name, s):
    """그 회사의 {"회사", "기사": [[날, 언론사, 제목, 주소]], "공시": [[날, 이름, 주소]]}. 우선주는 본래 회사의 것."""
    n = name if name in s["기사"] or name in s["공시"] else re.sub(r"\d?우[A-C]?$", "", name)
    return {"회사": n, "기사": s["기사"].get(n, []), "공시": [[d, t, DART + no] for d, t, no in s["공시"].get(n, [])]} | ({"일": done} if (done := s.get("일", {}).get(n)) else {})


def told(done):
    """「수주 3건, 소송과 제재 1건」. part5_money/happened.py가 센 것."""
    return ", ".join(f"{k} {n}건" for k, n in done.items())


def firms(question, data):
    from .facts import STOCKS
    stocks = data.live.get(STOCKS)
    return named(question, stocks["종목"]) if stocks else []


def reply(question, data):
    """회사의 기사나 공시를 물었으면 답, 아니면 None."""
    filed = re.search(FILED, question)
    if data.live is None or not (filed or re.search(NEWS, question)):
        return None
    names = firms(question, data)
    if not names:
        return None
    s = data.live.get(SHEET)
    if not s:
        return None
    got, front = of(names[0], s), f"한 번에 한 회사씩 답합니다. {names[0]}의 것입니다. " if len(names) > 1 else ""
    name, a, b = names[0], got["기사"], got["공시"]
    if not a and not b:
        return _no(f"최근 30일 사이 {josa(name, '을', '를')} 다룬 기사와 공시를 찾지 못했습니다. 모든 언론사의 기사를 모으는 것은 아니라서, 없었다는 뜻은 아닙니다.") | {"예시": ASKS}
    both = [w for w in (f"기사 {len(a)}개" if a else "", f"공시 {len(b)}건" if b else "") if w]
    text = f"{name}의 최근 {josa(both[0], '과', '와') + ' ' + both[1] if len(both) > 1 else both[0]}입니다. "
    if filed and not b:
        text += "최근 30일 사이의 공시는 찾지 못했습니다. "
    elif not a:
        text += "최근 30일 사이의 기사는 찾지 못했습니다. "
    new = (b[0][0], f"공시 「{b[0][1]}」") if filed and b or not a else (a[0][0], f"{a[0][1]}의 「{a[0][2]}」")
    text += f"가장 새 것은 {month_day(new[0])} {new[1]}입니다. "
    if got.get("일") and not filed:
        text += f"이 기간의 기사에서 찾은 일은 {told(got['일'])}입니다. AI가 제목만 읽고 나누고 세어서 틀릴 수 있습니다. "
    if re.search(r"호재|악재", question):
        text += "좋은 소식인지 나쁜 소식인지는 가르지 않습니다. "
    return {"됨": True, "답": front + text + "제목을 누르면 원문이 열립니다.", "읽은 뜻": f"{name}의 최근 기사와 공시", "메모": [f"출처: {s['출처']}"], "줄": [], "그래프": [], "예시": [f"{name} 주가 어때?", *[x for x in ASKS if name not in x][:2]], "소식": got | ({"먼저": "공시"} if filed else {})}


def attach(question, data, r):
    """한 회사의 주가나 실적을 물은 답에 최근 기사와 공시를 붙인다. 못 받아도 답은 그대로 나간다."""
    if data.live is None or not r or not r.get("됨") or "소식" in r or not re.search(PRICE, r.get("출처") or ""):
        return r
    names = firms(question, data)
    if len(names) != 1:
        return r
    s = data.live.get(SHEET)
    got = of(names[0], s) if s else None
    if got:  # 묻지 않은 것이라 새것 몇 개만. 다 보려면 「뉴스」를 물으면 된다
        got = got | {"기사": got["기사"][:3], "공시": got["공시"][:2]} | ({"있었던 일": told(got["일"])} if got.get("일") else {})
    return r | {"소식": got} if got and (got["기사"] or got["공시"]) else r
