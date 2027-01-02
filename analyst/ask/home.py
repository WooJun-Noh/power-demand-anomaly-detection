"""설정한 동네. 지역 없이 물은 질문을 그 동네의 것으로 답한다(「내일 비 와?」 → 「인천 부평구 내일 비 와?」).

동네는 설정 화면(site/settings.html)에서 고른 시군구 하나이고, 그 브라우저 안에만 있다.
시군구 이름을 앞에 붙여 다시 물어 보고, 그 이름으로 답이 나오면 그것을 쓴다. 안 되면 시, 시도의 차례로 넓힌다.
전력수요 · 환율처럼 지역이 없는 것과, 전국에서 어디인지를 물은 것은 그대로 둔다.
"""

import re

from .town import GWANGJU, SIDO

METRO = {"서울", "부산", "대구", "인천", "대전", "울산", "광주"}
TWICE = {"고성군", "광주시"}  # 도에 있는 시군구 가운데 이름만으로는 어디인지 모르는 곳(강원과 경남, 경기와 옛 광주광역시)
WIDE = (r"전국|우리\s*나라|한국|국내|나라\s*전체|시도|도시|광역시|(?:제일|가장|많|적|높|낮|큰|작|싼|비싼|심한|추운|더운|좋은|오른|내린|은|는)\s*(?:\S+\s+){0,2}?(?:시|구|군|지역|지방|곳|데)(?=[은는이가의]?\s*(?:어디|몇|[?.!]|$))")
STORE = r"주유소|충전|주차|응급실|병원|약국|도서관|정류장|지하철|학교|공원|카페|가게|식당|편의점"  # 이런 곳을 찾는 것이면 「제일 싼 곳」도 내 동네에서 찾는다
NONE = (r"독감|인플루엔자|감기|코로나\s*(?:19|환자|확진|유행|다시|요즘)|(?i:ETF)|나스닥|다우\s*(?:존스|지수)|(?i:S&P)|(?i:KODEX|TIGER)|코덱스|뉴욕|미장|전력(?!\s*자립)|수요|SMP|smp|도매\s*가격|예비율|발전|원자력|원전|석탄|태양광|풍력|신재생|코스피|코스닥|주가|주식|증시|배당|영업\s*이익|시가\s*총액|환율|달러|엔화|유로|위안|금리|이자|대출|빌리|갚|최저\s*임금|실\s*수령|세후|4\s*대\s*보험|(?:국민\s*연금|건강\s*보험|고용\s*보험)(?:료|율|\s*(?:얼마|몇))|(?:실업|구직)\s*급여|퇴직금|아이\s*맞이|아동\s*(?:기본\s*)?수당|부모\s*급여|첫\s*만남|육아\s*휴직|(?:출산|육아)\s*(?:지원금|장려금|수당)|낳으면|누진|kWh|와트|"
        r"(?<!충)전기(?!\s*차)|국제\s*유가|미국|일본|중국|공항|모델|나라\s*빚|국가\s*(?:부채|채무)|GDP|경제\s*성장|수출|수입|예측은|맞았|맞아|로또|(?<![가-힣])금\s*(?:값|시세|가격|(?:한|반|열|\d+)\s*돈)|순금|비트코인|"
        r"(?<![가-힣])(?!우리|동네|이번|다음|지역|주말|근처|겨울|여름|가을|봄|전통|재래)[가-힣]{2,}\s?(?:축제|시장|장날)(?=\s*(?:은|는|이)?\s*(?:장날|언제|며칠|기간|일정))")  # 지역으로 나뉘지 않는 것


def names(home):
    """「전남광주 여수시」 → (보일 이름, 시도, 앞에 붙여 물을 이름들). 시군구 이름은 stage.json의 것이다. 모르는 이름이면 None."""
    side, _, gu = " ".join(home.split())[:40].partition(" ")
    if side not in SIDO or not re.fullmatch(r"(?:[가-힣]{1,6}시 )?[가-힣]{1,6}[시군구]|", gu) or bool(gu) == (side == "세종"):
        return None
    if side == "전남광주":
        side = "광주" if gu in GWANGJU else "전남"
    full = f"{side} {gu}".strip()
    if side == "세종":
        return full, side, [side]
    city = gu.split()[0]
    return full, side, list(dict.fromkeys([full if side in METRO or gu in TWICE else gu, *([city] if " " in gu else []), side]))


def mine(q):
    """지역을 말하지 않았고 지역마다 답이 다른 질문인가. 이름을 말했는지는 자료(town)가 있어야 알아 여기서는 보지 않는다."""
    return not re.search(NONE, q) and (not re.search(WIDE, q) or bool(re.search(STORE, q)) and not re.search(r"시도|도시|전국|(?:많|적|높|낮)\S*\s*(?:구|시|군)(?=[은는이가]?\s*(?:어디|[?.!]|$))", q))


def _said(r, full, side):
    """답이 말한 곳. 그 시군구면 그 이름, 넓혀서 답했으면 시나 시도의 이름, 다른 이야기면 빈 글."""
    if not r["됨"] or re.search(r"「[^」]*[시군구도][^」]*」[^.]*넣지 못", r["답"]):
        return ""
    text, gu = " ".join([r["한줄"], *r["본문"], r.get("알림") or ""]), full.split()[1:]
    for n in reversed(gu):
        if n in text or len(n) > 2 and re.search(rf"(?<![가-힣]){n[:-1]}(?![가-힣]{{2}})", text):
            return full if n == gu[-1] else f"{side} {n}"
    return side if side in text else ""


def ro(w):
    return w + ("으로" if (ord(w[-1]) - 0xAC00) % 28 not in (0, 8) else "로")


def _with(r, note):
    return r | {"알림": note + (r.get("알림") or ""), "답": note + r["답"]}


def reply(q, home, town, ask):
    """설정한 동네의 답. 화면은 「동네」가 있으면 어느 동네로 답했는지 적는다. 지역을 넣을 질문이 아니면 None."""
    at = names(home)
    if not at or not mine(q) or town is not None and town.find(q)[0]:
        return None
    full, side, calls = at
    for n in calls:
        r = ask(f"{n} {q}")
        if got := _said(r, full, side):
            told = got == full or re.search(r"(?:없어|않아|모자라) [^.]*답합니다", r.get("알림") or "")  # 왜 넓혔는지를 답이 이미 말했다
            return _with(r, "" if told else f"{full}만의 자료가 없어 {ro(got)} 답합니다. ") | {"동네": full}
    r = ask(q)
    if not r["됨"] or re.search(NONE, r["한줄"]):  # 「작년 여름과 겨울 비교」처럼 전국 전력수요로 답하는 질문
        return r
    return _with(r, f"{full}의 자료는 없습니다. " if r.get("알림") else f"{full}의 자료가 따로 없어 전국 값으로 답합니다. ")
