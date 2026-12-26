"""집값과 주식을 묻는 질문에 답한다. 숫자는 part5_money가 미리 낸 dashboard/nation.json(시도마다의 집값) · market.json에서만 가져온다.

앞으로 오를지, 무엇을 살지는 답하지 않는다. 그런 질문에는 그렇게 말하고 지난 기록만 보인다.
맞는 질문이 아니면 None을 돌려주고, 그때는 전력 질문으로 읽는다.
"""

import re

HOME = r"집값|땅값|오피스텔|빌라|원룸|전세|월세|부동산|아파트|실거래|매매|(?:집|주택)(?:을|은|이|이나)?\s*(?:사|샀|살|값|팔|얼마|가격|시세)"
DEALS = r"(?<!실)거래\s*(?:량|수(?![가-힣])|건수|(?:가|는|이)?\s*(?:제일|가장|많|적|활발|얼마나|몇))"  # 얼마나 많이 팔렸나
PRICED = r"얼마(?!나)|가격|시세|평균|몇\s*억"
STOCK = r"코스피|코스닥|증시|주가|주식|투자|재테크|돈\s*(?:을\s*)?벌"
POWER = r"전기|전력|수요|사용량|SMP|smp|발전|요금"  # 「아파트 전기 사용량」은 전력 질문으로 둔다
AHEAD = r"오를|내릴|떨어질|전망|예측|내년|내후년|앞으로|미래|추천|사야|살까|사도|사면|어디(?:에|를|가)?\s*(?:사|살)|뭐\s*(?:사|살)|벌\s*수|(?:다음|이번)\s*(?:주|달|해)"
GENERAL = r"요즘|요새|최근|지금|현재|오늘|어제|올해|작년|한국|국내|우리나라|나라|전체|코스피|코스닥|내|나|돈|그냥|왜"
SIDO = {"인천": "인천", "서울": "서울", "경기": "경기", "부산": "부산", "대구": "대구", "대전": "대전", "세종": "세종", "울산": "울산",
        "광주": "광주", "경남": "경남|경상남", "경북": "경북|경상북", "충남": "충남|충청남", "충북": "충북|충청북", "강원": "강원",
        "전북": "전북|전라북", "전남": "전남|전라남", "제주": "제주"}
HERE = "인천"  # 지역을 말하지 않으면 여기로 답한다
NOT_AHEAD = "앞으로 오를지 내릴지는 이 자료로 말할 수 없습니다. 지난 기록만 답합니다. "
CREDIT = {"집": "국토교통부 실거래가(공공데이터포털)", "주식": "금융위원회 지수시세정보(한국거래소), 공공데이터포털"}


HERE_NOTE = "지역을 말하지 않아 인천으로 답합니다. "


def ro(text):
    """숫자 뒤의 「로/으로」. 0 · 3 · 6으로 끝나면 「으로」."""
    return text + ("으로" if text[-1] in "036" else "로")


def moved(v):
    """0.9 → 「0.9% 올랐습니다」."""
    if v is None:
        return "견줄 거래가 모자랍니다"
    if abs(v) < .05:
        return "그대로입니다"
    return f"{abs(v):.1f}% {'올랐' if v > 0 else '내렸'}습니다"


def ym(s):
    return f"{s[:4]}년 {int(s[5:7])}월"


def pct(v):
    return "자료 부족" if v is None else f"{v:+.1f}%"


BOUGHT = r"샀으면|샀다면|샀을|사는\s*(?:게|것)|나았|나아|유리|벌었|벌\s*수|이득|손해"


def counted(q):
    """얼마나 많이 팔렸는지를 물었나. 거래가 늘었는지나 거래된 값은 아니다."""
    return bool(re.search(DEALS, q)) and not re.search(rf"늘|줄|추이|변화|보다|{DEAR}|{CHEAP}|{UP}|{DOWN}", q)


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


def place(q, r):
    """질문에 나온 구나 동. (「구」·「동」, 줄) 또는 (None, None)."""
    for d in sorted(r["동"], key=lambda d: -len(d["동"])):
        name = d["동"]
        if len(name) > 1 and re.search(r"(?<![가-힣])" + name, q) or (
                re.fullmatch(r"[가-힣]{2,}동", name) and len(name) > 2 and re.search(r"(?<![가-힣])" + name[:-1] + r"(?![가-힣]*[구시군])", q)):
            return "동", d
    for g in r["구"]:
        s = short(g["구"])
        if g["구"] in q or re.search(r"(?<![가-힣])" + g["구"].split()[-1], q) or (len(s) > 1 and re.search(r"(?<![가-힣])" + s + r"(?!동)", q)):
            return "구", g
    return None, None


def places(q, r):
    """「부평구랑 남동구」처럼 나란히 말한 곳들. [(「구」·「동」, 줄)]."""
    out = []
    for part in re.split(r"(?:이랑|랑|하고|와|과|이나|보다|대|vs|VS)\s+|[,·/]", q):
        got = place(part, r)
        if got[0] and got not in out:
            out.append(got)
    return out


def _pair(ps, q, r):
    """두 곳을 견준다. 값을 물었으면 1㎡ 가격, 아니면 1년 변화로."""
    name = lambda k, p: p["구"] if k == "구" else f"{p['구']} {p['동']}"  # noqa: E731
    rows = [(name(k, p), p["1년(%)"], p["㎡당(만원)"], p["전세가율(%)"], p.get("전세 1년(%)")) for k, p in ps]
    lease = re.search(r"전세(?!가율)", q) and all(x[4] is not None for x in rows)
    dear = re.search(r"비싸|비싼|싸|싼|얼마|가격|높|낮", q) and not lease
    col = 4 if lease else 2 if dear else 1
    if any(x[col] is None for x in rows):
        return _no("견줄 거래가 모자란 곳이 있어 견주지 못했습니다.")
    top, *rest = sorted(rows, key=lambda x: -x[col])
    if dear:
        text = f"아파트 1㎡ 값은 {top[0]}가 가장 비싸 {top[2]:,}만 원입니다. " + ", ".join(f"{x[0]}는 {x[2]:,}만 원" for x in rest) + "입니다. "
        text += "1년 변화는 " + ", ".join(f"{x[0]} {pct(x[1])}" for x in (top, *rest)) + "입니다."
    else:
        what = "전세" if lease else "아파트값"
        text = f"1년 사이 {what} 변화는 {top[0]}가 {pct(top[col])}로 가장 높습니다. " + ", ".join(f"{x[0]}는 {pct(x[col])}" for x in rest) + "입니다. "
        text += "1㎡ 값은 " + ", ".join(f"{x[0]} {x[2]:,}만 원" for x in (top, *rest) if x[2] is not None) + "입니다."
    text = re.sub(r"(?<=동)(가|는)(?=\s)", lambda m: {"가": "이", "는": "은"}[m[1]], text)
    lines = _table(["곳", "1년", "㎡당(만 원)", "전세가율"], [(x[0], pct(x[1]), "-" if x[2] is None else f"{x[2]:,}", "-" if x[3] is None else f"{x[3]:.0f}%") for x in rows])
    return _out(text, " · ".join(x[0] for x in rows) + " 견주기", lines, [_bar("1㎡ 값" if dear else f"{'전세' if lease else '아파트값'} 1년 변화", "만 원" if dear else "%", [(x[0].split()[-1], x[col]) for x in (top, *rest)])], "집")


def quarter(k):
    return f"{k[:4]}년 {k[-1]}분기"


def gain(v):
    return f"{abs(v):.0f}%만큼 {'이득을' if v >= 0 else '손해를'} 봤"


def bought(r, years=None):
    """샀을 때와 전세로 살았을 때."""
    t = [x for x in r["샀으면"] if x["굴린 이자"] == 0.03]
    if not t:
        return _no("산 값 · 전세금 · 판 값이 모두 있는 거래가 모자라 견주지 못했습니다.")
    x = next((x for x in t if x["해"] == years), None) or min(t, key=lambda x: abs(x["해"] - (years or 4)))
    y5 = next((v for v in r["샀으면"] if v["해"] == x["해"] and v["굴린 이자"] == 0.05), None)
    text = (f"{r['지역']}에서는 전세로 사는 것보다 아파트를 사서 {x['해']}년 뒤 판 쪽이 나았던 경우가 {x['산 쪽이 나은 비율(%)']:.0f}%입니다. "
            f"대출 없이 산 것으로 쳤습니다. {quarter(x['처음'])}~{quarter(x['끝'])}에 산 {x['견준 수']:,}건을 보았고, 남는 돈에는 한 해 3% 이자가 붙는다고 쳤습니다. ")
    if y5:
        text += f"이자를 5%로 치면 {y5['산 쪽이 나은 비율(%)']:.0f}%입니다. "
    q = x["분기별"]
    best, worst = max(q, key=q.get), min(q, key=q.get)
    text += (f"언제 샀느냐에 따라 크게 달라, {quarter(best)}에 산 집은 전세로 산 쪽보다 처음 집값의 {gain(q[best])}고, "
             f"{quarter(worst)}에 산 집은 {gain(q[worst])}습니다.")
    rows = [(f"{v['해']}년", f"{v['굴린 이자']:.0%}", f"{v['산 쪽이 나은 비율(%)']:.0f}%", pct(v["차이 가운데(%)"]),
             f"{pct(v['나쁜 10%'])} ~ {pct(v['좋은 10%'])}") for v in r["샀으면"]]
    lines = _table(["보유", "이자", "산 쪽이 나음", "차이 가운데", "나쁜 10% ~ 좋은 10%"], rows)
    lines += ["", "- 차이는 처음 집값의 몇 %만큼 산 쪽 재산이 더 많은가입니다.",
              "- 산 쪽에는 취득세 · 중개보수 · 재산세(어림) · 수리비(어림)를 넣었습니다. 대출 이자와 양도세는 뺐습니다.",
              "- 전세 자료가 2011년부터라 집값이 낮던 2011~2016년에 산 경우가 많이 들어 있습니다. 오래 보유한 결과일수록 실제보다 좋게 보입니다."]
    q = {f"{k[:4]}-{int(k[-1]) * 3 - 2:02d}": v for k, v in x["분기별"].items()}
    return _out(text, f"{r['지역']} 아파트, 샀을 때와 전세로 살았을 때", lines,
                [_line(f"산 때마다, {x['해']}년 뒤 산 쪽이 더 번 정도(처음 집값 대비)", "%", {"산 쪽": q})], "집")


def keeps(r):
    p = r["이어짐"]
    if not p:
        return _no("견줄 동이 모자라 셈하지 못했습니다.")
    less = p["많이 오른 동의 다음 2년(%)"] < p["모든 동의 다음 2년(%)"]
    text = (f"{r['지역']}에서 2년 동안 많이 오른 동은 그다음 2년에 {'다른 동만큼 오르지 못했습니다' if less else '다른 동보다 더 올랐습니다'}. "
            f"많이 오른 동(위 20%)은 그다음 2년에 평균 {p['많이 오른 동의 다음 2년(%)']:+.1f}% 움직였습니다. "
            f"모든 동의 평균은 {p['모든 동의 다음 2년(%)']:+.1f}%입니다. 앞뒤 순위의 상관은 평균 {p['상관 평균']:.2f}입니다"
            "(1이면 그대로 이어짐, 0이면 관계없음, 음수면 뒤집힘).")
    return _out(text, f"{r['지역']}에서 많이 오른 동이 계속 올랐는지",
                [f"- 견준 분기 {p['분기 수']}개, 상관이 양수였던 분기 {p['상관이 양인 분기(%)']}%", "- 분기끼리 기간이 겹쳐 서로 독립은 아닙니다."],
                [_line("앞 2년과 다음 2년 순위의 상관", "", {"상관": {f"{v['분기'][:4]}-{int(v['분기'][-1]) * 3 - 2:02d}": v["상관"] for v in p["분기별"]}})], "집")


def short(name):
    """「성남 분당구」 → 「분당」."""
    return re.sub(r"(?:시|군|구|동|읍|면|리)$", "", name.split()[-1])


def pick(q, nation):
    """질문의 시도. 말하지 않았으면 구 · 시 · 동 이름으로 찾고, 여러 곳이면 고르지 않는다. (요약, 못 하는 까닭)."""
    said = [k for k, p in SIDO.items() if re.search(p, q)]
    if re.search("전국|수도권", q) or len(said) > 1:
        return None, "집값은 한 번에 시도 하나씩만 답합니다. 예: 「서울 집값」"
    if said:
        if said[0] == "광주" and "광주" not in nation and "경기" in nation:
            said = ["경기"]
        if said[0] in nation:
            return nation[said[0]], ""
        return None, f"{said[0]} 집값은 아직 다 받지 못했습니다. 지금 있는 곳: {', '.join(nation)}. 나머지는 날마다 차례로 넓히는 중입니다."
    if HERE in nation and place(q, nation[HERE])[0]:
        return nation[HERE], ""
    hit = [k for k in nation if place(q, nation[k])[0]]
    if len(hit) > 1:
        return None, f"같은 이름이 {', '.join(hit)}에 있습니다. 시도 이름을 함께 적어 주십시오."
    return nation.get(hit[0] if hit else HERE) or next(iter(nation.values())), ""


def names(nation):
    """답할 수 있는 시도 · 구 · 동 이름과 그 줄임말."""
    out = {n for p in SIDO.values() for n in p.split("|")} | {"경상도", "전라도", "충청도", "경기도", "강원도", "제주도", "특별시", "광역시", "전국", "수도권"}
    for r in nation.values():
        for n in [g["구"] for g in r["구"]] + [d["동"] for d in r["동"]]:
            out |= {n, *n.split(), short(n)}
    return {n for n in out if len(n) > 1}


def home(q, nation):
    """집값 답. 답에 넣지 못한 말이 있으면 맨 앞에서 밝힌다."""
    from .left import lead, money_left  # left가 planner를, data가 이 파일을 불러와 위에서 부르면 서로 물린다
    trade = bool(re.search(BOUGHT, q))
    left = [w for w in money_left(q, names(nation), trade=trade) if not (w.startswith("거래") and counted(q))]
    a = _home(q, nation, left)
    if a["됨"] and re.search(r"전세(?!가율)", q) and "전세" not in a["답"]:
        a["답"] += " 전세가 얼마나 올랐는지는 구 이름을 함께 물으시면 답합니다."
    if a["됨"] and not any(re.search(p, q) for p in SIDO.values()) and not any(place(q, r)[0] for r in nation.values()):
        cut = len(NOT_AHEAD) if a["답"].startswith(NOT_AHEAD) else 0
        a["답"] = a["답"][:cut] + HERE_NOTE + a["답"][cut:]
    if left and a["됨"]:
        a["답"] = lead(left, "아파트 실거래로 알 수 있는 것만 답합니다.") + a["답"]
    else:  # 못 찾은 동네 이름은 거절하는 까닭에 이미 들어 있다
        a["답"] = lead([w for w in left if not re.search(r"(?:구|동|군|읍|면)$", w) or w == "학군"], after="") + a["답"]
    if a["됨"] and re.search(r"왜|이유|원인|때문", q):
        a["답"] += " 왜 그런지는 이 자료로 알 수 없습니다."
    return a


SPAN = r"(\d+|한|두|석|세|넉|네)\s*(년|해|달|개월)(?!\s*(?:뒤|후))"
PLACE_RANK = r"동네|(?:어느|무슨|어떤)\s*(?:구|동|곳|데)(?![가-힣]*역)|동별|구별|(?:[은는한싼린른진높낮]|비싸게)\s*(?:구|동|곳|데)(?=[은는이가을를\s?.!]|$)"
DEAR, CHEAP = r"비싸|비싼|비쌌|비쌀", r"(?<!비)(?:싼|싸|쌌|쌀)|저렴"
DOWN, UP = r"떨어|내린|내렸|하락|덜\s*오른|덜\s*올랐", r"오른|올랐|오르|상승|뛴|뛰었"


def asked_span(q, have):
    """질문이 말한 「3년」 「석 달」. (자료 칸 이름, 말한 그대로). 그 칸이 없으면 (None, 말한 그대로), 말하지 않았으면 (None, "")."""
    m = re.search(SPAN, q)
    if not m:
        return None, ""
    n = int(m[1]) if m[1].isdigit() else {"한": 1, "두": 2, "석": 3, "세": 3, "넉": 4, "네": 4}[m[1]]
    unit = "년" if m[2] in ("년", "해") else "달"
    if unit == "달" and n % 12 == 0:
        n, unit = n // 12, "년"
    key = f"{n}{unit}(%)"
    return (key if key in have else None), m[0]


def budget(q):
    """「5억」 「2억 5천」 「3억대」를 만 원으로. (아래, 위) 또는 None. 「대」가 붙지 않으면 아래는 0."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*억(?:\s*(\d)\s*천|\s*(\d{3,4})(?:\s*만)?)?\s*(대)?", q)
    if not m:
        return None
    v = round(float(m[1]) * 10000) + int(m[2] or 0) * 1000 + int(m[3] or 0)
    return (v, v + (1000 if m[2] else 10000) - 1) if m[4] else (0, v)


def within(r, ds, where, money, q):
    """그 돈으로 84㎡ 안팎을 살 수 있는 동. 값이 큰 곳부터."""
    lease = bool(re.search(r"전세", q))
    key, what_ = ("전세 84㎡(만원)", "아파트 전세금") if lease else ("84㎡(만원)", "아파트")
    if re.search(r"월세", q) or lease and not any(d.get(key) for d in ds):
        return _no(f"{'월세가' if '월세' in q else '전세금이'} 얼마인지는 아직 셈해 두지 않아 돈에 맞는 동네를 찾지 못합니다. 사는 값으로는 답할 수 있습니다. 예: 「3억으로 살 수 있는 동네」")
    lo, hi = money
    ds = [d for d in ds if d.get(key)]
    hit = sorted((d for d in ds if lo <= d[key] <= hi), key=lambda d: -d[key])
    what = f"{eok(lo)}대" if lo else f"{eok(hi)} 이하"
    if not hit:
        low = min(ds, key=lambda d: d[key], default=None)
        return _no(f"{where}에서 84㎡ 안팎 {what_}의 가운데값이 {what}인 동은 없습니다." + (f" 가장 싼 곳은 {low['구']} {low['동']}({eok(low[key])})입니다." if low else ""))
    text = (f"{where}에서 84㎡ 안팎 {what_}의 가운데값이 {what}인 동은 {len(ds)}곳 가운데 {len(hit)}곳입니다. 비싼 곳부터 "
            + ", ".join(f"{d['구']} {d['동']}({eok(d[key])})" for d in hit[:5]) + "입니다. "
            "가운데값이라 같은 동에도 더 비싼 집과 더 싼 집이 있습니다. " + ("최근 1년에 새로 맺은 전세로 셈했습니다. 갱신한 계약은 뺐습니다." if lease else "최근 1년에 팔린 값으로 셈했습니다."))
    return _out(text, f"{where}에서 {'전세 ' if lease else ''}{what}인 동", _dong_table(hit), [_bar(f"84㎡ 안팎 {'전세금 ' if lease else ''}가운데값", "만 원", [(d["동"].split()[-1], d[key]) for d in hit[:12]])], "집")


def rank(r, q, rows, where, kind):
    """구나 동을 값 · 전세가율 · 오른 정도로 줄 세운다. kind는 「구」나 「동」."""
    note = ""
    if counted(q):
        key, what, down = "1년 거래" if kind == "구" else "거래", "최근 1년 아파트 매매가", bool(re.search(r"적", q))
        ends = ("많은", "적은")
        show = lambda v: f"{v:,}건"  # noqa: E731
    elif "전세가율" in q:
        key, what, down = "전세가율(%)", "전세가율", bool(re.search(r"낮|적|작", q))
        ends = ("높은", "낮은")
        show = lambda v: f"{v:.0f}%"  # noqa: E731
    elif re.search(f"{DEAR}|{CHEAP}", q) or re.search(r"높|낮", q) and not re.search(rf"{UP}|{DOWN}|상승|하락|률|율", q):
        key, what, down = "㎡당(만원)", "아파트 1㎡ 값", not re.search(f"{DEAR}|높", q)
        ends = ("비싼", "싼")
        show = lambda v: f"{v:,}만 원"  # noqa: E731
    else:
        key, said = asked_span(q, rows[0] if rows else {})
        lease = kind == "구" and re.search(r"전세", q)
        if said and (not key or lease and key != "1년(%)"):
            from .left import lead
            note, key = lead([" ".join(said.split())], "1년 변화로 답합니다."), None
        key, down = "전세 1년(%)" if lease else key or "1년(%)", bool(re.search(DOWN, q)) and not re.search(UP.replace("오른", r"(?<!덜 )오른"), q)
        when = {"3달": "석 달"}.get(key.replace("전세 ", "")[:-3], key.replace("전세 ", "")[:-3])
        what, ends, show = f"{when} 사이 {'전세가' if lease else '아파트값이'}", ("많이 오른", "덜 오르거나 내린"), pct
    ds = sorted((d for d in rows if d[key] is not None), key=lambda d: d[key], reverse=not down)
    if len(ds) < 2:
        return _no(f"{where}에서 {kind}끼리 견줄 거래가 모자랍니다.")
    name = (lambda d: d["구"]) if kind == "구" else (lambda d: f"{d['구']} {d['동']}")
    ends = ends[::-1] if down else ends
    change = key.endswith("년(%)") or key.endswith("달(%)")
    if down and change and ds[0][key] < 0:
        ends = ("많이 내린", ends[1])
    deals = key.endswith("거래")
    subject = what if change or deals else what + "이"
    text = (f"{note}{where}에서 {subject} 가장 {ends[0]} {kind}은 {name(ds[0])}({show(ds[0][key])})입니다. ".replace("구은", "구는")
            + "그다음은 " * (len(ds) > 3) + ", ".join(f"{name(d)}({show(d[key])})" for d in ds[1:4]) * (len(ds) > 3) + "입니다. " * (len(ds) > 3)
            + f"가장 {ends[1]} {kind}은 {name(ds[-1])}({show(ds[-1][key])})입니다.".replace("구은", "구는"))
    if deals and kind == "동":
        text += " 한 해 거래가 20건이 안 되는 동은 넣지 않았습니다."
    elif kind == "동":
        text += " 거래가 적은 동은 값이 크게 흔들립니다."
    title = {"전세가율(%)": "전세가율", "㎡당(만원)": "1㎡ 값", "거래": "1년 거래", "1년 거래": "1년 거래"}.get(key, f"{what} {'변화'}")
    return _out(text, f"{where} {kind}마다 {title.replace('아파트값이', '아파트값').replace('전세가 ', '전세 ')}", _gu_table(r) if kind == "구" else _dong_table(ds),
                [_bar(f"{ends[0]} {kind}부터, {title.replace('아파트값이', '아파트값').replace('전세가 ', '전세 ')}", "건" if deals else "만 원" if key == "㎡당(만원)" else "%", [((d["구"] if kind == "구" else d["동"].split()[-1]), d[key]) for d in ds[:12]])], "집")


def _home(q, nation, left):
    r, why = pick(q, nation)
    if why:
        return _no(why)
    ahead = NOT_AHEAD if re.search(AHEAD, q) else ""
    lease = bool(re.search(r"전세(?!가율)", q)) and not re.search(r"집값|매매", q)  # 전세만 물었으면 전세부터 답한다
    years = re.search(r"(\d+)\s*년\s*(?:뒤|후|살|보유|들고|전에\s*샀)", q)
    kind, p = place(q, r)
    many = places(q, r)
    inside = [d for d in r["동"] if kind != "구" or d["구"] == p["구"]]
    where = p["구"] if kind == "구" else r["지역"]
    if budget(q) and kind != "동":
        a = within(r, inside, where, budget(q), q)
    elif re.search(BOUGHT, q):
        a = bought(r, int(years[1]) if years else None)
    elif len(many) < 2 and counted(q):
        whole = re.search(r"(?:[은는한]|어느|무슨|어떤)\s*구(?=[은는이가을를\s?.!]|$)|구별", q) and kind != "구"
        a = _deals(p, kind, r) if kind == "동" or kind == "구" and not re.search(PLACE_RANK, q) else rank(r, q, r["구"] if whole else inside, where, "구" if whole else "동")
    elif re.search(r"계속|이어", q):
        a = keeps(r)
    elif kind != "동" and len(many) < 2 and (re.search(PLACE_RANK, q) or re.search(r"전세가율.*(?:높|낮)|(?:제일|가장)\s*(?:비싼|싼)", q)):
        gu = kind != "구" and re.search(r"(?:어느|무슨|어떤|[은는한싼린른진])\s*구(?![가-힣]*역)(?=[은는이가을를\s?.!]|$)|구별", q)
        a = rank(r, q, r["구"] if gu else inside, where, "구" if gu else "동")
    else:
        if len(many) > 1:
            a = _pair(many, q, r)
        elif kind == "동":
            a = _dong(p, r, lease)
        elif kind == "구":
            a = _gu(p, r, lease, bool(re.search(PRICED, q)))
        elif any(re.fullmatch(r"[가-힣]{2,}(?:동|구|군|읍|면)", w) and w != "학군" for w in left):
            return _no(f"{r['지역']}에서 그 이름의 구나 동을 찾지 못했거나, 최근 한 해 거래가 20건이 안 됩니다.")
        else:
            a = _all(r, lease, bool(re.search(PRICED, q)))
    if ahead and a["됨"]:
        a["답"] = ahead + a["답"]
    return a


def _deals(p, kind, r):
    """그 구나 동에서 한 해 동안 팔린 아파트 수와, 다른 곳에 견준 순위."""
    key, rows = ("거래", r["동"]) if kind == "동" else ("1년 거래", r["구"])
    name = lambda x: x["구"] if kind == "구" else f"{x['구']} {x['동']}"  # noqa: E731
    ds = sorted(rows, key=lambda x: -x[key])
    text = f"{name(p)}에서는 최근 1년 사이 아파트가 {p[key]:,}건 팔렸습니다. {r['지역']}의 {kind} {len(ds)}곳 가운데 "
    text += "가장 많습니다." if p is ds[0] else f"{ds.index(p) + 1}번째로 많습니다. 가장 많은 곳은 {name(ds[0])}({ds[0][key]:,}건)입니다."
    return _out(text, f"{name(p)} 아파트 거래 수", _gu_table(r) if kind == "구" else _dong_table(ds),
                [_bar(f"거래가 많은 {kind}부터, 1년 거래", "건", [(name(x).split()[-1], x[key]) for x in ds[:12]])], "집")


def worth(p, name):
    """「얼마야?」의 첫 문장. 값을 셈해 두지 않았으면 빈 문자열."""
    mid, m2 = p.get("84㎡(만원)"), p.get("㎡당(만원)")
    if mid:
        return f"{name} 아파트는 84㎡ 안팎의 가운데값이 {eok(mid)}입니다. " + (f"1㎡에 {m2:,}만 원입니다. " if m2 else "") + "최근 1년에 팔린 값으로 셈했습니다. "
    return f"{name} 아파트는 1㎡에 {m2:,}만 원입니다. 최근 1년에 팔린 값의 가운데값입니다. " if m2 else ""


def _dong(d, r, lease=False):
    won = f"84㎡ 안팎은 가운데값이 {eok(d['84㎡(만원)'])}이고, " if d["84㎡(만원)"] else ""
    past = "" if d["3년(%)"] is None else f"3년 사이로는 {moved(d['3년(%)'])}. "
    text = (f"{d['구']} {d['동']} 아파트값은 1년 사이 {moved(d['1년(%)'])}. {past}"
            f"{won}1㎡에 {d['㎡당(만원)']:,}만 원입니다(최근 1년 거래 {d['거래']:,}건).")
    if d["전세가율(%)"] is not None:
        text += f" 전세금은 매매가의 {d['전세가율(%)']:.0f}%쯤입니다."
    if lease and d["전세가율(%)"] is not None:
        text = (f"{d['구']} {d['동']} 아파트 전세금은 매매가의 {d['전세가율(%)']:.0f}%쯤입니다. {won}1㎡에 {d['㎡당(만원)']:,}만 원입니다(최근 1년 매매 {d['거래']:,}건). "
                "전세금이 얼마인지는 따로 셈해 두지 않아 비율로만 답합니다.").replace("84㎡ 안팎은", "84㎡ 안팎 매매는")
    if lease and d.get("전세 84㎡(만원)"):
        text = (f"{d['구']} {d['동']} 아파트 전세금은 84㎡ 안팎의 가운데값이 {eok(d['전세 84㎡(만원)'])}입니다. 최근 1년에 새로 맺은 전세로 셈했고 갱신한 계약은 뺐습니다."
                + (f" 매매가의 {d['전세가율(%)']:.0f}%쯤입니다." if d["전세가율(%)"] is not None else "") + (f" 매매는 84㎡ 안팎의 가운데값이 {eok(d['84㎡(만원)'])}입니다." if d["84㎡(만원)"] else ""))
    peers = [x for x in r["동"] if x["구"] == d["구"] and x["1년(%)"] is not None]
    rows = sorted(((x["동"].split()[-1], x["1년(%)"]) for x in peers), key=lambda x: -x[1])[:12]
    return _out(text, f"{d['구']} {d['동']} 아파트 집값", _dong_table(peers), [_bar(f"{d['구']} 동마다 1년 변화", "%", rows)] if rows else [], "집")


def _dong_table(ds):
    return _table(["동", "1년 거래", "㎡당(만 원)", "84㎡", "1년", "3년", "전세가율"],
                  [(f"{d['구']} {d['동']}", f"{d['거래']:,}", f"{d['㎡당(만원)']:,}", eok(d["84㎡(만원)"]) if d["84㎡(만원)"] else "-",
                    pct(d["1년(%)"]), pct(d["3년(%)"]), "-" if d["전세가율(%)"] is None else f"{d['전세가율(%)']:.0f}%") for d in ds])


def _gu(g, r, lease=False, priced=False):
    text = (f"{g['구']} 아파트값은 1년 사이 {moved(g['1년(%)'])}. 석 달 사이로는 {moved(g['3달(%)'])}. "
            f"5년 사이로는 {moved(g['5년(%)'])}. 전세는 1년 사이 {moved(g['전세 1년(%)'])}.")
    if g["전세가율(%)"] is not None:
        text += f" 전세금은 매매가의 {g['전세가율(%)']:.0f}%쯤입니다."
    if lease and g["전세 1년(%)"] is not None:
        text = f"{g['구']} 전세는 1년 사이 {moved(g['전세 1년(%)'])}. " + (f"전세금은 매매가의 {g['전세가율(%)']:.0f}%쯤입니다. " if g["전세가율(%)"] is not None else "") + f"아파트값은 1년 사이 {moved(g['1년(%)'])}."
    if priced and lease and g.get("전세 84㎡(만원)"):
        text = f"{g['구']} 아파트 전세금은 84㎡ 안팎의 가운데값이 {eok(g['전세 84㎡(만원)'])}입니다. " + text
    elif priced and not lease:
        text = worth(g, g["구"]) + text
    return _out(text, f"{g['구']} 아파트 집값", _gu_table(r), [_line("집값 흐름(마지막 달 = 100)", "", {g["구"]: g["지수"], r["지역"]: r["지수"]})], "집")


NOTE = ["", "- 변화는 두 때에 모두 팔린 같은 단지 · 같은 면적만 견준 값입니다. 흐름 그래프에는 그사이 새로 지은 집도 들어 있어 조금 다릅니다."]


def _gu_table(r):
    return _table(["구", "1년 거래", "㎡당(만 원)", "3달", "1년", "3년", "5년", "10년", "전세 1년", "전세가율"],
                  [(g["구"], f"{g['1년 거래']:,}", "-" if g["㎡당(만원)"] is None else f"{g['㎡당(만원)']:,}",
                    *(pct(g[k]) for k in ("3달(%)", "1년(%)", "3년(%)", "5년(%)", "10년(%)", "전세 1년(%)")),
                    "-" if g["전세가율(%)"] is None else f"{g['전세가율(%)']:.0f}%") for g in r["구"]]) + NOTE


def _all(r, lease=False, priced=False):
    gs = sorted((g for g in r["구"] if g["1년(%)"] is not None), key=lambda g: -g["1년(%)"])
    if not gs:
        return _no("구마다 견줄 거래가 모자랍니다.")
    text = (f"{r['지역']} 아파트값은 1년 사이 {moved(r['1년(%)'])}. 석 달 사이로는 {moved(r['3달(%)'])}. "
            f"5년 사이로는 {moved(r['5년(%)'])}. 1년 사이 가장 많이 오른 구는 {gs[0]['구']}({pct(gs[0]['1년(%)'])}), "
            f"가장 덜 오르거나 내린 구는 {gs[-1]['구']}({pct(gs[-1]['1년(%)'])})입니다. {r['마지막 거래']}까지의 거래로 셈했습니다.")
    text = (worth(r, r["지역"]) if priced and not lease else "") + text
    ls = sorted((g for g in r["구"] if g["전세 1년(%)"] is not None), key=lambda g: -g["전세 1년(%)"])
    if lease and len(ls) > 1:
        mid = r.get("전세 84㎡(만원)") if priced else None
        head = f"{r['지역']} 아파트 전세금은 84㎡ 안팎의 가운데값이 {eok(mid)}입니다. " if mid else ""
        return _out(head + f"{r['지역']}에서 1년 사이 전세가 가장 많이 오른 구는 {ls[0]['구']}({pct(ls[0]['전세 1년(%)'])})입니다. 가장 덜 오르거나 내린 구는 {ls[-1]['구']}({pct(ls[-1]['전세 1년(%)'])})입니다. "
                    f"아파트값은 {r['지역']} 전체로 1년 사이 {moved(r['1년(%)'])}.", f"{r['지역']} 전세", _gu_table(r), [_bar("구마다 전세 1년 변화", "%", [(g["구"], g["전세 1년(%)"]) for g in ls])], "집")
    return _out(text, f"{r['지역']} 아파트 집값", _gu_table(r),
                [_line("집값 흐름(마지막 달 = 100)", "", {r["지역"]: r["지수"]}), _bar("구마다 1년 변화", "%", [(g["구"], g["1년(%)"]) for g in gs])], "집")


def stock(q, m):
    """주가지수 답. 답에 넣지 못한 말이 있으면 맨 앞에서 밝힌다."""
    from .left import lead, money_left
    a = _stock(q, m)
    left = [w for w in money_left(q, [], stock=True) if not (a["됨"] and w in ("올해", "금년", "연초") and "올해 들어" in a["답"])
            and not (a["됨"] and w in ("오늘", "어제", "하루") and "가장 최근 거래일" in a["답"])]
    a["답"] = lead(left, "주가지수의 지난 값만 답합니다." if a["됨"] else "") + a["답"]
    return a


HIGH, LOW = r"최고|고점|꼭대기|천장|(?:제일|가장)\s*(?:높|비싸|비쌌)", r"최저|저점|바닥|(?:제일|가장)\s*(?:낮|싸|쌌)"


def peak(name, x, low):
    """지수가 가장 높았던(낮았던) 날. 하루를 마친 값으로 본다."""
    w, word = ("최저", "낮았던") if low else ("최고", "높았던")
    un = "코스닥이" if name == "코스닥" else "코스피가"
    if f"1년 {w} 날" in x:
        day, v = x[f"1년 {w} 날"], x[f"1년 {w}"]
        text = f"{un} 지난 1년 사이 가장 {word} 날은 {day}, {v:,.2f}입니다. "
        d2, v2 = x[f"통틀어 {w}"]
        text += f"자료가 있는 {x['처음'][:4]}년부터 통틀어도 이날입니다. " if d2 == day else f"자료가 있는 {x['처음'][:4]}년부터 통틀어서는 {d2}, {v2:,.2f}입니다. "
    else:  # 날짜를 셈하기 전에 만든 자료
        month, v = (min if low else max)(x["달마다"].items(), key=lambda kv: kv[1])
        text = f"{un} 달 끝 값으로 가장 {word} 때는 {ym(month)}, {v:,.2f}입니다. "
        return _out(text + f"가장 최근 값은 {x['날']} {x['종가']:,.2f}입니다.", f"{un} 가장 {word} 때", [], [_line(f"{name} 달 끝 값", "", {name: x["달마다"]})], "주식")
    text += f"하루를 마친 값으로 셈했습니다. 가장 최근 값은 {x['날']} {x['종가']:,.2f}입니다."
    return _out(text, f"{un} 가장 {word} 날", [], [_line(f"{name} 달 끝 값", "", {name: x["달마다"]})], "주식")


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
        text = f"{un} 하루에 가장 많이 {word} 날은 {day}입니다. {abs(v):.2f}% {'내려' if fell else '올라'} {ro(f'{close:,.2f}')} 마쳤습니다. 한 달로는 {ym(month)}에 {abs(by[month]):.1f}% {did}습니다."
    else:  # 날마다의 변화를 셈하기 전에 만든 자료
        text = f"{un} 한 달에 가장 많이 {word} 때는 {ym(month)}이고, 앞 달 끝보다 {abs(by[month]):.1f}% {did}습니다."
    text += f" {x.get('처음', end[0][0])[:4]}년부터의 자료에서 찾았습니다. 가장 최근 값은 {x['날']} {x['종가']:,.2f}입니다."
    return _out(text, f"{un} 가장 많이 {word} 때", [], [_line(f"{name} 달 끝 값", "", {name: x["달마다"]})], "주식")


def _stock(q, m):
    one = re.search(r"(\w+?)(?:의|은|는|이|가)?\s*(?:주가|주식)", q)
    if (one and not re.fullmatch(GENERAL, one[1])) or re.search(r"종목|미국|일본|중국|나스닥|S&P|비트코인|코인", q):
        return _no("주식은 코스피 · 코스닥 · 코스피 200 지수만 있습니다. 종목마다의 값이나 무엇을 살지는 답하지 않습니다.")
    ahead = NOT_AHEAD if re.search(AHEAD, q) else ""
    name = "코스닥" if "코스닥" in q and "코스피" not in q else "코스피"
    x = m["지수"][name]
    if re.search(r"언제|날|며칠|최고|최저|고점|저점|바닥|꼭대기|천장", q) and re.search(f"{HIGH}|{LOW}", q):
        return peak(name, x, not re.search(HIGH, q))
    if re.search(r"언제|날|며칠|때|달|역대", q) and re.search(BIG, q) and not ahead and not ("코스피" in q and "코스닥" in q):
        return big_move(name, x, bool(re.search(FELL, q)))
    if re.search(r"규칙|사고\s*팔|단타|들고|보유|타이밍|벌\s*수|벌어|수익|투자|재테크|벌", q):
        ru = {k: v for k, v in x["규칙"].items() if isinstance(v, dict)}
        hold = ru.pop("사서 들고 있기")
        text = (f"{name}{'을' if name == '코스닥' else '를'} {ym(x['규칙']['처음'])}~{ym(x['규칙']['끝'])}에 사서 들고 있었으면 한 해 평균 {pct(hold['한 해(%)'])}였습니다. 흔한 사고팔기 규칙은 "
                + ", ".join(f"「{k}」 {pct(v['한 해(%)'])}" for k, v in ru.items())
                + "였습니다(배당 빼고, 거래 비용 0.25%씩). 몇 해뿐인 짧은 기록이라 이것만으로 어느 쪽이 낫다고 할 수 없습니다. "
                "미국 1926~2026년 기록에서는 세 규칙 모두 들고 있기보다 못 벌었습니다.")
        return _out(ahead + text, f"{name}{'을' if name == '코스닥' else '를'} 사고팔 때와 들고 있을 때", _table(["방법", "한 해", "옮긴 횟수"],
                    [("사서 들고 있기", pct(hold["한 해(%)"]), hold["옮긴 횟수"])] + [(k, pct(v["한 해(%)"]), v["옮긴 횟수"]) for k, v in ru.items()]),
                    [_bar("한 해 수익률", "%", [("보유", hold["한 해(%)"])] + [(k[:4], v["한 해(%)"]) for k, v in ru.items()])], "주식")
    text = (f"{name}{'은' if name == '코스닥' else '는'} 한 달 사이 {moved(x['1달(%)'])}. {x['날']}에 {ro(format(x['종가'], ',.2f'))} 마쳤고, 하루 전보다 {moved(x['하루(%)'])}. 1년 사이로는 {moved(x['1년(%)'])}. "
            f"지금은 지난 1년 최고({x['1년 최고']:,.2f})보다 {abs(x['최고에서(%)']):.1f}% 낮습니다. 자료는 영업일로 하루 늦습니다.")
    key, said = ("올해(%)", "올해") if re.search(r"올해|금년|연초", q) else ("1년(%)", "1년") if re.search(r"(?:작년|지난해)\s*(?:보다|대비|에\s*비)", q) else asked_span(q, x)
    when = "올해 들어" if key == "올해(%)" else {"3달(%)": "석 달", "1달(%)": "한 달"}.get(key, (key or "")[:-3]) + " 사이"
    if key and x[key] is not None and key != "1달(%)" and not ("코스피" in q and "코스닥" in q):
        text = (f"{name}{'은' if name == '코스닥' else '는'} {when} {moved(x[key])}. {x['날']}에 {ro(format(x['종가'], ',.2f'))} 마쳤습니다. "
                f"한 달 사이로는 {moved(x['1달(%)'])}. 지금은 지난 1년 최고({x['1년 최고']:,.2f})보다 {abs(x['최고에서(%)']):.1f}% 낮습니다. 자료는 영업일로 하루 늦습니다.")
    elif not said and re.search(r"오늘|어제|하루", q) and not ("코스피" in q and "코스닥" in q):
        text = (f"가장 최근 거래일인 {x['날']}에 {name}{'은' if name == '코스닥' else '는'} 하루 전보다 {moved(x['하루(%)'])}. {ro(format(x['종가'], ',.2f'))} 마쳤습니다. "
                f"한 달 사이로는 {moved(x['1달(%)'])}. 1년 사이로는 {moved(x['1년(%)'])}. 자료는 영업일로 하루 늦습니다.")
    elif said and not key:
        from .left import lead
        text = lead([" ".join(said.split())], "지난 한 달, 석 달, 올해, 1년, 3년의 변화만 있습니다.") + text
    if "코스피" in q and "코스닥" in q:
        y = m["지수"]["코스닥"]
        text += f" 코스닥은 {ro(format(y['종가'], ',.2f'))} 마쳤고, 하루 {y['하루(%)']:+.2f}%, 한 달 {pct(y['1달(%)'])}, 1년 {pct(y['1년(%)'])}입니다."
        def pair(key, when):
            hi, lo = sorted((("코스피", x[key]), ("코스닥", y[key])), key=lambda v: -v[1])
            return f"{when} 변화는 {hi[0]}{'이' if hi[0] == '코스닥' else '가'} {pct(hi[1])}로 {lo[0]}({pct(lo[1])})보다 높습니다. "
        if x["1년(%)"] is not None and y["1년(%)"] is not None and x["1달(%)"] is not None and y["1달(%)"] is not None:
            text = pair("1년(%)", "1년 사이") + pair("1달(%)", "한 달 사이") + f"{x['날']} 종가는 코스피 {x['종가']:,.2f}, 코스닥 {y['종가']:,.2f}입니다. 자료는 영업일로 하루 늦습니다."
            if key and key not in ("1년(%)", "1달(%)") and x[key] is not None and y[key] is not None:
                text = pair(key, when) + text
    rows = [(k, f"{v['종가']:,.2f}", *(pct(v[c]) for c in ("1달(%)", "3달(%)", "올해(%)", "1년(%)", "3년(%)"))) for k, v in m["지수"].items()]
    return _out(ahead + text, f"{name} 흐름", _table(["지수", "종가", "1달", "3달", "올해", "1년", "3년"], rows),
                [_line(f"{name} 달 끝 값", "", {name: x["달마다"]})], "주식")


def reply(question, money):
    """집값 · 주식 질문이면 답, 아니면 None. money: {"nation": {시도: 요약}, "market": …}(없을 수 있음)."""
    if re.search(POWER, question):
        return None
    r = (money or {}).get("nation")
    if re.search(HOME, question) or (r and not re.search(STOCK, question) and re.search(r"올랐|오른|올라|내렸|내린|비싸|비싼|싼|싸|얼마(?!나)", question)
                                     and any(re.search(rf"(?<![가-힣]){g['구']}", question) for s in r.values() for g in s["구"])
                                     or r and not re.search(STOCK, question) and (re.search(r"\d\s*억", question) or counted(question) or re.search(PLACE_RANK, question) and re.search(f"{DEAR}|{CHEAP}|{DOWN}|{UP}", question)) or r and HERE in r and len(places(question, r[HERE])) > 1):  # 「부평구랑 남동구 중 어디가 더 올랐어?」
        return home(question, r) if r else _no("집값 자료를 아직 받지 못했습니다.")
    if re.search(STOCK, question):
        m = (money or {}).get("market")
        return stock(question, m) if m else _no("주가지수 자료를 아직 받지 못했습니다.")
    return None
