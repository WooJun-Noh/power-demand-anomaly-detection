"""「강남구 규제지역이야?」 「토지거래허가구역 어디야?」 「규제하면 집값 떨어져?」 「주담대 한도 얼마야?」에 답한다.

어디가 언제부터인지는 part5_money/rules.csv(국토교통부 발표), 그 뒤의 집값과 거래는 part5_money/rules_effect.json(part5_money/rules.py가 실거래가로 잰 것)에서만 가져온다.
정부가 새로 발표하면 rules.csv와 아래의 SEEN · UNTIL · 대출 한도를 함께 고친다. 앞으로 어디가 걸리거나 풀릴지는 말하지 않는다. 맞는 질문이 아니면 None을 돌려준다.
"""

import csv
import json
import re
from functools import lru_cache
from pathlib import Path

from .facts import asked
from .money import _no, _table
from .town import GWANGJU, eun

ROOT = Path(__file__).resolve().parents[2] / "part5_money"
SEEN = "2026년 12월 18일"  # 여기까지의 발표를 봤다
UNTIL = {"2026-07-05": "2027-12-31"}  # 허가구역이 시작한 날 → 끝나는 날. 나머지(서울 전체와 경기 12곳)는 END
END = "2027-06-30"
CREDIT = f"국토교통부 규제지역 · 토지거래허가구역 지정({SEEN} 발표까지)"
STUDY = "국토교통부 아파트 실거래가와 규제지역 지정으로 직접 계산한 값"
LOAN = "금융위원회 · 국토교통부 「주택시장 안정화 대책」(2025년 10월 15일)"
ASKS = ["규제지역 어디야?", "규제하면 집값 떨어져?", "대출 규제 때문에 집값이 내렸어?", "주담대 한도 얼마야?", "강남구 규제지역이야?"]
ZONE, HOT, LAND = "조정대상지역", "투기과열지구", "토지거래허가구역"
PERMIT = r"(?:토지\s*)?거래\s*허가\s*(?:구역|제도?|지역)?|토허(?:제|구역|지역)?|(?<![가-힣])허가\s*구역|(?<=\s)허가(?=\s*(?:를\s*)?(?:받|필요|없이))"
NAMED = rf"(?:부동산\s*)?규제\s*지역|조정\s*(?:대상\s*)?지역|투기\s*(?:과열\s*)?(?:지구|지역)|{PERMIT}"
RULE = rf"{NAMED}|(?:부동산|주택|집값|대출|주담대|정부|아파트)\s*(?:시장\s*)?규제|규제(?=\s*(?:하|를|가|이|때문|로|걸|풀|강화|완화|해제|이후|뒤|후|되|지정|효과))"
BORROW = r"대출\s*(?:을\s*)?(?:규제|막|조이|묶)|주담대\s*(?:를\s*)?(?:규제|막|조이)|(?:LTV|DSR)\s*(?:규제|강화)|15\s*억\S*\s*(?:대출\s*)?(?:금지|규제)"
EFFECT = r"영향|효과|때문|떨어|내려|내렸|내리|하락|잡[혔히았]|오르|올라|올랐|오를|상승|안정|거래\s*(?:량|수|가|는)?\s*(?:줄|늘|끊|얼|감소)|줄어|줄었|(?:집값|매매가|아파트값)[은이]?\s*(?:어떻게|어때|변)|소용|도움"
CAP = r"(?:대출|주담대|주택\s*담보\s*대출)\s*(?:최대\s*)?한도|(?:주담대|주택\s*담보\s*대출)\S*\s*(?:최대\s*)?(?:얼마(?:까지|나)?|몇\s*억)|\d+\s*억\S*\s*(?:이?\s*넘는|초과|짜리)?\s*(?:집|아파트|주택)\S*\s*(?:대출|주담대)\S*\s*(?:돼|되|가능|나와|나오|받)|(?:집|아파트|주택)[^?]*(?:대출|주담대)\S*\s*(?:최대\s*)?얼마\s*까지|(?<![가-힣])LTV(?![가-힣]*\s*규제)"
NOT = r"DSR|연봉|월급|소득|그린벨트|개발\s*제한|전기|발전|주식|코인|은행주|수소|학군|금리"
AHEAD = r"앞으로|될까|풀릴까|풀리나|걸릴까|추가|예정|예상|전망|내년|다음\s*(?:달|해)"
SAME = {"판교": "분당", "광교": "영통", "평촌": "동안구", "위례": "하남", "송도": "연수", "청라": "서해", "미사": "하남", "운정": "파주", "마곡": "강서구", "목동": "양천", "잠실": "송파", "여의도": "영등포", "성수동": "성동", "반포": "서초", "압구정": "강남", "한남동": "용산"}
OVER = r"언제\s*(?:까지|풀|해제)|풀[려리릴]|해제"
PART = "그 가운데 일부 동네만 걸려 있던 때가 있습니다. "


@lru_cache
def rows():
    with open(ROOT / "rules.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@lru_cache
def study():
    return json.loads((ROOT / "rules_effect.json").read_text(encoding="utf-8"))


def _out(text, read, credit, table=None, asks=(), q=""):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {credit}"], "줄": table or [], "그래프": [], "예시": [a for a in asks or ASKS if a != q][:3]}


def day(d):
    return f"{d[:4]}년 {int(d[5:7])}월 {int(d[8:])}일"


def on(kind, at=None):
    """지금(또는 그날) 걸려 있는 줄들."""
    return [r for r in rows() if r["규제"] == kind and (not r["끝"] if at is None else r["시작"] <= at and (not r["끝"] or r["끝"] > at))]


def ends(r):
    return UNTIL.get(r["시작"], END)


def listed(rs):
    """「서울 25개 구 전부와 경기의 과천시, …」. 한 도시의 여러 구는 묶는다."""
    other, out = [r for r in rs if r["시도"] != "서울"], {}
    for r in other:
        city, *gu = r["구"].split()
        out.setdefault(city, []).extend(gu)
    return ", ".join(f"{c}({', '.join(g)})" if g else c for c, g in out.items())


def spots(q, town):
    """질문이 말한 곳들 [(부르는 이름, 시도, rules.csv에서 부르는 이름, 더 좁은 곳을 말했는지)]. 이름만으로 모르면 None. 시도만 말하면 이름이 빈 글."""
    rest = re.sub(rf"{NAMED}|규제|아파트|주택|부동산|집값", " ", q)
    rest = re.sub("|".join(SAME), lambda m: f" {SAME[m[0]]} ", rest)
    rest = re.sub(r"강남\s*(?:3|삼|세)\s*구", " 강남구 서초구 송파구 ", rest)
    if town is None:
        return [(r["구"], r["시도"], r["구"], False) for r in {(r["시도"], r["구"]): r for r in rows()}.values() if re.search(rf"(?<![가-힣]){re.escape(r['구'].split()[-1])}", rest)]
    got = asked(town, rest)
    if got is None:
        return None
    out = []
    for label, level, at in got:
        if level == "나라":
            continue
        t = town.t.loc[sorted(at)]
        side, gus = t["시도"].iloc[0], list(dict.fromkeys(t["시군구"]))
        side = ("광주" if gus[0] in GWANGJU else "전남") if side == "전남광주" else side
        if side == "세종":
            out.append(("세종", "세종", "세종시", False))
        elif level == "시도":
            out.append((label, label, "", False))
        else:
            for gu in gus:
                city, *part = gu.split()
                out.append((f"{side} {gu}", side, " ".join([re.sub("시$", "", city), *part]) if part else gu, level == "동"))
    return list(dict.fromkeys(out))


def past(rs):
    """「2020년 6월 19일부터 2022년 11월 14일까지」를 이어 붙인다. 바로 이어진 때(일부 지정이 전체로 바뀐 것)는 하나로."""
    spans = []
    for r in sorted(rs, key=lambda r: r["시작"]):
        if spans and spans[-1][1] == r["시작"]:
            spans[-1][1] = r["끝"]
        else:
            spans.append([r["시작"], r["끝"]])
    return spans


def one(name, side, gu, inside, permit_first=False):
    at = lambda kind: [r for r in rows() if r["규제"] == kind and r["시도"] == side and r["구"] == gu]  # noqa: E731
    zone, land = at(ZONE), at(LAND)
    now, permit = [r for r in zone if not r["끝"]], [r for r in land if not r["끝"]]
    spans = past(zone)
    text = f"규제는 구나 시마다 정해지므로 {name} 전체로 답합니다. " if inside else ""
    if now:
        since = spans[-1][0]
        text += f"{eun(name)} {'토지거래허가구역이자 ' if permit_first and permit else ''}규제지역입니다. {day(since)}부터 조정대상지역이고, 지금은 투기과열지구도 함께 걸려 있습니다. "
        text += f"{day(permit[0]['시작'])}부터는 아파트를 살 때 허가를 받아야 하는 토지거래허가구역이기도 하고, 이 구역은 {day(ends(permit[0]))}까지로 정해져 있습니다. " if permit else ""
        text += f"그 전에도 {', '.join(f'{day(a)}부터 {day(b)}까지' for a, b in spans[:-1])} 조정대상지역이었습니다. " if spans[:-1] else ""
        text += PART if spans[:-1] and any(r["범위"] and r["끝"] <= since for r in zone) else ""
    else:
        text += f"{eun(name)} 지금 규제지역도, 아파트를 살 때 허가를 받는 토지거래허가구역도 아닙니다. "
        text += f"{', '.join(f'{day(a)}부터 {day(b)}까지' for a, b in spans)}는 조정대상지역이었습니다. " if spans else "2016년 11월부터 지금까지 조정대상지역이었던 적도 없습니다. "
        text += PART if any(r["범위"] for r in zone) else ""
        text += "외국인이 집을 살 때의 허가구역은 따로 있고, 인천과 경기의 대부분이 들어갑니다. " if side in ("인천", "경기") else ""
        text += "개발 예정지의 땅에 따로 정한 허가구역은 자료에 없습니다. 토지이음(eum.go.kr)에서 주소로 확인할 수 있습니다. "
    table = [(r["규제"] + (" 일부" if r["범위"] else ""), r["시작"], r["끝"] or "지금") for r in sorted(zone + at(HOT) + land, key=lambda r: (r["시작"], r["규제"]))]
    return text, table


def where(q, places):
    """어디가 걸려 있는지, 그곳이 걸려 있는지, 언제부터이고 언제 풀리는지."""
    permit = re.search(PERMIT, q)
    what = LAND if permit else "규제지역"
    named = [p for p in places if p[2]]
    if named:
        if len(named) == 1:
            text, table = one(*named[0], permit_first=bool(permit))
            return _out((again() if re.search(OVER, q) and "규제지역입니다" in text else "") + text, f"{named[0][0]} {what}", CREDIT, _table(["규제", "시작", "끝"], table), q=q)
        kind = LAND if permit else ZONE
        hit = {(r["시도"], r["구"]): r for r in on(kind)}
        yes, no = [p for p in named if p[1:3] in hit], [p for p in named if p[1:3] not in hit]
        if not no:
            text = f"{', '.join(p[0] for p in yes)} 모두 {what}입니다. "
        elif not yes:
            text = f"{', '.join(p[0] for p in no)} 모두 지금 {what}으로 지정되어 있지 않습니다. "
        else:
            text = f"{', '.join(p[0] for p in yes)}만 {what}이고, {eun(no[-1][0]) if len(no) == 1 else ', '.join(p[0] for p in no) + '는'} 아닙니다. "
        return _out(text + f"{SEEN} 발표까지 본 것입니다.", f"{what}인 곳", CREDIT, _table(["곳", "규제지역", "토지거래허가구역"], [(p[0], *("예" if any((r["시도"], r["구"]) == p[1:3] for r in on(k)) else "아니요" for k in (ZONE, LAND))) for p in named]), q=q)
    now = on(LAND if permit else ZONE)
    sides = [p[1] for p in places]
    table = _table(["곳", "규제지역", "토지거래허가구역", "허가구역이 끝나는 날"], [(f"{r['시도']} {r['구']}", r["시작"], x["시작"] if x else "", ends(x) if x else "") for r in on(ZONE) if not sides or r["시도"] in sides for x in [next((x for x in on(LAND) if x["코드"] == r["코드"]), None)]])
    if sides:
        mine = [r for r in now if r["시도"] in sides]
        said = ", ".join(dict.fromkeys(sides))
        if not mine:
            old = [r["끝"] for r in rows() if r["규제"] == ZONE and r["시도"] in sides]
            text = f"{said}에는 지금 {'아파트를 살 때 허가를 받는 토지거래허가구역이' if permit else '규제지역이'} 없습니다. " + (f"조정대상지역은 {day(max(old))}에 모두 풀렸습니다. " if old and not permit else "")
            text += "외국인이 집을 살 때의 허가구역은 따로 있고, 인천의 대부분이 들어갑니다. " if "인천" in sides and permit else ""
        else:
            full = [r for r in mine if r["시도"] == "서울"]
            other = [r for r in mine if r["시도"] != "서울"]
            text = (f"서울은 25개 구 모두 {what}입니다. " if full else "") + (f"경기에서는 {len(other)}곳이 {what}입니다. {listed(other)}입니다. " if other else "")
        return _out(text + f"{SEEN} 발표까지 본 것입니다.", f"{said}의 {what}", CREDIT, table if mine else None, q=q)
    text = f"{what}이 아닌 곳은 아래를 뺀 모든 곳입니다. " if re.search(r"아닌|안\s*걸린|없는", q) else ""
    text += f"지금 {eun(what)} 서울 25개 구 전부와 경기 {len(now) - 25}곳입니다. 경기는 {listed(now)}입니다. "
    if re.search(OVER, q):
        text = again() + text
    elif permit:
        text += f"이곳에서 아파트를 사려면 구청이나 시청의 허가를 받고 2년 동안 직접 살아야 합니다. 서울과 경기 12곳은 {day(END)}까지, 동탄구와 기흥구, 구리시는 {day(UNTIL['2026-07-05'])}까지로 정해져 있습니다. "
    else:
        text += "모두 조정대상지역이면서 투기과열지구이고, 아파트를 살 때 허가를 받아야 하는 토지거래허가구역도 같은 곳입니다. "
    return _out(text + f"{SEEN} 발표까지 본 것입니다.", f"지금의 {what}", CREDIT, table, q=q)


def again():
    return f"언제 풀릴지는 정해지지 않았습니다. 규제지역은 끝나는 날 없이 정부가 반년마다 다시 살피고, 토지거래허가구역은 서울과 경기 12곳이 {day(END)}, 동탄구와 기흥구, 구리시가 {day(UNTIL['2026-07-05'])}까지이며 그때 늘릴 수 있습니다. "


def meaning(q):
    if re.search(PERMIT, q):
        text = f"토지거래허가구역은 집이나 땅을 살 때 구청이나 시청의 허가를 먼저 받아야 하는 곳입니다. 지금은 서울 전체와 경기 {len(on(LAND)) - 25}곳의 아파트에 걸려 있고, 허가를 받으면 2년 동안 직접 살아야 해서 전세를 끼고 사기 어렵습니다. "
    else:
        text = f"규제지역은 집값이 많이 오른 곳을 정부가 정해 대출과 세금, 청약을 더 까다롭게 하는 곳이고, 조정대상지역과 투기과열지구가 있습니다. 이곳에서는 집을 살 때 집값의 40%까지만 빌릴 수 있습니다(생애 첫 집은 70%). 지금은 서울 전체와 경기 {len(on(ZONE)) - 25}곳이 두 가지 모두에 들어 있습니다. "
    return _out(text, "규제지역의 뜻", CREDIT, asks=["규제지역 어디야?", "규제하면 집값 떨어져?", "주담대 한도 얼마야?"], q=q)


def kinds(q):
    text = f"""지금 집에 걸린 큰 규제는 세 가지입니다. 규제지역과 토지거래허가구역, 대출 한도입니다.
        규제지역은 서울 전체와 경기 {len(on(ZONE)) - 25}곳이고 집값의 40%까지만 빌릴 수 있습니다(생애 첫 집은 70%). 같은 곳이 토지거래허가구역이라, 아파트를 사려면 허가를 받고 2년 동안 직접 살아야 합니다.
        대출은 서울과 인천, 경기에서 집값 15억 원까지 6억 원, 25억 원까지 4억 원, 그보다 비싸면 2억 원을 넘을 수 없습니다. {SEEN} 발표까지 본 것이고, 세금은 자료에 없습니다."""
    return _out(text, "지금의 부동산 규제", f"{CREDIT}, {LOAN}", asks=["규제하면 집값 떨어져?", "규제지역 어디야?", "대출 규제 때문에 집값이 내렸어?"], q=q)


def pct(v):
    return f"{abs(v):.1f}% {'올랐' if v > 0 else '내렸'}습니다" if v else "그대로였습니다"


def borrowed(q):
    """대출을 더 막은 값대가 덜 올랐는지."""
    d = {(r["시행"], r["규제"]): r for r in study()["대출"]}
    old, mid, top = (d[k]["12달"]["변화(%)"] for k in (("2019-12", "15억 원을 넘으면 대출 금지"), ("2025-10", "15억 원을 넘으면 4억 원까지"), ("2025-10", "25억 원을 넘으면 2억 원까지")))
    text = f"""대출을 더 많이 막은 비싼 집은 덜 올랐지만, 집값 전체가 내리지는 않았습니다.
        2025년 10월에 15억 원이 넘는 집의 대출을 4억 원까지로 줄인 뒤 1년 동안, 서울에서 15억~24억 원이던 아파트는 {pct(mid[0]).replace('습니다', '고')}, 한도가 그대로였던 10억~14억 원대는 {pct(mid[1])}.
        2억 원까지만 빌릴 수 있게 된 25억 원 넘는 집은 {pct(top[0])}.
        2019년 12월에 15억 원이 넘는 집의 대출을 아예 막았을 때도 1년 뒤 {old[0]:.1f}%와 {old[1]:.1f}%로 차이가 났습니다.
        규제가 바뀌지 않은 때에는 비싼 집이 오히려 조금 더 올랐습니다.
        다만 2025년 10월 뒤에는 비싼 집의 세금 이야기도 함께 있었으므로, 이 차이가 모두 대출 때문이라고는 할 수 없습니다.
        2025년 6월에 6억 원 한도를 처음 두었을 때는 이런 차이가 보이지 않았습니다."""
    table = [(r["규제"], r["시행"], *(f"{v:+.1f}%" for v in r["12달"]["변화(%)"])) for r in study()["대출"]]
    return _out(text, "대출을 더 막은 값대와 덜 막은 값대의 1년 변화(서울 아파트)", STUDY, _table(["규제", "시행", "더 막은 값대, 1년 뒤", "덜 막은 값대, 1년 뒤"], table), q=q)


def freed(q):
    got = {(r["날"], r["곳"]): r["3달"]["뒤(%)"] for r in study()["해제"] if "3달" in r}
    a, b = got["2019-11-08", "지방"], got["2022-09-26", "지방"]
    n = study()["해제 평균 3달"]["번"]
    text = f"""규제가 풀렸다고 늘 오르지는 않았고, 그때의 시장을 따라갔습니다.
        2019년 11월에 풀린 부산의 세 구는 석 달 사이 {a[0]:.1f}% 올라 다른 지방({a[1]:.1f}%)보다 훨씬 많이 올랐습니다.
        집값이 내리던 2022년 9월에 풀린 지방의 {next(r for r in study()['해제'] if r['날'] == '2022-09-26' and r['곳'] == '지방')['3달']['곳'][0]}곳은 석 달 사이 {abs(b[0]):.1f}% 내려, 규제가 없던 곳({pct(b[1]).replace('습니다', '음')})보다 더 내렸습니다.
        2018년부터 풀린 {n}번을 모두 견주면 방향이 서로 엇갈립니다. 앞으로 풀리면 어떻게 될지는 예측하지 않습니다."""
    text = re.sub(r"\((\d[\d.]*%) 내렸음\)", r"(\1 내림)", text)
    table = [(r["날"], r["곳"], f"{r['3달']['곳'][0]}곳", *(f"{v:+.1f}%" for v in r["3달"]["뒤(%)"])) for r in study()["해제"] if "3달" in r]
    return _out(text, "규제지역에서 풀린 뒤 석 달의 아파트값", STUDY, _table(["풀린 날", "곳", "풀린 시군구", "풀린 곳, 석 달 뒤", "그대로인 곳, 석 달 뒤"], table), q=q)


ONE_YEAR = "2025년 10월에 묶인 서울과 경기는 1년 동안 {:.1f}% 올랐고 수도권의 다른 곳은 {:.1f}% 올랐습니다. "


def effect(q, places=()):
    s = study()["지정 평균 3달"]
    drop, n, last = -s["거래(%)"][0], s["번"], next(r for r in study()["지정"] if r["날"] == "2025-10-16")["12달"]["뒤(%)"]
    deal = f"규제지역으로 묶인 뒤 석 달 동안 아파트 거래는 다른 곳보다 {drop}%쯤 줄었습니다. "
    price = f"규제지역으로 묶어도 집값이 내리지는 않았습니다. 2018년부터 묶인 {n}번을 실거래가로 견주면, 앞서 오르던 흐름이 비슷한 다른 곳과 석 달 뒤의 차이가 평균 {abs(s['값'][0]):.1f}%p로 거의 없습니다. "
    only = re.search(r"거래\s*(?:량|수|가|는|도)?\s*(?:줄|늘|끊|얼|감소|어떻|변|영향)", q)
    text = deal + f"{n}번 모두 줄었습니다. 집값은 그만큼 달라지지 않아, 앞선 흐름이 비슷한 곳과의 차이가 평균 {abs(s['값'][0]):.1f}%p였습니다. " if only else price + deal.replace("규제지역으로 묶인 뒤 석 달 동안 아파트 거래는", "대신 같은 석 달의 아파트 거래는")
    text += ONE_YEAR.format(*last) + "규제는 이미 많이 오르던 곳에 걸리므로, 걸린 곳이 더 오른 것을 규제 때문이라고 읽으면 안 됩니다. 묶지 않았으면 더 올랐을지는 이 자료로 알 수 없습니다. "
    text += "거래는 안 묶인 곳으로 옮겨 간 몫도 차이에 들어 있습니다. "
    if re.search(PERMIT, q):
        both = [r["3달"]["거래 차(%)"] for r in study()["지정"] if r["날"] in ("2025-10-16", "2026-07-01")]
        text = f"토지거래허가구역과 규제지역에 함께 묶인 두 번(2025년 10월과 2026년 7월)에는 석 달 동안 아파트 거래가 다른 곳보다 {-both[0]}%와 {-both[1]}% 줄었습니다. 허가구역만 따로 잰 값은 없습니다. " + text
    elif re.search(r"얼마나", q) and not re.search(r"때문|영향|효과", q):
        text = ONE_YEAR.format(*last) + text.replace(ONE_YEAR.format(*last), "")
    text = ("곳마다 따로 잰 값은 없어 지금까지 묶인 곳들을 모아 답합니다. " if any(p[2] for p in places) else "") + text
    text += "" if only else "대출을 더 막은 비싼 집은 덜 올랐습니다. 「대출 규제 때문에 집값이 내렸어?」로 물어보실 수 있습니다. "
    table = [(r["날"], r["곳"], f"{r['3달']['곳'][0]}곳", *(f"{v:+.1f}%" for v in r["3달"]["뒤(%)"]), f"{r['3달']['거래 차(%)']:+d}%") for r in study()["지정"]]
    return _out(text, "규제지역으로 묶인 뒤 석 달의 아파트값과 거래", STUDY, _table(["묶인 날", "곳", "묶인 시군구", "묶인 곳, 석 달 뒤", "안 묶인 곳, 석 달 뒤", "거래(다른 곳과의 차이)"], table), q=q)


def cap(q, places):
    price = re.search(r"(\d+(?:\.\d+)?)\s*억", q)
    first = "집을 살 때 주택담보대출은 서울과 인천, 경기에서 집값 15억 원까지 6억 원, 25억 원까지 4억 원, 그보다 비싸면 2억 원을 넘을 수 없습니다. "
    if price:
        v = float(price[1])
        top = re.search(r"넘|초과|이상", q)
        lim = 2 if v > 25 or v == 25 and top else 4 if v > 15 or v == 15 and top else 6
        first = f"서울과 인천, 경기에서 {price[0].replace(' ', '')} 원{'이 넘는' if top else '짜리'} 집을 살 때 주택담보대출은 {lim}억 원을 넘을 수 없습니다{'(25억 원을 넘으면 2억 원)' if lim == 4 and top and v < 25 else ''}. "
    ratio = "규제지역에서는 집값의 40%(생애 첫 집은 70%), 그 밖에서는 70%"
    lead = f"집값에 견준 대출 한도(LTV)는 {ratio}까지입니다. " if re.search("LTV", q, re.I) else "생애 첫 집은 규제지역에서도 집값의 70%까지 빌릴 수 있지만, 서울과 인천, 경기에서는 금액 한도도 함께 지켜야 합니다. " if re.search(r"생애\s*(?:최초|첫)|첫\s*집", q) else ""
    out = [p for p in places if p[1] not in ("서울", "인천", "경기")]
    front = f"{out[0][0]}에는 집값에 따른 금액 한도가 없고, 집값의 70%까지라는 비율만 있습니다. " if out and len(out) == len(places) else ""
    text = front + lead + first + f"""{'모두 정부가 정한 상한입니다.' if 'LTV' in lead else f'정부가 정한 상한이고, {ratio}를 넘을 수도 없습니다.'}
        소득에 견준 상환액(DSR)에 걸리면 더 줄고, 은행이 스스로 더 낮게 정하기도 합니다. 이미 집이 있는 사람은 서울과 인천, 경기, 규제지역에서 한 채를 더 사는 데 빌릴 수 없습니다(한 채뿐이고 여섯 달 안에 팔면 예외).
        실제로 얼마가 나오는지는 은행에서 확인하세요."""
    return _out(text, "집을 살 때의 주택담보대출 한도", LOAN, _table(["집값", "서울 · 인천 · 경기의 한도"], [("15억 원까지", "6억 원"), ("15억 원 넘고 25억 원까지", "4억 원"), ("25억 원 넘음", "2억 원")]), ["3억 빌리면 한 달에 얼마 갚아?", "대출 규제 때문에 집값이 내렸어?", "규제지역 어디야?"], q)


def reply(q, data):
    if re.search(NOT, q):
        return None
    lim, rule, named = re.search(CAP, q, re.I), re.search(RULE, q), re.search(NAMED, q)
    if not (lim or rule or re.search(BORROW, q, re.I)):
        return None
    if lim and not re.search(r"전세|신용|카드|학자금|자동차|사업자", q) and not re.search(r"때문|영향|효과", q):
        return cap(q, spots(q, data.town) or [])
    if re.search(AHEAD, q) and not re.search(r"(?:집값|거래|아파트)", q):
        if not named or not re.search(r"풀|해제|언제", q):
            return _no("앞으로 규제가 더해지거나 풀릴지는 예측하지 않습니다. 지금 걸려 있는 곳과 대출 한도, 지난 규제 뒤에 집값과 거래가 어떻게 달라졌는지는 답할 수 있습니다.") | {"예시": ASKS[:4]}
        return where(q + " 언제 풀려", spots(q, data.town) or [])
    if re.search(BORROW, q, re.I) and re.search(EFFECT, q):
        return borrowed(q)
    if re.search(EFFECT, q) and re.search(r"집값|아파트|부동산|매매|거래(?!\s*허가)|가격|규제\s*(?:의\s*)?(?:효과|소용)|값|시세", re.sub(PERMIT, " ", q) if named else q):
        return freed(q) if re.search(r"풀|해제|완화|없[애어]", q) else effect(q, spots(q, data.town) or [])
    if not named:
        return kinds(q) if re.search(r"(?:부동산|주택|집값|아파트)\s*(?:시장\s*)?규제", q) and re.search(r"뭐|무엇|어떤|종류|알려|요즘|지금|현재", q) else None
    if re.search(r"뭐|무엇|무슨\s*(?:뜻|말)|뜻|의미|설명|차이", q) and not re.search(r"[시군구동]\s", q):
        return meaning(q)
    if re.search(r"얼마|시세|몇\s*(?:억|평|만)|전세|월세|청약|세금|비싼|싼", q):
        return None
    places = spots(q, data.town)
    if places is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 「대구 중구 규제지역이야?」처럼 도시를 함께 적어 주세요.") | {"예시": ASKS[:4]}
    return where(q, places)
