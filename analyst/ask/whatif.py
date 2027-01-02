"""「만약에」. 「송도 대신 부평에 살면?」 「금리가 1%p 오르면?」 「전세 대신 사면 한 달에 얼마 더 내?」 「30년 말고 20년 동안 갚으면?」처럼 조건 하나를 바꿔 묻는 말에 두 쪽을 나란히 답한다.

값은 「만약에」 화면(site/whatif.html)과 같은 ask/whatif.json(analyst/whatif.py가 만듦)에서만 가져오고, 두지 않은 조건을 채우는 규칙도 화면(site/whatif.js의 side · both)과 같다. 그래서 답과 화면의 숫자가 같다.
답에는 그 조건 그대로 화면을 여는 글(「만약에」 칸)을 붙인다. 화면은 이것을 주소의 # 뒤에 두어 서버로 보내지 않는다.
집값과 금리가 어떻게 될지는 말하지 않는다. 바뀌었다고 치고 다달이 내는 돈만 셈한다.
"""

import re

from . import loan, rates
from .living import choose, nicknamed, spot
from .money import HERE, HERE_NOTE, _bar, _no, _table, renamed
from .rates import WAIT, pc
from .town import eun

SHEET = "ask/whatif.json"
CREDIT = "국토교통부 실거래가, 한국은행 경제통계시스템(ECOS)"
LIFE = "국토교통부 실거래가, 한국은행 경제통계시스템(ECOS), 행정안전부, 소상공인시장진흥공단, 에어코리아"
ASKS = ["송도 대신 부평에 살면?", "금리가 1%p 오르면?", "송도에서 전세 대신 집을 사면?", "3억 빌리면 30년 말고 20년 동안 갚으면?"]
NOT = r"예금|적금|저축|주가|주식|코스피|코스닥|환율|물가|경제|전기|날씨|비\s*오|미세먼지|카페|가게|창업|차리|도서관|양도세|취득세|종부세|보유세|상속|증여|청약|갈아타"
INSTEAD = r"\s*(?:대신(?:에)?|말고|보다(?=[^?]*면))\s+"
LIVE = r"(?:살면|살\s*때|살고|산다면|살게\s*되면|이사\s*(?:가|오|하|간|온|한|갈|올|할)\S*|이사\S*|옮기\S*|(?:집|아파트)\S*\s*(?:을|를)?\s*(?:사면|산다면|구하면|얻으면)|사면|산다면)"
PRICE = {"사기": "집값", "전세": "전세금", "월세": "보증금"}
COL = {("사기", "큰"): "매매 84", ("사기", "작은"): "매매 59", ("전세", "큰"): "전세 84", ("전세", "작은"): "전세 59", ("월세", "큰"): "보증금 큰", ("월세", "작은"): "보증금 작은"}
BASE = {"동네": None, "방법": "사기", "크기": "큰", "값": None, "월세": None, "내돈": None, "금리": None, "기간": 30, "갚기": "같은 돈"}
HOW = {"사기": "사는", "전세": "전세로 사는", "월세": "월세로 사는"}


def won(v):
    return rates.won(v) if v else "0원"


def _man(v):
    return round(v / 1e4) * 1e4


def _tail(w):
    """마지막 글자의 받침 번호. 숫자와 기호로 끝나면 읽는 소리로."""
    n = ord(w[-1]) - 0xAC00
    return n % 28 if 0 <= n < 11172 else {"1": 8, "7": 8, "8": 8, "3": 16, "6": 1, "0": 21}.get(w[-1], 0)


def _ro(w):
    return w + ("로" if _tail(w) in (0, 8) else "으로")


def _ga(w):
    return w + ("이" if _tail(w) else "가")


def _kind(way):
    return "주택담보대출" if way == "사기" else "전세자금대출"


def _plain(name):
    """「경기 성남시 분당구」를 거래 자료의 이름 「경기 성남 분당구」로."""
    return re.sub(r"(?<=[가-힣])시 (?=[가-힣]+구(?:\s|$))", " ", name)


class Sheet:
    def __init__(self, d):
        self.d, self.by = d, {r[0]: r for r in d["곳"]}
        self.near = {_plain(k): k for k in self.by}
        self.at = {k: i + 2 for i, k in enumerate(d["칸"])}

    def cell(self, place, k):
        r = self.by.get(place)
        return r[self.at[k]] if r else None


def month(s):
    """한 달에 내는 돈. site/sum.js의 month와 같은 셈(tests/test_whatif.py가 견준다)."""
    v, n = max(0, s["값"] - s["내돈"]), s["기간"] * 12
    first = v * s["금리"] / 1200
    back, last, whole = 0, first, first * n
    if s["방법"] == "사기" and s["갚기"] != "이자만" and v:
        if s["갚기"] == "원금":
            back, whole = v / n, first * (n + 1) / 2
            last = back * (1 + s["금리"] / 1200)
        else:
            last = loan.each_month(v, s["금리"], n)
            back, whole = last - first, last * n - v
    rent = s["월세"] if s["방법"] == "월세" else 0
    return {"빌림": v, "남음": max(0, s["내돈"] - s["값"]), "이자": first, "원금": back, "월세": rent, "모두": first + back + rent, "끝": last + rent, "이자 모두": whole}


def fill(sheet, a, d):
    """지금(a)과 만약에(a와 다른 것 d)의 빈 조건을 채운 두 쪽. 값을 모르면 「셈」이 없다."""
    out = []
    for n, s in enumerate(({**BASE, **a}, {**BASE, **a, **d})):
        if n and any(s[k] != out[0][k] for k in ("동네", "방법", "크기")):
            s |= {k: None for k in ("값", "월세") if k not in d}
        if n and _kind(s["방법"]) != _kind(out[0]["방법"]) and "금리" not in d:
            s["금리"] = None
        v, r = sheet.cell(s["동네"], COL[s["방법"], s["크기"]]), sheet.cell(s["동네"], "월세 큰" if s["크기"] == "큰" else "월세 작은")
        s["값"] = s["값"] if s["값"] is not None else v and v * 1e4
        s["월세"] = s["월세"] if s["월세"] is not None else r and r * 1e4
        s["금리"] = sheet.d["금리"][_kind(s["방법"])] if s["금리"] is None else s["금리"]
        out.append(s)
    lead = next((s for w in ("사기", "전세", "월세") for s in out if s["방법"] == w and s["값"] is not None), None)
    half = 0 if not lead else max(s["값"] or 0 for s in out) if lead["방법"] == "월세" else _man(lead["값"] / 2)
    for s in out:
        s["절반"] = s["내돈"] is None
        if s["절반"]:
            s["내돈"] = half
        if s["값"] is not None and (s["방법"] != "월세" or s["월세"] is not None):
            s["셈"] = month(s)
    return out, lead


def link(a, d=None):
    """화면을 그 조건으로 여는 글. 돈은 만 원."""
    text = lambda k, v: f"{v / 1e4:.10g}" if k in ("값", "월세", "내돈", "빌림", "소득") else f"{v:.10g}" if isinstance(v, (int, float)) else v  # noqa: E731
    return "&".join(f"{side}.{k}={text(k, v)}" for side, s in (("지금", a), ("만약에", d or {})) for k, v in s.items() if v is not None)


def place(text, data, sheet):
    """글이 말한 한 곳의 이름(whatif.json의 것). 없거나 여럿이면 None."""
    nation = (data.money or {}).get("nation") or {}
    said, _ = renamed(re.sub(rf"{loan.MONEY.pattern}|{loan.HOME}|신도시", " ", text), nation)
    bare = said.strip().rstrip("에")
    for ask in (said, nicknamed(said, nation)[0], *([f"{bare}구", f"{bare}동"] if re.fullmatch(r"[가-힣]{2,3}", bare) else [])):  # 「강남」 「분당」은 이름만으로는 구인지 역인지 모르지만, 살 곳을 말한 자리에서는 구다
        got, _ = data.town.find(ask)
        if not got or isinstance(got, str) or len(got) != 1:
            continue
        c, _ = choose(data.town, got[0])
        if c:
            name = " ".join(x for x in spot(data.town, *c) if x and x != "세종시")
            return sheet.near.get(_plain(name))
    return None


def short(sheet, a, b=None):
    """「송도동」. 두 곳의 끝 이름이 같으면(부산 중구와 인천 중구) 앞까지 적는다."""
    f = lambda p: p.split()[-1]  # noqa: E731
    return (f(a) if not b or f(a) != f(b) or a == b else a)


def km(v):
    return "30km 넘게" if v >= 30 else f"{max(10, round(v * 100) * 10)}m" if v < 1 else f"{v:.1f}km"


def life(sheet, a, b):
    """두 곳의 생활 여건에서 가장 크게 다른 것 한 문장. (글, 표의 줄들)."""
    p, q = short(sheet, a, b), short(sheet, b, a)
    at = lambda k: (sheet.cell(a, k), sheet.cell(b, k))  # noqa: E731
    far = [(abs(x - y), f"{_ga(k)} {km(abs(x - y))} 더 {'가깝' if y < x else '멀'}") for k in ("지하철역", "초등학교", "소아과", "응급실") for x, y in [at(k)] if None not in (x, y) and abs(x - y) >= .3 and max(x, y) >= 1.4 * min(x, y) and max(x, y) < 30]
    more = [(max(x, y) / min(x, y), f"주민 수에 비해 {_ga(k)} {'많' if y > x else '적'}") for k in ("음식점", "카페", "학원", "병원과 의원") for x, y in [at(k)] if x and y and max(x, y) >= 1.3 * min(x, y)]
    x, y = at("아이와 청소년")
    says = [max(v)[1] for v in (far, more) if v] + ([f"19세까지의 비율이 {abs(x - y):.1f}%p {'높' if y > x else '낮'}"] if abs(x - y) >= 3 else [])
    end = lambda w: w[:-1] + ("멉니다" if w[-1] == "멀" else w[-1] + "습니다")  # noqa: E731
    text = f"{eun(q)} {p}보다 {', '.join([w + '고' for w in says[:-1]] + [end(says[-1])])}. " if says else ""
    show = {"아이와 청소년": "{:.1f}%", "20~30대": "{:.1f}%", "60세 이상": "{:.1f}%", "음식점": "{:.1f}곳", "카페": "{:.1f}곳", "병원과 의원": "{:.1f}곳", "학원": "{:.1f}곳", "공원": "{:.1f}곳", "미세먼지": "{}일"}
    name = {"아이와 청소년": "19세까지", "공원": "공원(만 명마다)", "미세먼지": "초미세먼지 나쁨(한 해)"} | {k: f"{k}(천 명마다)" for k in ("음식점", "카페", "병원과 의원", "학원")}
    rows = [(k, *("-" if v is None else km(v) for v in at(k))) for k in ("지하철역", "초등학교", "소아과", "응급실")] + [(name.get(k, k), *("-" if v is None else f.format(v) for v in at(k))) for k, f in show.items()]
    return text, rows


def _answer(text, read, table, chart, lnk, q, credit=CREDIT):
    return rates.out(text, read, table, chart, [a for a in ASKS if a != q][:3]) | {"메모": [f"출처: {credit}"], "만약에": lnk}


def _diff(a, b, first="한 달에"):
    d = _man(b["셈"]["모두"]) - _man(a["셈"]["모두"])
    return f"{first} {won(abs(d))} {'더' if d > 0 else '덜'} 냅니다" if d else f"{first} 내는 돈은 같습니다"


def _parts(s):
    m = s["셈"]
    return ", ".join(f"{k} {won(_man(m[k]))}" for k in ("월세", "이자", "원금") if m[k] >= 5000) or "빌리는 돈 없음"


def _rows(a, b):
    return [("한 달에", *(won(_man(s["셈"]["모두"])) for s in (a, b))), ("그 가운데", *(_parts(s) for s in (a, b))),
            ("집값이나 보증금", *(won(_man(s["값"])) for s in (a, b))), ("내 돈", *(won(_man(s["내돈"])) for s in (a, b))),
            ("빌리는 돈", *(won(_man(s["셈"]["빌림"])) if s["셈"]["빌림"] else "없음" for s in (a, b))), ("금리", *(pc(s["금리"]) for s in (a, b)))]


def _chart(names, a, b, title="한 달에 내는 돈"):
    return [_bar(title, "만 원", [(n, round(s["셈"]["모두"] / 1e4)) for n, s in zip(names, (a, b))])]


def _given(sheet, ss, lead, a):
    """무엇을 무엇으로 두었는지. 말한 것은 되풀이하지 않는다."""
    out = []
    if "내돈" not in a and ss[0]["절반"] and lead and lead["방법"] != "월세" and a.get("동네"):
        whose = f"{short(sheet, lead['동네'])} " if ss[0]["동네"] != ss[1]["동네"] else ""
        out.append(f"내 돈은 {whose}{PRICE[lead['방법']]}의 절반인 {won(ss[0]['내돈'])}으로 두고, 나머지를 빌린다고 봤습니다.")
    kinds = list(dict.fromkeys(_kind(s["방법"]) for s in ss if s["셈"]["빌림"]))
    if kinds and "금리" not in a:
        out.append(f"금리는 {sheet.d['때']['금리']} 은행 평균({', '.join(f'{k} {pc(sheet.d['금리'][k])}' for k in kinds)})입니다.")
    if any(s["방법"] == "사기" and s["셈"]["빌림"] for s in ss):
        way = "원금과 이자를 합쳐 다달이 같은 돈을 갚는 것으로 계산했습니다."
        out.append(way if ss[0]["기간"] != ss[1]["기간"] else f"{ss[0]['기간']}년 동안 {way}")
    if any(s["방법"] != "사기" and s["셈"]["빌림"] for s in ss):
        out.append("전세금과 보증금을 빌리면 이자만 내는 것으로 봤습니다.")
    return " ".join(out) + " "


END = "세금과 중개 보수, 관리비는 넣지 않았고, 사거나 빌리라는 권유가 아닙니다. "


def _known(q, data, sheet):
    """질문에 적힌 지금 조건: 돈 · 기간 · 금리 · 곳."""
    a, had = {}, loan.roles(q)
    if "집값" in had:
        a["값"] = had["집값"]
    if "내돈" in had:
        a["내돈"] = had["내돈"]
    if "빌림" in had:
        a["빌림"] = had["빌림"]
    if at := place(re.sub(r"대신|말고|\d+\s*년|금리|전세|월세|매매", " ", q), data, sheet):
        a["동네"] = at
    return a


def _money(sheet, a, way="사기"):
    """빌리는 돈을 내 돈으로 바꾼다. 집값도 곳도 없으면 집값을 빌리는 돈의 두 배로 둔다(다달이 내는 돈에는 영향이 없다)."""
    a = dict(a)
    v = a.pop("빌림", None)
    if v is not None:
        have = a.get("값") or (sheet.cell(a.get("동네"), COL[way, "큰"]) or 0) * 1e4
        if have < v:
            have = a["값"] = 2 * v
        a["내돈"] = have - v
    return a


def moved(q, data, sheet):
    """곳을 바꾸는 말."""
    m = re.search(rf"^(?:만약에?|혹시)?\s*(?P<a>.+?)(?:{INSTEAD}|에서\s+)(?P<b>.+?)\s*(?:에서|에|으로|로)?\s*(?:{LIVE})", q)
    if not m or re.search(r"(?:몇\s*(?:분|시간)|얼마나\s*걸|인구|사람|몇\s*명)", q):
        return None
    a, b = (place(re.sub(r"전세|월세|매매|\d+\s*년", " ", m[k]), data, sheet) for k in "ab")
    if not a or not b or a == b:
        return None
    way = "전세" if "전세" in q and "월세" not in q else "월세" if "월세" in q and "전세" not in q else "사기"
    p, r = short(sheet, a, b), short(sheet, b, a)
    base = {"동네": a} | ({"방법": way} if way != "사기" else {}) | ({"크기": "작은"} if way == "월세" else {})
    known = {k: v for k, v in _known(re.sub(r"[^\d억천백만원년%.\s가-힣]", " ", q), data, sheet).items() if k in ("내돈",)}
    base |= known
    ss, lead = fill(sheet, base, {"동네": b})
    talk, rows = life(sheet, a, b)
    ways = {}
    for w in ("사기", "전세", "월세"):
        x, y = fill(sheet, {"동네": a, "방법": w, "크기": "작은" if w == "월세" else "큰"} | known, {"동네": b})[0]
        if "셈" in x and "셈" in y:
            ways[w] = x, y
    home = {"사기": "84㎡ 안팎 아파트를 살", "전세": "84㎡ 안팎 아파트에 전세로 살", "월세": "40㎡ 이하 오피스텔이나 빌라에 월세로 살"}
    if "셈" not in ss[0] or "셈" not in ss[1]:
        if not ways and not talk:
            return None
        lack = " ".join(eun(n) for n, s in zip((p, r), ss) if "셈" not in s).replace("은 ", "과 ").replace("는 ", "와 ")
        other = next(iter(ways.items()), None)
        text = f"{p} 대신 {r}에 살면 어떤지 나란히 봤습니다. " + (f"{home[other[0]]} 때 {_diff(*other[1])}. " if other else "") + talk + f"{lack} 거래가 적거나 아직 모으지 못한 곳이라 {PRICE[way]} 자료가 없습니다. "
        return _answer(text, f"{p} 대신 {r}에 살 때", _table(["항목", p, r], rows), [], link(base, {"동네": b}), q, LIFE)
    x, y = ss
    gap = _man(y["값"]) - _man(x["값"])
    size = {"사기": "84㎡ 안팎 아파트의 중간값", "전세": "84㎡ 안팎 아파트의 전세 중간값", "월세": "40㎡ 이하 오피스텔과 빌라의 월세 중간값"}[way]
    cost = f"{size}은 {p} {won(_man(x['월세'] if way == '월세' else x['값']))}, {r} {won(_man(y['월세'] if way == '월세' else y['값']))}입니다. "
    pays = f"{p} 대신 {r}에서 {home[way]}면 {_diff(x, y)}. 한 달에 {p}은 {won(_man(x['셈']['모두']))}, {r}은 {won(_man(y['셈']['모두']))}입니다. ".replace("아파트를 살면", "아파트를 사면").replace(f"{p}은", eun(p)).replace(f"{r}은", eun(r))
    if way != "월세" and (own := [n for n, s in zip((p, r), ss) if not s["셈"]["빌림"]]):
        pays += f"{eun(own[0])} {PRICE[way]}보다 내 돈이 많아 빌리지 않아도 됩니다. "
    front = f"{p} 대신 {r}에 살면 {PRICE[way]}이 {won(abs(gap))} {'더 듭니다' if gap > 0 else '덜 듭니다'}. " if gap and re.search(r"집값|아파트\s*값|매매가|전세\s*값|전세금|보증금", q) else ""
    rest = [f"{'전세로' if w == '전세' else '월세로' if w == '월세' else '사서'} 살면{'' if w == '월세' or known else f'({PRICE[w]}의 절반이 내 돈일 때)'} {_diff(*v)}" for w, v in ways.items() if w != way]
    text = front + pays + cost + talk + (f"{_glue(rest)}. " if rest else "") + _given(sheet, ss, lead, base) + END
    more = [(f"{ {'사기': '매매', '전세': '전세', '월세': '월세(40㎡ 이하)'}[w]}, 한 달에", *(won(_man(s['셈']['모두'])) for s in v)) for w, v in ways.items()]
    return _answer(text, f"{p} 대신 {r}에 살 때 한 달에 내는 돈과 생활 여건", _table(["항목", p, r], more + rows), _chart((p, r), x, y), link(base, {"동네": b}), q, LIFE)


def _glue(ws):
    """「전세로 살면 … 덜 내고, 월세로 살면 … 덜 냅니다」."""
    return ", ".join([re.sub(r"냅니다$", "내고", re.sub(r"같습니다$", "같고", w)) for w in ws[:-1]] + ws[-1:])


def rated(q, data, sheet):
    """금리가 바뀌는 말. 곳이나 집값, 빌린 돈이 있으면 그것으로, 없으면 1억 원으로(loan.change)."""
    span = re.search(r"금리\S*\s*(?:가|를|이)?\s*(?:연\s*)?(\d{1,2}(?:\.\d+)?)\s*(?:%|퍼센트|프로|퍼)?\s*(?:에서|대신|말고)\s*(\d{1,2}(?:\.\d+)?)\s*(?:%|퍼센트|프로|퍼)", q)
    m = span or re.search(rf"(?:대출\s*)?{loan.CHANGE}", q)
    if not m or not span and not re.search(r"면|때", m[0]):
        return None
    lease = "전세" in q
    lone = re.fullmatch(rf"(?:만약에?|혹시)?\s*(?:대출\s*|은행\s*|주담대\s*)?{re.escape(m[0])}\s*(?:어떻게\s*(?:돼|되|될까|되나)\S*|얼마\S*|어때\S*)?\s*[?.!]*", q)
    a = _known(q[:m.start()] + " " + q[m.end():], data, sheet)
    if not span and not a.get("동네") and "값" not in a:
        r = loan.change(re.sub(r"\s*(?:어떻게\S*(?:\s*\S+)?|얼마\S*|어때\S*)?\s*[?.!]*$", "", q) + " 한 달에 얼마 더 내?" if lone or re.fullmatch(r"\s*[?.!]*", q[m.end():]) else q, data)
        if not r or not r["됨"]:
            return r
        step = _step(m)
        now, v = sheet.d["금리"]["전세자금대출" if lease else "주택담보대출"], a.get("빌림") or 1e8
        return r | {"만약에": link(({"방법": "전세"} if lease else {}) | {"값": 2 * v, "빌림": v} | ({} if lease else {"기간": loan.years(q)}), {"금리": max(0, round(now + step, 2))})}
    if not lone and not re.search(r"얼마|몇|덜|더|줄|늘|부담|이자|갚|어떻게|면\s*[?.!]*$|때\s*[?.!]*$", q[m.start():]):
        return None
    way = {"방법": "전세"} if lease else {}
    if lease and "빌림" in a and not re.search(loan.LEND, q):  # 「5억 전세 사는데」의 5억은 전세금이다
        a["값"] = a.pop("빌림")
    if not a.get("동네") and "값" not in a and "빌림" not in a:
        a["빌림"] = 1e8
    told = "값" in a
    a = _money(sheet, a, "전세" if lease else "사기") | way | ({"기간": loan.years(q)} if re.search(r"\d\s*년", q) else {})
    now = float(span[1]) if span else sheet.d["금리"][_kind(way.get("방법", "사기"))]
    to = float(span[2]) if span else round(now + _step(m), 2)
    if not 0 < to <= 20 or not 0 < now <= 20 or to == now:
        return None
    a |= {"금리": now} if span else {}
    ss, lead = fill(sheet, a, {"금리": to})
    x, y = ss
    if "셈" not in x:
        return _no(f"{short(sheet, a['동네'])}의 집값은 거래가 적거나 아직 다 모으지 못해 모릅니다. 집값이나 빌리는 돈을 적어 주시면 계산합니다.") | {"예시": ASKS}
    if not x["셈"]["빌림"]:
        return None
    at, v, get = short(sheet, a["동네"]) if a.get("동네") else "", won(_man(x["값"])), "얻으며 " if way else "사며 "
    where = f"{at + '의 ' if at else ''}{v}짜리 {'전셋집' if way else '집'}을 {get}" if told else f"{at} 84㎡ 안팎 아파트({v})를 {'전세로 ' if way else ''}{get}" if at else ""
    text = (f"금리가 {f'{pc(now)}에서 {pc(to)}로' if span else f'{abs(to - now):.3g}%p'} {'오르' if to > now else '내리'}면 {_diff(x, y)}. {where}{won(_man(x['셈']['빌림']))}을 빌렸을 때 한 달에 {won(_man(x['셈']['모두']))}에서 {won(_man(y['셈']['모두']))}으로 {'늘어납니다' if to > now else '줄어듭니다'}. "
            + _given(sheet, ss, lead, a) + "고정금리로 빌렸으면 시장 금리가 바뀌어도 내는 돈은 그대로입니다. " + END)
    return _answer(text, f"금리가 {pc(now)}에서 {pc(to)}로 바뀔 때 한 달에 내는 돈", _table(["항목", pc(now), pc(to)], _rows(x, y)), _chart((pc(now), pc(to)), x, y), link(a, {"금리": to}), q)


def _step(m):
    p = re.search(r"(?<![\d.])(\d(?:\.\d+)?)\s*(?:%\s*p?|퍼센트|프로|퍼(?=\s|$))", m[0])
    p = float(p[1]) if p and 0 < float(p[1]) <= 3 else 1.0
    return -p if m["내림"] else p


# 「전세랑 월세 중에 뭐가 나아?」 「월세가 전세보다 싸?」
BETTER = r"(?:전세\S{0,3}\s*[^전?]{0,12}월세|월세\S{0,3}\s*[^월?]{0,12}전세).{0,16}?(?:나아|나을|나은|낫|유리|이득|이익|싸|저렴|덜\s*(?:들|내|나가))\S*(?:\s*(?:거야|건가|것|걸까)\S*)?\s*[?.!]*$"


def ways(q, data, sheet):
    """사는 방법을 바꾸는 말. 「전세 대신 사면」 「월세 말고 전세로 살면」."""
    name = r"전세|월세|매매|자가|(?:집(?:을)?\s*|아파트(?:를)?\s*)?사는\s*(?:거|것)?"
    m = re.search(rf"(?P<a>{name})(?:로|으로)?{INSTEAD}(?:\S+\s+){{0,2}}?(?P<b>전세|월세|매매|자가|(?:집|아파트)?(?:을|를)?\s*(?:사(?=면|는\s*게|는\s*거|고)|산다면|매수|구입))", q)
    way = lambda t: "전세" if "전세" in t else "월세" if "월세" in t else "사기"  # noqa: E731
    if m:
        a, b = way(m["a"]), way(m["b"])
    elif re.search(BETTER, q) and not re.search(r"매매|자가|사는|사면|살까|샀|사서|동네|지역|곳|(?:어느|무슨|어떤)\s*(?:구|동|시)(?![가-힣])", q):
        a, b = "전세", "월세"
    else:
        return None
    if a == b:
        return None
    k = _known(q, data, sheet)
    said = bool(k.get("동네"))
    if not said:  # 정해 둔 동네는 home.py가 이미 붙여 물었다. 그래도 없으면 다른 집값 답처럼 인천으로 둔다
        k["동네"] = HERE
    base = {"동네": k["동네"], "방법": a} | {x: k[x] for x in ("내돈",) if x in k}
    ss, lead = fill(sheet, base, {"방법": b})
    x, y = ss
    at = short(sheet, k["동네"])
    if "셈" not in x or "셈" not in y:
        parts = [p for p in sheet.by if at.endswith("시") and p.split()[-1].endswith("구") and at in p and "셈" in fill(sheet, base | {"동네": p}, {"방법": b})[0][1]]
        if parts:
            return _no(f"{at}는 구마다의 값으로만 계산합니다. 「{' '.join(parts[0].split()[-2:])}에서 {a if a != '사기' else '집을 사는 것'} 대신 {'집을 사면' if b == '사기' else b + '로 살면'}?」처럼 구 이름으로 물어 보세요.") | {"예시": [f"{' '.join(p.split()[-2:])}에서 {a if a != '사기' else '매매'} 대신 {'집을 사면' if b == '사기' else b + '로 살면'}?" for p in parts[:3]]}
        return _no(f"{at}의 집값이나 월세는 거래가 적거나 아직 다 모으지 못해 모릅니다. 가까운 다른 동네나 시군구 이름으로 물어 보세요.") | {"예시": ASKS}
    do = {"사기": "사면", "전세": "전세로 살면", "월세": "월세로 살면"}
    names = [{"사기": "살 때", "전세": "전세", "월세": "월세"}[w] for w in (a, b)]
    text = f"{at}에서 {'사는' if a == '사기' else a} 대신 {do[b]} {_diff(x, y)}. " + " ".join(_cost(s) for s in ss) + " "
    if "사기" in (a, b) and (buy := next(s for s in ss if s["방법"] == "사기"))["셈"]["원금"]:
        text += f"살 때 내는 돈 가운데 {won(_man(buy['셈']['모두']) - _man(buy['셈']['이자']))}은 빌린 돈이 줄어드는 원금이고, 이자와 월세는 내고 나면 없어지는 돈입니다. "
    if "월세" in (a, b):
        text += "월세는 40㎡가 넘는 오피스텔과 빌라의 값이라 아파트와 집이 다릅니다. "
    if left := [s for s in ss if s["셈"]["남음"] >= 1e7]:
        s = left[0]
        r = sheet.d["금리"]["정기예금"]
        text += f"{_ro({'사기': '사는 것', '전세': '전세', '월세': '월세'}[s['방법']])} 하면 내 돈 {_ga(won(_man(s['셈']['남음'])))} 남아, 정기예금({pc(r)})에 두면 한 달 이자가 세금을 떼기 전 {won(_man(s['셈']['남음'] * r / 1200))}쯤입니다. "
    text += _given(sheet, ss, lead, base) + "집값이 오르거나 내리는 것은 셈에 넣지 않았습니다. " + END
    r = _answer(text, f"{at}에서 {names[0]}와 {names[1]}의 한 달에 내는 돈", _table(["항목", *names], _rows(x, y)), _chart(names, x, y), link(base, {"방법": b}), q)
    return r if said else r | {"답": HERE_NOTE + r["답"], "알림": HERE_NOTE + (r.get("알림") or "")}


def _cost(s):
    m = s["셈"]
    how = {"사기": f"84㎡ 안팎 아파트({won(_man(s['값']))})를 사면", "전세": f"84㎡ 안팎 아파트 전세({won(_man(s['값']))})는", "월세": f"월세({won(_man(s['월세']))}, 보증금 {won(_man(s['값']))})는"}[s["방법"]]
    return f"{how} {won(_man(m['빌림']))}을 빌려 한 달에 {won(_man(m['모두']))}입니다." if m["빌림"] else f"{how} 빌리지 않고 한 달에 {won(_man(m['모두']))}입니다." if m["모두"] else f"{how} 내 돈으로 되어 다달이 내는 돈이 없습니다."


def paid(q, data, sheet):
    """기간이나 빌리는 돈을 바꾸는 말. 「30년 말고 20년」 「3억 대신 4억 빌리면」."""
    y = re.search(rf"(?<![\d.])(\d{{1,2}})\s*년(?:\s*동안|짜리)?(?:{INSTEAD}|에서\s+)(?:\S+\s+)?(\d{{1,2}})\s*년", q)
    v = re.search(rf"({loan.MONEY.pattern})(?:을|를)?(?:{INSTEAD})({loan.MONEY.pattern})", q)
    if y and 1 <= int(y[1]) <= 50 and 1 <= int(y[2]) <= 50 and y[1] != y[2] and re.search(r"갚|빌|대출|상환|주담대|만기|바꾸면|한\s*달|이자|면\s*[?.!]*$", q):
        a = _known(q[:y.start()] + " " + q[y.end():], data, sheet)
        said = "빌림" in a or "값" in a or "동네" in a
        a = _money(sheet, a if said else {"빌림": 1e8})
        rate, _ = loan.rate(q, {"달": {"주택담보대출": {"209912": sheet.d["금리"]["주택담보대출"]}}})
        a |= {"기간": int(y[1])} | ({"금리": rate} if re.search(r"\d\s*(?:%|퍼센트|프로)", q) else {})
        d = {"기간": int(y[2])}
        ss, lead = fill(sheet, a, d)
        x, z = ss
        if "셈" not in x or not x["셈"]["빌림"]:
            return None
        save = _man(z["셈"]["이자 모두"]) - _man(x["셈"]["이자 모두"])
        text = (f"{y[1]}년 대신 {y[2]}년 동안 갚으면 {_diff(x, z)}. 대신 끝까지 내는 이자는 {won(abs(save))} {'많습니다' if save > 0 else '적습니다'}. ".replace("대신 끝까지", "그 대신 끝까지")
                + f"{won(_man(x['셈']['빌림']))}을 빌렸을 때 한 달에 {won(_man(x['셈']['모두']))}에서 {won(_man(z['셈']['모두']))}으로 바뀌고, 이자는 모두 {won(_man(x['셈']['이자 모두']))}에서 {won(_man(z['셈']['이자 모두']))}으로 바뀝니다. "
                + ("" if said else "빌린 돈을 말씀하지 않아 1억 원으로 두었습니다. 3억 원이면 세 배입니다. ") + _given(sheet, ss, lead, a) + END)
        rows = [*_rows(x, z), ("이자 모두", *(won(_man(s["셈"]["이자 모두"])) for s in ss))]
        return _answer(text, f"{won(_man(x['셈']['빌림']))}을 {y[1]}년과 {y[2]}년 동안 갚을 때", _table(["항목", f"{y[1]}년", f"{y[2]}년"], rows), _chart((f"{y[1]}년", f"{y[2]}년"), x, z), link(a, d), q)
    if v and re.search(loan.LEND, q) and not re.search(r"전세|월세", q):
        got = [loan.value(m) for m in loan.MONEY.finditer(v[0])]
        if len(got) != 2 or got[0] == got[1]:
            return None
        a = {"값": 2 * max(got), "내돈": 2 * max(got) - got[0]} | ({"기간": loan.years(q)} if re.search(r"\d\s*년", q) else {})
        d = {"내돈": 2 * max(got) - got[1]}
        ss, lead = fill(sheet, a, d)
        x, z = ss
        text = (f"{won(got[0])} 대신 {won(got[1])}을 빌리면 {_diff(x, z)}. 한 달에 {won(_man(x['셈']['모두']))}에서 {won(_man(z['셈']['모두']))}으로 바뀌고, 끝까지 내는 이자는 모두 {won(_man(x['셈']['이자 모두']))}에서 {won(_man(z['셈']['이자 모두']))}으로 바뀝니다. " + _given(sheet, ss, lead, a) + END)
        n = [won(g) for g in got]
        return _answer(text, f"{n[0]}과 {n[1]}을 빌릴 때 한 달에 갚는 돈", _table(["항목", *n], _rows(x, z)), _chart(n, x, z), link(a, d), q)
    return None


SIZE = r"(?P<{0}>84|59|(?:3[0-5]|2[0-6])(?=\s*평))\s*(?:㎡|제곱(?:미터)?|평대?|타입)?"


def sized(q, data, sheet):
    """크기를 바꾸는 말. 「84㎡ 대신 59㎡ 사면」 「34평 말고 25평」."""
    m = re.search(rf"{SIZE.format('a')}(?:짜리)?\s*(?:아파트)?{INSTEAD}{SIZE.format('b')}", q)
    if not m or not re.search(r"사면|살면|면\s*[?.!]*$|얼마|빌리|갚", q[m.end():]):
        return None
    size = lambda n: "큰" if int(n) == 84 or 30 <= int(n) < 59 else "작은"  # noqa: E731
    a, b = size(m["a"]), size(m["b"])
    k = _known(q[:m.start()] + " " + q[m.end():], data, sheet)
    if a == b:
        return None
    if not k.get("동네"):
        return _no("동네를 함께 적어 주시면 두 크기의 집값과 한 달에 내는 돈을 나란히 계산합니다.") | {"예시": ["송도에서 84㎡ 대신 59㎡ 사면?", *ASKS[:2]], "만약에": link({"크기": a}, {"크기": b})}
    way = {"방법": "전세"} if "전세" in q else {}
    base = {"동네": k["동네"], "크기": a} | way | {x: k[x] for x in ("내돈",) if x in k}
    ss, lead = fill(sheet, base, {"크기": b})
    x, y = ss
    if "셈" not in x or "셈" not in y:
        return _no(f"{short(sheet, k['동네'])}의 두 크기 가운데 거래가 적어 값을 모르는 것이 있습니다. 시군구 이름으로 물어 보세요.") | {"예시": ASKS}
    n = [{"큰": "84㎡", "작은": "59㎡"}[s["크기"]] for s in ss]
    text = f"{short(sheet, k['동네'])}에서 {n[0]} 대신 {n[1]} 아파트를 {'전세로 얻으면' if way else '사면'} {_diff(x, y)}. {'전세' if way else '매매'} 중간값은 {n[0]} {won(_man(x['값']))}, {n[1]} {won(_man(y['값']))}이고, 한 달에 {won(_man(x['셈']['모두']))}과 {won(_man(y['셈']['모두']))}입니다. " + _given(sheet, ss, lead, base) + END
    return _answer(text, f"{n[0]}와 {n[1]} 아파트의 한 달에 내는 돈", _table(["항목", *n], _rows(x, y)), _chart(n, x, y), link(base, {"크기": b}), q)


def priced(q, data, sheet):
    """집값이 바뀌었다고 치는 말. 앞날을 예상하지 않고, 그 값에 살 때 다달이 내는 돈만."""
    m = re.search(r"(?:집값|아파트\s*값|매매가)\S*\s*(?:지금보다\s*)?(\d{1,2}(?:\.\d+)?)\s*(?:%|퍼센트|프로|퍼)\s*(?:더\s*)?(?:(?P<내림>떨어|내리|내려|빠지|하락|낮아|싸)|오르|올라|상승|뛰|비싸)\S*?(?:면|때)", q)
    if not m or not 0 < float(m[1]) <= 90:
        return None
    a = _known(q[:m.start()] + " " + q[m.end():], data, sheet)
    a.pop("빌림", None)
    said = "동네" in a or "값" in a
    if not said:
        a["값"] = 5e8
    x = fill(sheet, a, {})[0][0]
    if "셈" not in x:
        return None
    p = float(m[1]) * (-1 if m["내림"] else 1)
    a["내돈"] = x["내돈"]
    d = {"값": _man(x["값"] * (1 + p / 100))}
    ss, lead = fill(sheet, a, d)
    x, y = ss
    what = f"{short(sheet, a['동네'])} 84㎡ 안팎 아파트" if "동네" in a else f"{won(x['값'])}짜리 집"
    text = (f"집값이 {abs(p):g}% {'내린' if p < 0 else '오른'} 뒤에 {what.replace('짜리 집', '짜리였던 집')}를 사면 {_diff(x, y)}. ".replace("집를", "집을") + f"집값이 {won(_man(x['값']))}에서 {won(_man(y['값']))}으로 바뀌고, 내 돈 {won(_man(x['내돈']))}은 그대로라 빌리는 돈만 {won(abs(_man(y['셈']['빌림']) - _man(x['셈']['빌림'])))} {'줄어듭니다' if p < 0 else '늘어납니다'}. "
            + ("" if said else "집값을 말씀하지 않아 지금 5억 원으로 두었습니다. ") + "이미 빌린 돈은 집값이 바뀌어도 그대로 갚습니다. 집값이 실제로 그렇게 될지는 예상하지 않습니다. " + _given(sheet, ss, lead, a) + END)
    n = ["지금 집값", f"{abs(p):g}% {'내리면' if p < 0 else '오르면'}"]
    return _answer(text, f"집값이 {abs(p):g}% {'내릴' if p < 0 else '오를'} 때 한 달에 내는 돈", _table(["항목", *n], _rows(x, y)), _chart(n, x, y), link(a, d), q)


def shared(q, data, sheet):
    """소득에서 집에 나가는 몫. 「월급 300인데 송도 살면 월급의 몇 퍼센트 나가?」."""
    m = re.search(r"(월급|월\s*소득|연봉|연\s*소득)\S*\s*(\d[\d,]*(?:\.\d+)?)\s*(억|천만|백만|천|백|만)?", q)
    if not m or not re.search(r"몇\s*(?:퍼센트|프로|%|퍼)|비율|비중|몫|얼마나\s*나가", q[m.end():]) or not re.search(r"살면|사면|살\s*때|전세|월세", q):
        return None
    v = float(m[2].replace(",", "")) * {"억": 1e8, "천": 1e7, "천만": 1e7, "백": 1e6, "백만": 1e6}.get(m[3] or "", 1e4) / (12 if m[1][0] == "연" else 1)
    k = _known(q[:m.start()] + " " + q[m.end():], data, sheet)
    if not 3e5 <= v <= 1e9 or not k.get("동네"):
        return None
    got = []
    for w in ("사기", "전세", "월세"):
        s = fill(sheet, {"동네": k["동네"], "방법": w, "크기": "작은" if w == "월세" else "큰"} | {x: k[x] for x in ("내돈",) if x in k}, {})[0][0]
        if "셈" in s:
            got.append((w, s, s["셈"]["모두"] / v * 100))
    if not got:
        return None
    want = "월세" if "월세" in q else "전세" if "전세" in q else "사기"
    got.sort(key=lambda g: g[0] != want)
    name, at = {"사기": "84㎡ 안팎 아파트를 사면", "전세": "84㎡ 안팎 아파트에 전세로 살면", "월세": "40㎡ 이하 오피스텔이나 빌라에 월세로 살면"}, short(sheet, k["동네"])
    text = f"{at}에서 {name[got[0][0]]} 한 달에 {won(_man(got[0][1]['셈']['모두']))}, 소득 {won(_man(v))}의 {got[0][2]:.0f}%가 나갑니다. " + " ".join(f"{name[w]} {won(_man(s['셈']['모두']))}({p:.0f}%)입니다." for w, s, p in got[1:]) + " "
    text += ("" if "내돈" in k else "집값이나 전세금의 절반은 내 돈으로 내고 나머지를 빌린다고 봤습니다. ") + f"금리는 {sheet.d['때']['금리']} 은행 평균이고, 살 때는 30년 동안 원금과 이자를 합쳐 다달이 같은 돈을 갚는 것으로 계산했습니다. " + END
    rows = [({"사기": "매매", "전세": "전세", "월세": "월세"}[w], won(_man(s["셈"]["모두"])), f"{p:.0f}%") for w, s, p in got]
    return _answer(text, f"한 달 소득 {won(_man(v))}에서 {at}의 집에 나가는 몫", _table(["방법", "한 달에", "소득에서"], rows), [_bar("소득에서 집에 나가는 몫", "%", [(r[0], round(g[2])) for r, g in zip(rows, got)])], link({"동네": k["동네"], "방법": got[0][0], "소득": v} | ({"크기": "작은"} if got[0][0] == "월세" else {})), q)


START = re.compile(r"대신|말고|보다|이사|옮기|금리|(?:집값|아파트\s*값|매매가)[^?]*(?:면|때)|(?:월급|연봉|소득)[^?]*몇|\d\s*년에서")


def reply(question, data, today=None):
    """조건을 바꿔 묻는 말이 아니면 None."""
    q = re.sub(r"^\s*(?:만약에?|만일에?|혹시)\s*,?\s*", "", question.strip())
    if data.town is None or data.live is None or re.search(NOT, q) or re.search(r"어디로[^?]*이사|이사[^?]*어디로", q):
        return None
    if re.search(BETTER, q):
        return (d := data.live.get(SHEET)) and ways(q, data, Sheet(d)) or None
    if not START.search(q):
        return None
    if not re.search(r"면|때|몇|이사|얼마|차이|어때|비교", q):
        return None
    hint = re.search(r"대신|말고|이사|옮기|%|퍼센트|프로|금리|몇|\d\s*년에서", q)
    if not hint:
        return None
    d = None if not _maybe(q) else data.live.get(SHEET)
    if not d:
        return None
    sheet = Sheet(d)
    return shared(q, data, sheet) or paid(q, data, sheet) or rated(q, data, sheet) or sized(q, data, sheet) or ways(q, data, sheet) or moved(q, data, sheet) or priced(q, data, sheet)


def _maybe(q):
    """자료를 받아 볼 만한 말인가. 다른 질문까지 이 파일을 기다리지 않게 한다."""
    return bool(re.search(rf"(?:대신|말고|이사|옮기)[^?]*(?:{LIVE}|갚|빌|면)|에서\s[^?]*(?:이사|옮기|\d\s*년)|금리[^?]*(?:면|때)|금리[^?]*\d[^?]*에서|(?:집값|아파트\s*값|매매가)[^?]*\d[^?]*(?:면|때)|(?:월급|연봉|소득)[^?]*몇", q))


__all__ = ["ASKS", "SHEET", "fill", "link", "month", "reply", "WAIT"]
