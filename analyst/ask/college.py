"""대학마다의 취업률 · 신입생 충원율 · 경쟁률 · 중도탈락률을 묻는 질문에 답한다.

숫자는 facts/openapi.py가 낸 ask/open.json의 「대학」(한국대학교육협의회 대학알리미)에서만 가져온다.
맞는 질문이 아니면 None을 돌려준다. 어느 대학이 좋은지는 말하지 않는다. 등록금 · 입결 · 진학률은 topic.NONE이 자료가 없다고 답한다.
"""

import re

import pandas as pd

from .births import SHEET, WAIT, i, sides
from .money import _bar, _no, _table
from .town import eun

CREDIT = "한국대학교육협의회 대학알리미 대학정보공시"
ASKS = ["취업률이 가장 높은 대학은?", "인하대 취업률은?", "신입생을 가장 못 채운 대학은?"]
KINDS = [(r"중도\s*탈락|자퇴|그만두|그만둔|제적", "중도탈락률"), (r"경쟁률", "경쟁률"), (r"충원|미달|등록률|(?:신입생|정원)\S*\s*(?:(?:제일|가장|많이|잘|다)\s*)*(?:못|안)?\s*(?:채[우운웠]|모집|모자)", "충원율"), (r"취업", "취업률")]
MEAN = {"취업률": "취업률은 졸업생 가운데 진학하거나 입대한 사람 등을 뺀 취업 대상자에서 취업한 사람의 몫입니다. ", "충원율": "신입생 충원율은 뽑기로 한 정원 안에서 실제로 등록한 신입생의 몫입니다. ",
        "경쟁률": "경쟁률은 정원 안에서 뽑는 자리 하나에 몇 명이 지원했는지입니다. ", "중도탈락률": "중도탈락률은 다니던 학생 가운데 자퇴하거나 제적된 사람의 몫입니다. "}
BASE = {"취업률": ("취업 대상자", 300), "충원율": ("모집 정원", 300), "중도탈락률": ("학생", 1000), "경쟁률": ("모집 정원", 300)}  # 작은 학교는 몇 명으로도 비율이 크게 바뀌어 줄 세울 때 뺀다
NICK = {"이대": "이화여대", "외대": "한국외대", "카이스트": "한국과학기술원", "KAIST": "한국과학기술원", "포스텍": "포항공대", "시립대": "서울시립대", "성대": "성균관대", "홍대": "홍익대", "건대": "건국대", "인천대": "인천대", "한국외대": "한국외국어대"}


OWNER = r"국\s*[·,]?\s*공립|국립|공립|사립"
OWNED = {"국립": ("국립", "국립대법인", "특별법국립"), "공립": ("공립",), "사립": ("사립",)}  # 자료의 「설립」. 카이스트 같은 특별법법인은 어느 쪽에도 넣지 않는다


def show(kind, v):
    return f"{v:.1f}{' 대 1' if kind == '경쟁률' else '%'}"


def short(name):
    """「국립강릉원주대학교」를 「강릉원주대」로."""
    return re.sub(r"대학$", "대", re.sub(r"대학교$", "대", re.sub(r"^국립(?=.{3})", "", name)))


def sheet(d, kind):
    """학교마다 한 줄. 취업률 등의 분모가 함께 있다. 경쟁률은 분모가 없어 정원(충원율의 분모)을 붙인다."""
    v = d["값"].get(kind) or {}
    size = d["값"].get("충원율" if kind == "경쟁률" else kind) or {}
    rows = [(s, *d["학교"][s], x[0], (size.get(s) or [0, 0])[1], (x + [0, 0])[2]) for s, x in v.items() if x and s in d["학교"]]
    return pd.DataFrame(rows, columns=["번호", "이름", "종류", "지역", "설립", "캠퍼스", "갈래", "값", "분모", "분자"]).assign(짧은=lambda t: t["이름"].map(short))


def named(q, d):
    """질문이 말한 대학 이름들. 긴 이름부터 찾아 「서울과기대」를 「서울대」로 읽지 않는다."""
    q = re.sub(r"\s+(?=대학교|캠퍼스)", "", q)
    for k, v in NICK.items():
        q = re.sub(rf"(?<![가-힣A-Za-z]){k}(?=$|[\s,은는이가의랑와과하보학])", v, q)
    names, got = {}, []
    for r in d["학교"].values():
        for n in {r[0], short(r[0]), re.sub(r"여자대(?=$)", "여대", short(r[0])), re.sub(r"외국어대$", "외대", short(r[0])), re.sub(r"공과대$|공업대$", "공대", short(r[0])), re.sub(r"과학기술대$", "과기대", short(r[0])), re.sub(r"공업전문대$", "공전", short(r[0]))}:
            names.setdefault(n, r[0])
    for n in sorted(names, key=len, reverse=True):
        if len(n) > 2 and (m := re.search(rf"(?<![가-힣]){re.escape(n)}(?!학원)", q)):
            got.append((m.start(), names[n]))
            q = q[:m.start()] + " " * len(m[0]) + q[m.end():]
    return [n for _, n in sorted(got)]


def out(text, read, lines, charts, asks=ASKS):
    return {"됨": True, "답": text.strip(), "읽은 뜻": read, "메모": [f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks)}


def whole(t, kind):
    """여러 학교를 합친 값. 경쟁률은 지원자 수가 없어 중간값."""
    return float(t["값"].median()) if kind == "경쟁률" else t["분자"].sum() / t["분모"].sum() * 100


def reply(q, data, today):
    kind = next((k for pat, k in KINDS if re.search(pat, q)), None)
    if kind is None or data.live is None or not re.search(r"대학|(?<=[가-힣])대(?=$|[\s,은는이가의랑와과하보])|학교|캠퍼스|졸업|신입생|정원|자퇴|중도\s*탈락|카이스트|KAIST|포스텍|취업률|입시", q):
        return None
    if re.search(r"고등학교|고교|중학교|초등|특성화고|마이스터|대학원|로스쿨|의대|약대|간호|학과|전공|공대생|문과|이과|계열|한전|공기업|회사|취업\s*(?:방법|준비|하려|하고|박람|지원)|전기|전력|수요|집값|아파트|월세|전세|카페|가게", q):
        return _no("학과나 계열마다의 값은 없고, 대학 전체의 값만 있습니다.") | {"예시": ASKS} if re.search(r"취업률|경쟁률|충원율", q) and re.search(r"학과|전공|계열|의대|약대|간호|문과|이과", q) else None
    d = (data.live.get(SHEET) or {}).get("대학")
    if not d or not d["값"].get(kind):
        return _no("그 자료는 아직 받는 중입니다. 며칠 뒤에 다시 물어봐 주세요." if d else WAIT) | {"예시": ASKS[:2]}
    y = d["해"]
    said = re.search(r"(20\d\d)\s*년", q)
    if said and int(said[1]) != y or re.search(r"해마다|추이|추세|늘었|줄었|변했|변화|예전|갈수록|올랐|내렸|떨어졌", q):
        return _no(f"대학 자료는 {y}년에 공시된 것만 있어 해마다 어떻게 변했는지는 답하지 못합니다.") | {"예시": ASKS}
    t = sheet(d, kind)
    note = f"{MEAN[kind]}{y}년에 공시된 값입니다. "
    few = len(d["값"][kind]) < len(d["학교"]) * .9  # 받다 만 것으로 순위나 전국 값을 말하면 틀린다
    if d.get("덜") and len(d["값"][kind]) < len(d["학교"]):
        note += f"아직 {len(d['학교'])}곳 가운데 {len(d['값'][kind])}곳만 받았습니다. "
    junior = bool(re.search(r"전문\s*대", q)) and not re.search(r"4년제", q)
    peers = t[(t["종류"] == "전문대학") if junior else (t["갈래"] == "대학교")]
    group = "전문대" if junior else "4년제 대학"
    label = lambda r: r["짧은"] + ("" if r["캠퍼스"] == "본교" else f" {r['캠퍼스']}")  # noqa: E731
    who = named(q, d)
    owner = re.search(rf"(?<![가-힣])(?:{OWNER})(?=\s*(?:대|전문|4년제))", q)
    if owner and not who:  # 「경쟁률 낮은 국립대 어디야」
        q, owner = q[:owner.start()] + " " + re.sub(r"^\s*대(?!학)", "대학", q[owner.end():]), re.sub(r"[\s·,]", "", owner[0])
        peers = peers[peers["설립"].isin(OWNED["국립"] + OWNED["공립"] if owner == "국공립" else OWNED[owner])]
        group = f"{owner} {group}"
    if who:
        v = t[t["이름"].isin(who)].copy()
        if v.empty and any(d["학교"][k][0] in who and k not in d["값"][kind] for k in d["학교"]):
            return _no(f"{eun(short(who[0]))} 아직 {kind} 값을 받는 중입니다. 며칠 뒤에 다시 물어봐 주세요.") | {"예시": ASKS[:2]}
        if v.empty:
            return _no(f"{eun(short(who[0]))} {kind} 값이 공시 자료에 없습니다.") | {"예시": ASKS}
        v["순"] = v["이름"].map(who.index)
        v = v.sort_values(["순", "번호"])
        first = v.iloc[0]
        mates = t[t["갈래"] == first["갈래"]]
        name = "전문대" if first["종류"] == "전문대학" else "4년제 대학" if first["갈래"] == "대학교" else first["갈래"]
        avg = whole(mates, kind)
        rows = _table(["대학", kind] + ([] if kind == "경쟁률" else [BASE[kind][0]]), [(label(r), show(kind, r["값"])) + (() if kind == "경쟁률" else (f"{r['분모']:,}명",)) for _, r in v.iterrows()])
        if v["이름"].nunique() > 1:
            top = v.sort_values("값", ascending=False)
            text = f"{eun(kind)} {i(label(top.iloc[0]))} 더 높습니다. {', '.join(f'{label(r)} {show(kind, r["값"])}' for _, r in top.iterrows())}입니다. " if len(top) == 2 else f"{eun(kind)} {', '.join(f'{label(r)} {show(kind, r["값"])}' for _, r in top.iterrows())}입니다. "
        else:
            text = f"{label(first)}의 {eun(kind)} {show(kind, first['값'])}입니다. "
            if kind != "경쟁률":
                text += f"{BASE[kind][0]} {first['분모']:,}명 가운데 {first['분자']:,}명입니다. "
            text += "" if few else f"전국 {name} {'중간값' if kind == '경쟁률' else '전체'}{'은' if kind == '경쟁률' else '는'} {show(kind, avg)}입니다. "
            if len(v) > 1:
                text += f"캠퍼스가 나뉘어 있어, {', '.join(f'{r["캠퍼스"]}는 {show(kind, r["값"])}' for _, r in v.iloc[1:].iterrows())}입니다. "
        return out(text + note, f"{', '.join(map(short, who))} {kind}", rows, [_bar(f"{kind}", "대 1" if kind == "경쟁률" else "%", [(label(r), r["값"]) for _, r in v.iterrows()])] if len(v) > 1 else [])
    if re.search(r"[가-힣]{2,}대(?=$|[\s,은는이가의랑와과하])", re.sub(r"(?:전문|\S*년제)\s*대|비대|최대|상대|기대|시대|세대|대대", "", q)) and not re.search(r"대학|지방대", q):
        return _no("그 이름의 대학을 찾지 못했습니다. 대학 이름을 줄이지 않고 적어 주세요.") | {"예시": ASKS}
    if few:
        return _no(f"대학마다의 {eun(kind)} 아직 받는 중이라 순위나 평균을 말하지 못합니다. 며칠 뒤에 다시 물어봐 주세요.") | {"예시": ["출산율이 어떻게 변했어?"]}
    names, _ = sides(q, data.town)
    if re.search(r"지역(?:별|마다)|시도|(?:어느|어떤|무슨)\s*(?:지역|도시)|수도권|지방", q):
        g = pd.Series({k: whole(x, kind) for k, x in peers.groupby("지역") if len(x) >= 2}).sort_values(ascending=False)
        text = f"{group}을 지역마다 합치면 {i(kind)} 가장 높은 곳은 {g.index[0]}({show(kind, g.iloc[0])}), 가장 낮은 곳은 {g.index[-1]}({show(kind, g.iloc[-1])})입니다. 전국은 {show(kind, whole(peers, kind))}입니다. ".replace("전문대을", "전문대를")
        return out(text + note, f"지역마다 {group} {kind}", _table(["지역", kind, "대학"], [(k, show(kind, x), f"{(peers['지역'] == k).sum()}곳") for k, x in g.items()]), [_bar(f"지역마다 {group} {kind}", "대 1" if kind == "경쟁률" else "%", [(k, round(x, 1)) for k, x in g.items()])])
    side = names[0] if names else ""
    v = peers[peers["지역"] == side] if side else peers
    least = BASE[kind][1] if len(v) > 20 else 0
    v = v[v["분모"] >= least]
    if v.empty:
        return _no(f"{side}에는 {kind} 값이 있는 {i(group)} 없습니다.") | {"예시": ASKS}
    low = bool(re.search(r"낮|적|못|미달|안\s*채|꼴찌|하위|나쁜", q)) if kind != "중도탈락률" else bool(re.search(r"낮|적|안\s*그만", q))
    v = v.sort_values("값", ascending=low)
    lead = f"{side}에서 " if side else ""
    r = v.iloc[0]
    text = f"{lead}{i(kind)} 가장 {'낮은' if low else '높은'} {eun(group)} {label(r)}({show(kind, r['값'])})입니다. " + (f"그다음은 {', '.join(f'{label(x)}({show(kind, x["값"])})' for _, x in v.iloc[1:4].iterrows())}입니다. " if len(v) > 1 else "")
    text += f"{len(v)}곳을 비교했고, {'중간값은' if kind == '경쟁률' else '모두 합치면'} {show(kind, whole(v, kind))}입니다. " + (f"{BASE[kind][0]}가 {least:,}명이 안 되는 곳은 뺐습니다. ".replace("정원가", "정원이").replace("학생가", "학생이") if least else "")
    if re.search(r"평균|전체|통틀어|합치면", q) and not re.search(r"제일|가장|순위|높|낮|평균보다", q):
        text = f"{lead}{group}의 {eun(kind)} {'중간값이' if kind == '경쟁률' else '모두 합쳐'} {show(kind, whole(peers[peers['지역'] == side] if side else peers, kind))}입니다. " + re.sub(r"곳을 비교했고, [^.]*?\S+?(?:%|대 1)입니다", "곳을 비교했습니다", text)
    if re.search(r"진로|진학", q):
        text += "졸업 뒤에 어디로 진학하거나 취업했는지는 자료에 없습니다. "
    if re.search(r"좋은|추천|명문|갈\s*만", q):
        text = "어느 대학이 좋은지는 가려 드리지 못하고, 공시된 숫자로만 답합니다. " + text
    if not junior and not re.search(r"4년제", q):
        text += "전문대는 따로 물어보시면 답합니다. "
    return out(text + note, f"{lead}{group} {kind} 순위", _table(["대학", kind, "지역"], [(label(x), show(kind, x["값"]), x["지역"]) for _, x in v.head(40).iterrows()]), [_bar(f"{lead}{kind}", "대 1" if kind == "경쟁률" else "%", [(label(x), x["값"]) for _, x in v.head(12).iterrows()])], ["전문대 가운데 취업률이 가장 높은 곳은?", *ASKS[1:]])
