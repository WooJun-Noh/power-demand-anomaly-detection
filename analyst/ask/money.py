"""집값과 주식을 묻는 질문에 답한다. 숫자는 part5_money가 미리 낸 dashboard/nation.json(시도마다의 집값) · market.json에서만 가져온다.

앞으로 오를지, 무엇을 살지는 답하지 않는다. 그런 질문에는 그렇게 말하고 지난 기록만 보인다.
맞는 질문이 아니면 None을 돌려주고, 그때는 전력 질문으로 읽는다.
"""

import calendar
import itertools
import re
from datetime import date, timedelta

from ..sources.base import now_kst

HOME = r"평당|자취방?|집값|땅값|오피스텔|빌라|원룸|전세|월세|부동산|아파트|실거래|매매|(?:집|주택)(?:을|은|이|이나)?\s*(?:사|샀|살|값|팔|얼마|가격|시세)"
DEALS = r"(?<!실)거래\s*(?:량|수(?![가-힣])|건수|(?:가|는|이)?\s*(?:제일|가장|많|적|활발|얼마나|몇))|(?:많이|적게|덜|잘|안|몇\s*(?:채|건)(?:나|이나)?)\s*(?:팔[린리렸]|거래된)"  # 얼마나 많이 팔렸나
JUST_NAME = r"(?:집\s*값|아파트|아파트\s*(?:값|가격|시세|매매가?)|전세(?:금|값|가)?|매매가?|시세)(?:은|는|이|가)?\s*[?.!]*$"  # 「부평구 전세」처럼 이름만 적은 말은 얼마인지를 물은 것이다
PRICED = r"얼마(?!나)|얼마나\s*(?:해|하(?=[나니는])|할까)|평당|가격|시세|평균|몇\s*억"
STOCK = r"비트코인|이더리움|코인(?!\s*(?:노래|세탁|빨래))|코스피|코스닥|증시|주가|주식|투자|재테크|돈\s*(?:을\s*)?벌"
POWER = r"전기|전력|수요|사용량|SMP|smp|발전|요금|도매\s*가격"  # 「아파트 전기 사용량」은 전력 질문으로 둔다
AHEAD = r"어떨(?=까|지|\s)|어떻게\s*될|넘을|오를|내릴|떨어질|전망|예측|내년|내후년|앞으로|미래|추천|사야|살까|사도|사면|어디(?:에|를|가)?\s*(?:사|살(?!\s*수\s*있))|뭐\s*(?:사|살)|벌\s*수|(?:다음|이번)\s*(?:주|달|해)"
GENERAL = r"요즘|요새|최근|지금|현재|오늘|어제|올해|작년|한국|국내|우리나라|나라|전체|코스피|코스닥|내|나|돈|그냥|왜"
SIDO = {"인천": "인천", "서울": "서울", "경기": "경기", "부산": r"부산(?!동(?![가-힣]*구))", "대구": "(?<!해운)대구", "대전": "대전", "세종": "세종", "울산": "울산",
        "광주": "광주", "경남": "경남|경상남", "경북": "경북|경상북", "충남": "충남|충청남", "충북": "충북|충청북", "강원": "강원",
        "전북": "전북|전라북", "전남": "전남|전라남", "제주": "제주"}
HERE = "인천"  # 지역을 말하지 않으면 여기로 답한다
TRIED = ("부산", "대구", "광주", "대전", "울산", "세종", "경남", "경북", "충남")  # 석 달 앞의 예상을 시험했지만 내지 않는 곳(part6_ahead/README.md)
NOT_AHEAD = "앞으로 오를지 내릴지는 이 자료로 알 수 없습니다. 지난 기록으로만 답합니다. "
CREDIT = {"집": "국토교통부 실거래가(공공데이터포털)", "주식": "금융위원회 지수시세정보(한국거래소), 공공데이터포털"}


HERE_NOTE = "지역 이름이 없어 인천으로 답합니다. "
WIDE = 5  # 자료가 있는 시도가 이보다 많으면, 지역을 말하지 않은 질문에 인천이 아니라 전국으로 답한다(우준 12/31 「전국으로 확장시키자」)


def ro(text):
    """숫자 뒤의 「로/으로」. 0 · 3 · 6으로 끝나면 「으로」."""
    return text + ("으로" if text[-1] in "036" else "로")


def _ro(name):
    """받침이 있으면 「으로」, 없거나 ㄹ이면 「로」."""
    return name + ("로" if (ord(name[-1]) - 0xAC00) % 28 in (0, 8) else "으로")


def moved(v):
    """0.9 → 「0.9% 올랐습니다」."""
    if v is None:
        return "비교할 거래가 모자랍니다"
    if abs(v) < .05:
        return "거의 그대로입니다"
    return f"{abs(v):.1f}% {'올랐' if v > 0 else '내렸'}습니다"


FEW = "최근 거래가 적어 값이 얼마나 올랐는지는 계산하지 못했습니다."


def moves(p, spans):
    """「1년 사이 … 올랐습니다. 최근 석 달만 보면 …」. 비교할 거래가 모자란 기간은 빼고, 하나도 없으면 그렇다고 말한다. spans는 (앞말, 칸)."""
    have = [f"{say} {moved(p[k])}." for say, k in spans if p.get(k) is not None]
    return " ".join(have) or FEW


def gu_word(r):
    """구를 부르는 말. 경기처럼 시와 군이 섞여 있으면 「시·군·구」."""
    return "시·군·구" if any(g["구"].endswith("시") for g in r["구"]) else "구"


def _ga(name):
    return name + ("이" if (ord(name[-1]) - 0xAC00) % 28 else "가")


def _un(name):
    return name + ("은" if (ord(name[-1]) - 0xAC00) % 28 else "는")


def most(v):
    """줄 세운 것의 맨 위와 맨 아래를 부르는 말. 다 올랐는데 「내린 곳」이라 하지 않는다."""
    return ("많이 오른" if max(v) > 0 else "적게 내린", "많이 내린" if min(v) < 0 else "적게 오른")


def ends(rows, key):
    """구마다 1년 변화의 양 끝 한 문장. rows는 많이 오른 것부터."""
    up, down = most([g[key] for g in rows])
    verb = {"오른": "올랐", "내린": "내렸"}
    say = lambda w: f"{w.split()[0]} {verb[w.split()[1]]}"  # noqa: E731
    if len(rows) == 2 and pct(rows[0][key]) == pct(rows[1][key]):  # 「일산동구가 가장 적게 내렸고(-2.2%), 일산서구가 가장 많이 내렸습니다(-2.2%)」
        return f"{rows[0]['구']}, {rows[1]['구']} 모두 {moved(rows[0][key])}."
    return f"{_ga(rows[0]['구'])} 가장 {say(up)}고({pct(rows[0][key])}), {_ga(rows[-1]['구'])} 가장 {say(down)}습니다({pct(rows[-1][key])})."


def ym(s):
    return f"{s[:4]}년 {int(s[5:7])}월"


def pct(v):
    return "자료 부족" if v is None else f"{v:+.1f}%"


BOUGHT = r"샀으면|샀다면|샀을|사는\s*(?:게|것)|나았|나아|(?<![가-힣])유리|벌었|벌\s*수|이득|손해"


def counted(q):
    """얼마나 많이 팔렸는지를 물었나. 거래가 늘었는지나 거래된 값은 아니다."""
    return bool(re.search(DEALS, q)) and not re.search(rf"늘|줄|준\s|추이|변화|보다|{DEAR}|{CHEAP}|{UP}|{DOWN}", q)


def eok(v):
    """만 원 → 「5억 2,300만 원」."""
    v = int(round(v))
    a, b = divmod(v, 10000)
    return " ".join(([f"{a}억"] if a else []) + ([f"{b:,}만"] if b else [])) + " 원"


def _out(text, read, lines, charts, src):
    return {"됨": True, "답": text, "읽은 뜻": read, "메모": [f"출처: {CREDIT[src]}"], "줄": lines, "그래프": charts}


def _no(text):
    return {"됨": False, "답": text}


def _line(title, unit, series):
    x = sorted(set().union(*series.values()))
    return {"꼴": "선", "제목": title, "단위": unit, "x": [f"{m}-01" for m in x],
            "값": [{"이름": k, "y": [s.get(m) for m in x]} for k, s in series.items()]}


def _bar(title, unit, rows):
    return {"꼴": "막대", "제목": title, "단위": unit, "x": [r[0] for r in rows], "값": [{"이름": title, "y": [r[1] for r in rows]}]}


def _table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)] + ["| " + " | ".join(map(str, r)) + " |" for r in rows]


def coverage(money):
    """있는 자료의 범위를 한 줄씩."""
    out = []
    if money.get("nation"):
        n = money["nation"]
        out.append(f"- 아파트 실거래가({' · '.join(n)}, 매매 2006년부터 · 전세 2011년부터): {max(r['마지막 거래'] for r in n.values())}까지")
    if money.get("market"):
        out.append(f"- 코스피 · 코스닥 · 코스피 200(2020년부터): {money['market']['지수']['코스피']['날']}까지")
    return "\n".join(out)


def beside(q, d):
    """동 이름과 함께 그 동이 있는 구나 도시를 말했는지. 「강남구 논현동」 「마포 도화동」 「부천 중동」."""
    town, gu = d["구"].split()[0], d["구"].split()[-1]
    if town != gu and town in q and re.search(rf"(?<![가-힣]){town}(?:시)?(?=\s)", q):
        return True
    return short(gu) in q and bool(re.search(rf"(?<![가-힣])(?:{gu}|{short(gu)}(?=\s))" if len(short(gu)) > 1 else rf"(?<![가-힣]){gu}", q))


COMMON = {"동안", "만세", "가능", "가사", "가수", "가정", "감정", "고등", "공세", "공항", "광장", "방학", "개봉", "보라", "비전", "사우", "안녕", "오전", "은행", "이목", "일직", "장기", "중앙", "대화", "천천", "태평",
          "하중", "수색", "상수", "지금",
          "가장", "계산", "문화", "사정", "상대", "하기", "신호", "수정", "지사", "온천", "하단", "성당", "사월", "황금", "다정", "아름", "보람", "고운", "어진", "다운", "우정", "동부", "서부", "약사", "전하", "방어", "무거", "신용", "풍향", "우산",
          "소주", "자산", "회원", "중부", "남부", "북부", "반지", "합성", "신기", "무전", "신문", "미수", "정량", "아주", "해운", "지내", "마산",
          "거의", "망정", "신음", "공단", "인의", "대교", "신부", "강제", "주중", "비하", "하소", "개신", "단계", "정상", "장사", "석사", "발한", "시기", "서신", "검산", "만성", "장미", "화장", "여서", "조례", "인제", "해안",
          "서귀", "영등"}  # 흔한 말과 같은 이름은 「동」이나 「구」까지 적었을 때만 그곳으로 읽는다(「3년 동안」의 동안구, 「지금」의 지금동)
BARE = {"이동", "외동", "명동", "안동", "하동", "영동"}  # 이름 전체가 흔한 말이거나 더 이름난 곳(서울 명동, 경북 안동시)과 같은 동. 도시나 구를 함께 적었을 때만 그곳으로 읽는다
FAMED = {"목동": "양천구"}  # 도시를 말하지 않으면 거래가 더 많은 새 동네(화성 동탄 목동)가 아니라 누구나 아는 곳으로 읽는 이름
AREA = {"일산": ("고양 일산동구", "고양 일산서구"), "마산": ("창원 마산합포구", "창원 마산회원구")}  # 도시도 구도 아니지만 구 몇 개를 묶어 부르는 이름


def groups(r):
    """구가 여럿인 도시와 그 구들. {"수원시": [구 줄, …], "일산": […]}."""
    out = {}
    for g in r["구"]:
        if " " in g["구"]:
            out.setdefault(g["구"].split()[0] + "시", []).append(g)
    for name, gus in AREA.items():
        out[name] = [g for g in r["구"] if g["구"] in gus]
    return {k: v for k, v in out.items() if len(v) > 1}


def city(q, r):
    """「수원 집값」처럼 구가 여럿인 도시를 말했으면 그 도시의 줄. 「안」에 구 이름이 들어 있다. 도시 전체 값이 아직 없으면 그 칸은 None이다."""
    for name, gus in groups(r).items():
        s = {"고양시": "고양(?!이(?!랑))", "전주시": "전주(?!보다|대비)"}.get(name, name.removesuffix("시"))  # 고양이 · 지난주(전주)와 헷갈리지 않게
        if name[:2] in q and re.search(rf"(?<![가-힣]){s}(?!동(?![가-힣])|[가-힣]*구(?![가-힣]))", q):
            whole = next((c for c in r.get("시") or [] if c["구"] == name), None) or {k: None for k in gus[0]} | {k: sum(g.get(k) or 0 for g in gus) for k in ("1년 거래", "석 달 거래", "앞해 석 달 거래")}
            return {**whole, "구": name, "안": [g["구"] for g in gus]}
    return None


def named(gu, q):
    """구 이름을 다 적었는지. 「남동구」를 동구로, 「강남구」를 남구로 읽지 않되 「부산남구」 「성남분당구」처럼 붙여 쓴 것은 읽는다."""
    *town, last = gu.split()
    ahead = "|".join([*(t for t in SIDO if len(t) > 1), *town, "[시도]", "이?랑"])
    return bool(re.search(rf"(?:(?<![가-힣])|(?:{ahead})){last}", q))


ELSE = {"고령": r"고령(?=\s*(?:자|화|인구|층|사회|운전))", "예산": r"(?:내|제|우리|총)\s*예산|예산(?=\s*(?:이|은|으로|안에|범위|\d))", "공주": r"공주(?=\s*(?:님|옷|처럼))"}  # 시군구 이름이 다른 뜻으로 쓰인 자리


def place(q, r):
    """질문에 나온 구나 동. (「구」·「동」, 줄) 또는 (None, None). 「서초」 「부평」처럼 구와 동의 줄임말이 같으면 구로 읽는다(「부평역」은 부평동). 구가 여럿인 도시도 「구」로 낸다(city)."""
    gus = {short(g["구"]) for g in r["구"]} | {short(k) for k in groups(r)}
    near = [d for d in r["동"] if re.sub(r"동(?:\d가)?$", "", d["동"]) in q]  # 전국에는 동이 수천 곳이라, 글자가 들어 있는 것만 꼼꼼히 본다
    for d in sorted(near, key=lambda d: (d["동"] not in q, -len(d["동"]), not beside(q, d), d["구"].split()[-1] not in q, -(d.get("거래") or 0))):  # 「강남구 신사동」을 은평구 신사동으로 읽지 않는다
        name = d["동"]
        if name in BARE and not beside(q, d):
            continue
        if len(name) > 1 and re.search(r"(?<![가-힣])" + name + r"(?!구(?![가-힣]))", q) or (
                re.fullmatch(r"[가-힣]{2,}동", name) and len(name) > 2 and (name[:-1] not in COMMON or name[:-1] + "역" in q) and re.search(r"(?<![가-힣])" + name[:-1] + (r"역" if name[:-1] in gus else r"(?![가-힣]*[구시군])"), q)):
            return "동", d
    for d in sorted(near, key=lambda d: (not beside(q, d), -(d.get("거래") or 0))):  # 「성수동」은 성수동1가와 2가로 나뉘어 있다. 거래가 많은 쪽으로
        if (m := re.fullmatch(r"([가-힣]+동)\d가", d["동"])) and re.search(rf"(?<![가-힣]){m[1]}(?!\s*\d)", q):
            return "동", d
    for d in sorted((d for d in r["동"] if (e := d["동"].split()[0]) != d["동"] and e in q), key=lambda d: (not beside(q, d), -(d.get("거래") or 0))):  # 「물금읍」은 리마다 나뉘어 있다
        if re.search(rf"(?<![가-힣]){d['동'].split()[0]}(?![가-힣]*[구시군])", q) and (len(d["동"].split()[0]) > 2 or beside(q, d)):  # 「서면」 「가면」처럼 짧은 이름은 도시를 함께 적었을 때만
            return "동", d
    for g in r["구"]:
        s = short(g["구"])
        if s not in q or s in ELSE and not named(g["구"], q) and re.search(ELSE[s], q):
            continue
        if named(g["구"], q) or (len(s) > 1 and s not in COMMON and re.search(r"(?<![가-힣])" + s + r"(?!동)", q)):
            return "구", g
    if c := city(q, r):
        return "구", c
    for d in sorted((d for d in r["동"] if (e := d["동"].split()[0]).endswith("읍") and e[:-1] in q and e[:-1] not in COMMON and len(e) > 2), key=lambda d: -(d.get("거래") or 0)):
        if d["동"].split()[0][:-1] not in BARE and re.search(rf"(?<![가-힣]){d['동'].split()[0][:-1]}\s*(?:아파트|집값|전세|매매)", q):  # 「물금 아파트」
            return "동", d
    return None, None


def found(q, nation):
    """질문에 나온 구나 동을 시도마다 찾은 것 [(시도, 「구」·「동」, 줄)]. 답할 만한 것부터. 구가 둘 이상 남으면(여러 도시의 「중구」) 고를 수 없는 것이다."""
    said = sidos_in(q)
    hit = [(k, *got) for k in nation if (not said or k in said) and (got := place(q, nation[k]))[0]]
    hit = [h for h in hit if h[1] == "동" and beside(q, h[2])] or hit
    if any(h[1] == "구" for h in hit):  # 「시흥 집값」은 시흥시다. 금천구 시흥동은 「시흥동」이라고 다 적었을 때만
        hit = [h for h in hit if h[1] == "구" or h[2]["동"] in q]
    hit = [h for h in hit if h[1] == "동" and h[2]["동"] in q] or hit  # 「목동」은 파주 목동동이 아니다
    return sorted(hit, key=lambda h: (h[0] != HERE, h[1] == "동" and FAMED.get(h[2]["동"], h[2]["구"]) != h[2]["구"], -(h[2].get("거래") or 0)))


def sidos_in(q):
    """질문에 나온 시도. 「경기도 광주」의 광주는 광주광역시가 아니다."""
    said = [k for k, p in SIDO.items() if re.search(p, q)]
    return [k for k in said if k != "광주"] if "경기" in said else said


OLD_GU = {"서구": ("서해구", "검단구"), "중구": ("제물포구", "영종구"), "동구": ("제물포구",)}


def renamed(q, nation):
    """2026년 7월에 없어진 인천의 구를 지금 이름으로. (고친 질문, 답에 앞세울 말)."""
    if HERE not in nation or not (HERE in q or any(re.search(rf"(?<![가-힣]){g['구']}", q) for g in nation[HERE]["구"])) or any(re.search(p, q) for k, p in SIDO.items() if k != HERE):
        return q, ""
    m = re.search(r"(?<![가-힣])(서구|중구|동구)", q)
    if not m or not {g["구"] for g in nation[HERE]["구"]} >= set(OLD_GU[m[1]]):
        return q, ""
    new = OLD_GU[m[1]]
    return q[:m.start()] + "랑 ".join(new) + q[m.end():], f"인천 {m[1]}는 2026년 7월에 {'와 '.join(new)}{'로 나뉘어 두 곳으로' if len(new) > 1 else '에 들어가 그 구로'} 답합니다. "


NICK = {"광교": ("이의동", "하동", "원천동"), "위례": ("창곡동", "학암동", "장지동"), "미사": ("망월동", "풍산동", "선동"), "운정": ("동패동", "목동동", "야당동", "와동동", "다율동"),
        "한강신도시": ("장기동", "운양동", "구래동", "마산동"),
        "신촌": ("대현동", "노고산동"), "이화여대": ("대현동",), "이대역": ("대현동",), "이대 앞": ("대현동",), "이대앞": ("대현동",), "홍대": ("서교동", "상수동"), "건대": ("자양동", "화양동"), "대학로": ("명륜2가",), "왕십리": ("행당동", "하왕십리동"), "서울대입구": ("봉천동",), "성신여대": ("돈암동",),
        "연신내": ("불광동", "갈현동", "대조동"), "은평뉴타운": ("진관동",), "고속터미널": ("반포동", "잠원동"), "고터": ("반포동", "잠원동"), "구로디지털단지": ("구로동",), "가산디지털단지": ("가산동",),
        "마곡나루": ("마곡동",), "수유리": ("수유동",), "강남역": ("역삼동",), "동인천": ("송현동",), "뚝섬": ("성수동1가",)}  # 신도시나 역, 대학 둘레를 부르는 이름과 그곳에 걸친 동. 거래가 많은 동부터
NICK_GU = {"광교": ("수원 영통구",), "위례": ("송파구", "성남 수정구", "하남시"), "미사": ("하남시",), "운정": ("파주시",), "한강신도시": ("김포시",),
           "신촌": ("서대문구", "마포구"), "이화여대": ("서대문구",), "이대역": ("서대문구",), "이대 앞": ("서대문구",), "이대앞": ("서대문구",), "홍대": ("마포구",), "건대": ("광진구",), "대학로": ("종로구",), "왕십리": ("성동구",), "서울대입구": ("관악구",), "성신여대": ("성북구",),
           "연신내": ("은평구",), "은평뉴타운": ("은평구",), "고속터미널": ("서초구",), "고터": ("서초구",), "구로디지털단지": ("구로구",), "가산디지털단지": ("금천구",),
           "마곡나루": ("강서구",), "수유리": ("강북구",), "강남역": ("강남구",), "동인천": ("제물포구",), "뚝섬": ("성동구",)}


def nicknamed(q, nation):
    """신도시나 역 둘레를 부르는 이름을 그곳에서 거래가 가장 많은 동으로 바꾼다. (고친 질문, 답에 앞세울 말)."""
    said = sidos_in(q.replace("서울대입구", ""))
    for name, dongs in NICK.items():
        if re.search(rf"(?<![가-힣]){name}(?!동|대교|강변)", q):
            if said and not any(d["동"] in dongs and d["구"] in NICK_GU[name] for k in said for d in nation.get(k, {}).get("동", [])):  # 「부산 신촌」은 서울이 아니다
                continue
            ds = sorted((d for r in nation.values() for d in r["동"] if d["동"] in dongs and d["구"] in NICK_GU[name]), key=lambda d: -d["거래"])
            if ds:
                top = f"{ds[0]['구']} {ds[0]['동']}"
                to = re.sub(rf"{name}(?:신도시|입구역|입구|역)?(?:\s*(?:근처|주변|인근|쪽|앞))?", top, q, count=1)
                if len(ds) == 1:
                    return to, f"{_un(name)} {_ro(top)} 답합니다. "
                return to, f"{_un(name)} {', '.join(d['구'] + ' ' + d['동'] if len({x['구'] for x in ds}) > 1 else d['동'] for d in ds)}에 걸쳐 있어, 거래가 가장 많은 {_ro(top)} 답합니다. "
    return q, ""


def places(q, r):
    """「부평구랑 남동구」처럼 나란히 말한 곳들. [(「구」·「동」, 줄)]."""
    out = []
    for part in re.split(r"(?:이랑|랑|하고|와|과|이나|보다|대|vs|VS)\s+|[,·/]", q):
        got = place(part, r)
        if got[0] and got not in out:
            out.append(got)
    return out


def spread(q, nation):
    """places와 같되 시도마다 찾아 모은다. 「송도랑 강남」처럼 시도가 달라도 된다. 같은 이름의 구가 여러 시도에 있으면 빈 목록."""
    out = []
    for part in re.split(r"(?:이랑|랑|하고|와|과|이나|보다|대|vs|VS)\s+|[,·/]", q):
        hit = found(part, nation)
        if sum(h[1] == "구" for h in hit) > 1:
            return []
        out += [h[1:] for h in hit[:1] if h[1:] not in out]
    return out


def uneven(q, nation):
    """「수원이랑 인천 중에 어디가 싸」처럼 시도 하나와 다른 시도의 도시나 구를 나란히 말했으면 {이름: 줄}. across가 그대로 읽는다. 아니면 빈 것."""
    said = sidos_in(q)
    if len(said) != 1 or said[0] not in nation:
        return {}
    out = {said[0]: nation[said[0]]}
    for part in re.split(r"(?:이랑|랑|하고|와|과|이나|보다|대|vs|VS)\s+|[,·/]", q):
        if not re.search(SIDO[said[0]], part) and (hit := found(part, nation)) and hit[0][1] == "구" and hit[0][0] != said[0] and sum(h[1] == "구" for h in hit) == 1:
            out[hit[0][2]["구"]] = hit[0][2] | {"지역": hit[0][2]["구"]}
    return out if len(out) > 1 else {}


def _pair(ps, q, r):
    """두 곳을 견준다. 값을 물었으면 1㎡ 가격, 아니면 1년 변화로."""
    name = lambda k, p: p["구"] if k == "구" else f"{p['구']} {p['동']}"  # noqa: E731
    split = [(k, p) for k, p in ps if p.get("안") and p.get("㎡당(만원)") is None]
    if split and r and all(len(gs := [g for g in r["구"] if g["구"] in p["안"]]) == len(p["안"]) and all(g.get("㎡당(만원)") for g in gs) for _, p in split) and len(ps) + sum(len(p["안"]) - 1 for _, p in split) <= 5:  # 「일산」처럼 두 구를 묶어 부르는 곳은 구마다 나란히 비교한다
        a = _pair([x for k, p in ps for x in ([("구", g) for g in r["구"] if g["구"] in p["안"]] if (k, p) in split else [(k, p)])], q, r)
        both = split[0][1]
        return a | {"답": f"{_un(both['구'])} 한데 합친 값이 없어 {', '.join(g.split()[-1] for g in both['안'])}로 나누어 답합니다. " + a["답"]} if a["됨"] else a
    rows = [(name(k, p), p["1년(%)"], p["㎡당(만원)"], p["전세가율(%)"], p.get("전세 1년(%)")) for k, p in ps]
    lease = re.search(r"전세(?!가율)", q) and all(x[4] is not None for x in rows)
    dear = (re.search(r"비싸|비싼|싸|싼|얼마|가격|높|낮", q) or any(x[1] is None for x in rows) and all(x[2] is not None for x in rows)) and not lease  # 거래가 적어 변화를 모르는 곳이 있으면 값으로 비교한다
    if re.search(r"전세(?!가율)", q) and re.search(f"{DEAR}|{CHEAP}|얼마", q) and not re.search(rf"{UP}|{DOWN}", q) and all(p.get(LEASE) for _, p in ps):
        ls = sorted(((name(k, p), p[LEASE]) for k, p in ps), key=lambda x: x[1], reverse=not re.search(CHEAP, q))
        text = (f"전세는 {_ga(ls[0][0])} {'더' if len(ls) == 2 else '가장'} {'쌉' if re.search(CHEAP, q) else '비쌉'}니다. 84㎡ 안팎 아파트 전세금의 중간값은 " + ", ".join(f"{n} {eok(v)}" for n, v in ls) + "입니다. "
                "최근 1년 동안 새로 맺은 전세 계약으로 계산했고, 갱신한 계약은 뺐습니다." + (" 1년 사이 전세 변화는 " + ", ".join(f"{x[0]} {pct(x[4])}" for x in rows if x[4] is not None) + "입니다." if any(x[4] is not None for x in rows) else ""))
        return _out(text, " · ".join(x[0] for x in rows) + " 전세 비교", _table(["곳", "84㎡ 안팎 전세금", "전세 1년", "전세가율"], [(name(k, p), eok(p[LEASE]), pct(p.get("전세 1년(%)")), "-" if p["전세가율(%)"] is None else f"{p['전세가율(%)']:.0f}%") for k, p in ps]),
                    [_bar("84㎡ 안팎 전세금 중간값", "만 원", [(n.split()[-1], v) for n, v in ls])], "집")
    col = 4 if lease else 2 if dear else 1
    if whole := [p for _, p in ps if p.get("안") and p.get("㎡당(만원)") is None]:
        return _no(f"{_un(', '.join(p['구'] for p in whole))} 구별 값만 있고 전체를 합친 값은 아직 계산해 두지 않아 비교하지 못합니다.") | {"예시": [f"{whole[0]['구'].removesuffix('시')} 집값", f"{whole[0]['안'][0]} 집값"]}
    if any(x[col] is None for x in rows):
        return _no("거래가 모자란 곳이 있어 비교하지 못했습니다.")
    cheap = dear and re.search(CHEAP, q) and not re.search(DEAR, q)
    top, *rest = sorted(rows, key=lambda x: x[col] if cheap else -x[col])
    same = len(rows) == 2 and top[col] == rest[0][col]
    if dear:
        text = f"아파트값은 1㎡로 치면 {top[0]}가 {top[2]:,}만 원으로 {'더' if len(rows) == 2 else '가장'} {'쌉' if cheap else '비쌉'}니다. " + ", ".join(f"{x[0]}는 {x[2]:,}만 원" for x in rest) + "입니다. "
        if same:
            text = f"아파트값은 1㎡로 치면 두 곳 모두 {top[2]:,}만 원입니다. "
        elif len(rows) == 2 and re.search(r"차이|격차", q):
            text += f"차이는 1㎡에 {abs(top[2] - rest[0][2]):,}만 원입니다. "
        text += ("지난 1년 변화는 " + ", ".join(f"{x[0]} {pct(x[1])}" for x in (top, *rest) if x[1] is not None) + "입니다." if any(x[1] is not None for x in rows) else "")
        text += "".join(f" {_un(x[0])} 거래가 적어 1년 사이의 변화를 계산하지 못했습니다." for x in rows if x[1] is None)
    else:
        what = "전세" if lease else "아파트값"
        text = f"지난 1년 {what} 변화는 {top[0]}가 {pct(top[col])}로 {'더' if len(rows) == 2 else '가장'} 높습니다. " + ", ".join(f"{x[0]}는 {pct(x[col])}" for x in rest) + "입니다. "
        if same:
            text = f"지난 1년 {what} 변화는 두 곳 모두 {pct(top[col])}입니다. "
        if lease and re.search(r"얼마|가격", q) and all(p.get("전세 84㎡(만원)") for _, p in ps):
            text = "84㎡ 안팎 아파트 전세금의 중간값은 " + ", ".join(f"{name(k, p)} {eok(p['전세 84㎡(만원)'])}" for k, p in ps) + "입니다. " + text
        text += f"{'매매가는 1㎡에' if lease else '1㎡ 값은'} " + ", ".join(f"{x[0]} {x[2]:,}만 원" for x in (top, *rest) if x[2] is not None) + "입니다."
    text = re.sub(r"(?<=동)(가|는)(?=\s)", lambda m: {"가": "이", "는": "은"}[m[1]], text)
    lines = _table(["곳", "1년", "㎡당(만 원)", "전세가율"], [(x[0], pct(x[1]), "-" if x[2] is None else f"{x[2]:,}", "-" if x[3] is None else f"{x[3]:.0f}%") for x in rows])
    return _out(text, " · ".join(x[0] for x in rows) + " 비교", lines, [_bar("1㎡ 값" if dear else f"{'전세' if lease else '아파트값'} 1년 변화", "만 원" if dear else "%", [(x[0].split()[-1], x[col]) for x in (top, *rest)])], "집")


def quarter(k):
    return f"{k[:4]}년 {k[-1]}분기"


def gain(v):
    return f"{abs(v):.0f}%만큼 {'이득이었' if v >= 0 else '손해였'}"


def bought(r, years=None):
    """샀을 때와 전세로 살았을 때."""
    t = [x for x in r["샀으면"] if x["굴린 이자"] == 0.03]
    if not t:
        return _no("산 값과 전세금, 판 값이 모두 있는 거래가 모자라 비교하지 못했습니다.")
    x = next((x for x in t if x["해"] == years), None) or min(t, key=lambda x: abs(x["해"] - (years or 4)))
    y5 = next((v for v in r["샀으면"] if v["해"] == x["해"] and v["굴린 이자"] == 0.05), None)
    text = (f"{r['지역']}에서는 아파트를 사서 {x['해']}년 뒤에 판 쪽이 전세로 지낸 쪽보다 나았던 경우가 {x['산 쪽이 나은 비율(%)']:.0f}%입니다. "
            f"{quarter(x['처음'])}~{quarter(x['끝'])}에 아파트를 산 {x['견준 수']:,}건을 살펴본 결과입니다. 대출 없이 샀고, 남는 돈에는 한 해 3% 이자가 붙는다고 가정했습니다. ")
    if y5:
        text += f"이자를 5%로 잡으면 {y5['산 쪽이 나은 비율(%)']:.0f}%입니다. "
    q = x["분기별"]
    best, worst = max(q, key=q.get), min(q, key=q.get)
    text += (f"결과는 언제 샀느냐에 따라 크게 달랐습니다. {quarter(best)}에 산 집은 전세로 지낸 것보다 처음 집값의 {gain(q[best])}고, "
             f"{quarter(worst)}에 산 집은 {gain(q[worst])}습니다.")
    rows = [(f"{v['해']}년", f"{v['굴린 이자']:.0%}", f"{v['산 쪽이 나은 비율(%)']:.0f}%", pct(v["차이 가운데(%)"]),
             f"{pct(v['나쁜 10%'])} ~ {pct(v['좋은 10%'])}") for v in r["샀으면"]]
    lines = _table(["보유", "이자", "산 쪽이 나음", "차이 가운데", "나쁜 10% ~ 좋은 10%"], rows)
    lines += ["", "- 차이는 산 쪽의 재산이 전세 쪽보다 얼마나 많은지를 처음 집값의 %로 나타낸 것입니다.",
              "- 산 쪽에는 취득세 · 중개보수 · 재산세(어림) · 수리비(어림)를 넣었습니다. 대출 이자와 양도세는 뺐습니다.",
              "- 전세 자료가 2011년부터라 집값이 낮던 2011~2016년에 산 경우가 많이 들어 있습니다. 그래서 오래 보유한 결과일수록 실제보다 좋아 보입니다."]
    q = {f"{k[:4]}-{int(k[-1]) * 3 - 2:02d}": v for k, v in x["분기별"].items()}
    return _out(text, f"{r['지역']} 아파트, 샀을 때와 전세로 살았을 때", lines,
                [_line(f"집을 산 시기별, {x['해']}년 뒤 산 쪽이 더 번 정도(처음 집값 대비)", "%", {"산 쪽": q})], "집")


def keeps(r):
    p = r["이어짐"]
    if not p:
        return _no("비교할 동이 모자라 계산하지 못했습니다.")
    less = p["많이 오른 동의 다음 2년(%)"] < p["모든 동의 다음 2년(%)"]
    text = (f"{r['지역']}에서 2년 동안 많이 오른 동은 그다음 2년에는 {'다른 동만큼 오르지 못했습니다' if less else '다른 동보다 더 올랐습니다'}. "
            f"많이 오른 동(상위 20%)은 그다음 2년 동안 평균 {p['많이 오른 동의 다음 2년(%)']:+.1f}%, "
            f"전체 동은 평균 {p['모든 동의 다음 2년(%)']:+.1f}% 움직였습니다. 앞 2년과 다음 2년의 순위가 얼마나 이어졌는지 수치로 보면 평균 {p['상관 평균']:.2f}입니다"
            "(1이면 순위가 그대로 이어지고, 0이면 관계가 없고, 음수면 뒤집혔다는 뜻입니다).")
    return _out(text, f"{r['지역']}에서 많이 오른 동이 계속 올랐는지",
                [f"- 비교한 분기 {p['분기 수']}개, 상관이 양수였던 분기 {p['상관이 양인 분기(%)']}%", "- 분기마다 기간이 겹치므로 서로 독립된 결과는 아닙니다."],
                [_line("앞 2년과 다음 2년 순위의 상관", "", {"상관": {f"{v['분기'][:4]}-{int(v['분기'][-1]) * 3 - 2:02d}": v["상관"] for v in p["분기별"]}})], "집")


def short(name):
    """「성남 분당구」 → 「분당」."""
    return re.sub(r"(?:시|군|구|동|읍|면|리)$", "", name.split()[-1])


def same_dongs(q, nation):
    """「강남구 신사동 전세가 은평구 신사동보다 비싸?」처럼 구와 동을 함께 적은 곳이 둘 이상이면 [("동", 줄)]. 하나라도 자료에 없으면 빈 목록."""
    said = list(dict.fromkeys(re.findall(r"(?<![가-힣])([가-힣]{1,4}구)\s*([가-힣]{1,5}동)(?![가-힣]*구)", q)))
    if len(said) < 2 or len({d for _, d in said}) > 1:  # 동 이름이 다르면 places가 읽는다
        return []
    hit = [next((d for r in nation.values() for d in r["동"] if d["구"].split()[-1] == gu and d["동"] == dong), None) for gu, dong in said]
    return [("동", d) for d in hit] if all(hit) else []


def beside_each(q, nation):
    """「부평 계양 집값 비교」 「수원 화성 어디가 비싸」. 이음말 없이 나란히 적은 두 곳 사이에 「이랑」을 넣는다. 「성남 분당」처럼 한 곳이 다른 곳에 들어 있으면 그대로."""
    m = re.match(r"\s*([가-힣]{2,5})\s+([가-힣]{2,5})\s+(?=.*(?:집값|아파트|전세|매매|비싸|비싼|싸|싼|올랐|비교))", q)
    if not m or m[2].endswith("동") or any(re.search(p, w) for p in SIDO.values() for w in m.groups()):  # 「마포 도화동」은 한 곳이다
        return q
    hits = [found(w, nation) for w in m.groups()]
    got = [[h[2] for h in hit if h[1] == "구"] or [h[2] for h in hit[:1] if not re.search(r"구$", m[1])] for hit in hits]
    if any(len(g) != 1 for g in got):
        return q
    a, b = got[0][0], got[1][0]
    inside = {a["구"], *a.get("안", [])}
    if any(d["구"] in inside and d["동"].startswith(m[2]) for x in nation.values() for d in x["동"]):  # 「분당 정자」
        return q
    if a["구"] == b["구"] or b["구"] in a.get("안", []) or a["구"] in b.get("안", []) or set(a.get("안", [])) & set(b.get("안", [])):
        return q
    return f"{m[1]}이랑 {m[2]} {q[m.end():]}"


def twins(q, nation):
    """「남구 집값」처럼 시도를 말하지 않은 구가 여러 시도에 있으면 그 구를 모두 나란히. 그런 질문이 아니면 None."""
    if sidos_in(q) or re.search(rf"{BOUGHT}|{PLACE_RANK}|{FEWER}|{DEALS}|월세|원룸|자취|\d{{4}}\s*년|\d+\s*년|전세가율|동네|동은|규칙|계속", q):
        return None
    hit = [h for h in found(q, nation) if h[1] == "구"]
    if len(hit) < 2 or len({h[2]["구"] for h in hit}) > 1:
        return None
    gu, lease = hit[0][2]["구"], bool(re.search(r"전세", q)) and not re.search(r"집값|매매", q)
    col, year, word = (LEASE, "전세 1년(%)", "전세금") if lease else (DEAL, "1년(%)", "매매가")
    rows = sorted(((f"{k} {gu}", p) for k, _, p in hit if p.get(col)), key=lambda r: -r[1][col])
    if len(rows) < 2:
        return None
    text = (f"{_un(gu)} {', '.join(n.split()[0] for n, _ in rows)}에 모두 있어 나란히 답합니다. 84㎡ 안팎 아파트 {word}의 중간값은 " + ", ".join(f"{n} {eok(p[col])}" for n, p in rows) + "입니다. "
            "1년 사이 변화는 " + ", ".join(f"{n} {pct(p[year])}" for n, p in rows if p.get(year) is not None) + "입니다." + "".join(f" {_un(n)} 거래가 모자라 변화를 계산하지 못했습니다." for n, p in rows if p.get(year) is None))
    if gu in OLD_GU and HERE in nation:
        text += f" 인천의 옛 {_un(gu)} 2026년 7월에 {'와 '.join(OLD_GU[gu])}{'로 나뉘었습니다' if len(OLD_GU[gu]) > 1 else '에 들어갔습니다'}."
    return _out(text, f"여러 도시의 {gu} {word}", _table(["곳", "84㎡ 매매", "84㎡ 전세", "집값 1년", "전세 1년"], [(n, *("-" if p.get(c) is None else eok(p[c]) for c in (DEAL, LEASE)), pct(p["1년(%)"]), pct(p.get("전세 1년(%)"))) for n, p in rows]),
                [_bar(f"84㎡ 안팎 아파트 {word}", "만 원", [(n, p[col]) for n, p in rows])], "집") | {"예시": [f"{rows[0][0]} 집값", f"{rows[-1][0]} 집값"]}


def pick(q, nation):
    """질문의 시도. 말하지 않았으면 구 · 시 · 동 이름으로 찾고, 여러 곳이면 고르지 않는다. (요약, 못 하는 까닭)."""
    said = sidos_in(q)
    if re.search("전국|수도권", q) or len(said) > 1:
        if gone := [k for k in said if k not in nation]:
            return None, f"{', '.join(gone)} 집값 자료는 아직 다 모으지 못해 비교하지 못합니다. 지금은 {', '.join(nation)} 집값을 볼 수 있고, 나머지 지역도 날마다 차례로 더하고 있습니다."
        return None, "집값은 한 번에 시도 한 곳씩만 답할 수 있습니다. 예: 「서울 집값」"
    if said:
        if said[0] == "광주" and "광주" not in nation and "경기" in nation:
            said = ["경기"]  # 어느 광주인지는 home이 밝힌다
        if said[0] in nation:
            return nation[said[0]], ""
        return None, f"{said[0]} 집값 자료는 아직 다 모으지 못했습니다. 지금은 {', '.join(nation)} 집값을 볼 수 있고, 나머지 지역도 날마다 차례로 더하고 있습니다."
    hit = found(q, nation)  # 「강남구 논현동」은 인천에도 논현동이 있지만 함께 말한 구가 있는 서울이다
    same = [h[0] for h in hit if h[1] == "구"]
    if len(same) > 1:
        return None, f"{', '.join(same)}에 같은 이름의 구가 있습니다. 시도 이름을 함께 적어 주세요. 예: 「{same[0]} {hit[0][2]['구']} 집값」"
    return nation.get(hit[0][0] if hit else HERE) or next(iter(nation.values())), ""


def elsewhere(q, nation, town):
    """자료가 없는 시도의 도시나 구를 물었으면 그 까닭. 「수원 집값」에 인천 값을 내밀지 않는다. 그런 곳을 말하지 않았으면 빈 문자열."""
    if town is None:
        return ""
    if said := [p for p in SIDO.values() if re.search(p, q)]:  # 「천안이랑 대전 집값」에 대전 값만 내밀지 않는다
        have = {str(g["구"]).split()[-1] for r in nation.values() for g in r.get("구", [])}  # 광주 광산구처럼 시도 이름이 자료마다 다른 곳은 구 이름으로 안다
        got = town.find(re.sub("|".join(said), " ", q))[0] if re.search(r"비교|어디|보다|이랑|랑\s|하고", q) else []
        for cands in [] if isinstance(got, str) else got:
            level, rows = cands[0]
            if level == "시군구" and len(cands) == 1 and str(town.t.at[min(rows), "시군구"]).split()[-1] not in have and not {town.t.at[min(rows), "시도"]} & (set(nation) | set(sidos_in(q))) and any(len(short(w)) > 1 and short(w) in q for w in str(town.t.at[min(rows), "시군구"]).split()):
                return f"{town.label(level, rows)} 집값 자료는 아직 모으지 못해 비교하지 못합니다. 지금은 {', '.join(nation)} 집값을 볼 수 있고, 나머지 지역도 날마다 차례로 더하고 있습니다."
        return ""
    ours = [got for r in nation.values() if (got := place(q, r))[0]]
    if any(kind == "구" or beside(q, p) for kind, p in ours):
        return ""
    got = town.find(re.sub(r"(?:사상|수영)\s*(?=최|처음|장)", " ", q))[0]
    for cands in [] if isinstance(got, str) else got:
        level, rows = cands[0]
        sidos = {town.t.at[min(c[1]), "시도"] for c in cands}
        if ours and (len(cands) > 1 or level == "동" and not any(re.search(rf"(?<![가-힣]){short(w)}", q) for w in str(town.t.at[min(rows), "시군구"]).split() if len(short(w)) > 1)):
            continue  # 「부천 중동」은 마포구 중동이 아니다. 도시를 함께 말하지 않았으면 자료가 있는 곳으로 답한다
        typed = level == "시군구" or any(re.sub(r"\d[\d·]*(?=[동읍면]$)", "", town.t.at[i, "동"]) in q for i in rows)  # 「○○동」이라고 다 적지 않은 동 이름은 흔한 말일 수 있다
        if level in ("시군구", "동") and typed and not sidos & set(nation):
            name = town.label(level, rows) if len(cands) == 1 else f"{', '.join(sorted(sidos))}에 있는 {town.label(level, rows, True)}"
            return f"{name} 집값 자료는 아직 모으지 못했습니다. 지금은 {', '.join(nation)} 집값을 볼 수 있고, 나머지 지역도 날마다 차례로 더하고 있습니다."
        if level == "동" and typed and not ours and len(cands) == 1:  # 「명동 집값」에 인천 값을 내밀지 않는다
            gu = str(town.t.at[min(rows), "시군구"])
            return f"{town.label(level, rows)}은 최근 1년 아파트 거래가 적어 값을 계산해 두지 않았습니다. {gu} 전체로는 답할 수 있습니다. 예: 「{next(iter(sidos))} {gu} 집값」"
    station = re.search(r"(?<![가-힣])([가-힣]{2,7}(?:역|대학교|대)(?=\s*(?:근처|주변|인근|부근|둘레|앞|쪽))|[가-힣]{2,7}역)(?=\s|$|[에은이가의을,?])", q)
    if not ours and not got and station and not re.search(r"(?:지|구|전|권|광|무|영|세|내|통|하철|전철|기차)역$|역세권", station[1]):
        return f"「{station[1]}」{'이' if (ord(station[1][-1]) - 0xAC00) % 28 else '가'} 어느 동네인지 찾지 못했습니다. 구나 동 이름으로 물어보세요. 예: 「부평동 집값」"
    return ""


def namesakes(q, nation, town=None):
    """구를 말하지 않은 동이 다른 구에도 있으면 어느 쪽으로 답하는지. 「논현동 집값」 → 「같은 이름이 서울 강남구에도 있지만, 인천 남동구로 답합니다.」"""
    r = pick(q, nation)[0]
    if r is None or len(places(q, r)) > 1:
        return ""
    kind, p = place(q, r)
    if kind == "동" and p["동"] not in q and re.search(r"동\d가$", p["동"]):
        base = p["동"][:-2]
        if sum(re.fullmatch(rf"{base}\d가", d["동"]) is not None and d["구"] == p["구"] for d in r["동"]) > 1:
            return f"{base}은 {'·'.join(sorted(d['동'][-2:] for d in r['동'] if re.fullmatch(rf'{base}\d가', d['동']) and d['구'] == p['구']))}로 나뉘어 있어, 거래가 가장 많은 {p['동']}로 답합니다. "
    if kind == "동" and " " in p["동"] and p["동"] not in q and (base := p["동"].split()[0]).removesuffix("읍") in q:
        if sum(d["구"] == p["구"] and d["동"].startswith(base + " ") for d in r["동"]) > 1:
            return f"{base}은 리마다 따로 계산해 두어, 거래가 가장 많은 {p['동'].split()[-1]}로 답합니다. "
        return f"{base}에서는 거래가 모인 {p['동'].split()[-1]}로 답합니다. "
    if kind != "동" or beside(q, p):
        return ""
    said = any(re.search(x, q) for x in SIDO.values())
    other = [f"{k} {d['구']}" for k, v in nation.items() if not said or v is r for d in v["동"] if d["동"] == p["동"] and d is not p]
    got = town.find(p["동"])[0] if town and not said else ""  # 「중동 집값」의 부천 중동처럼 집값 자료가 아직 없는 도시의 동
    cands = sorted(got[0], key=lambda c: -town.total(c[1], ["인구"])) if got and not isinstance(got, str) else []
    far = [f"{town.t.at[min(rows), '시도']} {town.t.at[min(rows), '시군구']}" for _, rows in cands if town.t.at[min(rows), "시도"] not in nation
           and not ("광주" in nation and town.t.at[min(rows), "시도"] == "전남광주" and re.fullmatch(r"[동서남북]구|광산구", town.t.at[min(rows), "시군구"] or ""))]  # 동네 표에는 광주가 전남과 합쳐져 있다
    if cands and town.t.at[min(cands[0][1]), "시도"] in nation:  # 사람이 가장 많은 곳이 여기면 다른 도시까지 말하지 않는다(「송도」와 포항 송도동)
        far = []
    other += far[:2]
    return f"같은 이름이 {', '.join(other)}{' 등' if len(far) > 2 else ''}에도 있지만, {r['지역']} {p['구']}로 답합니다. " if other else ""


def names(nation):
    """답할 수 있는 시도 · 구 · 동 이름과 그 줄임말."""
    out = {n for p in SIDO.values() for n in p.split("|")} | {*SIDO, "경상도", "전라도", "충청도", "경기도", "강원도", "제주도", "특별시", "광역시", "전국", "수도권"}
    for r in nation.values():
        for n in [g["구"] for g in r["구"]] + [d["동"] for d in r["동"]] + list(groups(r)):
            out |= {n, *n.split(), short(n), re.sub(r"(?<=동)\d가$", "", n)}
    return {n for n in out if len(n) > 1 and (n in AREA or n not in COMMON)}


def near_gwangju(q, nation):
    """「광주시 경안동 전세」. 그 동이나 읍이 경기 광주시에만 있으면 경기 광주로 읽는다."""
    m = re.search(r"(?<![가-힣])광주시?\s+([가-힣]{2,4}[동읍면])(?![가-힣])", q)
    if not m or not {"경기", "광주"} <= set(nation) or "경기" in q:
        return q
    near, far = ({d["동"].split()[0] for d in nation[k]["동"] if k == "광주" or d["구"] == "광주시"} for k in ("경기", "광주"))
    return f"{q[:m.start()]}경기 광주시 {q[m.start(1):]}" if m[1] in near - far else q


def home(q, nation, town=None):
    """집값 답. 답에 넣지 못한 말이 있으면 맨 앞에서 밝힌다."""
    q = re.sub(rf"(?<![가-힣])({'|'.join(SIDO)})(?:특별시|광역시|시)?(?!진구)\s*(?=[가-힣]{{1,3}}[구군](?![가-힣]))", r"\1 ", q)  # 「부산남구」
    q = near_gwangju(q, nation)
    q = re.sub(r"(?<![가-힣])온양(?:시내|온천)?(?=\s|에|은|의|쪽)", "아산", q) if not re.search("울산|울주", q) else q  # 온양읍은 울산에도 있지만 「온양」이라고만 하면 아산의 옛 이름이다
    from .left import THEN, lead, money_left  # left가 planner를, data가 이 파일을 불러와 위에서 부르면 서로 물린다
    if (nick := nicknamed(q, nation))[1]:
        a = home(nick[0], nation, town)
        return a | {"답": nick[1] + a["답"]} if a["됨"] else a
    q = beside_each(re.sub(r"(?<=[가-힣]{2})신도시", "", q), nation)  # 「검단신도시」는 검단으로
    if ps := same_dongs(q, nation):
        a = _pair(ps, q, None)
        if a["됨"] and re.search(r"전세(?!가율)", q) and (lost := [p for _, p in ps if not p.get(LEASE)]):
            a["답"] = f"{', '.join(p['구'] + ' ' + p['동'] for p in lost)}은 최근 1년 동안 새로 맺은 84㎡ 안팎 전세 계약이 모자라 전세금을 내지 못해, 매매가로 비교합니다. " + a["답"]
        return a
    if why := elsewhere(q, nation, town):
        if not (m := re.search(r"(?<![가-힣])(?:서구|동구)(?=[은는이가의에\s?]|$)", q)) or not renamed(f"{HERE} {q}", nation)[1]:
            return _no(why)
        a = home(f"{HERE} {q}", nation, town)  # 「서구」는 여러 도시에 있다. 자료가 있는 인천으로 답하고 밝힌다
        return a | {"답": f"{m[0]}는 여러 도시에 있어, 집값 자료가 있는 {HERE}으로 답합니다. " + a["답"]} if a["됨"] else a
    trade = bool(re.search(BOUGHT, q))
    left = [w for w in money_left(renamed(q, nation)[0], names(nation), trade=trade) if not (w.startswith("거래") and counted(q))]
    a = _home(q, nation, left)
    if a["됨"] and "전세금의 차이" in a["읽은 뜻"]:
        left = [w for w in left if not re.search(r"차이|갭|비싸|싸|높|낮|배", w)]
    station = re.search(r"(?<![가-힣])([가-힣]{2,4})역(?=\s|$|[에은이가의을,?])", q)
    near = f"{station[1]}역 둘레만 따로 계산한 값은 없어 {station[1]}동으로 답합니다. " if station and a["됨"] and f" {station[1]}동" in a["답"] and "역" in left else ""
    if station and a["됨"] and not near and f"{station[1]}시" in a["답"] and "역" in left:
        near = f"{station[1]}역 둘레만 따로 계산한 값은 없어 {station[1]}시로 답합니다. "
    if station and a["됨"] and not near and f"{station[1]}구" in a["답"] and "역" in left:
        near = f"{station[1]}역 둘레만 따로 계산한 값은 없어 {station[1]}구로 답합니다. "
    if near:
        left = [w for w in left if not re.fullmatch(r"역|근처|주변|둘레|인근|앞", w)]
    if a["됨"] and re.search(r"평당|한\s*평", q) and "1㎡" in a["답"]:
        a["답"] = by_pyeong(a["답"])
        left = [w for w in left if not re.fullmatch(r"평당|한|평|한\s*평\w*|평에", w)]
    if a["됨"] and "코로나19 전" in a["읽은 뜻"]:
        left = [w for w in left if not re.match(rf"{COVID}|이전|이후|전후|터지|끝나|번지|직전|직후|시작|유행|비하", w)]
    left = [w for w in left if w != "앞으"]  # 「앞으로」. 앞날은 알 수 없다고 이미 밝힌다
    if a["됨"] and budget(q):
        left = [w for w in left if w not in ("아래", "밑", "안", "안쪽", "넘지", "넘는", "않는", "이상", "초과", "미만", "이하", "이상인", "이하인", "미만인", "초과인", "초과하는", "넘고", "넘어", "넘어가는", "사이", "사이인", "부터")]
    if a["됨"] and counted(q):
        left = [w for w in left if w not in ("채", "건")]
    if a["됨"] and "월세" in a["읽은 뜻"]:
        left = [w for w in left if not re.search(r"월세|자취|원룸|오피스텔|빌라|\d*만", w)]
    if a["됨"] and re.search(r"거래 변화|에서 전세", a["읽은 뜻"]):
        left = [w for w in left if not re.search(r"거래|줄|^준$|늘|정도|군데|비교|^갈$", w)]
    if a["됨"] and re.search(r"전세(?!가율)", q) and "전세" not in a["답"]:
        a["답"] += " 전세가 얼마나 올랐는지는 구 이름을 함께 적어 물어보세요."
    if a["됨"] and "전세" in q and "전세는 1년 사이" in a["답"] and "1년 변화로 대신" not in a["답"] and re.search(r"(?<!\d)(?:[2-9]|1\d)\s*년(?=\s*(?:동안|간|사이|새|전|내내|만에))|(?<!\d)\d\s*(?:개월|달)(?=\s*(?:동안|간|사이|새|전|만에))|반\s*년", q):  # 「강남구 전세 5년 동안 얼마나 올랐어」에 말없이 1년의 변화로 답하던 것
        a["답"] = "전세의 변화는 1년 사이의 것만 계산해 두어 그 값으로 답합니다. " + a["답"]
    left = [w for w in left if w != "지난" or not re.search(r"지난\s*\d", q)]
    many = a.pop("여러 시도", False)
    if a.pop("전국으로", False):
        many, cut = True, len(NOT_AHEAD) if a["답"].startswith(NOT_AHEAD) else 0
        if not a["답"][cut:].startswith("전국 집값은 아직"):
            a["답"] = a["답"][:cut] + "지역 이름이 없어 전국으로 답합니다. " + a["답"][cut:]
    if a["됨"] and " 거래 변화" not in a["읽은 뜻"] and not re.search("수도권|전국", q) and not many and not any(re.search(p, q) for p in SIDO.values()) and not any(place(q, r)[0] for r in nation.values()):
        cut = len(NOT_AHEAD) if a["답"].startswith(NOT_AHEAD) else 0
        a["답"] = a["답"][:cut] + HERE_NOTE + a["답"][cut:]
    if a["됨"] and re.match(r".*?\d{4}년에 팔린", a["답"]):  # 그해 값으로 답했으니 못 넣은 것이 아니다
        left = [w for w in left if not re.fullmatch(THEN, w)]
    elif a["됨"] and then_year(q, 0) is not None:
        then = [w for w in left if re.fullmatch(THEN, w)]
        left = [w for w in left if w not in then]
        a["답"] = lead(then, "그때 얼마였는지는 아직 계산해 두지 않아 지금 값과 그동안의 변화로 답합니다.") + a["답"]
    twin = namesakes(q, nation, town) if a["됨"] else ""
    this = [w for w in left if re.fullmatch(rf"올해|금년|{now_kst().year}\s*년", w)]
    if this and a["됨"] and "1년 사이" in a["답"]:
        left = [w for w in left if w not in this]
        a["답"] = "올해 들어서의 변화는 따로 계산해 두지 않아 지난 1년의 변화로 답합니다. " + re.sub(r"「[^」]*」[은는] 답에 넣지 못했습니다\. 1년 변화로 대신 답합니다\. ", "", a["답"])
    if a["됨"] and "1년 사이" in a["답"] and now_kst().month == 1 and any(w in ("작년", "지난해") for w in left):  # 1월에는 지난 1년이 거의 그대로 지난해다
        left = [w for w in left if w not in ("작년", "지난해")]
        a["답"] = "지난해 한 해는 최근 1년과 거의 겹쳐, 1년 사이의 변화로 답합니다. " + a["답"]
    if a["됨"] and "최근 1년 아파트 매매가" in a["답"] and now_kst().month == 1 and any(w in ("작년", "지난해") for w in left):
        left = [w for w in left if w not in ("작년", "지난해")]
        a["답"] = "지난해 한 해는 최근 1년과 거의 겹쳐, 최근 1년의 거래로 답합니다. " + a["답"]
    if left and a["됨"]:
        a["답"] = lead(left, "아파트 실거래 자료로 알 수 있는 것만 답합니다.") + a["답"]
    else:  # 못 찾은 동네 이름은 거절하는 까닭에 이미 들어 있다
        a["답"] = lead([w for w in left if not re.search(r"(?:구|동|군|읍|면)$", w) or w == "학군"], after="") + a["답"]
    if a["됨"] and sidos_in(q) == ["광주"] and "광주" not in nation and "광주시" in a["답"]:
        near += "광주광역시 집값 자료는 아직 모으는 중이라, 이름이 같은 경기 광주시로 답합니다. "
    a["답"] = near + twin + a["답"]
    if a["됨"] and "전세가율" in q and (m := re.match(r"((?:[^.]*?(?:답합니다|못했습니다)\.\s*)*)(\S[^.]*?) 아파트값은 (.*?) ?전세금은 매매가의 (\d+)%쯤입니다\.", a["답"])):  # 「부평구 전세가율」에는 전세가율부터
        a["답"] = f"{m[1]}{m[2]} 아파트의 전세금은 매매가의 {m[4]}%쯤입니다(전세가율). 아파트값은 {m[3]}{a['답'][m.end():]}"
    elif a["됨"] and "전세가율" in q and (m := re.match(r"((?:[^.]*?(?:답합니다|못했습니다)\.\s*)*)(\S[^.]*?)의 84㎡ 안팎 아파트는 (.*?) ?전세금은 매매가의 (\d+)%쯤입니다\.", a["답"])):  # 「부평 전세가율 얼마야」
        a["답"] = f"{m[1]}{m[2]} 아파트의 전세금은 매매가의 {m[4]}%쯤입니다(전세가율). 84㎡ 안팎 아파트는 {m[3]}{a['답'][m.end():]}"
    if a["됨"] and re.search(r"왜|이유|원인|때문", q):
        a["답"] += " 왜 그런지는 이 자료로 알 수 없습니다."
    return a


M2 = 3.305785  # 한 평은 3.3㎡


def by_pyeong(text):
    """1㎡ 값을 적은 답을 한 평 값으로 바꾼다. 줄 세우거나 비교한 답은 값이 모두 1㎡ 값이고, 한 곳의 답은 「1㎡로 치면」 뒤의 것만 그렇다."""
    turn = lambda m: eok(int(m[1].replace(",", "")) * M2)  # noqa: E731
    if re.search(r"1㎡ 값이 가장|아파트값은 1㎡로 치면", text):
        text = re.sub(r"([\d,]+)만 원", turn, text)
    else:
        text = re.sub(r"(?<=1㎡로 치면 )([\d,]+)만 원|(?<=1㎡에 )([\d,]+)만 원", lambda m: turn(m if m[1] else {1: m[2]}), text)
    return re.sub(r"1㎡(?=로| 값|에)", "3.3㎡(한 평)", text)


SPAN = r"(\d+|한|두|석|세|넉|네)\s*(년|해|달|개월)(?!\s*(?:뒤|후))"
PLACE_RANK = r"동네|(?:어느|무슨|어떤|[은는한싼린른진높낮던뛴된준](?<!광진)(?<!부산진)(?<!\s진)(?<!^진))\s*(?:아파트\s*)?지역|(?:어느|무슨|어떤)\s*(?:구|동|곳|데)(?![가-힣]*역)|동별|구별|(?:[은는한싼린른높낮든난뛴준]|진(?<!광진)(?<!부산진)(?<!\s진)(?<!^진)|비싸게)\s*(?:구|동|곳|데)(?=[은는이가을를\s?.!]|$)"
CITIES = r"(?:어느|무슨|어떤|[은는한싼린른진뛴](?<!광진)(?<!부산진)(?<!\s진)(?<!^진)(?<!당진)(?<!강진)(?<!울진))\s*(?:시|군|도시)(?=[은는이가을를\s?.!]|$)|시별"  # 「경기도에서 제일 싼 시」
DEAR, CHEAP = r"비싸|비싼|비쌌|비쌀", r"(?<!비)(?:싼|싸|쌌|쌀)|저렴"
DOWN, UP = r"떨어|내린|내렸|하락|덜\s*오른|덜\s*올랐", r"오른|올랐|오르|상승|뛴|뛰었"


STILL = r"[안못]\s오른"  # 「별로 안 오른 동네」


def each(gs, key):
    """「일산동구 23.9%, 일산서구 26.6% 내렸습니다」. 오른 곳과 내린 곳이 섞였으면 부호로 적는다."""
    name, same = lambda g: g["구"].split()[-1], len({g[key] > 0 for g in gs}) == 1 and all(abs(g[key]) >= .05 for g in gs)  # noqa: E731
    return ", ".join(f"{name(g)} {abs(g[key]):.1f}%" for g in gs) + (" 올랐습니다" if gs[0][key] > 0 else " 내렸습니다") if same else ", ".join(f"{name(g)} {pct(g[key])}" for g in gs) + "입니다"


def asked_span(q, have):
    """질문이 말한 「3년」 「석 달」. (자료 칸 이름, 말한 그대로). 그 칸이 없으면 (None, 말한 그대로), 말하지 않았으면 (None, "")."""
    if m := re.search(MIXED, q):
        n = (int(m[1]) if m[1].isdigit() else COUNT[m[1]]) * 12 + int(m[2] or 6)
        key = "1년 6개월(%)" if n == 18 else ""
        return (key if key in have else None), m[0]
    m = re.search(SPAN, q)
    if not m:
        return None, ""
    n = int(m[1]) if m[1].isdigit() else {"한": 1, "두": 2, "석": 3, "세": 3, "넉": 4, "네": 4}[m[1]]
    unit = "년" if m[2] in ("년", "해") else "달"
    if unit == "달" and n % 12 == 0:
        n, unit = n // 12, "년"
    key = "1년 6개월(%)" if (n, unit) == (18, "달") else f"{n}{unit}(%)"
    return (key if key in have else None), m[0]


INF = float("inf")
_EOK = r"(\d+(?:\.\d+)?)\s*억(?:\s*(\d)\s*천|\s*(\d{3,4})(?:\s*만)?)?"


def edge(rest):
    """금액 바로 뒤의 말이 어느 쪽을 가리키는지. 「이상」 「초과」 「미만」, 나머지(이하 · 안 넘는 · 말하지 않음)는 「이하」."""
    m = re.match(r"\s*(?:만\s*)?원?\s*(?:을|를|이|은|는)?\s*(?:(이상|부터|위로)|(초과|넘(?!지)|보다\s*(?:비싼|비싸|높))|(미만|보다\s*(?:싼|싸|낮|저렴)))", rest)
    return "이하" if not m else "이상" if m[1] else "초과" if m[2] else "미만"


def budget(q):
    """「5억」 「2억 5천」 「3억대」 「10억 넘는」 「5억에서 7억 사이」를 만 원으로. (아래, 위) 또는 None. 딱 그 값을 빼는 「넘는」과 「미만」은 0.5만 원을 비켜 둔다."""
    q = re.sub(r"(?<![\d.])(\d{1,2})\s*(?=[~\-–]\s*\d{1,2}\s*억)", r"\1억", q)  # 「5~7억」
    m = re.search(_EOK + r"\s*(대)?", q)
    if not m:
        return None
    worth = lambda m: round(float(m[1]) * 10000) + int(m[2] or 0) * 1000 + int(m[3] or 0)  # noqa: E731
    v, rest = worth(m), q[m.end():]
    if (two := re.match(r"\s*원?\s*(에서|부터|이상|초과|넘고|넘는데|~|-|–)\s*(?:이고|이면서)?[,\s]*" + _EOK + r"\s*원?\s*(대|이상|넘)?", rest)) and not two[5] and (w := worth(re.match(_EOK, rest[two.start(2):]))) > v:
        return v + (.5 if two[1] in ("초과", "넘고", "넘는데") else 0), w - (.5 if edge(rest[two.end():]) == "미만" else 0)
    if m[4]:
        return v, v + (1000 if m[2] else 10000) - 1
    kind = edge(rest)
    return (v, INF) if kind == "이상" else (v + .5, INF) if kind == "초과" else (0, v - .5) if kind == "미만" else (0, v)


def limits(money):
    """물은 범위를 「동」 앞에 붙이는 말로. 「5억 원 이하인」 「10억 원을 넘는」."""
    lo, hi = money
    if hi == INF:
        return f"{eok(lo)} 이상인" if lo == int(lo) else f"{eok(lo - .5)}을 넘는"
    if not lo:
        return f"{eok(hi)} 이하인" if hi == int(hi) else f"{eok(hi + .5)} 미만인"
    if hi - lo in (999, 9999):
        return f"{eok(lo)}대인"
    return f"{eok(int(lo)).removesuffix(' 원')}에서 {eok(int(hi + .5))} 사이인"


DEARER = r"비싸(?:요|나|나요|니|냐|지|죠|ㄴ가)?\s*[?.!]*$|비싼가\S*\s*[?.!]*$|(?:비싼|싼|저렴한|높은|낮은)\s*(?:편|축)|(?<!비)싸(?:요|나|나요|니|냐)?\s*[?.!]*$|저렴(?:해|한가|하)\S*\s*[?.!]*$"  # 「수성구 아파트 비싸?」. 다른 곳과 견주어 달라는 말이다


def dearer(name, v, wide, base, what):
    """「비싼 편이야?」의 첫 문장. 그 시도 전체의 중간값과 견준다."""
    r = (v / wide - 1) * 100
    end = "비슷합니다" if abs(r) < 5 else f"{abs(r):.0f}% {'비쌉니다' if r > 0 else '쌉니다'}"
    return f"{name} {what} 84㎡ 안팎의 중간값이 {eok(v)}으로, {base} 전체({eok(wide)}){'와' if abs(r) < 5 else '보다'} {end}. "


FAIR = r"적당|적절|괜찮|비싼\s*(?:편|거|건|가|축)|비싸|싼\s*(?:편|거|건|가|축)|(?<!비)싸(?:요|지|냐|나)?\s*[?.!]*$|저렴|바가지|시세(?:에)?\s*(?:맞|대로)|맞[나는아]\S*\s*[?.!]*$|합리적"


def fair(q, name, v, what):
    """「간석동 전세 2억 5천 적당한가요」의 첫 문장. 물은 값을 84㎡ 안팎의 중간값과 견준다. 값을 말하지 않았거나 싼지 묻지 않았으면 빈 글."""
    money = budget(q) if re.search(FAIR, q) and not re.search(r"동네|어디|곳|살\s*수|이하|이상|미만|넘는|대\s", q) else None
    if not money or money[0] or not money[1] or money[1] == INF:
        return ""
    ask, gap = int(money[1]), money[1] - v
    end = "비슷합니다" if abs(gap) < v * .05 else f"{eok(round(abs(gap)))}({abs(gap) / v * 100:.0f}%) {'비쌉니다' if gap > 0 else '쌉니다'}"
    return f"{name}에서 {eok(ask)}은 84㎡ 안팎 {what} 중간값({eok(v)}){'과' if end == '비슷합니다' else '보다'} {end}. 집이 이보다 작거나 크면 1㎡ 값으로 따져 보세요. 층과 지은 해에 따라서도 다릅니다. "


def among(nation, r, key, what):
    """「서울 아파트 비싸?」의 첫 문장. 자료가 있는 시도끼리 견준다."""
    v = sorted((x[key] for x in nation.values() if x.get(key)), reverse=True)
    if len(v) < 3 or not r.get(key):
        return ""
    n = v.index(r[key])
    place = "가장 비쌉니다" if not n else "가장 쌉니다" if r[key] == v[-1] else f"{n + 1}번째로 비쌉니다"
    return f"{r['지역']} {what} 84㎡ 안팎의 중간값이 {eok(r[key])}으로, 자료가 있는 시도 {len(v)}곳 가운데 {place}. "


def within(r, ds, where, money, q, unit="동"):
    """그 돈으로 84㎡ 안팎을 살 수 있는 동(또는 구). 값이 큰 곳부터."""
    lease = bool(re.search(r"전세", q))
    key, what_ = ("전세 84㎡(만원)", "아파트 전세금") if lease else ("84㎡(만원)", "아파트")
    if re.search(r"월세", q) or lease and not any(d.get(key) for d in ds):
        return _no(f"{'월세가' if '월세' in q else '전세금이'} 얼마인지는 아직 계산해 두지 않아 예산에 맞는 동네를 찾지 못합니다. 매매가로는 찾아 드릴 수 있습니다. 예: 「3억으로 살 수 있는 동네」")
    lo, hi = money
    ds = [d for d in ds if d.get(key)]
    name, table = (lambda d: d["구"], lambda v: _gu_table({"구": v})) if unit == "구" else (lambda d: f"{d['구']} {d['동']}", _dong_table)
    eun_ = lambda w: w + ("은" if (ord(w[-1]) - 0xAC00) % 28 else "는")  # noqa: E731
    hit = sorted((d for d in ds if lo <= d[key] <= hi), key=lambda d: -d[key])
    what = limits(money)
    if not hit:
        low = (max if hi == INF else min)(ds, key=lambda d: d[key], default=None)
        return (_no if not low else lambda t: _out(t, f"{where}에서 {'전세 ' if lease else ''}{what} {unit}", table([low]), [], "집"))(f"{where}에서 84㎡ 안팎 {what_}의 중간값이 {what} {eun_(unit)} 없습니다." + (f" 가장 {'비싼' if hi == INF else '싼'} 곳은 {name(low)}({eok(low[key])})입니다." if low else ""))
    text = (f"{where}에서 84㎡ 안팎 {what_}의 중간값이 {what} {eun_(unit)} {len(ds)}곳 가운데 {len(hit)}곳입니다. " + ("비싼 곳부터 " if len(hit) > 1 else "")
            + ", ".join(f"{name(d)}({eok(d[key])})" for d in hit[:5]) + "입니다. "
            f"중간값이므로 같은 {unit}에도 더 비싼 집과 더 싼 집이 있습니다. " + ("최근 1년 동안 새로 맺은 전세 계약으로 계산했고, 갱신한 계약은 뺐습니다." if lease else "최근 1년 동안 팔린 값으로 계산했습니다."))
    return _out(text, f"{where}에서 {'전세 ' if lease else ''}{what} {unit}", table(hit), [_bar(f"84㎡ 안팎 {'전세금 ' if lease else ''}중간값", "만 원", [(name(d).split()[-1], d[key]) for d in hit[:12]])], "집")


def side_table(rows):
    return _table(["시도", "84㎡ 안팎", "전세 84㎡ 안팎", "3달", "1년", "3년", "5년", "10년"], [(r["지역"], *(eok(r[k]) if r.get(k) else "-" for k in ("84㎡(만원)", LEASE)), *(pct(r.get(k)) for k in ("3달(%)", "1년(%)", "3년(%)", "5년(%)", "10년(%)"))) for r in rows])


def so_far(have, gone):
    """「전국」을 물었는데 아직 없는 시도가 있을 때 앞세울 말. 시도가 많이 찼으면 있는 곳이 아니라 빠진 곳을 말한다."""
    if not gone:
        return ""
    if len(have) > WIDE:
        return f"전국 집값은 아직 다 모으지 못해, {_rul('·'.join(gone))} 뺀 {len(have)}개 시도로 답합니다. "
    return f"전국 집값은 아직 다 모으지 못해, 지금까지 모은 {_ro('·'.join(have))} 답합니다. "


def _rul(name):
    return name + ("을" if (ord(name[-1]) - 0xAC00) % 28 else "를")


def many_sides(rows, key, price, lease, low, q, asked):
    """시도가 여럿일 때의 비교. 하나하나 늘어놓지 않고 양 끝과 시군구의 양 끝을 말한다. 나머지는 표에 있다. rows는 물은 차례로 줄 세운 것."""
    say = (lambda r, k=key: f"{r['지역']}({eok(r[k])})") if price else lambda r, k=key: f"{r['지역']}({pct(r[k])})"  # noqa: E731
    gus = [g | {"지역": f"{r['지역']} {g['구']}" if g["구"] != f"{r['지역']}시" else r["지역"]} for r in rows for g in r["구"] if g.get(key) is not None and g.get("1년 거래", 0) >= 100]
    gus.sort(key=lambda g: g[key], reverse=not low)
    if price:
        ends, what = ("싼", "비싼") if low else ("비싼", "싼"), f"84㎡ 안팎 아파트{'의 전세금이' if lease else '가'}"
        text = f"시도 가운데 {what} 가장 {ends[0]} 곳은 {say(rows[0])}입니다. 그다음은 {', '.join(map(say, rows[1:4]))}입니다. 가장 {ends[1]} 곳은 {say(rows[-1])}입니다. "
    else:
        ends, span = most([r[key] for r in rows]), {"3달": "석 달", "전세 1년": "1년"}.get(key[:-3], key[:-3])
        thing = "전세가" if key == LEASE_YEAR else "아파트값이"
        ends = ends[::-1] if low else ends
        ups = sum(r[key] >= .05 for r in rows)
        text = (f"{span} 사이 시도 {len(rows)}곳 가운데 {ups}곳에서 {thing} 올랐습니다. " if ups else f"{span} 사이 시도 {len(rows)}곳 모두에서 {thing} 오르지 않았습니다. ")
        text += f"가장 {ends[0]} 곳은 {say(rows[0])}이고, 그다음은 {', '.join(map(say, rows[1:4]))}입니다. 가장 {ends[1]} 곳은 {say(rows[-1])}입니다. "
    if len(gus) > 1:
        text += f"시군구로 나눠 보면 {say(gus[0])}{_ga(gus[0]['지역'])[-1]} 가장 {ends[0]} 곳이고, {say(gus[-1])}{_ga(gus[-1]['지역'])[-1]} 가장 {ends[1]} 곳입니다. "
    if not price and asked and key == "1년(%)" and not re.match(r"(?:1|한)\s*[년해]|\d{4}", asked):  # 「2020년」은 home이 먼저 밝힌다
        from .left import lead
        text = lead([asked], "1년 변화로 답합니다.") + text
    return text + (f"최근 1년 동안 {'새로 맺은 전세 계약' if lease else '팔린 값'}의 중간값입니다." if price else "같은 단지, 같은 면적끼리 비교했습니다.")


def year_table(rows):
    return _table(["시도", "전세 1년", "아파트값 1년", "전세 84㎡ 안팎"], [(r["지역"], pct(r.get(LEASE_YEAR)), pct(r.get("1년(%)")), eok(r[LEASE]) if r.get(LEASE) else "-") for r in rows])


def side_by_side(q, nation):
    """「전세가 집값보다 더 올랐어?」 「집값이랑 전세 중에 뭐가 더 올랐어」. 두 가지의 1년 변화를 나란히 말한다. 그렇게 묻지 않았으면 None."""
    if (not re.search(r"전세(?!가율|\s*(?:사기|대출|보증|살))", q) or not re.search(r"집값|매매|아파트\s*(?:값|가격)", q) or not re.search(rf"{UP}|{DOWN}", q)
            or not re.search(r"보다|중에|뭐가|무엇이|어느\s*(?:게|것|쪽)|둘|비교|(?:이?랑|하고|와|과)\s", q) or re.search(rf"{BOUGHT}|{AHEAD}|월세|대출|금리|동네|{PLACE_RANK}", q)):
        return None
    hit, said = found(q, nation), sidos_in(q)
    if len(hit) > 1 or len(said) > 1 or "수도권" in q or any(k not in nation for k in said):
        return None
    if hit or said:
        p = hit[0][2] if hit else nation[said[0]]
        name = (f"{p['구']} {p['동']}" if hit[0][1] == "동" else p["구"]) if hit else p["지역"]
        a, b = p.get(LEASE_YEAR), p.get("1년(%)")
        if a is None or b is None:
            return None
        if abs(a - b) < .05:
            head = "전세와 집값이 거의 같은 만큼 움직였습니다"
        elif a > 0 > b or b > 0 > a:
            head = "전세는 오르고 집값은 내렸습니다" if a > b else "집값은 오르고 전세는 내렸습니다"
        else:
            more, less = ("전세가", "집값") if (a > b) == (max(a, b) > 0) else ("집값이", "전세")
            head = f"{more} {less}보다 더 {'올랐' if max(a, b) > 0 else '내렸'}습니다"
        text = f"{name}에서는 {head}. 전세는 1년 사이 {moved(a).replace('입니다', '이고').replace('습니다', '고')}, 아파트값은 {moved(b)}. 같은 단지, 같은 면적끼리 비교했습니다."
        text += f" 지금 전세금은 매매가의 {p['전세가율(%)']:.0f}%쯤입니다." if p.get("전세가율(%)") else ""
        return _out(text, f"{name}의 전세와 집값 1년 변화", [], [_bar("1년 변화", "%", [("전세", a), ("아파트값", b)])], "집")
    rows = sorted((r for r in nation.values() if r.get(LEASE_YEAR) is not None and r.get("1년(%)") is not None), key=lambda r: r["1년(%)"] - r[LEASE_YEAR])
    if len(rows) <= WIDE:
        return None
    won = [r for r in rows if r[LEASE_YEAR] > r["1년(%)"]]
    say = lambda r: f"{r['지역']}(전세 {pct(r[LEASE_YEAR])}, 집값 {pct(r['1년(%)'])})"  # noqa: E731
    lost = [r for r in rows[::-1] if r not in won]
    text = (so_far([r["지역"] for r in rows], [k for k in SIDO if k not in nation]) + f"1년 사이 시도 {len(rows)}곳 가운데 {len(won)}곳에서 전세가 집값보다 더 오르거나 덜 내렸습니다. "
            + (f"차이가 가장 큰 곳은 {say(won[0])}입니다. " if won else "") + (f"집값 쪽이 앞선 곳은 {', '.join(map(say, lost))}입니다. " if lost else "") + "같은 단지, 같은 면적끼리 비교했습니다.")
    return _out(text, "전세와 집값의 1년 변화", year_table(rows), [_bar("전세 1년 변화에서 집값 1년 변화를 뺀 것", "%p", [(r["지역"], round(r[LEASE_YEAR] - r["1년(%)"], 1)) for r in rows])], "집") | ({} if "전국" in q else {"전국으로": True})


def side_rank(q, money):
    """「서울에서 전세가 집값보다 더 오른 구 어디야」. 둘의 1년 변화 차이로 구와 시, 군을 줄 세운다. 그렇게 묻지 않았으면 None."""
    m = re.search(r"(전세|집값|매매\s*(?:가격|가|값)?|아파트\s*(?:값|가격))(?:이|가)?\s*(?:(?:더|많이|크게)\s*)*(전세|집값|매매\s*(?:가격|가|값)?|아파트\s*(?:값|가격))\s*보다\s*(?:(?:더|많이|크게)\s*)*(오른|뛴|상승한)"
                  r"|(전세|집값|매매\s*(?:가격|가|값)?|아파트\s*(?:값|가격))\s*보다\s*(전세|집값|매매\s*(?:가격|가|값)?|아파트\s*(?:값|가격))(?:이|가)\s*(?:(?:더|많이|크게)\s*)*(?:오른|뛴|상승한)", q)
    nation = (money or {}).get("nation")
    if not m or not nation or not (unit := re.search(r"(?:오른|뛴|상승한)\s*(시군구|구|시|군|곳|데|지역|동네|동)(?![가-힣]*역)", q)) or re.search(rf"{BOUGHT}|월세|인구|가게|대출|금리|\d", q):
        return None
    more = "전세" if (m[1] or m[5]).startswith("전세") else "집값"
    said = sidos_in(q)
    have = [nation[k] for k in (said or (["서울", "인천", "경기"] if "수도권" in q else SIDO)) if k in nation]
    if (m[1] or m[5]).startswith("전세") == (m[2] or m[4]).startswith("전세") or not have or len(have) < WIDE and not said and "수도권" not in q or found(q, nation) and not said:
        return None
    sign = 1 if more == "전세" else -1
    rows = [(f"{x['지역']} {g['구']}" if len(have) > 1 else g["구"], g[LEASE_YEAR], g["1년(%)"]) for x in have for g in x["구"]
            if g.get(LEASE_YEAR) is not None and g.get("1년(%)") is not None and (unit[1] not in ("시", "군", "구") or g["구"].endswith(unit[1]))]
    won = sorted((r for r in rows if sign * (r[1] - r[2]) > 0 and (r[1] if sign > 0 else r[2]) > 0), key=lambda r: sign * (r[2] - r[1]))
    if not rows:
        return None
    where = "·".join(said) if said else "수도권" if "수도권" in q else "전국"
    kind = {"시": "시", "군": "군", "구": "구"}.get(unit[1], "시·군·구")
    less = "집값" if more == "전세" else "전세"
    front = "동마다 나눈 전세 변화는 없어 구와 시, 군으로 답합니다. " if unit[1] in ("동", "동네") else ""
    gap = lambda r: f"{r[0]}(전세 {pct(r[1])}, 집값 {pct(r[2])})"  # noqa: E731
    if won:
        text = (f"{where}에서 1년 사이 {more}{'가' if more == '전세' else '이'} {less}보다 가장 크게 앞서 오른 곳은 {gap(won[0])}입니다. " + (f"그다음은 {', '.join(map(gap, won[1:4]))}입니다. " if len(won) > 1 else "")
                + f"{kind} {len(rows)}곳 가운데 {len(won)}곳에서 {more}{'가' if more == '전세' else '이'} {less}보다 더 올랐습니다. ")
    else:
        text = f"{where}에서 1년 사이 {more}{'가' if more == '전세' else '이'} {less}보다 더 오른 {kind}는 없습니다. ".replace("군는", "군은")
    text += "같은 단지, 같은 면적끼리 비교했습니다. 값을 계산할 만큼 거래가 없는 곳은 뺐습니다."
    lines = ["| 곳 | 전세 1년 변화 | 집값 1년 변화 |", "| --- | --- | --- |"] + [f"| {n} | {pct(a)} | {pct(b)} |" for n, a, b in won[:10]] if won else []
    chart = [_bar(f"{more} 1년 변화에서 {less} 1년 변화를 뺀 것", "%p", [(n, round(sign * (a - b), 1)) for n, a, b in won[:10]])] if won else []
    return _out(front + text, f"{where}에서 {more}가 {less}보다 더 오른 곳".replace("값가", "값이"), lines, chart, "집")


def across(q, nation, said):
    """「서울 경기 인천 중에 어디가 제일 올랐어?」 「수도권 집값」. 자료가 있는 시도끼리 비교한다. 비교할 것이 없으면 None."""
    whole = "수도권" if "수도권" in q else "전국" if "전국" in q else ""
    want = ["서울", "인천", "경기"] if whole == "수도권" else list(SIDO) if whole == "전국" else said
    have = [nation[k] for k in want if k in nation]
    if len(have) < 2 or re.search(rf"{BOUGHT}|계속|이어|월세|자취|원룸", q) or counted(q) and whole != "전국" or re.search(FEWER, q):
        return None
    gone = [k for k in want if k not in nation]
    note = "" if not gone else f"{', '.join(gone)} 집값 자료는 아직 모으는 중이라 비교에 넣지 못했습니다."
    name = "·".join(r["지역"] for r in have) if whole != "수도권" or gone else whole
    name = "전국" if whole == "전국" and len(have) > WIDE else name  # 빠진 시도가 있으면 so_far가 앞에서 밝힌다
    ahead = NOT_AHEAD if re.search(AHEAD, q) else ""
    if whole == "전국" and gone:
        ahead, note = so_far([r["지역"] for r in have], gone) + ahead, ""
    ranked = whole == "전국" and len(have) > WIDE and (counted(q) or "전세가율" in q)  # 시도의 값으로는 줄 세우지 못하는 것
    if ranked and not counted(q) and not re.search(r"제일|가장|젤|높|낮|많|적|순위", q):
        return None
    if ranked or budget(q) or re.search(rf"동네|(?:[은는한싼린른진뛴](?<!광진)(?<!부산진)(?<!\s진)(?<!^진)|어느|무슨|어떤)\s*(?:동|구)(?=[은는이가을를\s?.!]|$)|동별|구별", q):
        both = {"지역": name, "구": [g | {"구": f"{r['지역']} {g['구']}"} for r in have for g in r["구"]], "동": [d | {"구": f"{r['지역']} {d['구']}"} for r in have for d in r["동"]]}
        gu = not re.search(r"동네|동(?=[은는이가을를\s?.!]|$)|동별", q)
        a = within(both, both["동"], name, budget(q), q) if budget(q) else rank(both, q, both["구"] if gu else both["동"], name, "구" if gu else "동")
        return a | {"답": ahead + a["답"] + (" " + note if note else "")}
    lease = bool(re.search(r"전세(?!가율)", q)) and not re.search(r"집값|매매", q)
    rose = lease and bool(re.search(rf"{UP}|{DOWN}", q)) and not re.search(rf"얼마(?!나)|{DEAR}|{CHEAP}", q)  # 「전국 전세 얼마나 올랐어」에 전세금이 비싼 곳으로 답하던 것
    price = lease and not rose or bool(re.search(rf"{PRICED}|{DEAR}|{CHEAP}|높|낮", q)) and not re.search(rf"{UP}|{DOWN}", q)
    span, asked = asked_span(q, have[0])
    span = LEASE_YEAR if rose else span or "1년(%)"
    thing = "전세" if rose else "아파트값"
    key = (LEASE if lease else "84㎡(만원)") if price else span
    if any(r.get(key) is None for r in have):
        return _no("거래가 모자란 곳이 있어 비교하지 못했습니다.")
    low = bool(re.search(CHEAP if price else rf"{DOWN}|{STILL}", q)) and not re.search(DEAR if price else UP.replace("오른", r"(?<!덜 )(?<!안 )(?<!못 )오른"), q)
    rows = sorted(have, key=lambda r: r[key], reverse=not low)
    change = lambda k: ", ".join(f"{r['지역']} {pct(r[k])}" for r in rows if r.get(k) is not None)  # noqa: E731
    if len(rows) > WIDE:
        return _out(ahead + many_sides(rows, key, price, lease, low, q, asked) + (" " + note if note else ""), f"{name} {'전세' if rose else '집값'} 비교", year_table(rows) if rose else side_table(rows), [_bar("84㎡ 안팎 중간값" if price else f"{thing} {key[:-3].split()[-1]} 변화", "만 원" if price else "%", [(r["지역"], r[key]) for r in rows])], "집")
    how = "더" if len(rows) == 2 else "가장"
    if price:
        text = (f"84㎡ 안팎 아파트{'의 전세금' if lease else ''}은 {_ga(rows[0]['지역'])} {how} {'쌉' if low else '비쌉'}니다. 중간값은 ".replace("아파트은", "아파트는")
                + ", ".join(f"{r['지역']} {eok(r[key])}" for r in rows) + f"입니다. 최근 1년 동안 {'새로 맺은 전세 계약' if lease else '팔린 값'}으로 계산했습니다. 1년 사이 아파트값 변화는 {change('1년(%)')}입니다.")
    else:
        up, down = most([r[key] for r in rows])
        word = down if low else up
        said_ = {"3달": "석 달", "전세 1년": "1년"}.get(key[:-3], key[:-3])
        text = (f"{said_} 사이 {'전세가' if rose else '아파트값이'} {how + ' ' if len(rows) > 2 else '더 '}{word} 곳은 {rows[0]['지역']}({pct(rows[0][key])})입니다. "
                + ", ".join(f"{_un(r['지역'])} {pct(r[key])}" for r in rows[1:]) + "입니다. "
                + (f"같은 동안 아파트값은 {change('1년(%)')}입니다. " if rose else f"5년 전과 비교하면 {change('5년(%)')}입니다. " if key != "5년(%)" else "")
                + ("84㎡ 안팎 아파트의 중간값은 " + ", ".join(f"{r['지역']} {eok(r['84㎡(만원)'])}" for r in rows) + "입니다." if not rose and all(r.get("84㎡(만원)") for r in rows) else "")).strip()
        if asked and key == "1년(%)" and not re.match(r"(?:1|한)\s*[년해]", asked):
            from .left import lead
            text = lead([asked], "1년 변화로 답합니다.") + text
    lines = year_table(rows) if rose else side_table(rows)
    return _out(ahead + text + (" " + note if note else ""), f"{name} {'전세' if rose else '집값'} 비교", lines, [_bar("84㎡ 안팎 중간값" if price else f"{thing} {key[:-3].split()[-1]} 변화", "만 원" if price else "%", [(r["지역"], r[key]) for r in rows])], "집")


DEAL, LEASE, LEASE_YEAR = "84㎡(만원)", "전세 84㎡(만원)", "전세 1년(%)"
RENT = "작은 월세(만원)"
FEWER = r"(?<!실)거래(?!가격)[^?]*?(?:줄|준(?=\s)|감소|급감|늘|증가|급증|(?<=많이\s)는(?=\s))"  # 거래가 줄거나 늘어난 곳
SMALL = "전용 40㎡ 이하 아파트에 최근 1년 동안 새로 맺은 월세 계약 가운데 보증금이 5,000만 원 이하인 것만 계산했습니다. 월세가 아주 싼 공공임대로 보이는 단지는 뺐습니다."
TOGETHER = "여러 조건을 함께 물으시면 월세는 작은 아파트의 값으로 답합니다. "
NO_ROOM = "그곳의 원룸, 오피스텔, 빌라 월세는 아직 받지 못해 작은 아파트의 월세로 답합니다. "


RENT_MOVE = "월세 변화"
NO_WHY = "까닭은 이 자료로 알 수 없어 얼마나 오르내렸는지만 답합니다. "
RENT_HOW = ("새로 맺은 계약을 같은 단지, 같은 크기의 집끼리 비교했습니다. 보증금이 다르면 월세로 바꿔(한 해 6%) 더했고, 보증금이 2억 원을 넘는 계약은 전세에 가까워 뺐습니다. "
            "갱신한 계약과, 월세가 아주 싼 공공임대로 보이는 단지도 뺐습니다.")


def rent_rows(rows, key="모두"):
    """[(이름, [변화(%), 짝, 흔들림])]. 많이 오른 곳부터."""
    return sorted(((g.get("구") or g["지역"], g[RENT_MOVE][key]) for g in rows if (g.get(RENT_MOVE) or {}).get(key)), key=lambda r: -r[1][0])


def rent_span(last):
    first = f"{int(last[:4]) - (last[4:] != '12')}{int(last[4:]) % 12 + 1:02d}"
    return f"{last[:4]}년과 {int(last[:4]) - 1}년에 " if last[4:] == "12" else f"{first[:4]}년 {int(first[4:])}월부터 열두 달과 그 앞 열두 달에 "


def rent_moved(r, q, kind, p, where):
    """아파트 월세가 한 해 사이 오르내렸는지. 값이 아직 없으면 None."""
    from .rooms import FELL, went
    if not r.get(RENT_MOVE, {}).get("모두"):
        return None
    how, fell = rent_span(r[RENT_MOVE]["까지"]) + RENT_HOW, bool(re.search(FELL, q))
    rows, unit = rent_rows(r["구"]), gu_word(r)
    lines = _table([unit, "1년 변화", "비교한 집"], [(n, f"{x[0]:+.1f}%", f"{x[1]:,}곳") for n, x in rows])
    chart = [_bar("아파트 월세 1년 변화", "%", [(n.split()[-1], x[0]) for n, x in (rows[::-1] if fell else rows)[:12]])] if len(rows) > 1 else []
    if kind != "동" and not (kind == "구" and not p.get("안")) and re.search(rf"{PLACE_RANK}|어디", q) and not p and len(rows) > 2:
        a, b = (rows[-1], rows[0]) if fell else (rows[0], rows[-1])
        none = fell and a[1][0] >= 0
        show = lambda x: f"{x[0]}({x[1][0]:+.1f}%)"  # noqa: E731
        text = (f"{where}에서 1년 사이 아파트 월세가 내린 {unit}는 없습니다. 가장 적게 오른 곳은 {show(a)}이고, 가장 많이 오른 곳은 {show(b)}입니다. " if none else
                f"{where}에서 1년 사이 아파트 월세가 가장 많이 {'내린' if fell else '오른'} {unit}는 {show(a)}입니다. 그다음은 {', '.join(map(show, (rows[::-1] if fell else rows)[1:4]))}입니다. 가장 {'많이 오른' if fell else '많이 내린' if b[1][0] < 0 else '적게 오른'} 곳은 {show(b)}입니다. ")
        return _out(text + how, f"{where} {unit}마다의 아파트 월세 1년 변화", lines, chart, "집")
    front, here = "", p or r
    if kind == "동":
        front, here = f"동마다 나눈 변화는 없어 {p['구']} 전체로 답합니다. ", next(g for g in r["구"] if g["구"] == p["구"])
    at = where if kind != "동" else p["구"]
    if kind == "구" and p.get("안") and not p.get(RENT_MOVE):  # 구가 여럿인 도시
        parts = rent_rows([g for g in r["구"] if g["구"] in p["안"]])
        if not parts:
            return None
        return _out(f"{at}의 아파트 월세는 1년 사이 " + ", ".join(f"{_un(n.split()[-1])} {went(x, '고' if k < len(parts) - 1 else '습니다')}" for k, (n, x) in enumerate(parts)) + f". {how}", f"{at} 아파트 월세 1년 변화", lines, chart, "집")
    if not (here.get(RENT_MOVE) or {}).get("모두"):
        front, here, at = f"{_un(at)} 두 해에 모두 계약된 아파트가 모자라 {r['지역']} 전체로 답합니다. ", r, r["지역"]
    x, small = here[RENT_MOVE]["모두"], here[RENT_MOVE].get("작은")
    text = f"{at} 아파트 월세는 1년 사이 {went(x)}. " + (f"전용 40㎡ 이하로 작은 아파트는 {went(small)}. " if small else "")
    if here is not r:
        text += f"{r['지역']} 전체로는 {went(r[RENT_MOVE]['모두'])}. "
    elif len(rows) > 2:
        text += f"{unit}별로 보면 {rows[0][0]}({rows[0][1][0]:+.1f}%)에서 가장 많이 올랐고, {rows[-1][0]}({rows[-1][1][0]:+.1f}%)에서 가장 {'많이 내렸' if rows[-1][1][0] < 0 else '적게 올랐'}습니다. " if rows[0][1][0] > 0 else ""
    return _out(front + text + how, f"{at} 아파트 월세 1년 변화", lines, chart, "집")


def rent_nation(q, nation):
    """「아파트 월세 작년보다 올랐어?」처럼 지역이 없는 것. 시도끼리, 구를 물었으면 시군구끼리 줄 세운다."""
    from .rooms import FELL, sure, went
    have = [r for r in nation.values() if r.get(RENT_MOVE, {}).get("모두")]
    if len(have) <= WIDE:
        return None
    gone, fell = [k for k in SIDO if k not in {r["지역"] for r in have}], bool(re.search(FELL, q))
    how = rent_span(max(r[RENT_MOVE]["까지"] for r in have)) + RENT_HOW
    show = lambda x: f"{x[0]}({x[1][0]:+.1f}%)"  # noqa: E731
    by_gu = re.search(rf"{PLACE_RANK}|{CITIES}|(?:어느|무슨|어떤|[은는한른린뛴])\s*(?:구|시군구)(?=[은는이가을를\s?.!]|$)", q) and not re.search("시도", q)
    rows = rent_rows([g | {"구": f"{r['지역']} {g['구']}"} for r in have for g in r["구"]] if by_gu else [{"지역": r["지역"], RENT_MOVE: r[RENT_MOVE]} for r in have])
    order = rows[::-1] if fell else rows
    lines = _table(["곳", "1년 변화", "비교한 집"], [(n, f"{x[0]:+.1f}%", f"{x[1]:,}곳") for n, x in order[:40]])
    chart = [_bar("아파트 월세 1년 변화", "%", [(n.split(" ", 1)[-1], x[0]) for n, x in order[:12]])]
    if by_gu:
        text = f"전국에서 1년 사이 아파트 월세가 가장 많이 {'내린' if fell else '오른'} 곳은 {show(order[0])}입니다. 그다음은 {', '.join(map(show, order[1:4]))}입니다. 비교할 집이 20곳이 넘는 시군구 {len(rows)}곳을 줄 세웠습니다. "
    else:
        up = [x for x in rows if sure(x[1]) and x[1][0] > 0]
        big = [x for x in rows if x[0] in ("서울", "경기", "인천", "부산")]
        text = (f"1년 사이 아파트 월세는 {'비교한 시도 ' + str(len(rows)) + '곳 모두' if len(up) == len(rows) else f'시도 {len(rows)}곳 가운데 {len(up)}곳'}에서 올랐습니다. "
                + (", ".join(f"{_un(n)} {went(x, '고' if k < len(big) - 1 else '습니다')}" for k, (n, x) in enumerate(big)) + ". " if big else "") + f"가장 많이 오른 곳은 {show(rows[0])}, 가장 {'많이 내린' if rows[-1][1][0] < 0 else '적게 오른'} 곳은 {show(rows[-1])}입니다. ")
    text = (NO_WHY if re.search(r"(?<![가-힣])왜|이유|까닭|원인", q) else "") + text
    return _out(so_far([r["지역"] for r in have], gone).replace("집값은", "아파트 거래는") + text + how, "전국 아파트 월세 1년 변화", lines, chart, "집") | {"전국으로": True}


def rented(r, q, kind, p, where, inside):
    """작은 아파트의 월세. 한 곳이면 그 값, 아니면 싼(비싼) 동부터."""
    top = re.search(r"(\d{2,3})\s*만", q)
    if p and kind == "동" or not (re.search(rf"{PLACE_RANK}|어디|{CHEAP}|{DEAR}|추천", q) or top):
        x = p or r
        if (gus := [g for g in r["구"] if g["구"] in x.get("안", []) and g.get(RENT)]) and not x.get(RENT):  # 도시 전체 값이 아직 없으면 구마다
            return _out(f"{where}에서 작은 아파트의 월세 중간값은 한 달에 " + ", ".join(f"{g['구'].split()[-1]} {g[RENT]:,}만 원" for g in gus) + f"입니다. {SMALL}", f"{where} 작은 아파트 월세", _table(["구", "월세 중간값"], [(g["구"], f"{g[RENT]:,}만 원") for g in gus]), [], "집")
        if not x.get(RENT):
            return _no(f"{x.get('동', where)}에는 새로 맺은 월세 계약이 모자라 중간값을 내지 못합니다.")
        more = f"말씀하신 {int(top[1]):,}만 원{'보다 ' + format(x[RENT] - int(top[1]), ',') + '만 원 비쌉니다' if x[RENT] > int(top[1]) else '을 넘지 않습니다'}. " if top else ""
        return _out(f"{where if kind != '동' else p['구'] + ' ' + p['동']}에서 작은 아파트의 월세는 중간값이 한 달 {x[RENT]:,}만 원입니다. {more}{SMALL}", f"{where} 작은 아파트 월세",
                    _table(["동", "월세 중간값"], [(f"{d['구']} {d['동']}", f"{d[RENT]:,}만 원") for d in sorted((d for d in inside if d.get(RENT)), key=lambda d: d[RENT])]), [], "집")
    gu = (kind != "구" or p.get("안")) and re.search(r"(?:어느|무슨|어떤|[은는한싼린른진](?<!광진)(?<!부산진)(?<!\s진)(?<!^진)(?<!당진)(?<!강진)(?<!울진))\s*(?:구|시|군|도시|시군구)(?=[은는이가을를\s?.!]|$)|구별", q)  # 「월세 제일 싼 구」
    rows = [g for g in r["구"] if kind != "구" or g["구"] in p["안"]] if gu else inside
    ds = sorted((d for d in rows if d.get(RENT)), key=lambda d: d[RENT], reverse=bool(re.search(f"{DEAR}|높", q)))
    if gu and len(ds) > 1 and not top:
        dear, name = re.search(f"{DEAR}|높", q), lambda d: f"{d['구']}(월 {d[RENT]:,}만 원)"  # noqa: E731
        return _out(f"{where}에서 작은 아파트의 월세가 가장 {'비싼' if dear else '싼'} {gu_word(r)}는 {name(ds[0])}입니다. 그다음은 {', '.join(map(name, ds[1:4]))}입니다. 가장 {'싼' if dear else '비싼'} 곳은 {name(ds[-1])}입니다. {SMALL}", f"{where} 구별 작은 아파트 월세",
                    _table(["구", "월세 중간값"], [(d["구"], f"{d[RENT]:,}만 원") for d in ds]), [_bar("작은 아파트 월세 중간값", "만 원", [(d["구"].split()[-1], d[RENT]) for d in ds[:12]])], "집")
    if len(ds) < 2:
        return _no(f"{where}에서는 새로 맺은 월세 계약이 모자라 동끼리 비교하지 못합니다.")
    name = lambda d: f"{d['구']} {d['동']}(월 {d[RENT]:,}만 원)"  # noqa: E731
    if top:
        side, v = edge(q[top.end():]), int(top[1])
        hit = [d for d in ds if (d[RENT] <= v if side == "이하" else d[RENT] < v if side == "미만" else d[RENT] > v if side == "초과" else d[RENT] >= v)]
        text = f"{where}에서 작은 아파트의 월세 중간값이 한 달 {v:,}만 원{'을 넘는' if side == '초과' else f' {side}인'} 동은 {len(ds)}곳 가운데 {len(hit)}곳입니다. " + (("싼 곳부터 " if len(hit) > 1 else "") + ", ".join(map(name, hit[:5])) + "입니다. " if hit else f"가장 {'비싼' if side in ('이상', '초과') else '싼'} 곳은 {name((max if side in ('이상', '초과') else min)(ds, key=lambda d: d[RENT]))}입니다. ")
        ds = hit or ds
    else:
        text = f"{where}에서 작은 아파트의 월세가 가장 {'비싼' if re.search(f'{DEAR}|높', q) else '싼'} 동은 {name(ds[0])}입니다. 그다음은 {', '.join(map(name, ds[1:5]))}입니다. 새 계약이 10건 이상인 {len(ds)}개 동을 비교했습니다. " + ("" if re.search(f"{DEAR}|높", q) else "아주 싼 곳에는 청년주택이나 공공임대가 섞여 있을 수 있습니다. ")
    return _out(text + SMALL, f"{where} 작은 아파트 월세", _table(["동", "월세 중간값"], [(f"{d['구']} {d['동']}", f"{d[RENT]:,}만 원") for d in ds]),
                [_bar("작은 아파트 월세 중간값", "만 원", [(d["동"].split()[-1], d[RENT]) for d in ds[:12]])], "집")


def fewer(r, q, rows, where, kind, one=None):
    """거래가 가장 많이 줄어든(늘어난) 구나 동. 석 달 동안과 한 해 앞 같은 석 달을 비교한다."""
    if not r.get("거래 비교"):
        return _no("거래가 줄었는지 늘었는지는 아직 계산해 두지 않았습니다. 최근 1년 동안 거래가 몇 건이었는지는 답할 수 있습니다.")
    up, least = not re.search(r"줄|준(?=\s)|감소|급감", q), 100 if kind == "구" else 30
    a, b = r["거래 비교"]
    when = f"{ym(a)}~{int(b[5:7])}월" if a[:4] == b[:4] else f"{ym(a)}~{ym(b)}"
    gap = lambda x: (x["석 달 거래"] / x["앞해 석 달 거래"] - 1) * 100  # noqa: E731
    say = lambda x: f"{x['앞해 석 달 거래']:,}건에서 {x['석 달 거래']:,}건으로 {abs(gap(x)):.0f}% {'늘었' if gap(x) > 0 else '줄었'}습니다"  # noqa: E731
    ds = sorted((d for d in rows if d.get("앞해 석 달 거래", 0) >= least), key=gap, reverse=up)
    if len(ds) < 2:
        return _no(f"{where}에서는 한 해 앞 석 달의 거래가 {least}건이 넘는 {kind}이 모자라 비교하지 못합니다.")
    name = (lambda d: d["구"]) if kind == "구" else (lambda d: f"{d['구']} {d['동']}")
    word = "늘어난" if up else "줄어든"
    if (gap(ds[0]) > 0) != up:
        text = f"{where}에서 1년 사이 아파트 매매가 {word} {_ga(kind)} 없습니다. {'가장 적게 ' + ('줄어든' if up else '늘어난')} 곳은 {name(ds[0])}로, {say(ds[0])}. "
    else:
        text = f"{where}에서 1년 사이 아파트 매매가 가장 많이 {word} {'구는' if kind == '구' else '동은'} {name(ds[0])}입니다. {say(ds[0])}. "
        text += "그다음은 " + ", ".join(f"{name(d)}({gap(d):+.0f}%)" for d in ds[1:4] if (gap(d) > 0) == up) + "입니다. " if (gap(ds[1]) > 0) == up else ""
    if r["지역"] == where or one and one.get("앞해 석 달 거래"):
        whole = f"{where} 전체는 {say(one or r)}. "
        text = text + whole if re.search(rf"{PLACE_RANK}|제일|가장|어디", q) else f"{where} 아파트 매매는 1년 사이 {say(one or r)}. " + text  # 「거래량 늘었어?」에는 늘었는지부터 답한다
    text += f"{when}과 한 해 앞 같은 석 달을 비교했습니다. 그 뒤의 거래는 아직 신고 기한(30일)이 남아 뺐고, 한 해 앞 거래가 {least}건이 안 되는 {kind}도 뺐습니다."
    return _out(text, f"{where} {kind}별 거래 변화", _table([kind, "한 해 앞", "최근", "변화"], [(name(d), f"{d['앞해 석 달 거래']:,}건", f"{d['석 달 거래']:,}건", f"{gap(d):+.0f}%") for d in ds[:30]]),
                [_bar(f"1년 사이 거래 변화, 많이 {word} {kind}부터", "%", [(name(d).split()[-1], round(gap(d))) for d in ds[:12]])], "집")


def joined(nation):
    """시도를 말하지 않았을 때, 가진 시도의 구를 한데 모은 것. 거래 수를 비교할 때만 쓴다."""
    last = [r for r in nation.values() if r.get("거래 비교")]
    if not last or len({tuple(r["거래 비교"]) for r in last}) > 1:  # 시도마다 마지막 달이 다르면 섞지 않는다
        last = last[:1] or list(nation.values())[:1]
    return {"지역": "", "거래 비교": last[0].get("거래 비교"), "구": [g | {"구": f"{r['지역']} {g['구']}"} for r in last for g in r["구"]]}


def compare_budget(nation, sidos, money):
    """여러 시도에서 그 전세금으로 구할 만한 구와 동. 자료가 없는 시도는 밝힌다."""
    lo, hi = money
    have = [s for s in sidos if s in nation]
    parts, rows, best = [], [], []
    for s in have:
        ds = [d for d in nation[s]["동"] if d.get(LEASE)]
        hit = sorted((d for d in ds if lo <= d[LEASE] <= hi), key=lambda d: -d[LEASE])
        if hit:
            parts.append(f"{s}에서는 전세금이 높은 곳부터 " + ", ".join(f"{d['구']} {d['동']}({eok(d[LEASE])})" for d in hit[:4]) + "입니다.")
            best.append((s, len(hit)))
        elif ds:
            low = min(ds, key=lambda d: d[LEASE])
            parts.append(f"{s}에는 없습니다. 가장 싼 곳이 {low['구']} {low['동']}({eok(low[LEASE])})입니다.")
        rows += [(s, f"{d['구']} {d['동']}", eok(d[LEASE]).removesuffix(" 원"), "-" if d["전세가율(%)"] is None else f"{d['전세가율(%)']:.0f}%") for d in hit[:15]]
    if not have:
        return _no(f"{', '.join(sidos)}의 전세금 자료는 아직 다 모으지 못했습니다.")
    gone = [s for s in sidos if s not in nation]
    what = limits(money)
    text = (f"84㎡ 안팎 아파트의 전세금이 {what} 동은 " + (", ".join(f"{s}에 {n}곳" for s, n in best) + " 있습니다. " if best else f"{', '.join(have)}에 없습니다. ") + " ".join(sorted(parts, key=lambda p: "없습니다" in p[:12]))
            + (f" {_un(', '.join(gone))} 거래 자료를 아직 모으는 중이라 비교에 넣지 못했습니다." if gone else "")
            + " 최근 1년 동안 새로 맺은 전세 계약의 중간값이므로, 같은 동에도 더 비싼 집과 더 싼 집이 있습니다. 전세가율이 높은 곳은 집값이 내릴 때 전세금을 돌려받기 어려울 수 있어 표에 함께 적었습니다.")
    return _out(text, f"{', '.join(have)}에서 전세 {what} 동", _table(["시도", "동", "전세금", "전세가율"], rows), [_bar("맞는 동의 수", "곳", best)] if len(best) > 1 else [], "집")


def rank(r, q, rows, where, kind):
    """구나 동을 값 · 전세가율 · 오른 정도로 줄 세운다. kind는 「구」나 「동」."""
    note = ""
    if counted(q):
        key, what, down = "1년 거래" if kind == "구" else "거래", "최근 1년 아파트 매매가", bool(re.search(r"적|덜|안\s*팔", q))
        ends = ("많은", "적은")
        show = lambda v: f"{v:,}건"  # noqa: E731
    elif "전세가율" in q:
        key, what, down = "전세가율(%)", "전세가율", bool(re.search(r"낮|적|작", q))
        ends = ("높은", "낮은")
        show = lambda v: f"{v:.0f}%"  # noqa: E731
    elif re.search(r"전세", q) and re.search(f"{DEAR}|{CHEAP}|높|낮", q) and not re.search(rf"{UP}|{DOWN}", q) and sum(bool(d.get(LEASE)) for d in rows) > 1:
        key, what, down, show = LEASE, "84㎡ 안팎 아파트 전세금", not re.search(f"{DEAR}|높", q), eok
        ends = ("비싼", "싼")
    elif re.search(f"{DEAR}|{CHEAP}", q) and rows and rows[0].get("크기"):  # 크기를 말했으면 1㎡ 값이 아니라 그 크기의 값으로
        key, what, down, show = DEAL, "84㎡ 안팎 아파트의 중간값", not re.search(DEAR, q), eok
        ends = ("비싼", "싼")
    elif re.search(f"{DEAR}|{CHEAP}", q) or re.search(r"(?:집값|아파트\s*값|시세)\S*\s*(?:차이|격차)", q) and not re.search(rf"{UP}|{DOWN}|상승|하락", q) or re.search(r"높|낮", q) and not re.search(rf"{UP}|{DOWN}|상승|하락|률|율", q):
        key, what, down = "㎡당(만원)", "아파트 1㎡ 값", not re.search(f"{DEAR}|높|차이|격차", q)
        ends = ("비싼", "싼")
        show = lambda v: f"{v:,}만 원"  # noqa: E731
        if re.search(r"전세", q):
            from .left import lead
            note = lead(["전세"], "전세금은 아직 계산해 두지 않아 매매가로 답합니다.")
    else:
        key, said = asked_span(q, rows[0] if rows else {})
        lease = kind == "구" and re.search(r"전세", q)
        if said and (not key or lease and key != "1년(%)"):
            from .left import lead
            note, key = lead([" ".join(said.split())], "1년 변화로 대신 답합니다."), None
        key, down = "전세 1년(%)" if lease else key or "1년(%)", bool(re.search(rf"{DOWN}|{STILL}", q)) and not re.search(UP.replace("오른", r"(?<!덜 )(?<!안 )(?<!못 )오른"), q)
        when = {"3달": "석 달"}.get(key.replace("전세 ", "")[:-3], key.replace("전세 ", "")[:-3])
        what, ends, show = f"{when} 사이 {'전세가' if lease else '아파트값이'}", ("많이 오른", "많이 내린"), pct
    ds = sorted((d for d in rows if d.get(key) is not None), key=lambda d: d[key], reverse=not down)
    if len(ds) < 2:
        return _no(f"{where}에서 {kind}끼리 비교하기에는 거래가 모자랍니다.")
    name = (lambda d: d["구"]) if kind == "구" else (lambda d: f"{d['구']} {d['동']}")
    ends = ends[::-1] if down else ends
    change = key.endswith("년(%)") or key.endswith("달(%)")
    if change:
        ends = most([d[key] for d in ds])[::-1 if down else 1]
    deals = key.endswith("거래")
    subject = what if change or deals else what + "이"
    text = (f"{note}{where}에서 {subject} 가장 {ends[0]} {kind}은 {name(ds[0])}({show(ds[0][key])})입니다. ".replace("구은", "구는")
            + "그다음은 " * (len(ds) > 3) + ", ".join(f"{name(d)}({show(d[key])})" for d in ds[1:min(4, len(ds) - 1)]) * (len(ds) > 3) + "입니다. " * (len(ds) > 3)
            + f"가장 {ends[1]} {kind}은 {name(ds[-1])}({show(ds[-1][key])})입니다.".replace("구은", "구는"))
    hit = [d for d in ds if (d[key] < 0 if down else d[key] > 0)]
    if change and 0 < len(hit) < min(4, len(ds)):  # 「서울에서 집값 떨어진 구」에 오른 구를 「그다음」으로 대던 것
        done, rest, other = ("내린", ds[len(hit):], "올랐") if down else ("오른", ds[len(hit):], "내렸")
        flat = any(not d[key] for d in rest)
        text = (f"{note}{where}에서 {what} {done} {kind}은 {', '.join(f'{name(d)}({show(d[key])})' for d in hit)} {['하나', '둘', '셋'][len(hit) - 1]}뿐입니다. "
                f"나머지 {kind} {len(rest)}곳은 {'그대로이거나 ' if flat else '모두 '}{other}습니다. 가장 많이 {ends[1].split()[-1]} {kind}은 {name(ds[-1])}({show(ds[-1][key])})입니다.").replace("구은", "구는")
    if key in ("㎡당(만원)", DEAL, LEASE) and re.search(r"차이|몇\s*배|격차", q) and ds[-1][key]:
        text += f" 가장 비싼 곳이 가장 싼 곳의 {max(ds[0][key], ds[-1][key]) / min(ds[0][key], ds[-1][key]):.1f}배입니다."
    if kind == "구" and any(d["구"].endswith("시") for d in rows):
        text = re.sub(r"(가장 \S+(?: \S+)?) 구는", r"\1 시·군·구는", text)
    if deals and kind == "동":
        text += " 한 해 거래가 20건이 안 되는 동은 뺐습니다."
    elif kind == "동":
        text += " 거래가 적은 동은 몇 건만으로도 값이 크게 달라집니다."
    if key == LEASE:
        text += " 최근 1년 동안 새로 맺은 전세 계약의 중간값입니다."
    title = {LEASE: "전세금 중간값", DEAL: "84㎡ 안팎 중간값", "전세가율(%)": "전세가율", "㎡당(만원)": "1㎡ 값", "거래": "1년 거래", "1년 거래": "1년 거래"}.get(key, f"{what} {'변화'}")
    return _out(text, f"{where} {kind}별 {title.replace('아파트값이', '아파트값').replace('전세가 ', '전세 ')}", _gu_table(r) if kind == "구" else _dong_table(ds),
                [_bar(f"{ends[0]} {kind}부터, {title.replace('아파트값이', '아파트값').replace('전세가 ', '전세 ')}", "건" if deals else "만 원" if key in ("㎡당(만원)", LEASE, DEAL) else "%", [((d["구"] if kind == "구" else d["동"].split()[-1]), d[key]) for d in ds[:12]])], "집")


LESS_THAN = re.compile(r"(?P<a>[가-힣]+?(?: [가-힣]+?[시군구])?)(?:에서|에|의|\s*안에서)?\s+(?:아파트\s*|집\s*)?(?P<b>[가-힣]+?(?: [가-힣]+?[시군구])?)\s*보다\s*(?:더\s*)?(?:(?:집|아파트)\s*(?:값|가격)?(?:이|가)?\s*)?(?:더\s*)?(?P<w>싼|비싼|저렴한|낮은|높은)\s*(?:(?:집|아파트)\s*(?:있는\s*)?)?(?:동네|동|곳|데)(?![가-힣]*구)")


def cheaper_than(q, nation):
    """「인천에서 부산보다 집 싼 동네」. 뒤의 지역 전체의 84㎡ 중간값보다 싼(비싼) 앞 지역의 동. 두 지역의 동을 섞어 줄 세우던 것. 물은 것이 아니면 None."""
    m = LESS_THAN.search(q)
    if not m or re.search(r"월세|전세|오른|내린|인구|가게|병원|\d", q) or not re.search(r"집|아파트", q):
        return None

    def at(w):
        if said := [k for k in sidos_in(w) if re.fullmatch(SIDO[k] + r"(?:시|도|청도|상도|라도)?", w)]:
            return (said[0], nation[said[0]], nation[said[0]]["동"]) if said[0] in nation else None
        got = [(p["구"], p, [d for d in r["동"] if d["구"] in p.get("안", [p["구"]])]) for r in nation.values() for kind, p in [place(w, r)] if kind == "구"]
        return got[0] if len(got) == 1 else None
    a, b = at(m["a"]), at(m["b"])
    if not a or not b or a[0] == b[0] or not b[1].get(DEAL):
        return None
    line, low = b[1][DEAL], m["w"] in ("싼", "저렴한", "낮은")
    have = [d for d in a[2] if d.get(DEAL)]
    hit = sorted((d for d in have if (d[DEAL] < line if low else d[DEAL] > line)), key=lambda d: d[DEAL], reverse=not low)
    w = "싼" if low else "비싼"
    if len(have) < 2:
        return _no(f"{a[0]}에서 동끼리 비교하기에는 거래가 모자랍니다.")
    top = ", ".join(f"{d['구']} {d['동']}({eok(d[DEAL])})" for d in hit[:4])
    text = (f"{a[0]}의 동 {len(have)}곳 가운데 {len(hit)}곳이 {b[0]} 전체({eok(line)})보다 {'쌉' if low else '비쌉'}니다. 가장 {w} 곳부터 {top}{' 순' if len(hit) > 1 else ''}입니다. " if hit
            else f"{a[0]}에는 {b[0]} 전체({eok(line)})보다 {w} 동이 없습니다. ")
    text += "84㎡ 안팎 아파트가 최근 1년 동안 팔린 값의 중간값으로 비교했습니다. 거래가 적은 동은 몇 건만으로도 값이 크게 달라집니다."
    return _out(text, f"{b[0]}보다 집값이 {w} {a[0]}의 동", _dong_table(hit) if hit else [], [_bar(f"{a[0]} 안에서 {w} 동부터, 84㎡ 안팎 중간값", "만 원", [(d["동"].split()[-1], d[DEAL]) for d in hit[:12]])] if len(hit) > 1 else [], "집")


TOWNS = r"(?:제일|가장|젤)\s*(?:(?:아파트|집)\s*값(?:이)?\s*|(?:아파트|전세)(?:가|금이|이)?\s*)?(?:많이\s*)?(?:싼|비싼|저렴한|높은|낮은|오른|오르는|내린|떨어진)\s*(시|도시|군)(?=[은는이가을를\s?.!]|$)|(?:(시|도시|군)\s*(?:중에?서?|가운데)?\s*(?:에서\s*)?(?:어디가\s*)?(?:제일|가장|젤)\s*(?:싼|비싼))"


def towns(q, nation):
    """「집값 제일 싼 시」 「전국에서 전세 제일 비싼 군」. 구가 있는 도시는 한데 합친 값으로, 광역시와 특별시는 통째로 줄 세운다. 그런 말이 아니면 None."""
    m = re.search(TOWNS, q)
    said = sidos_in(q)
    if not m or budget(q) or counted(q) or re.search(rf"{BOUGHT}|월세|자취|원룸|전세가율|계속|이어", q):
        return None
    unit = "군" if (m[1] or m[2]) == "군" else "시"
    have = [nation[k] for k in (said or (["서울", "인천", "경기"] if "수도권" in q else SIDO)) if k in nation]
    rows = []
    for x in have:
        front = "" if len(have) == 1 else f"{x['지역']} "
        whole = x["지역"] in ("서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종")
        if unit == "시" and whole:
            rows.append(x | {"구": x["지역"]})
        rows += [g | {"구": front + g["구"]} for g in [*(x.get("시") or []), *x["구"]] if g["구"].endswith(unit) and not (whole and unit == "시")]
    rows = [g | {"크기": 84} for g in rows]
    if len(rows) < 2:
        return None
    where = "전국" if len(have) > WIDE and not said else "·".join(x["지역"] for x in have)
    gone = [k for k in SIDO if k not in nation] if not said and "수도권" not in q else []
    a = rank({"지역": where, "구": [dict.fromkeys(("3달(%)", "1년(%)", "3년(%)", "5년(%)", "10년(%)", "전세 1년(%)")) | g | {"1년 거래": 0, "㎡당(만원)": None, "전세가율(%)": None} for g in rows]}, q, rows, where, "구")
    if not a["됨"]:  # 값이 있는 곳이 하나뿐이면 전처럼 동으로 답한다
        return None
    text = re.sub(r"(가장 \S+(?: \S+)?) (?:구는|시·군·구는)", rf"\1 {unit}{'는' if unit == '시' else '은'}", a["답"])
    text = so_far([x["지역"] for x in have], gone) + text.replace(f"{where}에서 ", "", 1) if gone else text
    if unit == "시" and any(x["지역"] in g["구"] and x["지역"] == g["구"] for x in have for g in rows):
        text += " 특별시와 광역시는 통째로 한 곳으로 셌습니다."
    won = lambda g, k: eok(g[k]) if g.get(k) else "-"  # noqa: E731
    for g in a["그래프"]:
        g["제목"] = g["값"][0]["이름"] = re.sub(r" 구부터,", f" {unit}부터,", g["제목"])
    return a | {"여러 시도": len(have) > 1, "답": text, "읽은 뜻": a["읽은 뜻"].replace(" 구별", f" {unit}별"), "줄": _table([unit, "84㎡ 안팎", "전세 84㎡ 안팎", "1년", "5년"], [(g["구"], won(g, DEAL), won(g, LEASE), pct(g.get("1년(%)")), pct(g.get("5년(%)"))) for g in sorted(rows, key=lambda g: g.get(LEASE if "전세" in q else DEAL) or 10 ** 9)])}


PEAK = (r"전\s*고점|최고점|고점|꼭대기|꼭지|정점|반\s*토막|최고가(?=[^?]*(?:언제|때|였))|(?:제일|가장|젤|최고로)\s*(?:비쌌|높았|비쌀|높을)|(?:제일|가장|젤|최고로)\s*(?:비싼|높은)\s*(?:때|시기|적|해(?![가-힣])|건\s*언제|게\s*언제)"
        r"|(?:몇\s*년(?:도|에|이)?|어느\s*해|언제)[^?]*(?:비쌌|높았)")
NOT_PEAK = r"전세|월세|거래|동네|어디|지역|단지|아파트는|(?:어느|무슨|어떤|비쌌던|높았던)\s*(?:구|동|시|군|곳)(?![가-힣])|얼마(?!나)|㎡|평(?![가-힣])"


def asks_peak(q):
    """집값이 가장 비쌌던 때를 묻는 말인지. 「비쌌던 동네」는 아니지만 「전고점 회복한 지역」은 맞다."""
    return re.search(PEAK, q) and (not re.search(NOT_PEAK, q) or re.search(r"고점[^?]*(?:회복|넘)", q) and not re.search(r"전세|월세|거래", q))


def season_of(a):
    """["2021-10", "2021-12"] → 「2021년 10~12월」. 해를 넘기면 「2021년 11월~2022년 1월」."""
    (y, m), (z, n) = (x.split("-") for x in a)
    return f"{y}년 {int(m)}~{int(n)}월" if y == z else f"{y}년 {int(m)}월~{z}년 {int(n)}월"


def peaked(g):
    """가장 비쌌던 때와 견준 지금을 말하는 한 문장의 뒷부분. 1% 안이면 거의 같다고 한다."""
    gap = g["최고"]["그때보다(%)"]
    return "지금이 가장 비쌉니다" if not gap else f"{season_of(g['최고']['때'])}이 가장 비쌌고, 지금은 그때{'와 거의 같습니다' if gap > -1 else f'보다 {-gap:.1f}% 낮습니다'}"


def peak_time(q, g, where, r):
    """「대구 집값 제일 비쌌던 때」 「노원구 전고점 회복했어?」. 값이 없는 옛 자료면 None."""
    if not asks_peak(q) or not g.get("최고"):
        return None
    gap, when = g["최고"]["그때보다(%)"], season_of(g["최고"]["때"])
    text = (f"{where} 아파트값은 지금이 가장 비쌉니다. 지난 거래를 석 달씩 끊어 모두 비교해도 최근 석 달({when})보다 비쌌던 때가 없습니다. " if not gap else
            f"{where} 아파트값이 가장 비쌌던 때는 {when}입니다. 지금은 그때{'와 거의 같습니다' if gap > -1 else f'보다 {-gap:.1f}% 낮습니다'}. ")
    if re.search(r"회복|넘었|넘어|뚫|돌파", q):
        text = f"{where} 아파트값은 {'앞선 최고점을 넘었습니다' if not gap else '앞선 최고점을 거의 회복했습니다' if gap > -1 else '아직 앞선 최고점에 못 미칩니다'}. " + text
    if re.search(r"반\s*토막", q):
        text = ("절반까지 내리지는 않았습니다. " if gap > -45 else "거의 절반으로 내렸습니다. ") + text
    gs = sorted((x for x in r["구"] if x.get("최고") and (not g.get("안") or x["구"] in g["안"])), key=lambda x: x["최고"]["그때보다(%)"]) if g is r or g.get("안") else []
    if len(gs) > 2:
        new = [x["구"] for x in gs if not x["최고"]["그때보다(%)"]]
        text += (f"구별로 보면 {'모두 ' if len(new) == len(gs) else ''}{', '.join(new[:5])}{f' 등 {len(new)}곳' if len(new) > 5 else ''}{'은' if len(new) > 5 or (ord(new[min(len(new), 5) - 1][-1]) - 0xAC00) % 28 else '는'} 지금이 가장 비쌉니다. " if new else "")
        low = gs[0]
        text += f"최고점에서 가장 멀리 떨어진 곳은 {low['구']}({season_of(low['최고']['때'])}보다 {-low['최고']['그때보다(%)']:.1f}% 낮음)입니다. " if low["최고"]["그때보다(%)"] <= -1 else ""
    text += "그때와 지금 모두 팔린 같은 단지, 같은 크기끼리 비교했습니다."
    rows = gs or [g | {"구": where}]
    return _out(text.strip(), f"{where} 아파트값이 가장 비쌌던 때", _table([gu_word(r), "가장 비쌌던 때", "그때와 비교한 지금"], [(x["구"], season_of(x["최고"]["때"]), pct(x["최고"]["그때보다(%)"]) if x["최고"]["그때보다(%)"] else "지금이 최고") for x in rows]),
                [_bar("가장 비쌌던 때와 비교한 지금", "%", [(x["구"], x["최고"]["그때보다(%)"]) for x in gs[:12]])] if len(gs) > 2 else [], "집")


def peak_near(q, kind, p, where, r):
    """값이 그곳에 없으면 그곳을 품은 더 넓은 곳으로 답하고, 그렇게 답한다고 먼저 밝힌다."""
    g, why = p or r, ""
    if kind == "동":
        g, where = next((x for x in r["구"] if x["구"] == p["구"]), {}), p["구"]
        why = f"집값이 가장 비쌌던 때는 동마다 계산해 두지 않아 {where} 전체로 답합니다. "
    parts = [x for x in r["구"] if g is not r and not g.get("최고") and x["구"] in g.get("안", []) and x.get("최고")]
    if len(parts) > 1 and asks_peak(q):  # 「일산」처럼 구 몇을 묶어 부르는 곳
        a = peak_time(q, parts[0], parts[0]["구"], r)
        return a | {"답": f"{where} 전체를 합친 값은 없어 구마다 답합니다. " + " ".join(f"{_un(x['구'])} {peaked(x)}." for x in parts) + " 그때와 지금 모두 팔린 같은 단지, 같은 크기끼리 비교했습니다.",
                    "줄": _table(["구", "가장 비쌌던 때", "그때와 비교한 지금"], [(x["구"], season_of(x["최고"]["때"]), pct(x["최고"]["그때보다(%)"]) if x["최고"]["그때보다(%)"] else "지금이 최고") for x in parts])}
    if g is not r and not g.get("최고"):
        g, why, where = r, f"{_un(where)} 거래가 적어 가장 비쌌던 때를 가려내지 못했습니다. {r['지역']} 전체로 답합니다. ", r["지역"]
    a = peak_time(q, g, where, r)
    return a and a | {"답": why + a["답"]}


def peak_nation(q, nation):
    """지역을 말하지 않은 「집값 제일 비쌌던 때」. 시도마다 말한다."""
    near = ("서울", "인천", "경기") if "수도권" in q else tuple(nation)
    gs = sorted((x for x in nation.values() if x.get("최고") and x["지역"] in near), key=lambda x: -x["최고"]["그때보다(%)"])
    if not asks_peak(q) or len(gs) < 3:
        return None
    new, old = [x for x in gs if not x["최고"]["그때보다(%)"]], [x for x in gs if x["최고"]["그때보다(%)"]]
    head = "수도권 " if len(near) == 3 else ""
    text = f"{head}아파트값은 지금이 가장 비싼 시도가 {len(gs)}곳 가운데 {len(new)}곳입니다({', '.join(x['지역'] for x in new)}). " if new else f"{head}아파트값이 지금 가장 비싼 시도는 {len(gs)}곳 가운데 한 곳도 없습니다. "
    text += " ".join(f"{_un(x['지역'])} {peaked(x)}." for x in old[:3]) + " "
    low = old[-1] if len(old) > 3 else None
    text += f"최고점에서 가장 멀리 떨어진 곳은 {low['지역']}({season_of(low['최고']['때'])}보다 {-low['최고']['그때보다(%)']:.1f}% 낮음)입니다. " if low else ""
    return _out(text + f"그때와 지금 모두 팔린 같은 단지, 같은 크기끼리 비교했습니다. {'수도권' if head else '전국'}을 합친 값은 계산해 두지 않았습니다.", "시도마다 아파트값이 가장 비쌌던 때",
                _table(["시도", "가장 비쌌던 때", "그때와 비교한 지금"], [(x["지역"], season_of(x["최고"]["때"]), pct(x["최고"]["그때보다(%)"]) if x["최고"]["그때보다(%)"] else "지금이 최고") for x in gs]),
                [_bar("가장 비쌌던 때와 비교한 지금", "%", [(x["지역"], x["최고"]["그때보다(%)"]) for x in gs[::-1]])], "집")


def _home(q, nation, left):
    if re.search(r"전세", q) and budget(q) and (sidos := ["서울", "인천", "경기"] if "수도권" in q else [k for k, p in SIDO.items() if re.search(p, q)])[1:]:
        return compare_budget(nation, sidos, budget(q))
    if re.search(FEWER, q) and not any(re.search(p, q) for p in SIDO.values()) and not any(place(q, r)[0] for r in nation.values()):
        wide = len(nation) > WIDE
        a = fewer(joined(nation), q, joined(nation)["구"], "전국" if wide else "·".join(nation), "구")
        return a | {"답": so_far(list(nation), [k for k in SIDO if k not in nation]) + re.sub(r"(늘어난|줄어든) 구는", r"\1 시·군·구는", a["답"])} if wide and a["됨"] else a
    q, old = renamed(q, nation)
    said = sidos_in(q)
    if a := side_by_side(q, nation):
        return a
    if a := cheaper_than(q, nation):
        return a
    if a := towns(q, nation):
        return a
    if (mix := uneven(q, nation)) and (a := across(q, mix, list(mix))):
        return a
    if not said and re.search(PEAK, q) and not any(place(q, r)[0] for r in nation.values()) and (a := peak_nation(q, nation)):
        return a | ({} if re.search("전국|수도권", q) else {"전국으로": True})
    far = [] if len(said) == 1 or any(len(places(q, r)) > 1 for r in nation.values()) else spread(q, nation)
    if len(far) < 2 and (len(said) > 1 or re.search("수도권|전국", q)) and (a := across(q, nation, said)):
        return a
    if len(far) > 1:
        return _pair(far, q, None)
    if a := twins(q, nation):
        return a
    if re.search("월세", q) and re.search(rf"{UP}|{DOWN}", q) and not re.search(r"전세|자취|원룸|오피스텔|빌라", q) and not said and not any(place(q, r)[0] for r in nation.values()) and (a := rent_nation(q, nation)):
        return a
    if not said and len(nation) > WIDE and not re.search("수도권|전국", q) and not any(place(q, r)[0] for r in nation.values()) and (a := across(f"전국 {q}", nation, [])) and a["됨"]:
        return a | {"전국으로": True}
    r, why = pick(q, nation)
    if why:
        return _no(why)
    ahead = NOT_AHEAD if re.search(AHEAD, q) else ""
    from . import homes_ahead
    if ahead and r["지역"] in TRIED and re.search(homes_ahead.ASK, q) and not re.search(homes_ahead.NOT, q):
        ahead = f"{_un(r['지역'])} 앞날을 예상해 봐도 「지금 그대로일 것」이라고 보는 것보다 뚜렷이 낫지 않아, 지난 기록으로만 답합니다. "
    lease = bool(re.search(r"전세(?!가율)", q)) and not re.search(r"집값|매매", q)  # 전세만 물었으면 전세부터 답한다
    years = re.search(r"(\d+)\s*년\s*(?:뒤|후|살|보유|들고|전에\s*샀)", q)
    kind, p = place(q, r)
    many = places(q, r)
    gu = next((g["구"] for g in r["구"] if (w := g["구"].split()[-1]) in q and re.search(rf"(?<![가-힣]){w}", q)), None)
    if kind == "동" and gu and len(many) < 2 and not beside(q, p) and p["동"] in q:  # 「관악구 신사동」을 은평구 신사동으로 답하지 않는다
        return _no(f"{gu} {p['동']}은 최근 1년 거래가 적어 값을 계산해 두지 않았습니다. {gu} 전체로는 답할 수 있습니다.") | {"예시": [f"{gu} 집값", f"{gu}에서 집값이 제일 많이 오른 동은?"]}
    inside = [d for d in r["동"] if kind != "구" or d["구"] in p.get("안", [p["구"]])]
    where = p["구"] if kind == "구" else r["지역"]
    year = then_year(q, int(r["마지막 거래"][:4])) if len(many) < 2 and not re.search(PLACE_RANK, q) else None
    spot, at = (dated(p), f"{p['구']} {p['동']}") if kind == "동" else (p or r, where)
    then = past(spot, at, year, int(r["마지막 거래"][:4]) - year) if year else None
    then = covid(spot, at) if re.search(COVID, q) and not re.search(r"전세|월세|거래", q) and len(many) < 2 and not re.search(PLACE_RANK, q) else then
    then = (two_years(spot, at, q) if len(many) < 2 and not re.search(PLACE_RANK, q) else None) or then
    then = (peak_near(q, kind, p, where, r) if len(many) < 2 else None) or then
    gap = between(p or r, f"{p['구']} {p['동']}" if kind == "동" else where) if re.search(r"전세", q) and re.search(r"집값|매매|아파트\s*값|아파트\s*(?:이?랑|와|하고)\s*전세", q) and re.search(GAP, q) and len(many) < 2 and not year and not re.search(PLACE_RANK, q) else None
    if then:
        a = then
    elif gap:
        a = gap
    elif re.search(FEWER, q) and len(many) < 2 and kind != "동":
        gu = kind != "구" and re.search(r"지역|구별|(?:어느|무슨|어떤|[은는한린른진준든난뛴](?<!광진)(?<!부산진)(?<!\s진)(?<!^진))\s*구(?=[은는이가을를\s?.!]|$)", q)
        a = fewer(r, q, r["구"] if gu else inside, where, "구" if gu else "동", p)
    elif re.search(r"월세|자취|원룸", q) and not re.search(r"전세", q) and any(d.get(RENT) for d in r["동"]):
        moving = re.search(rf"{UP}|{DOWN}|(?:작년|지난해|전년|\d\s*년\s*전)\s*(?:이랑|랑|하고|과|와|이과)\s*(?:\S+\s*)?비교", q) and not re.search(r"자취|원룸|오피스텔|빌라", q)
        went = rent_moved(r, q, kind, p, where) if moving else None
        a = went or rented(r, q, kind, p, where, inside)
        if went and re.search(r"(?<![가-힣])왜|이유|까닭|원인", q):
            a["답"] = NO_WHY + a["답"]
        if not went and a["됨"] and re.search(rf"{UP}|{DOWN}", q):
            a["답"] = "월세가 올랐는지 내렸는지는 아직 계산해 두지 않아 지금 값으로 답합니다. " + a["답"]
        if a["됨"] and re.search(r"자취|원룸|오피스텔|빌라", q):
            a["답"] = NO_ROOM + a["답"]
    elif budget(q) and kind != "동":
        by_gu = kind != "구" and re.search(r"(?:어느|무슨|어떤|[은는한싼린있])\s*(?:구|시군구)(?=[은는이가을를\s?.!]|$)|구별", q)  # 「5억이면 살 수 있는 구」
        a = within(r, r["구"], where, budget(q), q, "구") if by_gu else within(r, inside, where, budget(q), q)
    elif re.search(BOUGHT, q):
        a = bought(r, int(years[1]) if years else None)
    elif len(many) < 2 and counted(q):
        whole = re.search(r"(?:[은는한린]|어느|무슨|어떤)\s*구(?=[은는이가을를\s?.!]|$)|구별", q) and kind != "구"
        a = _deals(p, kind, r) if p and p.get("안") and not re.search(PLACE_RANK, q) else _deals(p, kind, r) if kind == "동" or kind == "구" and not re.search(PLACE_RANK, q) else rank(r, q, r["구"] if whole else inside, where, "구" if whole else "동")
    elif re.search(r"계속|이어", q):
        a = keeps(r)
    elif kind != "동" and len(many) < 2 and (re.search(PLACE_RANK, q) or gu_word(r) != "구" and re.search(CITIES, q) or re.search(r"전세가율.*(?:높|낮)|(?:제일|가장)\s*(?:비싼|싼)", q)):
        town = p.get("안") if p else None
        gu = (kind != "구" or town) and re.search(r"지역|(?:어느|무슨|어떤|[은는한싼린른진뛴](?<!광진)(?<!부산진)(?<!\s진)(?<!^진))\s*(?:구|시군구)(?![가-힣]*역)(?=[은는이가을를\s?.!]|$)|구별", q) or gu_word(r) != "구" and re.search(CITIES, q)
        a = rank(r, q, [g for g in r["구"] if not town or g["구"] in town] if gu else inside, where, "구" if gu else "동")
    else:
        if len(many) > 1:
            a = _pair(many, q, r)
        elif kind == "동":
            a = _dong(p, r, lease, bool(re.search(rf"{PRICED}|{JUST_NAME}", q)))
        elif kind == "구":
            a = _gu(p, r, lease, bool(re.search(rf"{PRICED}|{JUST_NAME}", q)))
        elif any(re.fullmatch(r"[가-힣]{2,}(?:동|구|군|읍|면)", w) and w != "학군" for w in left):
            return _no(f"{r['지역']}에서 그런 이름의 구나 동을 찾지 못했습니다. 최근 한 해 거래가 20건이 안 되는 동도 나오지 않습니다.")
        else:
            a = _all(r, lease, bool(re.search(rf"{PRICED}|{JUST_NAME}", q)))
        said = asked_span(q, p or r) if len(many) < 2 else (None, "")
        key = LEASE if lease else "84㎡(만원)"
        if a["됨"] and p and len(many) < 2 and p.get(key) and (one := fair(q, f"{p['구']} {p['동']}" if kind == "동" else p["구"], p[key], "아파트 전세금" if lease else "아파트")):
            a["답"] = one + re.sub(rf"(?:^|(?<=\. ))[^.]*84㎡ 안팎(?:의 중간값이| 아파트는 중간값이) {re.escape(eok(p[key]))}입니다\. ", "", a["답"], count=1)  # 바로 앞에서 말한 값
        elif a["됨"] and p and len(many) < 2 and re.search(DEARER, q) and not re.search(r"보다|어디", q) and p.get(key) and r.get(key):
            a["답"] = a["답"].replace(f"84㎡ 안팎은 중간값이 {eok(p[key])}이고, ", "")  # 바로 앞에서 말한 값
            a["답"] = dearer(f"{p['구']} {p['동']}" if kind == "동" else p["구"], p[key], r[key], r["지역"], "아파트 전세금은" if lease else "아파트는") + a["답"]
        elif a["됨"] and not p and sidos_in(q) and re.search(DEARER, q) and not re.search(r"보다|어디", q):
            a["답"] = among(nation, r, key, "아파트 전세금은" if lease else "아파트는") + a["답"]
        parts = [g for g in r["구"] if g["구"] in p["안"] and g.get(said[0]) is not None] if p and p.get("안") and said[0] and p.get(said[0]) is None else []
        if a["됨"] and parts and len(many) < 2 and not lease:  # 「일산 집값 5년 전보다」. 합친 값은 없어도 구마다의 값은 있다
            a["답"] = f"{p['구']} 아파트값은 {SINCE[said[0]].removesuffix('는').removesuffix(' 보면')} {each(parts, said[0])}. " + a["답"]
        elif a["됨"] and said[0] and len(many) < 2 and not lease:
            a["답"] = span_first(a["답"], said[0], (p or r)[said[0]])
        if a["됨"] and said[1] and not said[0] and not re.match(r"\d{4}", said[1]) and then_year(q, 0) is None:
            from .left import lead
            have = [k[:-3].replace("3달", "석 달") for k in ("3달(%)", "1년(%)", "3년(%)", "5년(%)", "10년(%)") if (p or r).get(k) is not None]
            a["답"] = lead([" ".join(said[1].split())], f"계산해 둔 {', '.join(have)} 변화로 답합니다.") + a["답"]
    if old and a["됨"]:
        a["답"] = old + a["답"]
    if ahead and a["됨"]:
        a["답"] = ahead + a["답"]
    if kind == "동" and a["됨"] and (m := budget(q)) and m[1] == INF and (v := p.get(LEASE if re.search(r"전세", q) else "84㎡(만원)")):  # 「송도 10억 넘어?」
        a["답"] = f"84㎡ 안팎 {'아파트 전세금' if '전세' in q else '아파트'}의 중간값은 {eok(v)}으로, {eok(int(m[0]))}{'을 넘습니다' if v > int(m[0]) else ' 그대로입니다' if v == int(m[0]) else '에 못 미칩니다'}. " + a["답"]
    return a


SINCE = {"3달(%)": "최근 석 달만 보면", "1년 6개월(%)": "1년 6개월 전보다는", "2년(%)": "2년 전보다는", "3년(%)": "3년 전보다는", "5년(%)": "5년 전보다는", "10년(%)": "10년 전보다는"}


def span_first(text, key, v):
    """「대구 집값 5년 전이랑 비교」. 1년 변화부터 늘어놓지 않고 물은 기간의 변화를 맨 앞에 말한다. 이미 1년으로 시작하는 답은 그대로."""
    m = re.search(r"(?P<곳>[^.]+?) 아파트값은 1년 사이(?= )", text)
    if key in SINCE and not m and v is not None and (said := f" 아파트값은 {SINCE[key]} {moved(v)}.") in text:
        return text.replace(said, said.replace("보다는", "보다", 1), 1)
    if key in SINCE and not m and v is not None and (m := re.search(rf"(?P<곳>[^.]+?) 아파트값은 (?P<앞>[^.]*\.\d%[^.]*\. )(?P<말>{SINCE[key]} {re.escape(moved(v))}\.)", text)):  # 1년 사이의 변화가 없는 동
        return text[:m.start()] + f"{m['곳']} 아파트값은 {m['말'].replace('보다는', '보다', 1)} {m['앞'].strip()}" + text[m.end():]
    if key not in SINCE or not m:
        return text
    if v is None:
        n = key[:-3]
        return text[:m.start()] + f"{m['곳']}에는 {'최근 석 달' if n == '3달' else f'{n} 전'}과 비교할 거래가 모자랍니다. 아파트값은 1년 사이" + text[m.end():]
    rest = text[m.end():].replace(f" {SINCE[key]} {moved(v)}.", "", 1)
    return text[:m.start()] + f"{m['곳']} 아파트값은 {SINCE[key].removesuffix('는') if '전' in key or '년' in key else '최근 석 달 사이'} {moved(v)}. 1년 사이에는" + rest


def then_year(q, now):
    """「5년 전에는 얼마였어」 「2015년 가격」이 가리키는 해. 지난 값을 묻지 않았으면 None. now는 올해."""
    named = re.search(r"집값|아파트\s*값|매매가", q) and re.search(r"20\d\d\s*년|\d+\s*년\s*전", q) and not re.search(r"부터|까지|동안(?!구)|이후|사이|내내", q)  # 「2020년 부평 집값」
    if not (re.search(PRICED, q) or named) or re.search(rf"{DEALS}|{UP}|{DOWN}|{BOUGHT}|전세|월세", q):
        return None
    m = re.search(rf"(20\d\d)\s*년(?!{THAN})|(\d+)\s*년\s*전(?!{THAN})|(재작년)(?!{THAN})|(작년|지난해)(?!{THAN})", q)
    return m and (int(m[1]) if m[1] else now - (int(m[2]) if m[2] else 2 if m[3] else 1))


THAN = r"\s*(?:보다|대비|에\s*비|이랑|하고|과|와)"
YEARS = "해마다 84㎡(만원)"


BOTH_YEARS = r"(20\d\d)\s*년?(?:에)?\s*(?:이랑|랑|하고|과|와|,|·|에서|부터|대비|보다|~|vs)\s*(20\d\d)\s*년"


DONG_FROM = 2016  # 동의 「해마다」는 이 해부터 차례로 늘어놓은 값이다(part5_money/realty.py)


def dated(d):
    """동의 줄에 구와 같은 꼴의 해마다 값을 붙인다. 아직 없으면 그대로."""
    v = d.get("해마다")
    return d | {YEARS: {str(DONG_FROM + i): x for i, x in enumerate(v) if x}} if v else d


COVID = r"코로나(?:\s*(?:19|바이러스|사태|시기|시절))?|팬데믹"


def covid(p, name):
    """「코로나 전이랑 후 인천 집값」 「코로나 이후 얼마나 올랐어?」. 번지기 전(2019년 10~12월)과 비교하고, 그사이의 해마다 값을 함께 말한다. 값이 없으면 None."""
    v, got, now = p.get("코로나 전(%)"), p.get(YEARS) or {}, p.get(DEAL)
    if v is None and not (got.get("2019") and now):
        return None
    text = f"{name} 아파트값은 코로나19가 번지기 전보다 {moved(v)}. 2019년 10~12월과 최근 석 달에 모두 팔린 같은 단지, 같은 면적끼리 비교했습니다. " if v is not None else ""
    if got.get("2019") and now:
        between_ = {y: got[y] for y in ("2020", "2021", "2022", "2023") if got.get(y)}
        top = max(between_, key=between_.get) if between_ else None
        text += (f"{'' if text else name + '의 '}84㎡ 안팎 아파트의 중간값은 2019년에 {eok(got['2019'])}이었고, " + (f"{top}년에 {eok(got[top])}까지 올랐으며, " if top and got[top] > max(got["2019"], now) else "")
                 + f"최근 1년은 {eok(now)}입니다. " + ("중간값에는 그사이 새로 지은 아파트도 들어 있습니다. " if v is not None else "그사이 새로 지은 아파트도 섞여 있어, 같은 집의 값이 그만큼 변했다는 뜻은 아닙니다. "))
    index = {k: x for k, x in (p.get("지수") or {}).items() if k >= "2018"}
    return _out(text.strip(), f"코로나19 전과 지금의 {name} 아파트값", _table(["해", "84㎡ 안팎 중간값"], [(f"{y}년", eok(x)) for y, x in got.items() if y >= "2018"]),
                [_line("집값 흐름(마지막 달 = 100)", "", {name: index})] if index else [_bar("해마다 84㎡ 안팎 중간값", "만 원", [(f"{y}년", x) for y, x in got.items() if y >= "2018"])], "집")


def two_years(p, name, q):
    """「2020년이랑 2025년 부평 집값 차이」. 두 해에 팔린 84㎡ 안팎의 중간값을 비교한다. 어느 한 해의 값이 없으면 None."""
    m = re.search(BOTH_YEARS, q)
    if not m or re.search(rf"{DEALS}|{BOUGHT}|전세|월세", q):
        return None
    (a, b), got = sorted(m.groups()), p.get(YEARS) or {}
    if a == b or a not in got or b not in got:
        return None
    gap = (got[b] / got[a] - 1) * 100
    text = (f"{a}년에 팔린 {name}의 84㎡ 안팎 아파트는 중간값이 {eok(got[a])}, {b}년에 팔린 것은 {eok(got[b])}입니다. "
            + ("두 해의 값이 거의 같습니다. " if abs(gap) < .5 else f"{b}년이 {eok(abs(got[b] - got[a]))}({abs(gap):.1f}%) {'높' if gap > 0 else '낮'}습니다. ")
            + "그사이 새로 지은 아파트도 섞여 있어, 같은 집의 값이 그만큼 변했다는 뜻은 아닙니다.")
    if p.get("5년(%)") is not None and gap > 0 > p["5년(%)"]:  # 새 아파트가 섞여 올랐을 뿐 같은 집은 내린 곳
        text += f" 같은 단지, 같은 면적끼리만 비교하면 최근 5년 동안은 {moved(p['5년(%)'])}."
    return _out(text, f"{name} {a}년과 {b}년 아파트값", _table(["해", "84㎡ 안팎 중간값"], [(f"{y}년", eok(x)) for y, x in got.items()]),
                [_bar("해마다 84㎡ 안팎 중간값", "만 원", [(f"{y}년", x) for y, x in got.items()])], "집")


def past(p, name, year, ago):
    """그해에 팔린 84㎡ 안팎의 중간값과 지금. 그해 값이 없으면 None."""
    v, now = (p.get(YEARS) or {}).get(str(year)), p.get("84㎡(만원)")
    if not v:
        return None
    if not now:  # 아파트가 적은 군은 최근 1년에 그 크기가 거의 팔리지 않아 지금의 중간값이 없다
        each = p.get("㎡당(만원)")
        return _out(f"{year}년에 팔린 {name}의 84㎡ 안팎 아파트는 중간값이 {eok(v)}이었습니다. 최근 1년에는 그 크기가 거의 팔리지 않아 지금 값과는 비교하지 못합니다." + (f" 최근 1년 동안 팔린 아파트는 모든 크기를 합쳐 1㎡에 {each:,.0f}만 원입니다." if each else ""),
                    f"{name} {year}년 아파트값", _table(["해", "84㎡ 안팎 중간값"], [(f"{y}년", eok(x)) for y, x in p[YEARS].items()]), [_bar("해마다 84㎡ 안팎 중간값", "만 원", [(f"{y}년", x) for y, x in p[YEARS].items()])], "집")
    gap = (now / v - 1) * 100
    text = (f"{year}년에 팔린 {name}의 84㎡ 안팎 아파트는 중간값이 {eok(v)}이었습니다. 최근 1년 동안 팔린 것은 {eok(now)}으로, "
            + ("거의 같습니다. " if abs(gap) < .5 else f"그때보다 {abs(gap):.1f}% {'높' if gap > 0 else '낮'}습니다. ")
            + "그사이 새로 지은 아파트도 섞여 있어, 같은 집의 값이 그만큼 변했다는 뜻은 아닙니다.")
    near = next((k for k in (ago, *([5] if 5 < ago < 9 else [10] if ago >= 9 else [])) if p.get(f"{k}년(%)") is not None), None)  # 새 아파트가 섞인 값만 말하면 같은 집도 오른 것으로 읽힌다
    if near:
        text += f" 같은 단지, 같은 면적끼리만 비교하면 {near}년 전보다 {moved(p[f'{near}년(%)'])}."
    return _out(text, f"{name} {year}년 아파트값", _table(["해", "84㎡ 안팎 중간값"], [(f"{y}년", eok(x)) for y, x in p[YEARS].items()]),
                [_bar("해마다 84㎡ 안팎 중간값", "만 원", [(f"{y}년", x) for y, x in p[YEARS].items()])], "집")


def _deals(p, kind, r):
    """그 구나 동에서 한 해 동안 팔린 아파트 수와, 다른 곳에 견준 순위."""
    key, rows = ("거래", r["동"]) if kind == "동" else ("1년 거래", r["구"])
    name = lambda x: x["구"] if kind == "구" else f"{x['구']} {x['동']}"  # noqa: E731
    ds = sorted((x for x in rows if x["구"] in p.get("안", [x["구"]])), key=lambda x: -x[key])
    if p.get("안"):
        return _out(f"{name(p)}에서는 최근 1년 사이 아파트가 {p[key]:,}건 팔렸습니다. 구별로는 " + ", ".join(f"{name(x).split()[-1]} {x[key]:,}건" for x in ds) + "입니다.", f"{name(p)} 아파트 거래 수", _gu_table(r | {"구": ds}),
                    [_bar("거래가 많은 구부터, 1년 거래", "건", [(name(x).split()[-1], x[key]) for x in ds])], "집")
    text = f"{name(p)}에서는 최근 1년 사이 아파트가 {p[key]:,}건 팔렸습니다. {r['지역']}의 {gu_word(r) if kind == '구' else kind} {len(ds)}곳 가운데 "
    text += "가장 많습니다." if p is ds[0] else f"{ds.index(p) + 1}번째로 많습니다. 가장 많은 곳은 {name(ds[0])}({ds[0][key]:,}건)입니다."
    return _out(text, f"{name(p)} 아파트 거래 수", _gu_table(r) if kind == "구" else _dong_table(ds),
                [_bar(f"거래가 많은 {kind}부터, 1년 거래", "건", [(name(x).split()[-1], x[key]) for x in ds[:12]])], "집")


GAP = r"차이|갭|얼마나\s*(?:더\s*)?(?:비싸|싸|높|낮)|몇\s*배"


def between(p, name):
    """「집값이 전세보다 얼마나 비싸?」. 84㎡ 안팎의 매매와 전세 중간값의 차이. 둘 중 하나라도 없으면 None."""
    sale, lease = p.get("84㎡(만원)"), p.get("전세 84㎡(만원)")
    if not sale or not lease:
        return None
    text = (f"{name}의 84㎡ 안팎 아파트는 매매가가 전세금보다 {eok(abs(sale - lease))} {'비쌉니다' if sale >= lease else '쌉니다'}. 매매 중간값은 {eok(sale)}, 전세 중간값은 {eok(lease)}입니다. "
            + (f"같은 단지와 면적끼리 비교하면 전세금은 매매가의 {p['전세가율(%)']:.0f}%쯤입니다. " if p.get("전세가율(%)") is not None else "")
            + "팔린 집과 전세를 놓은 집이 서로 달라, 한 집의 매매가와 전세금 차이와는 다를 수 있습니다.")
    return _out(text, f"{name} 아파트 매매가와 전세금의 차이", [], [_bar(f"{name} 84㎡ 안팎 아파트의 중간값", "만 원", [("매매", sale), ("전세", lease)])], "집")


def worth(p, name):
    """「얼마야?」의 첫 문장. 값을 셈해 두지 않았으면 빈 문자열."""
    mid, m2 = p.get("84㎡(만원)"), p.get("㎡당(만원)")
    if mid:
        return f"{name}의 84㎡ 안팎 아파트는 중간값이 {eok(mid)}입니다. " + (f"1㎡로 치면 {m2:,}만 원입니다. " if m2 else "") + "최근 1년 동안 팔린 값으로 계산했습니다. "
    return f"{name} 아파트는 1㎡에 {m2:,}만 원입니다. 최근 1년 동안 팔린 값의 중간값입니다. " if m2 else ""


def apart(p):
    """84㎡의 두 중간값을 나눈 것과 전세가율이 크게 어긋나면 그 까닭. 팔린 집과 전세로 나온 집이 서로 달라 전세가 매매보다 비싸게 나오는 구도 있다."""
    sale, lease, rate = p.get("84㎡(만원)"), p.get(LEASE), p.get("전세가율(%)")
    if not (sale and lease and rate) or abs(lease / sale * 100 - rate) < 20 and lease <= sale:
        return ""
    return (" 84㎡의 중간값은 " + ("전세가 매매보다 높습니다. " if lease > sale else f"전세가 매매의 {lease / sale * 100:.0f}%입니다. ")
            + "팔린 집과 전세로 나온 집이 서로 달라 생긴 차이입니다. " + f"{rate:.0f}%는 같은 단지, 같은 크기의 집끼리 비교한 값입니다.")


def _dong(d, r, lease=False, priced=False):
    if d["구"] in ("동구", "서구", "남구", "북구", "중구", "강서구") and r.get("지역"):  # 여러 도시에 있는 이름이라 어느 도시인지 함께 적는다
        d = d | {"구": f"{r['지역']} {d['구']}"}
    won = f"84㎡ 안팎은 중간값이 {eok(d['84㎡(만원)'])}이고, " if d["84㎡(만원)"] else ""
    change = moves(d, (("1년 사이", "1년(%)"), ("3년 전보다는", "3년(%)"), *((("5년 전보다는", "5년(%)"),) if d["1년(%)"] is None or d["3년(%)"] is None else ())))
    if d["1년(%)"] is None and change != FEW:
        change += " 최근 1년 사이의 변화는 비교할 거래가 모자라 계산하지 못했습니다."  # 최근 거래가 적은 동도 5년 전과는 비교해 둔 곳이 있다
    now = f"{won}1㎡로 치면 {d['㎡당(만원)']:,}만 원입니다(최근 1년 거래 {d['거래']:,}건)."
    text = f"{d['구']} {d['동']} 아파트는 {now.replace('안팎은 중간값', '안팎의 중간값')} {change}" if change == FEW else f"{d['구']} {d['동']} 아파트값은 {change} {now}"
    if priced and d["㎡당(만원)"]:  # 값을 물었으면 오르내린 것보다 값부터
        text = worth(d, f"{d['구']} {d['동']}") + change + f" 최근 1년 거래는 {d['거래']:,}건입니다."
    if d["전세가율(%)"] is not None:
        text += f" 전세금은 매매가의 {d['전세가율(%)']:.0f}%쯤입니다."
    if lease and d["전세가율(%)"] is not None:
        text = (f"{d['구']} {d['동']} 아파트 전세금은 매매가의 {d['전세가율(%)']:.0f}%쯤입니다. {won}1㎡로 치면 {d['㎡당(만원)']:,}만 원입니다(최근 1년 매매 {d['거래']:,}건). "
                "전세금이 얼마인지는 따로 계산해 두지 않아 비율로만 알려 드립니다.").replace("84㎡ 안팎은", "84㎡ 안팎 매매는")
    if lease and d.get("전세 84㎡(만원)"):
        text = (f"{d['구']} {d['동']} 아파트 전세금은 84㎡ 안팎의 중간값이 {eok(d['전세 84㎡(만원)'])}입니다. 최근 1년 동안 새로 맺은 전세 계약으로 계산했고, 갱신한 계약은 뺐습니다."
                + (f" 매매가의 {d['전세가율(%)']:.0f}%쯤입니다." if d["전세가율(%)"] is not None else "") + (f" 매매가는 84㎡ 안팎의 중간값이 {eok(d['84㎡(만원)'])}입니다." if d["84㎡(만원)"] else ""))
    text += apart(d) if lease else ""
    peers = [x for x in r["동"] if x["구"] == d["구"] and x["1년(%)"] is not None]
    rows = sorted(((x["동"].split()[-1], x["1년(%)"]) for x in peers), key=lambda x: -x[1])[:12]
    return _out(text, f"{d['구']} {d['동']} 아파트 집값", _dong_table(peers), [_bar(f"{d['구']} 동별 1년 변화", "%", rows)] if rows else [], "집")


def _dong_table(ds):
    return _table(["동", "1년 거래", "㎡당(만 원)", "84㎡", "1년", "3년", "전세가율"],
                  [(f"{d['구']} {d['동']}", f"{d['거래']:,}", f"{d['㎡당(만원)']:,}", eok(d["84㎡(만원)"]) if d["84㎡(만원)"] else "-",
                    pct(d["1년(%)"]), pct(d["3년(%)"]), "-" if d["전세가율(%)"] is None else f"{d['전세가율(%)']:.0f}%") for d in ds])


def _city(g, r, lease, priced):
    """구가 여럿인 도시. 도시 전체 값이 있으면 그것부터, 이어서 구마다의 값을 말한다."""
    rows = [x for x in r["구"] if x["구"] in g["안"]]
    name = lambda x: x["구"].split()[-1]  # noqa: E731
    head, text = "", []
    if g.get("㎡당(만원)") is not None:
        head = _gu({k: v for k, v in g.items() if k != "안"}, r, lease, priced)["답"] + " "
    for key, what in ((LEASE, "84㎡ 안팎 아파트 전세금의 중간값"),) if priced and lease else (("84㎡(만원)", "84㎡ 안팎 아파트의 중간값"),) if priced else ():
        if have := sorted((x for x in rows if x.get(key)), key=lambda x: -x[key]):
            text.append(f"{'구마다 보면 ' if head else g['구'] + '에서 '}{what}은 " + ", ".join(f"{name(x)} {eok(x[key])}" for x in have) + "입니다.")
    key, what = ("전세 1년(%)", "전세") if lease else ("1년(%)", "아파트값")
    have = sorted((x for x in rows if x.get(key) is not None), key=lambda x: -x[key])
    if len(have) > 1:
        text.append(f"{'' if text else '구마다 보면 ' if head else g['구'] + ' '}{what}{'는' if lease else '은'} 1년 사이 " + ends([{**x, "구": name(x)} for x in have], key) + (f" 나머지는 {', '.join(f'{name(x)} {pct(x[key])}' for x in have[1:-1])}입니다." if len(have) > 2 else ""))
    if not head and not lease and (have := sorted((x for x in rows if x.get("전세 1년(%)") is not None), key=lambda x: -x["전세 1년(%)"])):
        text.append("전세는 1년 사이 " + ", ".join(f"{name(x)} {pct(x['전세 1년(%)'])}" for x in have) + "입니다.")
    if not head:
        text.append(f"{g['구']} 전체를 합친 값은 아직 계산해 두지 않았습니다.")
    title = "84㎡ 안팎 중간값" if priced else f"구별 {what} 1년 변화"
    show = LEASE if priced and lease else "84㎡(만원)" if priced else key
    return _out(head + " ".join(text), f"{g['구']} 아파트 집값", _gu_table(r | {"구": rows}),
                [_bar(title, "만 원" if priced else "%", [(name(x), x[show]) for x in sorted((x for x in rows if x.get(show) is not None), key=lambda x: -x[show])])], "집")


def _gu(g, r, lease=False, priced=False):
    if g.get("안"):
        return _city(g, r, lease, priced)
    change = moves(g, (("1년 사이", "1년(%)"), ("최근 석 달만 보면", "3달(%)"), ("5년 전보다는", "5년(%)")))
    text = change if change == FEW else f"{g['구']} 아파트값은 {change}"
    if change == FEW and not priced:
        text = (worth(g, g["구"]) + change) if not lease else change
    if g.get("전세 1년(%)") is not None:
        text += f" 전세는 1년 사이 {moved(g['전세 1년(%)'])}."
    if g["전세가율(%)"] is not None:
        text += f" 전세금은 매매가의 {g['전세가율(%)']:.0f}%쯤입니다."
    if lease and g["전세 1년(%)"] is not None:
        text = f"{g['구']} 전세는 1년 사이 {moved(g['전세 1년(%)'])}. " + (f"전세금은 매매가의 {g['전세가율(%)']:.0f}%쯤입니다. " if g["전세가율(%)"] is not None else "") + (f"아파트값은 1년 사이 {moved(g['1년(%)'])}." if g["1년(%)"] is not None else "")
    if priced and lease and g.get("전세 84㎡(만원)"):
        text = f"{g['구']} 아파트 전세금은 84㎡ 안팎의 중간값이 {eok(g['전세 84㎡(만원)'])}입니다. " + text
    elif priced and not lease:
        text = worth(g, g["구"]) + text
    text += apart(g) if priced and lease else ""
    if lease and not g.get(LEASE) and g.get("전세 1년(%)") is None:  # 「태안 전세 얼마야」에 전세가 없다는 말 없이 답하던 것
        home = worth(g, g["구"]) or (f"{g['구']}의 아파트는 1㎡에 {g['㎡당(만원)']:,}만 원에 팔렸습니다(최근 1년의 중간값). " if g.get("㎡당(만원)") else "")
        text = f"{_un(g['구'])} 최근 1년 동안 새로 맺은 아파트 전세 계약이 적어 전세금을 계산하지 못했습니다. " + (f"대신 팔린 값을 보면, {home}" if home else "")
    elif not lease and change == FEW and g.get("㎡당(만원)") is None:
        text = f"{_un(g['구'])} 최근 1년 동안 팔린 아파트가 적어 값을 계산하지 못했습니다."
    return _out(text.strip(), f"{g['구']} 아파트 집값", _gu_table(r), [_line("집값 흐름(마지막 달 = 100)", "", {g["구"]: g["지수"], r["지역"]: r["지수"]})], "집")


NOTE = ["", "- 변화는 두 시기에 모두 팔린 같은 단지, 같은 면적끼리만 비교한 값입니다. 흐름 그래프에는 그사이 새로 지은 집도 들어 있어 조금 다릅니다."]


def _gu_table(r):
    return _table(["구", "1년 거래", "㎡당(만 원)", "3달", "1년", "3년", "5년", "10년", "전세 1년", "전세가율"],
                  [(g["구"], f"{g['1년 거래']:,}", "-" if g["㎡당(만원)"] is None else f"{g['㎡당(만원)']:,}",
                    *(pct(g[k]) for k in ("3달(%)", "1년(%)", "3년(%)", "5년(%)", "10년(%)", "전세 1년(%)")),
                    "-" if g["전세가율(%)"] is None else f"{g['전세가율(%)']:.0f}%") for g in r["구"]]) + NOTE


def _all(r, lease=False, priced=False):
    gs = sorted((g for g in r["구"] if g["1년(%)"] is not None), key=lambda g: -g["1년(%)"])
    if not gs:
        return _no("구끼리 비교하기에는 거래가 모자랍니다.")
    text = (f"{r['지역']} 아파트값은 1년 사이 {moved(r['1년(%)'])}. 최근 석 달만 보면 {moved(r['3달(%)'])}. "
            + (f"3년 전보다는 {moved(r['3년(%)'])}. " if r.get("3년(%)") is not None else "") +
            f"5년 전보다는 {moved(r['5년(%)'])}. 1년 동안의 변화를 {gu_word(r)}별로 보면 {ends(gs, '1년(%)')} "
            f"{r['마지막 거래']}까지의 거래로 계산했습니다.")
    text = (worth(r, r["지역"]) if priced and not lease else "") + text
    ls = sorted((g for g in r["구"] if g["전세 1년(%)"] is not None), key=lambda g: -g["전세 1년(%)"])
    if lease and len(ls) > 1:
        mid = r.get("전세 84㎡(만원)") if priced else None
        head = f"{r['지역']} 아파트 전세금은 84㎡ 안팎의 중간값이 {eok(mid)}입니다. " if mid else ""
        whole = r.get("전세 1년(%)")  # 시도 전체의 값은 새로 낸 요약부터 있다
        way = {g["전세 1년(%)"] > 0 for g in ls} if all(g["전세 1년(%)"] for g in ls) else set()
        lead = f"{r['지역']} 전세는 1년 사이 " + (f"{moved(whole)}. {gu_word(r)}별로 보면 " if whole is not None else f"모든 {gu_word(r)}에서 {'올랐' if way == {True} else '내렸'}습니다. " if len(way) == 1 else "")
        return _out(head + f"{lead}{ends(ls, '전세 1년(%)')} "
                    f"아파트값은 {r['지역']} 전체로 1년 사이 {moved(r['1년(%)'])}.", f"{r['지역']} 전세", _gu_table(r), [_bar("구별 전세 1년 변화", "%", [(g["구"], g["전세 1년(%)"]) for g in ls])], "집")
    return _out(text, f"{r['지역']} 아파트 집값", _gu_table(r),
                [_line("집값 흐름(마지막 달 = 100)", "", {r["지역"]: r["지수"]}), _bar("구별 1년 변화", "%", [(g["구"], g["1년(%)"]) for g in gs])], "집")


LEVEL = r"(\d[\d,]*)\s*(만|천)?\s*(?:포인트|선|대)?(?:을|를|은|이|까지|보다|에|으로|로)?\s*(?:(?:언제|처음(?:으로)?|맨\s*처음)\s*)*(넘|돌파|찍|도달|위|이상|아래|밑|이하|깨|무너|떨어)"


def crossed(name, x, q):
    """「코스피 5000 넘은 적 있어?」. 그런 질문이 아니면 None."""
    m = re.search(LEVEL, re.sub(r"(?<=\s)만(?=\s*(?:포인트|선)?(?:을|를)?\s*(?:넘|돌파|찍))", "1만", re.sub(r"코스피\s*200(?!\d)", "코스피", q)))
    if not m or re.search(rf"{AHEAD}|[을를]까", q):
        return None
    n = int(m[1].replace(",", "")) * {"만": 10000, "천": 1000, None: 1}[m[2]]
    if n < 300:
        return None
    low = bool(re.search(r"아래|밑|이하|깨|무너|떨어", m[3]))
    over = (lambda v: v < n) if low else (lambda v: v > n)
    un, s, word = "코스닥이" if name == "코스닥" else f"{name}{'이' if name[-1] == '0' else '가'}", x["달마다"], "낮았던" if low else "높았던"
    day, far = x.get("통틀어 최저" if low else "통틀어 최고") or (min if low else max)(s.items(), key=lambda kv: kv[1])
    day, what = day if len(day) > 7 else ym(day), f"{n:,}{'보다 낮았던' if low else '을 넘은'}"
    end = f"종가로 가장 {word} 날은 {day}, {far:,.2f}입니다."
    if not over(far):
        text = f"{un} {what} 적은 없습니다. {end} 자료가 있는 {next(iter(s))[:4]}년부터 살펴본 결과입니다."
    else:
        text = f"{un} {what} 적이 있습니다. {end} "
        ks = list(s)
        hit = next((b for a, b in zip(ks, ks[1:]) if over(s[b]) and not over(s[a])), None)
        if hit and re.search(r"언제|처음|며칠", q):
            text = f"{un} {n:,}{' 아래로 처음 내려간' if low else '을 처음 넘은'} 때는 달마다 마지막 날의 종가로 보면 {ym(hit)}({s[hit]:,.2f})입니다. {end} "
        elif hit:
            text += f"달마다 마지막 날의 종가로 보면 {ym(hit)}({s[hit]:,.2f})에 처음 {'그 아래로 내려갔' if low else '넘었'}습니다. "
        text += f"자료는 {next(iter(s))[:4]}년부터 있습니다."
    text += f" 가장 최근 종가는 {x['날']}의 {x['종가']:,.2f}입니다."
    return _out(text, f"{un} {what} 때 찾기", [], [_line(f"{name} 달 끝 값", "", {name: s})], "주식")


def pandemic(q, m):
    """「코로나 때 코스피 얼마나 떨어졌어?」. 2020년 1월 말과 3월의 바닥, 그해 말을 비교한다. 그런 질문이 아니거나 그때 자료가 없으면 None."""
    name = "코스닥" if "코스닥" in q and "코스피" not in q else "코스피"
    x = m["지수"][name]
    s, low = x["달마다"], x.get("통틀어 최저", ["", 0])
    if not re.search(r"코로나|팬데믹", q) or re.search(r"전망|[을를]까|202[1-9]|올해|작년|지금|요즘", q) or not {"2020-01", "2020-12"} <= set(s) or not low[0].startswith("2020-03"):
        return None
    a, end = s["2020-01"], s["2020-12"]
    text = (f"{name}{'은' if name == '코스닥' else '는'} 코로나19가 번지던 {low[0]}에 {low[1]:,.2f}까지 내려 1월 말({a:,.2f})보다 {(1 - low[1] / a) * 100:.1f}% 낮았습니다. "
            f"그해 말에는 {ro(f'{end:,.2f}')} 1월 말보다 {abs(end / a - 1) * 100:.1f}% {'높' if end > a else '낮'}았습니다. 모두 종가 기준입니다.")
    return _out(text, f"2020년의 {name}", [], [_line(f"{name} 달 끝 값", "", {name: {k: v for k, v in s.items() if k < "2021-07"}})], "주식")


def month_habit(name, x, q, today):
    """「코스피 1월에 보통 올라?」. 그달의 변화를 해마다 세어 말한다. 해를 말했거나 세 해가 안 되면 None."""
    ms = re.findall(r"(?<![\d년])(?<!년 )(1[0-2]|[1-9])\s*월", q)
    if len(ms) != 1 or not re.search(r"보통|대체로|대개|원래|해마다|매년|자주|주로|늘\s|항상|효과|편이", q) or re.search(r"작년|지난|올해|재작년|\d\s*년|보다", q):
        return None
    n = int(ms[0])
    s = (x["달마다"] if x.get("옛 값은 평균") else (x.get(OLD) or {}) | x["달마다"])
    before = lambda y: f"{y}-{n - 1:02d}" if n > 1 else f"{y - 1}-12"  # noqa: E731
    got = {y: (s[b] / s[before(y)] - 1) * 100 for b in sorted(s) if int(b[5:]) == n and b < f"{today:%Y-%m}" and before(y := int(b[:4])) in s}
    if len(got) < 3:
        return None
    up, down = [y for y, v in got.items() if v > 0], [y for y, v in got.items() if v <= 0]
    ga, first, last = "은" if name == "코스닥" else "는", min(got), max(got)
    mean = sum(got.values()) / len(got)
    word = "오른 해가 더 많았습니다" if len(up) > len(down) else "내린 해가 더 많았습니다" if len(up) < len(down) else "오른 해와 내린 해가 같았습니다"
    text = f"{name}{ga} {n}월에 {word}. {first}년부터 {last}년까지 {len(got)}번의 {n}월 가운데 {len(up)}번 올랐고, 평균은 {mean:+.1f}%입니다. ".replace("+", "")
    hi, lo = max(got, key=got.get), min(got, key=got.get)
    text += f"가장 좋았던 해는 {hi}년({got[hi]:+.1f}%), 가장 나빴던 해는 {lo}년({got[lo]:+.1f}%)입니다. "
    text += f"{len(got)}번뿐이라 올해도 그럴 것이라고 볼 근거는 되지 못합니다. 달의 마지막 날 종가끼리 견주었습니다."
    if f"{last}-{n:02d}" == x["날"][:7] and int(x["날"][8:]) < 30:
        text += f" {last}년 {n}월은 {int(x['날'][8:])}일까지의 값입니다."
    return _out(text, f"해마다 {n}월의 {name}", _table(["해", f"{n}월 변화"], [(f"{y}년", f"{v:+.1f}%") for y, v in sorted(got.items(), reverse=True)]), [_bar(f"해마다 {n}월 {name} 변화", "%", [(f"{y}년", round(v, 1)) for y, v in got.items()])], "주식")


def back_then(name, x, q, today):
    """「코스피 작년에 얼마나 올랐어?」 「코스피 작년 3월에 떨어졌어?」. 지난 해나 달의 변화를 달 끝 값으로 계산한다. 자료가 없거나 올해 전체를 물었으면 None."""
    from .closed import no_trade
    s = (x["달마다"] if x.get("옛 값은 평균") else (x.get(OLD) or {}) | x["달마다"])
    if re.search(rf"(?:작년|지난해|전년|20\d\d\s*년|월)\s*(?:보다|대비|에\s*비|이랑|하고|부터|까지|과|와)|언제|최고|최저|고점|저점|바닥|이맘때|\d\s*일|겨울|여름|봄(?![가-힣])|가을|규칙|사고\s*팔|샀|벌|{AHEAD}", q):
        return None
    ys, ms = re.findall(r"((?:19|20)\d\d)\s*년", q), re.findall(r"(?<!\d)(1[0-2]|[1-9])\s*월", q)
    if len(ys) > 1 or len(ms) > 1 or re.search(r"(?:작년|지난해)\S*\s*마지막\s*(?:거래일|날)", q):  # 그날의 종가는 year_end가 답한다
        return None
    y = int(ys[0]) if ys else today.year - 2 if "재작년" in q else today.year - 1 if re.search(r"작년|지난해", q) else None
    if ms:
        y = y or (today.year if int(ms[0]) < today.month else today.year - 1)
        b = f"{y}-{int(ms[0]):02d}"
        a = f"{y}-{int(ms[0]) - 1:02d}" if int(ms[0]) > 1 else f"{y - 1}-12"
        when, before = f"{y}년 {ms[0]}월에", "한 달 앞 마지막 날"
    elif y:
        a, b, when, before = f"{y - 1}-12", f"{y}-12", f"{y}년에", f"{y - 1}년 마지막 날"
    else:
        return None
    if a not in s or b not in s or b >= f"{today:%Y-%m}":
        return None
    gap = (s[b] / s[a] - 1) * 100
    ga = "이" if name == "코스닥" else "가"
    end = "그달 마지막 날" if ms else "그해 마지막 날"
    if x["날"][:7] == b and any(not no_trade(date.fromisoformat(x["날"]) + timedelta(days=n)) for n in range(1, calendar.monthrange(y, int(b[5:]))[1] - int(x["날"][8:]) + 1)):
        end = x["날"]  # 그달의 마지막 거래일 값이 아직 안 들어왔다
    text = f"{when} {name}{ga} {moved(gap)}. {before} {s[a]:,.2f}에서 {end} {ro(f'{s[b]:,.2f}')} 바뀌었습니다. "
    if not ms:
        part = {k: v for k, v in s.items() if k[:4] == str(y)}
        hi, lo = max(part, key=part.get), min(part, key=part.get)
        text += f"달마다 마지막 날로 보면 {int(hi[5:])}월({part[hi]:,.2f})에 가장 높았고, {int(lo[5:])}월({part[lo]:,.2f})에 가장 낮았습니다. "
    text += f"지금({x['날']}) 종가는 {x['종가']:,.2f}입니다. 모두 종가이고, 배당은 넣지 않았습니다."
    return _out(text, f"{when[:-1]} {name}", _table(["달", f"{name} 달 끝 값"], [(ym(k), f"{v:,.2f}") for k, v in sorted(s.items(), reverse=True) if k[:4] == str(y)]), [_line(f"{name} 달 끝 값", "", {name: s})], "주식") | {"변화": gap, "길": f"{s[a]:,.2f}에서 {end} {ro(f'{s[b]:,.2f}')}"}


def both_then(m, q, today):
    """「코스닥이 코스피보다 작년에 더 올랐어?」 「2024년에 코스피랑 코스닥 중 뭐가 더 올랐어」. 그해(그달)의 두 변화를 비교한다. 때를 말하지 않았거나 값이 없으면 None."""
    a, b = (back_then(k, m["지수"][k], q, today) for k in ("코스피", "코스닥"))
    if not a or not b:
        return None
    x, y, when = a["변화"], b["변화"], a["읽은 뜻"].removesuffix(" 코스피")
    up = "코스피가" if x > y else "코스닥이"
    text = f"{when}에는 {up} {'더 올랐습니다' if max(x, y) > 0 else '덜 내렸습니다'}. " if abs(x - y) >= .05 else f"{when}에는 두 지수가 비슷하게 움직였습니다. "
    text += "".join(f"{name} {r['길']} {moved(r['변화'])}. " for name, r in (("코스피는", a), ("코스닥은", b)))
    now = {k: m["지수"][k] for k in ("코스피", "코스닥")}
    text += f"가장 최근 종가({now['코스피']['날']})는 코스피 {now['코스피']['종가']:,.2f}, 코스닥 {now['코스닥']['종가']:,.2f}입니다. 모두 종가이고, 배당은 넣지 않았습니다."
    return _out(text, f"{when} 코스피와 코스닥 비교", _table(["지수", "변화"], [(k, f"{v:+.1f}%") for k, v in (("코스피", x), ("코스닥", y))]), [_bar(f"{when} 지수 변화", "%", [("코스피", round(x, 1)), ("코스닥", round(y, 1))])], "주식")


YEAR_END = r"폐장|마지막\s*(?:거래일|종가|날)|(?:얼마|몇|어떻게)\S*\s*(?:에|로|으로)?\s*(?:끝났|끝나|마감|마쳤)|(?:끝났|마감했|마쳤)"


def year_end(name, x, q, today):
    """「올해 마지막 날 코스피 얼마로 끝났어」. 주식시장은 12월 31일에 쉬므로 그 앞의 거래일이 마지막이다. 그날의 값이 아직 없으면 없다고 말하고 가진 마지막 종가를 준다."""
    from .closed import no_trade
    if (m := re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월\s*(3[01]|[12]\d|[1-9])\s*일", q)) and not re.search(r"20\d\d|보다|대비|부터|이후|최고|최저", q):  # 「12월 30일 코스피」인데 그날의 값이 아직 없을 때
        try:
            on = date(today.year, int(m[1]), int(m[2]))
            on = on if on <= today else on.replace(year=today.year - 1)
        except ValueError:
            return None
        if f"{on}" > x["날"] and not no_trade(on):
            return f"{on}의 {name} 종가는 아직 들어오지 않았습니다. 가장 최근 값은 {x['날']}의 {x['종가']:,.2f}입니다. 자료는 영업일 기준으로 하루 늦게 들어옵니다."
    if not re.search(YEAR_END, q) or not re.search(r"올해|금년|작년|지난해|한\s*해|폐장|12월\s*31일|연말", q) or re.search(r"20\d\d|이번\s*주|지난\s*주|어제|재작년|보다|대비|(?:작년|지난해)\S*\s*어떻게", q):  # 「작년 어떻게 끝났어」는 한 해의 변화를 묻는 말이다
        return None
    if re.search(r"작년|지난해", q) or today.month == 1 and not re.search(r"올해|금년", q):  # 「작년 마지막 날 코스피 얼마로 끝났어」
        end, y = date(today.year - 1, 12, 31), today.year - 1
        while no_trade(end):
            end -= timedelta(days=1)
        topic, got = f"{name}{'은' if name == '코스닥' else '는'}", x["달마다"].get(f"{y}-12")
        late = x["날"] < f"{end}"
        if got is None or late and x["날"][:4] != str(y):
            return None
        if late:
            return f"지난해 마지막 거래일은 {end}이고, 그날의 {name} 종가는 아직 들어오지 않았습니다. 바로 앞의 값은 {x['날']}의 {x['종가']:,.2f}입니다. 자료는 영업일 기준으로 하루 늦게 들어옵니다."
        now = f" 가장 최근 종가는 {x['날']}의 {x['종가']:,.2f}이고, 그때보다 {moved((x['종가'] / got - 1) * 100)}." if x["날"] > f"{end}" else ""
        return f"{topic} 지난해 마지막 거래일인 {end}에 {got:,.2f}로 끝났습니다.{now} 12월 31일에는 주식시장이 쉽니다."
    if today.month < 12:
        return None
    end = date(today.year, 12, 31)
    while no_trade(end):
        end -= timedelta(days=1)
    got, topic = date.fromisoformat(x["날"]), f"{name}{'은' if name == '코스닥' else '는'}"
    year = f" 지난해 마지막 종가보다 {moved(x['올해(%)'])}." if x.get("올해(%)") is not None else ""
    if got >= end:
        return f"{topic} 올해 마지막 거래일인 {end}에 {x['종가']:,.2f}로 끝났습니다.{year} 12월 31일에는 주식시장이 쉽니다."
    if today <= end:
        return f"올해 주식시장은 {end}까지 열립니다. {topic} {x['날']}에 {x['종가']:,.2f}로 끝났습니다.{year} 자료는 영업일 기준으로 하루 늦게 들어옵니다."
    return f"올해 마지막 거래일은 {end}이고, 그날의 {name} 종가는 아직 들어오지 않았습니다. 바로 앞의 값은 {x['날']}의 {x['종가']:,.2f}입니다.{year} 자료는 영업일 기준으로 하루 늦게 들어옵니다."


def stock(q, m, today=None):
    """주가지수 답. 답에 넣지 못한 말이 있으면 맨 앞에서 밝힌다."""
    if a := pandemic(q, m):
        return a
    q = re.sub(r"(?<![가-힣])(?:작년|지난해)\s*(?:연?말|마지막\s*날|12월\s*말)\s*(?:보다|대비|이랑|과|와|하고|에\s*비해서?|부터)는?", "올해 들어", q)  # 지난 한 해의 변화가 아니라 그 뒤의 변화를 물은 것이다
    from .left import THEN, lead, money_left
    a = _stock(q, m, today)
    left = [w for w in money_left(q, [], stock=True) if not (a["됨"] and a["읽은 뜻"].startswith("해마다 ") and re.fullmatch(r"\d+\s*월|효과|편", w))
            and not (a["됨"] and w in ("올해", "금년", "연초") and "올해 들어" in a["답"])
            and not (a["됨"] and "때 찾기" in a["읽은 뜻"] and re.match(r"처음|\d|돌파|찍|도달|포인트|깨|무너|아래|밑|이상|위", w))
            and not (a["됨"] and w in ("올해", "금년") and re.search(r"^코스[피닥][이가] 올해", a["답"]))
            and not (a["됨"] and re.fullmatch(r"(?:지난|저번|이번)\s*주", w) and "그 앞 주" in a["답"])
            and not (a["됨"] and re.fullmatch(THEN, w) and re.search(r"에서 (?:그[해달] 마지막 날|20\d\d-\S+) ", a["답"]))
            and not (a["됨"] and re.fullmatch(THEN, w) and re.search(r"^(?:코스[피닥][은는] )?\d{4}년(?: \d+월)?(?:부터 | 말보다 |의 값은 자료에 없어)", a["답"]))
            and not (a["됨"] and (re.fullmatch(THEN, w) or w in ("올해", "금년")) and re.search(r"(?:^|답합니다\. )코스[피닥][이가] \d{4}년에 가장 ", a["답"]))
            and not (a["됨"] and (re.fullmatch(THEN, w) or w in ("올해", "금년")) and re.search(r"^\d{4}년에 코스[피닥][이가] 하루에 가장 많이 ", a["답"]))
            and not (a["됨"] and w in ("작년", "지난해") and re.search(rf"^코스[피닥][이가] 하루에 가장 많이 \S+ 날은 {(today or now_kst().date()).year - 1}-", a["답"]))
            and not (a["됨"] and "한 해 마지막 거래일" in a["읽은 뜻"] and re.match(rf"올해|금년|작년|지난해|연말|한|해|12월|31일|날|{YEAR_END}|끝|마감|마지막|거래일", w))
            and not (a["됨"] and a["읽은 뜻"].endswith("오른 날과 내린 날") and (re.fullmatch(THEN, w) or re.match(r"올해|금년|며칠|몇|일|번", w)))
            and not (a["됨"] and w in ("오늘", "어제", "하루") and "자료에 있는 마지막 거래일" in a["답"])]
    a["답"] = lead(left, "주가지수의 지난 기록만 답합니다." if a["됨"] else "") + a["답"]
    return last_year(a, m["지수"]["코스피"]["날"], today or now_kst().date())


def last_year(a, day, today):
    """새해 첫 거래일의 값이 들어오기 전(1월 초). 자료의 「올해 들어」는 지난해의 것이므로 몇 년 것인지로 바꾸고 그렇게 말한다. day는 자료의 마지막 날."""
    if int(day[:4]) >= today.year or not a or not a.get("됨"):
        return a
    said = re.search(r"올해 들어|올해 가장", a["답"])

    def put(x):
        if isinstance(x, str):
            return re.sub(r"올해(?= 들어| 가장)|^올해$|(?<=\| )올해(?= \|)", f"{day[:4]}년", x)
        return {k: put(v) for k, v in x.items()} if isinstance(x, dict) else [put(v) for v in x] if isinstance(x, (list, tuple)) else x
    a = put(a)
    return a | {"답": f"올해 거래된 값은 아직 자료에 없어 지난해로 답합니다. {a['답']}"} if said else a


HIGH, LOW = r"최고|고점|꼭대기|천장|(?:제일|가장)\s*(?:높|비싸|비쌌)", r"최저|저점|바닥|(?:제일|가장)\s*(?:낮|싸|쌌)"


def peak(name, x, low, year=None):
    """지수가 가장 높았던(낮았던) 날. 하루를 마친 값으로 본다."""
    w, word = ("최저", "낮았던") if low else ("최고", "높았던")
    un = "코스닥이" if name == "코스닥" else "코스피가"
    if f"1년 {w} 날" in x:
        day, v = x[f"1년 {w} 날"], x[f"1년 {w}"]
        text = f"{un} {'올해' if year and day.startswith(str(year)) else '지난 1년 사이'} 가장 {word} 날은 {day}, {v:,.2f}입니다. "
        d2, v2 = x[f"통틀어 {w}"]
        text += f"자료가 있는 {x['처음'][:4]}년부터 모두 살펴봐도 이날입니다. " if d2 == day else f"자료가 있는 {x['처음'][:4]}년부터 모두 살펴보면 {d2}, {v2:,.2f}입니다. "
    else:  # 날짜를 셈하기 전에 만든 자료
        month, v = (min if low else max)(x["달마다"].items(), key=lambda kv: kv[1])
        text = f"{un} 달 끝 값으로 가장 {word} 때는 {ym(month)}, {v:,.2f}입니다. "
        return _out(text + f"가장 최근 종가는 {x['날']}의 {x['종가']:,.2f}입니다.", f"{un} 가장 {word} 때", [], [_line(f"{name} 달 끝 값", "", {name: x["달마다"]})], "주식")
    text += f"모두 종가 기준입니다. 가장 최근 종가는 {x['날']}의 {x['종가']:,.2f}입니다."
    return _out(text, f"{un} 가장 {word} 날", [], [_line(f"{name} 달 끝 값", "", {name: x["달마다"]})], "주식")


def said_year(q, today):
    """「작년 코스피 최고점」 「2024년 코스닥 최저점」의 해. 해를 말하지 않았거나 달까지 말했거나 올해면 None."""
    ys = re.findall(r"((?:19|20)\d\d)\s*년(?!\s*(?:부터|이후|이래|보다|대비))", q)
    if len(ys) > 1 or re.search(r"\d\s*월|올해|금년|\d\s*년\s*(?:동안|사이|간|전)|(?:작년|지난해)\s*(?:부터|이후|보다|대비)", q):
        return None
    y = int(ys[0]) if ys else today.year - 2 if "재작년" in q else today.year - 1 if re.search(r"작년|지난해", q) else None
    return y if y and y < today.year else None


def peak_of(name, x, low, y):
    """지난 어느 해에 지수가 가장 높았던(낮았던) 때. 그날을 알면 그날로, 모르면 달마다의 마지막 날로 본다. 그해 값이 다 없으면 None."""
    w, word, un = "최저" if low else "최고", "낮았던" if low else "높았던", "코스닥이" if name == "코스닥" else "코스피가"
    s = (x["달마다"] if x.get("옛 값은 평균") else (x.get(OLD) or {}) | x["달마다"])
    part = {k: v for k, v in s.items() if k[:4] == str(y)}
    now = f"가장 최근 종가는 {x['날']}의 {x['종가']:,.2f}입니다."
    chart = [_line(f"{name} 달 끝 값", "", {name: s})]
    end = date.fromisoformat(x["날"])
    for key in ("통틀어", "1년"):  # 1년은 그해가 그 안에 거의 다 들 때만
        got = x.get("통틀어 " + w) if key == "통틀어" else [x[f"1년 {w} 날"], x[f"1년 {w}"]] if f"1년 {w} 날" in x and date(y, 12, 20) <= end <= date(y + 1, 1, 10) else None
        if got and got[0].startswith(str(y)):
            return _out(f"{un} {y}년에 가장 {word} 날은 {got[0]}, {got[1]:,.2f}입니다. 종가 기준입니다. {now}", f"{y}년에 {un} 가장 {word} 날", [], chart, "주식")
    if len(part) < 12:
        return None
    k = (min if low else max)(part, key=part.get)
    return _out(f"{un} {y}년에 가장 {word} 때는 {int(k[5:])}월이고, 그달 마지막 날 {ro(f'{part[k]:,.2f}')} 마쳤습니다. 하루하루의 값은 최근 1년만 있어 달마다 마지막 날의 종가만 비교했습니다. {now}",
                f"{y}년에 {un} 가장 {word} 때", _table(["달", f"{name} 달 끝 값"], [(ym(m), f"{v:,.2f}") for m, v in sorted(part.items(), reverse=True)]), chart, "주식")


BIG = r"폭락|급락|폭등|급등|(?:제일|가장|최대|역대|크게)[^?]*(?:떨어|내린|내렸|빠[진졌]|하락|오른|올랐|상승|뛴|뛰었)"
FELL = r"폭락|급락|떨어|내린|내렸|빠[진졌]|하락"


def big_move(name, x, fell):
    """하루와 한 달에 가장 많이 오른(내린) 때."""
    key, word, pick_ = ("가장 내린 날", "내린", min) if fell else ("가장 오른 날", "오른", max)
    un = "코스닥이" if name == "코스닥" else "코스피가"
    end = list(x["달마다"].items())
    by = {k: (v / before - 1) * 100 for (_, before), (k, v) in zip(end, end[1:])}
    month = pick_(by, key=by.get)
    did = "내렸" if fell else "올랐"
    if key in x:
        day, v, close = x[key]
        text = f"{un} 하루에 가장 많이 {word} 날은 {day}입니다. {abs(v):.2f}% {'내려' if fell else '올라'} {ro(f'{close:,.2f}')} 마감했습니다. 한 달 단위로는 {ym(month)}에 {abs(by[month]):.1f}% {did}습니다."
    else:  # 날마다의 변화를 셈하기 전에 만든 자료
        text = f"{un} 한 달에 가장 많이 {word} 때는 {ym(month)}이고, 앞 달 끝보다 {abs(by[month]):.1f}% {did}습니다."
    text += f" {x.get('처음', end[0][0])[:4]}년부터의 자료에서 찾았습니다. 가장 최근 종가는 {x['날']}의 {x['종가']:,.2f}입니다."
    return _out(text, f"{un} 가장 많이 {word} 때", [], [_line(f"{name} 달 끝 값", "", {name: x["달마다"]})], "주식")


def big_day(name, x, q, today):
    """「코스닥 작년에 제일 많이 떨어진 날」. 그해의 하루를 찾는다. 해를 말하지 않았거나 그해의 날을 모르면 None."""
    if not re.search(BIG, q) or not re.search(r"날|언제|며칠|하루", q):
        return None
    years = re.findall(r"(20\d\d)\s*년", q)
    y = int(years[0]) if len(years) == 1 else today.year - 2 if "재작년" in q else today.year - 1 if re.search(r"작년|지난해", q) else today.year if re.search(r"올해|금년", q) else None
    if not y or len(years) > 1 or re.search(r"부터|까지|이후|사이|(?<!\d)(?:1[0-2]|[1-9])\s*월", q):
        return None
    fell = bool(re.search(FELL, q))
    key, word = ("가장 내린 날", "내린") if fell else ("가장 오른 날", "오른")
    got = x.get("해마다", {}).get(str(y), {}).get(key) or x.get(key, [""])
    if not got[0].startswith(str(y)):
        return None
    un, (day, v, close) = "코스닥이" if name == "코스닥" else f"{name}{'가' if name == '코스피' else '이'}", got
    text = (f"{y}년에 {un} 하루에 가장 많이 {word} 날은 {day}입니다. {abs(v):.2f}% {'내려' if fell else '올라'} {ro(f'{close:,.2f}')} 마감했습니다. "
            + (f"{x['처음'][:4]}년부터의 자료를 통틀어서도 가장 많이 {word} 날입니다. " if x.get(key, [""])[0] == day and "처음" in x else "") + f"가장 최근 종가는 {x['날']}의 {x['종가']:,.2f}입니다.")
    return _out(text, f"{y}년에 {un} 가장 많이 {word} 날", [], [_line(f"{name} 달 끝 값", "", {name: {k: v for k, v in x["달마다"].items() if k[:4] == str(y)}})], "주식")


def how_often(name, x, q, today):
    """「코스피 작년에 며칠 올랐어?」 「오른 날이 많아 내린 날이 많아?」. 해를 말하지 않았으면 올해(아직 없으면 지난해). 모르면 None."""
    if not re.search(r"(?:며칠|몇\s*일|몇\s*번)\s*(?:이나\s*)?(?:올랐|오른|내렸|내린|떨어)|(?:오른|내린|떨어진|상승|하락)\s*(?:한\s*)?날(?:이|은|수)?[^?]*(?:며칠|몇|많|더|얼마)", q) or re.search(r"제일|가장|연속|잇달아|째|월(?!급)|부터|까지|지난\s*(?:달|주)|이번\s*(?:달|주)|최근", q):
        return None
    ys = re.findall(r"(20\d\d)\s*년", q)
    y = int(ys[0]) if len(ys) == 1 else today.year - 2 if "재작년" in q else today.year - 1 if re.search(r"작년|지난해", q) else int(x["날"][:4])
    g = x.get("해마다", {}).get(str(y), {})
    if len(ys) > 1 or "오른 날수" not in g:
        return None
    up, down, now = g["오른 날수"], g["내린 날수"], y == today.year
    who = "코스닥이" if name == "코스닥" else "코스피가"
    text = f"{y}년{f' 들어 {x['날']}까지' if now else '에'} {who} 오른 날은 {up}일, 내린 날은 {down}일입니다. "
    text += f"거래한 날의 {up / (up + down) * 100:.0f}%에 올랐습니다. " if up + down else ""
    text += f"가장 많이 오른 날은 {g['가장 오른 날'][0]}({g['가장 오른 날'][1]:+.2f}%), 가장 많이 내린 날은 {g['가장 내린 날'][0]}({g['가장 내린 날'][1]:+.2f}%)입니다. 앞 거래일의 종가와 비교했습니다."
    rows = [(f"{k}년", f"{v['오른 날수']}일", f"{v['내린 날수']}일") for k, v in sorted(x["해마다"].items(), reverse=True) if "오른 날수" in v]
    return _out(text, f"{y}년에 {who} 오른 날과 내린 날", _table(["해", "오른 날", "내린 날"], rows), [_line(f"{name} 달 끝 값", "", {name: {k: v for k, v in x["달마다"].items() if k[:4] == str(y)} if len([k for k in x["달마다"] if k[:4] == str(y)]) > 1 else x["달마다"]})], "주식")


def week(name, x, q, today):
    """이번 주나 지난주에 얼마나 움직였나. 이번 주 자료가 아직 없으면 그렇다고 말하고 마지막 주로 답한다."""
    begin, un = date.fromisoformat(x["주 시작"]), name + ("은" if name == "코스닥" else "는")
    monday = today - timedelta(days=today.weekday())
    back = (monday - begin).days // 7  # 자료의 마지막 주가 몇 주 전인가
    last = re.search(r"(?:지난|저번)\s*주(?!\s*보다)", q)
    front, v, when = "", x["주(%)"], f"{begin}이 든 주에" if back > 1 else "지난주에" if back == 1 else "이번 주에"
    if last and back <= 0:
        v, when = x["앞 주(%)"], "지난주에"
    elif not last and back == 1:
        front = "이번 주 종가는 아직 들어오지 않아 지난주로 답합니다. "
    end = "" if when == "지난주에" and back <= 0 else f" {x['날']} 종가는 {x['종가']:,.2f}입니다."
    return (f"{front}{un} {when} {moved(v)}.{end} 그 앞 주의 마지막 종가와 비교한 값입니다. " + (f"그 앞 주에는 {moved(x['앞 주(%)'])}. " if v == x["주(%)"] else f"이번 주에는 {x['날']}까지 {moved(x['주(%)'])}. ")
            + f"한 달 전보다는 {moved(x['1달(%)'])}. 자료는 영업일 기준으로 하루 늦게 들어옵니다.")


def _stock(q, m, today=None):
    one = re.search(r"(\w+?)(?:의|은|는|이|가)?\s*(?:주가|주식)", q)
    if (one and not re.fullmatch(GENERAL, one[1])) or re.search(r"종목|미국|일본|중국|나스닥|S&P|비트코인|이더리움|코인", q):
        if re.search(r"비트코인|이더리움|코인", q):
            return _no("비트코인 같은 가상자산의 값은 모으지 않습니다. 코스피와 코스닥, 큰 회사의 주가, 환율은 물어보실 수 있습니다.") | {"예시": ["코스피 요즘 어때?", "삼성전자 주가 얼마야?", "오늘 환율 얼마야?"]}
        return _no("업종이나 테마로 묶은 주가 자료는 없습니다. 「삼성전자 주가」 「KODEX 반도체」처럼 회사나 ETF의 이름을 적어 주세요. 무엇을 살지는 답하지 않습니다.")
    ahead = NOT_AHEAD if re.search(AHEAD, re.sub(r"이번\s*주(?=.*[았었랐렸])", " ", q)) else ""  # 「이번 주에 올랐어?」는 지난 일이다
    name = "코스닥" if "코스닥" in q and "코스피" not in q else "코스피"
    x = m["지수"][name]
    if not ("코스피" in q and "코스닥" in q) and (a := crossed(name, x, q)):
        return a
    if not ("코스피" in q and "코스닥" in q) and (a := month_habit(name, x, q, today or now_kst().date()) or how_often(name, x, q, today or now_kst().date()) or big_day(name, x, q, today or now_kst().date()) or back_then(name, x, q, today or now_kst().date())):
        return a
    if "코스피" in q and "코스닥" in q and (a := both_then(m, q, today or now_kst().date())):
        return a
    if re.search(r"언제|날|며칠|때|적|최고|최저|고점|저점|바닥|꼭대기|천장", q) and re.search(f"{HIGH}|{LOW}", q):
        now = today or now_kst().date()
        new = re.search(r"올해|금년", q) and int(x["날"][:4]) == now.year - 1  # 새해 첫 거래일 전의 「올해」
        if new and (r := peak_of(name, x, not re.search(HIGH, q), now.year - 1)):
            return r | {"답": f"올해 거래된 값은 아직 자료에 없어 지난해로 답합니다. {r['답']}"}
        if (y := said_year(q, now)) and (r := peak_of(name, x, not re.search(HIGH, q), y)):
            return r
        return peak(name, x, not re.search(HIGH, q), (today or now_kst().date()).year if re.search(r"올해|금년", q) else None)
    if re.search(r"언제|날|며칠|때|달|역대", q) and re.search(BIG, q) and not ahead and not ("코스피" in q and "코스닥" in q):
        return big_move(name, x, bool(re.search(FELL, q)))
    if re.search(r"규칙|사고\s*팔|단타|들고|보유|타이밍|벌\s*수|벌어|수익|투자|재테크|벌", q) and not (re.search(r"수익률", q) and asked_span(q, x)[1]):  # 「코스피 2년 수익률」은 그 사이의 변화다
        ru = {k: v for k, v in x["규칙"].items() if isinstance(v, dict)}
        hold = ru.pop("사서 들고 있기")
        text = (f"{name}{'을' if name == '코스닥' else '를'} {ym(x['규칙']['처음'])}에 사서 {ym(x['규칙']['끝'])}까지 들고 있었다면 한 해 평균 {pct(hold['한 해(%)'])}였습니다. 널리 알려진 매매 규칙대로 했다면 "
                + ", ".join(f"「{k}」 {pct(v['한 해(%)'])}" for k, v in ru.items())
                + "였습니다(배당은 빼고, 거래 비용은 0.25%씩). 몇 해 치뿐인 짧은 기록이라 이것만으로 어느 쪽이 낫다고 할 수 없습니다. "
                "미국의 1926~2026년 기록에서는 세 규칙 모두 계속 들고 있는 것보다 적게 벌었습니다.")
        return _out(ahead + text, f"{name}{'을' if name == '코스닥' else '를'} 사고팔 때와 들고 있을 때", _table(["방법", "한 해", "옮긴 횟수"],
                    [("사서 들고 있기", pct(hold["한 해(%)"]), hold["옮긴 횟수"])] + [(k, pct(v["한 해(%)"]), v["옮긴 횟수"]) for k, v in ru.items()]),
                    [_bar("한 해 수익률", "%", [("보유", hold["한 해(%)"])] + [(k[:4], v["한 해(%)"]) for k, v in ru.items()])], "주식")
    if r := year_end(name, x, q, today or now_kst().date()):
        return _out(r, f"{name}의 한 해 마지막 거래일", [], [], "주식")
    text = (f"{name}의 {x['날']} 종가는 {x['종가']:,.2f}{'이' if x['하루(%)'] is not None else '입니다'}{'고, 하루 전보다 ' + moved(x['하루(%)']) if x['하루(%)'] is not None else ''}. {runs(x)}"
            f"지난 1년 최고({x['1년 최고']:,.2f})보다는 {abs(x['최고에서(%)']):.1f}% 낮습니다. 자료는 영업일 기준으로 하루 늦게 들어옵니다.")
    key, said = ("올해(%)", "올해") if re.search(r"올해|금년|연초", q) else ("1년(%)", "1년") if re.search(r"(?:작년|지난해)\s*(?:보다|대비|에\s*비)", q) else asked_span(q, x)
    when = "올해 들어" if key == "올해(%)" else {"3달(%)": "석 달", "1달(%)": "한 달"}.get(key, (key or "")[:-3]) + " 사이"
    if (dated := from_month(name, x, q, today or now_kst().date())) and not ("코스피" in q and "코스닥" in q):
        text = dated
    elif key and x[key] is not None and not ("코스피" in q and "코스닥" in q):
        text = (f"{name}{'은' if name == '코스닥' else '는'} {when} {moved(x[key])}. {x['날']} 종가는 {x['종가']:,.2f}입니다. "
                f"{runs(x, skip=(when[:-3],))}지난 1년 최고({x['1년 최고']:,.2f})보다는 {abs(x['최고에서(%)']):.1f}% 낮습니다. 자료는 영업일 기준으로 하루 늦게 들어옵니다.")
    elif not said and x.get("주 시작") and re.search(r"(?:이번|지난|저번|금)\s*주(?!\s*식)|일주일|한\s*주", q) and not ("코스피" in q and "코스닥" in q):
        text = week(name, x, q, today or now_kst().date())
    elif not said and re.search(r"오늘|어제|하루", q) and not ("코스피" in q and "코스닥" in q):
        text = no_deal(q, today or now_kst().date()) + (f"자료에 있는 마지막 거래일인 {x['날']}에 {name}{'은' if name == '코스닥' else '는'} 하루 전보다 {moved(x['하루(%)'])}. 종가는 {x['종가']:,.2f}입니다. "
                f"한 달 전보다는 {moved(x['1달(%)'])}. 1년 전보다는 {moved(x['1년(%)'])}. 자료는 영업일 기준으로 하루 늦게 들어옵니다.")
    elif said and not key:
        text = since(name, x, said) or text
    if "코스피" in q and "코스닥" in q:
        y = m["지수"]["코스닥"]
        text += f" 코스닥 종가는 {y['종가']:,.2f}이고, 하루 {y['하루(%)']:+.2f}%, 한 달 {pct(y['1달(%)'])}, 1년 {pct(y['1년(%)'])}입니다."
        def pair(key, when):
            hi, lo = sorted((("코스피", x[key]), ("코스닥", y[key])), key=lambda v: -v[1])
            return f"{when} 변화는 {hi[0]}{'이' if hi[0] == '코스닥' else '가'} {pct(hi[1])}로 {lo[0]}({pct(lo[1])})보다 높습니다. "
        if x["1년(%)"] is not None and y["1년(%)"] is not None and x["1달(%)"] is not None and y["1달(%)"] is not None:
            text = pair("1년(%)", "1년 사이") + pair("1달(%)", "한 달 사이") + f"{x['날']} 종가는 코스피 {x['종가']:,.2f}, 코스닥 {y['종가']:,.2f}입니다. 자료는 영업일 기준으로 하루 늦게 들어옵니다."
            if key and key not in ("1년(%)", "1달(%)") and x[key] is not None and y[key] is not None:
                text = pair(key, when) + text
            elif (a := month_of(x, q)) and (b := month_of(y, q)):
                hi, lo = sorted((("코스피", (x["종가"] / a[0] - 1) * 100), ("코스닥", (y["종가"] / b[0] - 1) * 100)), key=lambda v: -v[1])
                text = f"{a[2]} 지금까지는 {hi[0]}{'이' if hi[0] == '코스닥' else '가'} {pct(hi[1])}로 {lo[0]}({pct(lo[1])})보다 높습니다. {a[1]}의 마지막 종가와 비교했습니다. " + text
            elif said and not key and x["달마다"] and y["달마다"] and (a := ago(x, said))[2] and (b := ago(y, said))[2]:
                hi, lo = sorted((("코스피", (x["종가"] / a[2] - 1) * 100), ("코스닥", (y["종가"] / b[2] - 1) * 100)), key=lambda v: -v[1])
                text = f"{int(a[1][:4])}년 {int(a[1][5:])}월의 마지막 종가부터 지금까지는 {hi[0]}{'이' if hi[0] == '코스닥' else '가'} {pct(hi[1])}로 {lo[0]}({pct(lo[1])})보다 높습니다. " + text
            elif said and not key:
                text = "두 지수를 함께 물으면 정해 둔 기간의 변화로 답합니다. " + text
    rows = [(k, f"{v['종가']:,.2f}", *(pct(v[c]) for c in ("1달(%)", "3달(%)", "올해(%)", "1년(%)", "3년(%)"))) for k, v in m["지수"].items()]
    return _out(ahead + text, f"{name} 흐름", _table(["지수", "종가", "1달", "3달", "올해", "1년", "3년"], rows),
                [_line(f"{name} 달 끝 값", "", {name: x["달마다"]})], "주식")


OTHER = r"기온|온도|날씨|미세\s*먼지|공기|인구|사람|가게|일자리|기름|휘발유|물가"  # 시도끼리 비교해도 집값이 아닌 것


PYEONG = r"(?<!\d)3[0-5]\s*평(?:대|형|짜리)?(?:의|은|는)?|국민\s*평(?:수|형)|국평(?:은|는)?"  # 분양 면적 30평대는 전용면적 84㎡ 안팎이다
SIZE = r"(?<!\d)8[45]\s*(?:㎡|m²|m2|제곱(?:\s*미터)?|미터)(?:대|형|짜리)?(?:의|은|는|이|가)?(?![가-힣])"


SMALL_FLAT = r"(?<!\d)(?:2[3-6]\s*평(?:대|형|짜리)?|20\s*평대|(?:59|60)\s*(?:㎡|m²|m2|제곱(?:\s*미터)?|미터)(?:대|형|짜리)?)(?:의|은|는|이|가)?(?![가-힣])"  # 분양 면적 25평 안팎은 전용면적 59㎡ 안팎이다


def small_view(money):
    """84㎡ 자리에 59㎡의 값을 넣은 요약. 답하는 길을 그대로 쓰고 글의 면적만 바꾸려는 것이다. 값이 아직 없으면 None."""
    nation = (money or {}).get("nation") or {}
    if not any("59㎡(만원)" in r for r in nation.values()):
        return None
    turn = lambda p: {k: v for k, v in p.items() if k not in (YEARS, "해마다", "59㎡(만원)", "전세 59㎡(만원)")} | {DEAL: p.get("59㎡(만원)"), LEASE: p.get("전세 59㎡(만원)"), "크기": 59}  # noqa: E731
    return money | {"nation": {s: turn(r) | {k: [turn(x) for x in r.get(k) or []] for k in ("구", "시", "동")} for s, r in nation.items()}}


COUNT = {"한": 1, "두": 2, "석": 3, "세": 3, "넉": 4, "네": 4}
MIXED = r"(\d+|한|두)\s*년\s*(?:(\d+)\s*(?:개월|달)|반)(?![가-힣]*\s*(?:뒤|후))"  # 1년 6개월, 1년 반


FROM = r"(?:(20\d\d)\s*년|(재작년|작년|지난해|올해|금년))?\s*(?:(\d{1,2})\s*월)?\s*(?:초|달)?\s*(부터|이후|이래|보다|대비|에\s*비)"


def month_of(x, q):
    """「2024년 6월부터」의 (그때의 종가, 그 달, 「2024년 6월부터」). 그런 말이나 값이 없으면 None."""
    m = next((m for m in re.finditer(FROM, q) if m[1] and m[4] in ("부터", "이후", "이래")), None)
    if not m or not x["달마다"] or m[3] and not 1 <= int(m[3]) <= 12:
        return None
    y, mo = divmod(int(m[1]) * 12 + int(m[3] or 1) - 2, 12)
    was = x["달마다"].get(f"{y}-{mo + 1:02d}")
    return (was, f"{y}년 {mo + 1}월", f"{m[1]}년{f' {int(m[3])}월' if m[3] else ''}부터") if was else None


def from_month(name, x, q, today):
    """「2024년 6월부터 얼마나 올랐어」 「작년 3월보다」. 그 달 바로 앞 달(「보다」면 그 달)의 마지막 종가와 비교한다. 그런 말이 없으면 빈 말."""
    m = next((m for m in re.finditer(FROM, q) if m[3] or m[4] in ("부터", "이후", "이래") and (m[1] or m[2] in ("재작년", "작년", "지난해"))), None)
    if not m or not x["달마다"] or m[3] and not 1 <= int(m[3]) <= 12:
        return ""
    month = int(m[3] or 1)
    year = int(m[1]) if m[1] else today.year - {"재작년": 2, "작년": 1, "지난해": 1}.get(m[2], 0) - (not m[2] and month > today.month)
    began = m[4] in ("부터", "이후", "이래")
    y, mo = divmod(year * 12 + month - 1 - began, 12)
    if (year, month) > (today.year, today.month):
        return ""
    key = f"{y}-{mo + 1:02d}"
    was, it = x["달마다"].get(key) or (None if x.get("옛 값은 평균") else (x.get(OLD) or {}).get(key)), f"{name}{'은' if name == '코스닥' else '는'}"
    first = min(x["달마다"])
    if not was:
        return (f"{year}년{f' {month}월' if m[3] else ''}의 값은 자료에 없어 {int(first[:4])}년 {int(first[5:])}월부터 답합니다. {it} 그때보다 {moved((x['종가'] / x['달마다'][first] - 1) * 100)}. "
                f"그달의 마지막 종가는 {x['달마다'][first]:,.2f}이고, {x['날']} 종가는 {x['종가']:,.2f}입니다.")
    when = f"{year}년{f' {month}월' if m[3] else ''}" + ("부터" if began else " 말보다")
    return (f"{it} {when} {moved((x['종가'] / was - 1) * 100)}. {y}년 {mo + 1}월의 마지막 종가는 {was:,.2f}이고, {x['날']} 종가는 {x['종가']:,.2f}입니다. "
            f"지난 1년 최고({x['1년 최고']:,.2f})보다는 {abs(x['최고에서(%)']):.1f}% 낮습니다. 자료는 영업일 기준으로 하루 늦게 들어옵니다.")


OLD = "옛 달마다"  # 2019년까지의 달마다의 값(part5_money/charts.py가 붙인다). 코스피와 코스닥은 달의 마지막 종가, S&P 500은 달 평균이다


def no_deal(q, today):
    """「코스피 어제 왜 떨어졌어」를 쉬는 날 다음 날 물은 때의 첫 문장. 그날 주식시장이 열렸으면 빈 글."""
    from .closed import no_trade  # closed가 이 파일을 쓰는 days를 쓴다
    word = re.search(r"오늘|어제|$", q)[0]
    shut = no_trade(today - timedelta(days=word == "어제")) if word else ""
    return f"{word}{'은' if word == '오늘' else '는'} {shut}{'이라' if (ord(shut[-1]) - 0xAC00) % 28 else '라'} 주식시장이 열리지 않{'는 날입' if word == '오늘' else '았습'}니다. " if shut else ""


def runs(x, skip=()):
    """「한 달 사이에는 6.6%, 1년 사이에는 24.1% 올랐습니다. 」 재어 둔 기간을 짧은 것부터. 같은 쪽으로 움직인 것끼리 묶는다."""
    now = lambda k: (x["종가"] / v - 1) * 100 if (v := then(x, k)[0]) else None  # noqa: E731
    rows = [("한 달", x.get("1달(%)")), ("1년", x.get("1년(%)")), ("5년", x.get("5년(%)", now(60))), ("10년", x.get("10년(%)", now(120)))]
    return together([(w, v) for w, v in rows if v is not None and w not in skip])


def together(rows):
    """[(「한 달」, 6.6), …] → 오른 것끼리, 내린 것끼리 묶은 문장."""
    if not rows:
        return ""
    way = lambda v: 0 if round(v, 1) == 0 else 1 if v > 0 else -1  # noqa: E731
    said = {1: " 올랐", -1: " 내렸", 0: " 그대로였"}
    part = [(k, list(g)) for k, g in itertools.groupby(rows, key=lambda r: way(r[1]))]
    return ", ".join(", ".join(f"{w} 사이에는 {abs(v):,.1f}%" if k else f"{w} 사이에는" for w, v in g) + said[k] + ("습니다" if i == len(part) - 1 else "고") for i, (k, g) in enumerate(part)) + ". "


def then(x, months):
    """마지막 값에서 months달 앞의 (값, 「2016-12」, 달 평균인지). 2020년 앞이면 옛 달마다에서 찾는다."""
    end = max(x["달마다"]) if x.get("달마다") else x["날"][:7]
    at = int(end[:4]) * 12 + int(end[5:]) - 1 - months
    key = f"{at // 12}-{at % 12 + 1:02d}"
    if v := (x.get("달마다") or {}).get(key):
        return v, key, False
    return (x.get(OLD) or {}).get(key), key, bool(x.get("옛 값은 평균"))


def ago(x, said):
    """말한 기간 앞의 달 끝 값. (달 수, 「2024-12」, 그때의 값이나 None)."""
    number = lambda w: int(w) if w.isdigit() else COUNT[w]  # noqa: E731
    if m := re.search(MIXED, said):
        months = number(m[1]) * 12 + int(m[2] or 6)
    else:
        m = re.search(SPAN, said)
        months = number(m[1]) * (12 if m[2] in ("년", "해") else 1)
    end = max(x["달마다"])
    at = int(end[:4]) * 12 + int(end[5:]) - 1 - months
    key = f"{at // 12}-{at % 12 + 1:02d}"
    return months, key, x["달마다"].get(key) or then(x, months)[0]


def since(name, x, said):
    """「코스피 2년 동안」 「6개월 전보다」. 정해 둔 기간(1 · 3달, 1 · 3년)이 아니면 달 끝 값과 견준다. 그때의 값이 없으면 1년 사이로 답하고 밝힌다."""
    if not x["달마다"]:
        return ""
    first, (months, key, was) = min(x["달마다"]), ago(x, said)
    it = f"{name}{'은' if name == '코스닥' else '는'}"
    now = f"{x['날']} 종가는 {x['종가']:,.2f}입니다."
    more = f"지난 1년 최고({x['1년 최고']:,.2f})보다는 {abs(x['최고에서(%)']):.1f}% 낮습니다. 자료는 영업일 기준으로 하루 늦게 들어옵니다."
    if was:
        year, month = divmod(months, 12)
        when = " ".join(filter(None, [f"{year}년" if year else "", {2: "두 달", 4: "넉 달"}.get(month, f"{month}개월") if month and not year else f"{month}개월" if month else ""]))
        return f"{it} {when} 사이 {moved((x['종가'] / was - 1) * 100)}. {int(key[:4])}년 {int(key[5:])}월의 {'평균은' if then(x, months)[2] else '마지막 종가는'} {was:,.2f}{'이었' if then(x, months)[2] else '이'}고, {now} {more}"
    if x["1년(%)"] is None:
        return ""
    return (f"{' '.join(said.split())} 전의 값은 자료에 없어 1년 사이로 답합니다. {it} 1년 사이 {moved(x['1년(%)'])}. {now} "
            f"자료는 {int(first[:4])}년 {int(first[5:])}월부터 있고, 그때보다는 {moved((x['종가'] / x['달마다'][first] - 1) * 100)}. {more}")


def reply(question, money, today=None, town=None):
    """집값 · 주식 질문이면 답, 아니면 None. 30평대는 84㎡ 안팎의 값으로 답하고 밝힌다."""
    question = re.sub(r"(?<=[가-힣]\s)(?:사는데|살고\s*있는데)(?=\s)", " ", question)  # 「수원 사는데 집값 얼마야」의 「는데」는 어느 데를 묻는 말이 아니다
    if re.search(SIZE, question):
        r = answer(re.sub(SIZE, " " if re.search(HOME, question) else " 아파트 ", question), money, today, town)
        if r and r["됨"] and "84㎡ 안팎" in r["답"]:
            return r
    if re.search(SMALL_FLAT, question) and (small := small_view(money)):
        r = answer(re.sub(SMALL_FLAT, " " if re.search(HOME, question) else " 아파트 ", question), small, today, town)
        if r and r["됨"] and "84㎡ 안팎" in r["답"]:
            turn = lambda x: x.replace("84㎡", "59㎡") if isinstance(x, str) else [turn(y) for y in x] if isinstance(x, list) else {k: turn(y) for k, y in x.items()} if isinstance(x, dict) else x  # noqa: E731
            return turn(r) | {"답": ("20평대 중반은 전용면적 59㎡ 안팎으로 보고 답합니다. " if "평" in question else "") + turn(r["답"]).replace("입니다. 1㎡로 치면", "입니다. 크기를 가리지 않고 1㎡로 치면")}
    if re.search(PYEONG, question):
        r = answer(re.sub(PYEONG, " " if re.search(HOME, question) else " 아파트 ", question), money, today, town)
        if r and r["됨"] and "84㎡ 안팎" in r["답"]:
            return r | {"답": "30평대는 전용면적 84㎡ 안팎으로 보고 답합니다. " + r["답"]}
    return answer(question, money, today, town)


def answer(question, money, today=None, town=None):
    """집값 · 주식 질문이면 답, 아니면 None. money: {"nation": {시도: 요약}, "market": …}(없을 수 있음)."""
    if re.search(POWER, question):
        return None
    r = (money or {}).get("nation")
    if re.search(HOME, question) or (r and not re.search(STOCK, question) and re.search(r"올랐|오른|올라|내렸|내린|비싸|비싼|싼|싸|얼마(?!나)", question)
                                     and any(re.search(rf"(?<![가-힣]){g['구']}", question) for s in r.values() for g in s["구"])
                                     or r and not re.search(STOCK, question) and (re.search(r"\d\s*억", question) or counted(question) or re.search(FEWER, question) or re.search(PLACE_RANK, question) and re.search(f"{DEAR}|{CHEAP}|{DOWN}|{UP}", question)) or r and HERE in r and len(places(question, r[HERE])) > 1  # 「부평구랑 남동구 중 어디가 더 올랐어?」
                                     or r and not re.search(STOCK, question) and re.search(f"{DEAR}|{CHEAP}|{DOWN}|{UP}", question) and (len(spread(question, r)) > 1 or uneven(question, r) or len(sidos_in(question)) > 1 and any(k in r for k in sidos_in(question)) and not re.search(OTHER, question))):  # 「서울 경기 어디가 더 올랐어?」 「송파랑 강남 중에 어디가 더 비싸?」
        return home(question, r, town) if r else _no("집값 자료를 아직 받지 못했습니다.")
    if re.search(STOCK, question):
        m = (money or {}).get("market")
        return stock(question, m, today) if m else _no("주가지수 자료를 아직 받지 못했습니다.")
    return None
