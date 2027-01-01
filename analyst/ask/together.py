"""「의사 많고 집값 싼 동네」처럼 시군구를 찾는 말(pick)과, 「혼인율 높은 동네는 집값도 비싸?」 「노인 많은 지역은 빈집도 많아?」 「이혼율이랑 집값 관계 있어?」 — 시군구마다의 값 둘이 함께 움직이는지.

동마다의 인구, 가게, 집값은 match.py가 동끼리 비교한다. 여기서는 시군구까지만 있는 통계(town_stats.py의 비율, 출산율, 고용률)가 하나라도 든 질문만 받는다.
한쪽 값으로 시군구를 반으로 갈라 다른 값의 중간값을 견주고, 순위가 함께 움직인 정도가 우연으로 보기 어려울 때만 함께 움직였다고 말한다.
"""

import re

import pandas as pd

from . import births_town, jobs_town, town_stats
from .money import DEAL, SIDO, _no, _table, eok

ASKS = ["혼인율 높은 동네는 집값도 비싸?", "빈집 많은 지역은 노인도 많아?", "고용률 높은 곳이 출산율도 높아?"]
ENOUGH = 40  # 이보다 적은 시군구로는 말하지 않는다
CLEAR = .2  # 순위 상관이 이보다 작으면 우연이 아니어도 뚜렷하다고 하지 않는다
MUCH = r"높|많|비[싸싼쌀]|잘|크|큰|좋"
LESS = r"낮|적|(?<!비)싸|(?<!비)싼|(?<!비)쌀|덜|안\s|못"
AREA = r"(?:시군구|동네|지역|도시|곳|(?<=\s)데|구|시|군)"
LINK = rf"(?:{MUCH}|{LESS})\S*\s*(?:하는\s*)?{AREA}(?:은|는|이|가|일수록|에서는|에는)?\s|(?:{MUCH}|{LESS})\S*수록|면\s|관계|상관|연관|관련"
NOT = r"제일|가장|젤|순위|몇\s*(?:명|곳|개|건|채)|어디|찾아|추천|골라|알려\s*줘?\s*[?.!]*$|살기|키우기|작년보다|전보다|올랐|내렸|늘었|줄었|오를|내릴|전세|월세|미분양|(?:[많적높낮크싸]|은|는)(?:고|으면서|면서|지만|은데|데)\s|(?:동네|지역|도시|곳|데)(?:\s+[가-힣]{2,4})?\s*[?.!]*$|전기(?!\s*차)|전력"
PRICE = r"집\s*값|아파트\s*(?:값|가격)|(?<![가-힣])아파트(?:가|도|는)?\s*(?=비싸|비싼|싸|싼)|(?<![가-힣])집(?:이|도|은)?\s*(?=비싸|비싼|싸|싼)"
HIGH, MANY, DEAR = ("높은", "낮은", "높지는", "낮지는"), ("많은", "적은", "많지는", "적지는"), ("비싼", "싼", "비싸지는", "싸지는")
# 이름 → (표와 그래프에 쓰는 이름, 문장의 임자말, 크고 작음을 말하는 낱말들, 그래프의 단위)
SAY = {"집값": ("아파트값", "아파트값", DEAR, "만 원"), "출산율": ("출산율", "출산율", HIGH, "명"), "고용률": ("고용률", "고용률", HIGH, "%"),
       "혼인": ("혼인율", "혼인율", HIGH, "건"), "이혼": ("이혼율", "이혼율", HIGH, "건"), "사망": ("사망률", "사망률", HIGH, "명"),
       "어린이집": ("어린이집 수", "어린이 수에 비해 어린이집", MANY, "곳"), "병상": ("병상 수", "주민 수에 비해 병원 병상", MANY, "개"), "의사": ("의사 수", "주민 수에 비해 의사", MANY, "명"),
       "자동차": ("자동차 수", "주민 수에 비해 자동차", MANY, "대"), "외국인": ("외국인 비율", "외국인 비율", HIGH, "명"), "빈집": ("빈집 비율", "빈집 비율", HIGH, "%"),
       "오래된 집": ("30년 넘은 집의 비율", "30년 넘은 집의 비율", HIGH, "%"), "학급": ("한 반 학생 수", "한 반 학생 수", MANY, "명"), "혼자 사는 집": ("1인 가구 비율", "1인 가구 비율", HIGH, "%"),
       "고령인구": ("65세 이상 비율", "65세 이상 비율", HIGH, "%"), "문화시설": ("문화시설 수", "주민 수에 비해 문화시설", MANY, "곳"), "경로당": ("경로당 수", "어르신 수에 비해 경로당", MANY, "곳"),
       "교통사고": ("교통사고 수", "주민 수에 비해 교통사고", MANY, "건"), "음주운전 사고": ("음주운전 사고의 비율", "교통사고 가운데 음주운전 사고의 비율", HIGH, "%"), "화재": ("화재 수", "주민 수에 비해 화재", MANY, "건"),
       "사업체": ("사업체 수", "주민 수에 비해 사업체", MANY, "곳"), "유치원": ("유치원 수", "주민 수에 비해 유치원", MANY, "곳"), "쓰레기": ("쓰레기의 양", "주민 수에 비해 생활쓰레기", MANY, "kg")}


def _ga(w):
    return w + ("이" if (ord(w[-1]) - 0xAC00) % 28 else "가")


def _eun(w):
    return w + ("은" if (ord(w[-1]) - 0xAC00) % 28 else "는")


def found(q):
    """질문에 나온 값들 [(자리, 이름)]. 나온 차례대로."""
    out = []
    more = {"집값": PRICE, "혼인": r"혼인|결혼", "출산율": r"(?:합계\s*)?출산율|아[기이]\s*(?:를|을)?\s*(?:많이\s*)?낳", "고용률": r"고용\s*[률율]"}
    pats = {k: p for k, p, *_ in town_stats.KINDS} | more
    pats["고령인구"] = rf"{pats['고령인구']}|노인(?!\s*(?:일자리|복지|회관|정))|어르신|고령"
    pats["병상"] = rf"{pats['병상']}|병원"  # 병원이 많은지는 병상 수로 견준다
    for k, p in pats.items():
        if m := re.search(p, q):
            out.append((m.start(), k))
    return sorted(out)


def prices(nation):
    """{「서울 종로구」: 84㎡ 안팎 아파트의 중간값(만 원)}. 구가 여럿인 도시는 시 하나로."""
    return {f"{s} {g['구']}": g[DEAL] for s, r in nation.items() for g in [*r.get("시", []), *(g for g in r["구"] if " " not in g["구"])] if g.get(DEAL)}


def series(k, data):
    """({시군구: 값}, 값을 글로, 언제의 값인지, 출처)."""
    if k == "집값":
        return prices((data.money or {}).get("nation") or {}), lambda v: eok(round(v)), "최근 1년", "국토교통부 아파트 실거래가"
    if k in ("출산율", "고용률"):
        mod, n = (births_town, 1) if k == "출산율" else (jobs_town, 0)
        d = data.live.get(mod.SHEET)
        rows = {p: v[n][-1] for p, v in d["값"].items() if len(v) > n and v[n] and v[n][-1] is not None and " " in p} if d else {}
        return rows, (lambda v: f"{v:.2f}명") if n else (lambda v: f"{v:.1f}%"), f"{d['해'][-1]}년" if d else "", mod.CREDIT
    d = data.live.get(town_stats.SHEET)
    x = (d or {}).get("값", {}).get("초등 학급" if k == "학급" else k)
    if not x:
        return {}, str, "", ""
    r = next(r for r in town_stats.KINDS if r[0] == k)
    n = 0 if k == "학급" else 1
    unit = r[4][1] if n and isinstance(r[4], tuple) else "명"
    lead = r[4][0] if n and isinstance(r[4], tuple) and unit != "%" else ""
    fmt = lambda v: f"{lead}{v:,.1f}{unit}"  # noqa: E731
    return {p: v[n][-1] for p, v in x["값"].items() if len(v) > n and v[n] and v[n][-1] is not None and " " in p}, fmt, f"{x['해'][-1]}년", town_stats.VITAL if k in town_stats.LIVES else town_stats.CREDIT


AND = rf"(?:{MUCH}|{LESS})\S*(?:고|으면서|면서|지만|은데|데)\s"  # 「빈집 적고 집값 싼 동네」
WANT = rf"(?:{MUCH}|{LESS})\S*\s*(?:{AREA}|시군구)(?:이|가|은|는|을|를)?(?:\s+(?:어디\S*|찾아\S*|추천\S*|알려\S*|있\S*|골라\S*|좀|줘\S*|뭐야|[가-힣]{{2,3}}(?:에서|에)?))*\s*[?.!]*$"
MORE = r"카페|가게|식당|음식점|편의점|학원|약국|치킨|미용실|마트|일자리|월급|월세|전세|보증금|지하철|역세권|(?<![가-힣])역|공원|인구|사람|아이|아기(?!\s*(?:를|을)?\s*(?:많이\s*)?낳)|청년|초등|미세|공기|범죄|충전|\d(?!\s*인\s*가구)|제일|가장|작년|보다|오른|내린|올랐|내렸|살기|순위"
AND_WORD = {"높은": "높고", "낮은": "낮고", "많은": "많고", "적은": "적고", "비싼": "비싸고", "싼": "싸고"}
FINDS = ["의사 많고 집값 싼 동네", "빈집 적고 출산율 높은 곳 경기", "고용률 높고 집값 싼 도시"]


def pick(q, data):
    """「의사 많고 집값 싼 동네」 「빈집 적고 출산율 높은 곳 경기」. 조건 둘이나 셋을 모두 넘는 시군구를, 조건마다의 순위를 평균해 줄 세운다. 물은 것이 아니면 None."""
    if data.live is None or data.money is None or not re.search(AND, q) or not re.search(WANT, q) or re.search(MORE, q):
        return None
    got = found(q)
    if len(got) < 2 or len(got) > 3 or {k for _, k in got} <= {"집값", "고령인구", *(() if re.search(r"병상", q) else ("병상",))}:
        return None
    ends = [at for at, _ in got[1:]] + [len(q)]
    col, ask = {}, []
    for (at, k), end in zip(got, ends):
        w = q[at:end]
        less = bool(re.search(LESS, w)) and not re.search(MUCH, w)
        if not less and not re.search(MUCH, w):  # 「의사랑 병상 많은 곳」은 짝을 짓기 어려워 두지 않는다
            return None
        x, fmt, when, credit = series(k, data)
        col[k] = pd.Series({p: v for p, v in x.items() if len(p.split()) == 2}, dtype=float)
        ask.append((k, less, fmt, when, credit))
    d = pd.DataFrame(col).dropna()
    missing = [s for s in SIDO if s not in ((data.money or {}).get("nation") or {})] if "집값" in col else []
    side = next((s for s in SIDO if re.search(rf"(?<![가-힣]){s}(?=\s|시|도|에|[?.!]|$)", q)), None)
    if side in missing:
        return _no(f"{_eun(side)} 집값을 아직 다 모으지 못해 찾지 못합니다.") | {"예시": FINDS}
    last = re.findall(r"(?:도시|시군구|동네|지역|곳|데|구|시|군)(?=[이가은는을를]?(?:\s|[?.!]|$))", q[ends[-2]:])
    kind = {"구": "구", "군": "군", "시": "시", "도시": "도시"}.get(last[0] if last else "", "시군구")  # 「군」을 물었으면 군만
    ok = [i[-1] == kind if len(kind) == 1 else kind != "도시" or i[-1] != "군" for i in d.index]
    here = pd.Series(ok, index=d.index) & (d.index.str.startswith(f"{side} ") if side else True)
    if len(d) < ENOUGH or not here.any():
        return _no(f"{f'{side}에는 ' if side else ''}조건의 값을 모두 아는 {_ga(kind)} 없어 찾지 못합니다.") | {"예시": FINDS}
    mid = {k: v.median() for k, v in col.items()}
    place = pd.concat([d[k].rank(pct=True, ascending=not less) for k, less, *_ in ask], axis=1).mean(axis=1)  # 1에 가까울수록 잘 맞는다
    fit = pd.concat([(d[k] < mid[k]) if less else (d[k] > mid[k]) for k, less, *_ in ask], axis=1).all(axis=1)
    hit = place[fit & here].sort_values(ascending=False, kind="stable")
    word = [SAY[k][2][less] for k, less, *_ in ask]
    cond = " ".join(f"{_ga(SAY[k][1])} {AND_WORD[w]}" for (k, *_), w in zip(ask[:-1], word)) + f" {_ga(SAY[ask[-1][0]][1])} {word[-1]}"
    show = lambda i: ", ".join(f"{SAY[k][0]} {fmt(d.at[i, k])}" for k, _, fmt, *_ in ask)  # noqa: E731
    where = f"{side}에서 " if side else ""
    if len(hit):
        text = f"{where}{cond} {kind} 가운데 가장 잘 맞는 곳은 {hit.index[0].split()[-1] if side else hit.index[0]}입니다. {hit.index[0]}의 값은 {show(hit.index[0])}입니다. "
        if len(hit) > 1:
            text += f"그다음은 {', '.join(f'{i}({show(i)})' for i in hit.index[1:4])}입니다. "
        text += f"모두 {len(hit)}곳이 조건에 맞고, 조건마다 순위를 매겨 평균한 차례로 세웠습니다. " if len(hit) > 1 else "조건에 맞는 곳은 이 한 곳뿐입니다. "
    else:
        text = f"{where}{cond} {_eun(kind)} 없습니다. "
    text += f"전국 시군구의 중간값({', '.join(f'{SAY[k][0]} {fmt(mid[k])}' for k, _, fmt, *_ in ask)})과 비교했습니다. 동까지 나눈 값은 없어 시와 군, 구로 찾았습니다. "
    if missing and not side:
        text += f"{_eun('·'.join(missing))} 집값을 아직 다 모으지 못해 뺐습니다. "
    lines = _table(["시군구", *(SAY[k][0] for k, *_ in ask)], [(i, *(fmt(d.at[i, k]) for k, _, fmt, *_ in ask)) for i in hit.index[:30]]) if len(hit) else []
    lines += ["", "- " + ", ".join(f"{_eun(SAY[k][0])} {when}" for k, _, _, when, _ in ask) + " 값입니다."]
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": ", ".join(f"{_ga(SAY[k][1])} {SAY[k][2][less]}" for k, less, *_ in ask) + " 시군구", "메모": [f"출처: {', '.join(dict.fromkeys(c for *_, c in ask))}"], "줄": lines, "그래프": [], "예시": [x for x in FINDS if x != q][:2]}


def reply(q, data):
    if r := pick(q, data):
        return r
    if data.live is None or data.money is None or re.search(NOT, q) or not re.search(LINK, q):
        return None
    got = found(q)
    if len(got) != 2 or {k for _, k in got} <= {"집값", "고령인구", *(() if re.search(r"병상", q) else ("병상",))}:  # 노인과 집값, 병원 수는 동마다의 값이 있어 match.py가 답한다
        return None
    (_, a), (at, b) = got
    parts = re.split(rf"{AREA}(?:은|는|이|가|일수록|에서는|에는)?\s|수록\s*|면\s", q, maxsplit=1)
    front, back = (parts[0], parts[-1]) if len(parts) > 1 else (q[:at], q[at:])
    low = bool(re.search(LESS, front)) and not re.search(MUCH, front)
    (x, fa, wa, ca), (y, fb, wb, cb) = series(a, data), series(b, data)
    d = pd.concat([pd.Series(x, dtype=float).rename("a"), pd.Series(y, dtype=float).rename("b")], axis=1).dropna()
    d = d[[len(i.split()) == 2 for i in d.index]]  # 「경기 수원시 장안구」는 수원시에 들어 있어 두 번 세지 않는다
    if len(d) < ENOUGH:
        return _no("두 값을 모두 아는 시군구가 모자라 비교하지 못합니다.") | {"예시": ASKS}
    edge = d["a"].median()
    big, small = d[d["a"] > edge], d[d["a"] <= edge]
    mine, other = (small, big) if low else (big, small)
    r = d["a"].rank().corr(d["b"].rank())
    real = abs(r) >= CLEAR and abs(r) * (len(d) - 1) ** .5 > 2.6
    up = (r > 0) != low  # mine에서 b가 더 큰가
    real = real and (mine["b"].median() > other["b"].median()) == up  # 순위와 중간값이 서로 다른 쪽을 가리키면 말하지 않는다
    (na, sa, wa_, ua), (nb, sb, wb_, ub) = SAY[a], SAY[b]
    hers, his = (f"{_ga(sa)} {w} 시군구" for w in (wa_[1::-1] if low else wa_[:2]))
    less = bool(re.search(LESS, back)) and not re.search(MUCH, back)  # 「집값도 싸?」
    if real:
        text = f"{hers}는 {sb + '도' if r > 0 else _ga(sb)} {wb_[not up]} 편입니다. "  # 「이혼율이 높은 곳은 빈집 비율도 높은 편입니다」
    else:
        text = f"{hers}라고 {_ga(sb)} 더 {wb_[2 + less]} 않았습니다. "
    text += (f"시군구 {len(d)}곳을 반으로 나누면, {nb}의 중간값은 {hers}에서 {fb(mine['b'].median())}, {his}에서 {fb(other['b'].median())}입니다. ")
    text += ("함께 나타났다는 뜻일 뿐, 하나가 다른 하나의 원인이라는 뜻은 아닙니다. 사는 사람의 나이나 도시의 크기가 달라서 이렇게 나왔을 수도 있습니다. " if real else "두 값이 함께 움직이는 모습은 뚜렷하지 않았습니다. ")
    text += f"{_eun(na)} {wa}, {_eun(nb)} {wb} 값입니다. " if wa != wb else f"모두 {wa} 값입니다. "
    if "집값" in (a, b) and (gone := [s for s in SIDO if s not in ((data.money or {}).get("nation") or {})]):
        text += f"{_eun('·'.join(gone))} 집값을 아직 다 모으지 못해 뺐습니다. "
    told = f"한 지역만으로는 견줄 시군구가 적어, {m[0]}만 따로 보지 않고 전국으로 답합니다. " if (m := re.search(rf"(?<![가-힣])(?:{'|'.join(SIDO)})(?=\s|시|에서|도)", q)) else ""
    d = d.sort_values("a", ascending=low)
    chart = {"꼴": "점", "제목": f"가로는 {na}, 세로는 {nb}. 점 하나가 시군구 하나", "단위": ub, "x단위": ua, "x": [round(v, 2) for v in d["a"]], "값": [{"이름": "시군구", "y": [round(v, 2) for v in d["b"]]}], "이름표": list(d.index)}
    lines = _table(["시군구", na, nb], [(i, fa(v), fb(w)) for i, v, w in d.head(30).itertuples()])
    lines += ["", f"- 표는 {_ga(sa)} {wa_[low]} 쪽부터 30곳입니다. 두 순위가 얼마나 함께 움직였는지 나타내는 수는 {r:.2f}입니다. 1이나 -1에 가까울수록 뚜렷하고, 0이면 관계가 없다는 뜻입니다."]
    return {"됨": True, "답": told + " ".join(text.split()), "알림": told.strip(), "읽은 뜻": f"시군구마다 {na}, {nb}", "메모": [f"출처: {', '.join(dict.fromkeys((ca, cb)))}"], "줄": lines, "그래프": [chart], "예시": [x for x in ASKS if x != q][:2]}
