"""이어 묻기. 「내일 부산 날씨 알려줘」 뒤의 「모레는?」을 「모레 부산 날씨 알려줘」로 고쳐 읽는다.

앞 질문에 기대는 것이 글에 드러날 때만 잇는다: 「그럼」 「거기」 같은 말로 시작하거나, 「수원은?」처럼 이름 하나만 적었거나, 「작년과 비교하면?」처럼 견줄 것만 적은 때.
그렇지 않으면 새 질문으로 본다. 앞의 지역을 말없이 붙이는 것이 더 나쁘다. 어떻게 읽었는지는 답 앞에 밝힌다.
"""

import re

LEAD = r"^(?:그럼|그러면|그렇다면|그리고|그런데|근데|그래서)\s+"
THERE = r"(?:그|이)\s*(?:동네|지역|도시|곳|구|동|시)(?:에서|에는|에|은|는|의)?|거기(?:에서|서|에는|는|에|의)?|여기(?:에서|서|는|에)?"
AMONG = r"^(?:그|이)\s*중(?:에서?|에)?\s*"
IT = r"(?:그|이)\s*(?:회사|종목|주식)(?:의|는|은)?|그거(?:는)?|그건"
WHEN = (r"(?:오늘|내일|모레|글피|어제|그저께|그제|(?:이번|다음|지난)\s*(?:주말|주|달|연휴)|지난주말|지난주|지난달|주말|평일|작년|재작년|지난해|올해|내년|요즘|최근|지금|현재|(?:19|20)\d\d년|\d{1,2}월(?:\s*\d{1,2}일)?|[월화수목금토일]요일|아침|오전|오후|저녁|밤|새벽|봄|여름|가을|겨울|"
        r"\d+\s*(?:일|주|달|개월|년)\s*(?:전|뒤|후))")
SAME = [  # 서로 바꿔 넣을 수 있는 것들. 긴 이름이 앞
    r"아파트\s*(?:매매\s*)?(?:가격|값)|매매\s*가격|매매가|매매|집값|전세\s*가격|전세금|전셋값|전세가율|전세|월세",
    r"날씨|기온|체감\s*온도|미세\s*먼지|습도|바람|비|눈|자외선",
    r"카페|편의점|치킨집|미용실|음식점|식당|빵집|약국|병원|소아과|학원|헬스장|술집|세탁소",
    r"주가|배당|영업이익|매출|실적|시가총액|뉴스|공시", r"휘발유|경유|등유", r"원자력|원전|석탄|가스|태양광|풍력|수력",
    r"(?:예금|적금|대출|기준|전세대출|신용대출)\s*금리", r"인구|출생아|출산율|혼인율|이혼율", r"엔화|달러|유로|위안화?|엔",
]
TAIL = r"(?:\s*(?:에서|에는|에|까지|이랑|랑|하고|과|와|의|이|가|은|는|도|을|를|로|으로|요|쪽은|쪽))?"
HOW = r"(?:어때|어떤데|어떨까|어떻게\s*돼|얼마(?:야|나|예요|인데)?|몇\S*|알려\s*줘|보여\s*줘|궁금해|뭐야)?(?:요)?"
ASKS = (r"얼마\S*|알려\S*|어때\S*|어떨\S*|보여\S*|비교\S*|찾아\S*|추천\S*|궁금\S*|예측\S*|예상\S*|전망\S*|뭐\S*|몇\S*|언제\S*|어디\S*|줘\S*|좀|많\S*|적\S*|높\S*|낮\S*|오를\S*|올랐\S*|내릴\S*|내렸\S*|추\S*|더\S*|와\S*|올까\S*|와요|될까\S*|사람\S*|동네\S*|지역\S*|곳\S*|구는|동은|가장|제일|"
        r"국내|우리나라|전국|전기\S*|전력\S*|수요\S*|가격\S*|값\S*|추세\S*|사용량\S*|아파트\S*|집\S*|살\S*|있\S*|없\S*|수|중에\S*|회사\S*|주식\S*|환율\S*|금리\S*|발전\S*|비중\S*|괜찮\S*|좋\S*|나가\S*|하\S*|되\S*|돼\S*")
VERSUS = r"(?:과는|와는|과|와|이랑|랑|하고)?\s*비교(?:하면|해\s*줘|해\s*봐|해)(?:\s*어때|\s*어떤데)?|보다는(?:\s*(?:어때|어떤데))?"
SPAN = rf"(?:{WHEN}|같은\s*(?:기간|때|달|날|시기)|이맘때)"


def _bare(w):
    return re.sub(r"(?:에서는|에서|에는|에|까지|이랑|랑|하고|과|와|의|은|는|이|가|도|을|를|로|으로)?[?.!,]*$", "", w)


def _place(w, town):
    return town is not None and len(w) >= 2 and w in town.at and not re.fullmatch(rf"{WHEN}|" + "|".join(SAME), w)


def _parts(q, town):
    """{"때": [...], "곳": [...], "이름": [...]}. 이름은 아는 말이 아닌 것(회사, 물건)."""
    out = {"때": [m[0] for m in re.finditer(rf"(?<![가-힣]){WHEN}(?:\s+{WHEN})*", q)], "곳": [], "이름": []}
    for w in q.split():
        b = w if _place(w.rstrip("?.!,"), town) else _bare(w)
        b = b.rstrip("?.!,")
        if _place(b, town):
            out["곳"].append(b)
        elif len(b) >= 2 and not re.fullmatch(rf"{WHEN}|{ASKS}|" + "|".join(SAME), b) and not re.search(WHEN, b):
            out["이름"].append(b)
    return out


def _particle(before, old, new):
    """바꿔 넣은 이름의 받침에 맞춰 바로 뒤의 조사도 고친다."""
    i = before.index(old)
    rest, has = before[i + len(old):], "가" <= new[-1] <= "힣" and (ord(new[-1]) - 0xAC00) % 28 > 0
    for a, b in (("은", "는"), ("이", "가"), ("을", "를"), ("과", "와")):
        if re.match(rf"(?:{a}|{b})(?=[\s?.!,]|$)", rest):
            rest = (a if has else b) + rest[1:]
    return before[:i] + new + rest


def join(before, q, town=None):
    """이어 읽은 질문. 이을 것이 아니면 None."""
    before, q = " ".join((before or "").split()).rstrip("?.! "), " ".join(q.split())
    if not before or not q or len(q) > 60:
        return None
    lead, text = bool(re.match(LEAD, q)), re.sub(LEAD, "", q)
    was, body = _parts(before, town), text.rstrip("?.! ")
    now = _parts(text, town)
    # 「거기」 「그 회사」 「그중」
    spot = " ".join(was["곳"])
    if re.search(rf"(?<![가-힣])(?:{THERE})(?![가-힣])", text) and was["곳"] and not now["곳"]:
        return re.sub(rf"(?<![가-힣])(?:{THERE})(?![가-힣])", spot, text, count=1)
    if re.search(rf"(?<![가-힣])(?:{IT})(?![가-힣])", text) and was["이름"]:
        return re.sub(rf"(?<![가-힣])(?:{IT})(?![가-힣])", was["이름"][0], text, count=1)
    if re.match(AMONG, text):
        rest = re.sub(AMONG, "", text)
        return f"{spot}에서 {rest}" if was["곳"] and not now["곳"] and len(rest) > 2 else None
    # 「작년 같은 기간과 비교하면?」 「SK하이닉스와 비교하면?」
    if (m := re.fullmatch(rf"(?P<무엇>.{{2,20}}?)(?:{VERSUS})", body)):
        what = m["무엇"].strip()
        if re.fullmatch(rf"{SPAN}(?:\s*(?:의\s*)?{SPAN})*", what) and not re.search(r"비교|보다", before):
            return f"{_cut(before)} {what}{'과' if (ord(what[-1]) - 0xAC00) % 28 else '와'} 비교"
        for kind in ("곳", "이름"):
            if " " not in what and _bare(what) in now[kind] and len(was[kind]) == 1:
                old = was[kind][0]
                return re.sub(r"\s*비교$", "", f"{_cut(before)}".replace(old, f"{old} {_bare(what)}", 1)).rstrip("을를") + " 비교"
        return None
    # 이름 하나만 적은 것: 「모레는?」 「수원은?」 「전세는 얼마야?」
    m = re.fullmatch(rf"(?P<무엇>.{{1,14}}?){TAIL}\s*{HOW}", body)
    what = m and m["무엇"].strip()
    alone = lead or re.search(r"[은는](?:\s*(?:어때|얼마야?|어떤데))?$", body)  # 「미세먼지 어때?」는 앞 질문 없이도 뜻이 통하는 새 질문이다
    if what and alone and len(body) <= 16:
        if re.fullmatch(rf"{WHEN}(?:\s*{WHEN})*", what):
            return _particle(before, was["때"][0], what) if was["때"] else f"{what} {before}"
        for group in SAME:
            if re.fullmatch(group, what):
                if (old := re.search(rf"(?<![가-힣])(?:{group})", before)):
                    return _particle(before, old[0], what) if old[0] != what else None
                return f"{spot} {text}" if was["곳"] else None
        for kind in ("곳", "이름"):
            if what in now[kind] and len(was[kind]) == 1:
                return _particle(before, was[kind][0], what) if was[kind][0] != what else None
        if what in now["곳"] and not was["곳"]:
            return f"{what} {before}"
    # 「그럼 전세가격은 어느 쪽이 더 비싸?」: 드러내 놓고 이은 말이고 지역이 빠졌으면 앞의 지역을
    if lead and was["곳"] and not now["곳"] and (now["이름"] or any(re.search(rf"(?<![가-힣])(?:{g})", text) for g in SAME)):
        return f"{'과 '.join(was['곳']) if len(was['곳']) > 1 else spot} {text}"
    return None


def _cut(q):
    return re.sub(r"\s*(?:좀\s*)?(?:알려\s*줘|보여\s*줘|얼마야|어때|궁금해)\S*$", "", q)


def reply(before, question, answer, town=None):
    """이어 읽은 답. 이을 것이 아니거나 이어 읽어도 답하지 못하면 None(그때는 적힌 대로 답한다)."""
    full = join(before, question, town)
    if not full or not (r := answer(full)).get("됨"):
        return None
    tell = f"앞 질문에 이어 「{full.rstrip('?')}」{'로' if (ord(full.rstrip('? .!')[-1]) - 0xAC00) % 28 in (0, 8) else '으로'} 보고 답합니다. "
    if re.match(AMONG, re.sub(LEAD, "", " ".join(question.split()))):
        tell += "앞에서 나온 곳들 안에서만 고르지는 못합니다. "
    return r | {"답": tell + r["답"], "알림": (tell + (r.get("알림") or "")).strip(), "이음": full}
