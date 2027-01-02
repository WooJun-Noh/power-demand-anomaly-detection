"""「내일 비 와?」 「주말에 우산 챙겨야 해?」 「내일 서울 최저기온은?」 — 앞날의 비 · 눈과 최저 · 최고기온.

값은 part4_forecast/spots_sky.py가 자정 뒤에 낸 지점 97곳의 예상이다. 비 확률은 지난 예보와 실제를 맞대어 맞춘 것이라,
70%라고 한 날들 가운데 실제로 일곱에 가까운 날에 비가 왔는지 시험해 두었다(part4_forecast/README.md).
"""

import math
import re

import pandas as pd

from . import ahead, spots, words

FAR_DAYS = " 먼 날일수록 잘 맞지 않습니다."
PARTS = ["새벽", "오전", "오후", "밤"]  # 0시부터 여섯 시간씩
WHEN = {"새벽": r"새벽", "오전": r"아침|오전|출근\S*(?:\s*(?:시간|때|길)\S*)?", "오후": r"점심\S*|한낮|대낮|(?<![가-힣])낮(?:에|에는|엔)?(?=\s|$)|오후", "밤": r"저녁|(?<![가-힣])밤|퇴근\S*(?:\s*(?:시간|때|길)\S*)?"}
UMBRELLA, LAUNDRY = r"우산(?!동)\S*(?:\s*(?:챙|가져|들고|가지고|필요|있어야|써야|쓰)\S*)*(?:\s*(?:가야|나가|해야|할까|해|하나|돼|되나|될까)\S*)*", r"(?:빨래|세탁|이불)\S*(?:\s*(?:밖에|널|말려|말리|마[르를]|말라|마른|잘(?=\s)|해도|하기|돌려)\S*)*(?:\s*(?:돼|되나|될까|좋|괜찮)\S*)*"
SKY = (r"(?<![가-힣])(?:비|눈|소나기|장마|첫눈|빗방울|눈비|폭우|호우|큰\s*비|장대비|집중\s*호우)(?:이나|가|이|는|은|도|나|랑|올)?\s*(?:많이\s*|제일\s*많이\s*|좀\s*|안\s*)*"
       r"(?:(?:오|온|올|와|내리|내린|내릴|내려|쏟|그치|그칠|그쳐|예보|소식|확률|가능성)[가-힣]*|(?=\s|[?.!]|$))|강[수우설](?:량|\s*확률)?\S*|적설량?|비\s*(?:예보|소식|확률)|눈\s*(?:예보|소식|확률)|(?<![가-힣])눈[이은도]?\s+(?:[가-힣0-9]+\s+){0,3}쌓|쌓\S*\s*눈|눈사람|눈\s*치[우워울]|(?<![가-힣])(?:폭설|대설)(?:이|은|도)?(?:\s*(?:주의보|특보|예보|오|올|와|온|내)[가-힣]*)?")
FOLLOW = r"(?:확률|가능성|예보|소식|예정|정도|양)\S*|있(?:어|나|을까|니|을지|나요|어요)\S*|몇\s*(?:퍼센트|%|mm|밀리)\S*|얼마나|많이|언제\S*|올까\S*|올지\S*|오나\S*|온대\S*|온다\S*|와(?:요)?(?=\s|[?.!]|$)|오는\s*(?:날|곳|데)\S*|날(?=\s|[?.!]|$)|안(?=\s)"
HOURLY = "최저 · 최고기온은 매시 정각의 기온 가운데 가장 낮은 것과 높은 것입니다. 기상청이 발표하는 최고기온은 1분마다 잰 값이라 이보다 평균 0.4°C 높습니다."
CREDIT = "출처: 유럽중기예보센터 예보(ECMWF, CC BY 4.0, AI 날씨 모델 AIFS 포함)와 미국 해양대기청 예보(GFS · GEFS)를 섞고 기상청 관측에 맞춰 고친 값"
DRY = r"(?:제일|가장)?\s*(?:적게|덜|조금|안|적은|낮은|없는)(?=\s*(?:오|온|올|내리|내릴|확률|곳|지역|데))"
WASH = r"세차\S*(?:\s*(?:돼|되나|될까|좋|괜찮)\S*)*"
BIG = r"폭우|호우|큰\s*비|장대비|(?<![가-힣])비\S*\s*(?:얼마나\s*)?(?:많이|엄청|쏟아)"  # 하루 30mm가 넘을지 묻는 말
PILE = r"쌓\S*(?:\s*(?:있|만큼|정도|것|거)\S*)*|적설\S*|눈사람\S*(?:\s*만들\S*)?|눈\s*치[우워울]\S*"  # 눈이 쌓일지 묻는 말
THREE = [f"비 {h}시" for h in range(0, 24, 3)]  # 세 시간마다의 확률(part4_forecast/rain_hours.py)
HIT = [79, 76, 74, 69, 65, 61, 54]  # 하루 ~ 이레 뒤를 시험했을 때, 확률이 절반을 넘는다고 한 세 시간에 실제로 온 비율(%). rain_hours_score.csv의 값
ASKS = ["내일 비 와?", "주말에 비 와?", "내일 서울 최저기온은?"]


def ga(word):
    return word + ("이" if (ord(word[-1]) - 0xAC00) % 28 else "가")


def _slots(d):
    """(날과 곳 × 새벽 · 오전 · 오후 · 밤의 기온, 확률). 시각마다의 기온이 없는 날이면 None."""
    if "0시" not in d or d["0시"].isna().any():
        return None
    ends_ = [[d[f"{h}시"] for h in (6 * i, 6 * i + 3, (6 * i + 6) % 24)] for i in range(4)]
    ends_[3][2] = ends_[3][1]  # 밤의 끝은 이튿날 0시라 21시 값을 쓴다
    return pd.concat([(a + 2 * b + c) / 4 for a, b, c in ends_], axis=1).to_numpy(float), d[PARTS].to_numpy(float)


def falling(d, part=None):
    """비나 눈이 올 만한 때의 기온. 날과 곳마다 확률이 가장 높은 때(part를 말했으면 그때)의 기온을 골라, 그 확률만큼 무게를 두고 평균한다. 시각마다의 기온이 없거나 올 만한 때가 없으면 None."""
    got = _slots(d)
    if got is None or got[1].max() < 10:
        return None
    temps, chance = got
    top = [PARTS.index(part)] * len(d) if part in PARTS else chance.argmax(axis=1)
    on = range(len(d))
    w = chance[on, top] + .01
    return float((temps[on, top] * w).sum() / w.sum())


def what(d, part=None):
    """그날들의 기온으로 비인지 눈인지. 비나 눈이 올 만한 때의 기온이 0°C 아래면 눈, 3°C 아래면 둘 다 말한다. 다른 때에도 20% 넘게 올 수 있고 그때는 반대쪽이면 둘 다 말한다.

    2024~2026년 11~3월 실측에서 가장 많이 온 때의 기온으로 가른 것이 97% 맞았다(내린 양의 절반 넘게 1°C 아래에서 왔는지). 하루 최저와 최고의 가운데로 가르면 92%였고,
    낮에 비가 오고 밤늦게 추워지는 날을 눈이라고 했다. 시각마다의 기온이 없는 날에는 그 가운데로 가른다(0°C와 4°C)."""
    t = falling(d, part)
    if t is not None:
        temps, chance = _slots(d)
        other = temps[chance >= 20] if part not in PARTS else temps[:0]
        return "비나 눈" if 0 <= t < 3 or t < 0 and (other >= 3).any() or t >= 3 and (other < 0).any() else "눈" if t < 0 else "비"
    mid = (d["최저"].mean() + d["최고"].mean()) / 2
    return "눈" if mid < 0 else "비나 눈" if mid < 4 else "비"


def odds(p):
    return f"{int(5 * round(p / 5))}%" if 5 <= p < 95 else "5% 아래" if p < 5 else "95% 이상"


def will(p, name, kind="비"):
    """「…에 비가 올 것으로 예상합니다.」 name에는 때와 곳이 들어 있다."""
    if p >= 60:
        return f"{name} {ga(kind)} 올 것으로 예상합니다. 확률은 {odds(p)}입니다."
    if p >= 40:
        return f"{name} {ga(kind)} 올지 안 올지 반반입니다. 확률은 {odds(p)}입니다."
    if p >= 20:
        return f"{name} {ga(kind)} 올 가능성은 낮습니다. 확률은 {odds(p)}입니다."
    return f"{name} {ga(kind)} 오지 않을 것으로 예상합니다. 확률은 {odds(p)}입니다."


def ends(d):
    """최저 · 최고기온 한 문장. d는 그날 그곳(들)의 줄."""
    return f"최저기온은 {d['최저'].mean():.1f}°C, 최고기온은 {d['최고'].mean():.1f}°C쯤입니다."


def days(question, today):
    """(첫날, 마지막 날, 때를 뺀 질문). 때를 말하지 않았으면 오늘, 「언제」를 물었으면 엿새 뒤까지. 지난 일을 물으면 None."""
    q = words.spell(question)
    if not re.search(r"작년|지난해|재작년|내년|\d\s*년\s*전|해마다|매년", q):  # 오늘을 날짜로 말한 것
        q = re.sub(rf"(?:(?<!\d){today.year}년\s*|올해\s*)?(?<!년 )(?<![\d년~]){today.month}월\s*{today.day}일(?!\s*(?:~|부터|까지|이후|뒤))", "오늘", q)
    q = re.sub(r"이번\s*주말|주말(?=에|은|\s|$)", "오늘" if today.weekday() == 6 else "이번 주말", re.sub(r"다음\s*주말", "다음 주 토요일이랑 다음 주 일요일", q))
    q = re.sub(rf"(?<!앞으로 )({words.N})\s*(?:동안|간)", r"앞으로 \1", q)
    this = re.search(r"(?:이번\s*주|금주)(?!\s*(?:말|[월화수목금토일]요일))", q)
    if this and re.search(r"[왔렸였했었]|온(?=\s|$)|내린(?=\s|$)", q):  # 「이번 주에 비 왔어?」는 지난 며칠을 묻는다
        return None
    got = ahead.find(q.replace("금주", "이번 주") + " 예상", today)
    if this and not got:  # 일요일에 말하는 이번 주는 오늘만 남았다
        return today, today, re.sub(r"이번\s*주|금주", " ", q)
    if got:
        a, b, rest = got
        a = today if this and a == today + pd.Timedelta(days=1) else a
        weekend = today.weekday() == 5 and "이번 주말" in q
        return today if weekend or re.search(r"오늘|지금", rest) else a, b, re.sub(r"오늘|지금|예상$", " ", rest)
    if re.search(r"어제|그제|그저께|지난|저번|작년|재작년|[왔았었렸]|온\s|내린\s|최근|이번\s*달|올해|\d", q):
        return None
    rest = re.sub(r"오늘|지금|이따\S*|현재", " ", q)
    all_days = re.search(r"언제|며칠|날", rest) and not re.search(r"날씨", rest) and rest == q
    return (today, today + pd.Timedelta(days=6) if all_days else today, rest)


def rain(question, data, today):
    """앞날의 비 · 눈. 비를 묻지 않았거나 지난 일이면 None."""
    from .planner import cannot
    from .talk import OTHER, _ok
    asked = next((k for k, pat in (("우산", UMBRELLA), ("빨래", LAUNDRY), ("세차", WASH)) if re.search(pat, question)), "")
    if not (asked or re.search(SKY, question)) or re.search(OTHER.replace("|쓰|쓴|썼|써|쓸", ""), question):
        return None
    if re.search(r"쌓[였인]|쌓여\s*있", question) and not re.search(rf"내일|모레|글피|주말|다음|앞으로|{words.N}\s*뒤", question):
        return None  # 이미 쌓인 눈은 관측으로 답한다(spots.py)
    clock = None if asked in ("빨래", "세차") else _clock(question)  # 널어 두거나 닦은 뒤에 오는 비도 문제라 하루 전체로 답한다
    window = _window(question)
    got = days(question.replace(m[0], " ") if (m := window[2] if window else _clock(question)) else question, today)
    if not got:
        return None
    a, b, rest = got
    if clock and a == b and clock["때"] == "밤" and clock_of(clock) < 6:  # 「오늘 밤 1시」는 이튿날이다
        a = b = a + pd.Timedelta(days=1)
    t = data.sky
    t = t[t.index.get_level_values(0) >= pd.Timestamp(today)] if len(t) else t
    if t.empty:
        return {"됨": False, "답": "비와 눈 예보를 아직 받지 못했습니다. 예보는 하루에 한 번, 밤 9시쯤 새로 받습니다."}
    end, t.attrs["첫날"] = t.index.get_level_values(0).max().date(), data.sky.index.get_level_values(0).min().date()
    said, rest = spots.find(rest, list(t.index.get_level_values(1).unique()))
    parts = [k for k, pat in WHEN.items() if re.search(pat, rest)]
    dry = bool(re.search(DRY, rest))  # 「비가 적게 오는 곳」은 확률이 낮은 곳부터
    rest = re.sub(DRY, " ", rest)
    where = re.search(rf"{spots.WHERE}|어느\s*게", rest) and (not said or len(said) == 1 and len(said[0][1]) > 1)
    hour = bool(re.search(HOUR, rest))
    rest = re.sub("|".join([HOUR, PILE, r"(?:\d+|몇)\s*(?:cm|센티\S*|센치\S*)\s*(?:넘게|이상|정도|쯤|나|까지)?", UMBRELLA, LAUNDRY, WASH, SKY, spots.WHERE, r"어느\s*게", FOLLOW, words.MOST, r"날씨|하루\s*종일|종일|혹시|밖에|전국\S*|우리나라\S*|외출\S*|나가\S*|나들이\S*|놀러\S*|여행\S*|가려고\S*|갈\s*건데|가기\S*|하는데|좋은|좋을까\S*"] + list(WHEN.values())), " ", rest)
    if re.search(r"\S", re.sub(r"[?.!,~]", " ", rest)) and (why := cannot(rest)):
        if small := spots.too_small(rest):
            return {"됨": False, "답": spots.no_small(small, f"내일 {said[0][0] if said else '서울'} 비 와?")}
        return {"됨": False, "답": why}
    d = t[(t.index.get_level_values(0) >= pd.Timestamp(a)) & (t.index.get_level_values(0) <= pd.Timestamp(b))]
    if d.empty:
        return {"됨": False, "답": f"그날의 비와 눈 예상은 아직 없습니다. 지금은 {end}까지 있습니다. 엿새 뒤까지만 답할 수 있습니다."}
    n = d.index.get_level_values(0).nunique()
    first = d.index.get_level_values(0).min().date()
    when = f"{first}" if n == 1 else f"{first}~{d.index.get_level_values(0).max().date()}"
    fine = n == 1 and _fine(d)
    parts = [PARTS[clock_of(clock) // 6]] if clock and n == 1 else parts
    window = window if n == 1 and asked not in ("빨래", "세차") else None
    if window:  # 그사이의 칸 가운데 확률이 가장 높은 것으로 답한다
        cells = THREE[window[0] // 3:(window[1] - 1) // 3 + 1] if fine else PARTS[window[0] // 6:(window[1] - 1) // 6 + 1]
        col = d[d.index.isin(said[0][1], level=1)][cells].mean().idxmax() if said and len(said) == 1 else d[cells].mean().idxmax()
        parts, clock = [PARTS[THREE.index(col) // 2] if fine else col], None
    at = "비" if len(parts) != 1 or n > 1 else parts[0]  # 비인지 눈인지를 볼 때
    col = col if window else THREE[clock_of(clock) // 3] if clock and fine else at
    part = f" {window[0]}~{window[1]}시" if window else f" {_span(THREE.index(col))}" if col in THREE else f" {at}" if at != "비" else ""
    between = "" if not window else f" {'세' if fine else '여섯'} 시간씩 나누어 예상한 값{' 가운데 그사이에서 가장 높은 때의 것' if len(cells) > 1 else ''}입니다."
    ahead_ = (first - t.attrs["첫날"]).days
    only_snow = re.search(r"눈|적설|폭설|대설", question) and not re.search(r"(?<![가-힣])비", question)
    near = d[d.index.isin([x for _, v in said for x in v], level=1)] if said else d
    likely = near[near[col] >= 40]  # 며칠을 물으면 올 만한 날마다 가른다. 하루만 비이고 나머지가 눈이면 눈이라고만 하지 않는다
    kinds = {what(x, at) for _, x in (likely.groupby(level=[0, 1]) if n > 1 and len(likely) and "0시" in likely else near.groupby(level=1))}
    kind = next(iter(kinds)) if len(kinds) == 1 else "비나 눈"
    warm = any((falling(x, at) or 0) >= 1 for _, x in near.groupby(level=0) if x[col].mean() >= 40 or n == 1)  # 1°C가 넘으면 눈보다 비로 내린 양이 많았다. 며칠을 물으면 올 만한 날만 본다
    kind = "눈" if kind == "비나 눈" and only_snow and "비" not in kinds and not warm else "비나 눈" if kind == "눈" and not only_snow and near[col].max() < 40 else kind
    big = bool(re.search(BIG, question)) and not only_snow
    late = "" if b <= end else " 그 뒤는 아직 예상이 없습니다."
    asks = [x for x in ASKS if x != question]
    read, more = f"비 예상 {when}", {"메모": [CREDIT], "풀이": ["비가 올 확률은 하루 0.1mm 이상 내릴 가능성입니다. 지난 예보로 시험했을 때, 확률이 70%라고 한 날은 열에 일곱쯤 실제로 비나 눈이 왔습니다."]}
    if re.search(PILE, question) or only_snow and re.search(rf"{CM}|cm|센티|센치", question):
        if got := piled(d, said, when, where, question):
            return _ok(got[0] + late, f"눈이 쌓일 확률 {when}", ["내일 눈 와?", "내일 눈 제일 많이 쌓이는 곳은?"] if said else ["내일 대관령 눈 쌓여?"], 그래프=got[1], **{**more, "풀이": [PILED + (THICK if "깊게" in d else "")]})
        if re.search(PILE, question):
            return {"됨": False, "답": "눈이 쌓일 확률은 11월부터 3월까지의 날만 냅니다. 「내일 비 와?」처럼 비나 눈이 올 확률은 답할 수 있습니다." if not set(d.index.get_level_values(0).month) & {11, 12, 1, 2, 3} else
                    f"{' · '.join(k for k, _ in said)}에는 쌓인 눈을 재는 곳이 없어 눈이 쌓일 확률을 내지 못합니다." if said and "쌓임" in d and d["쌓임"].notna().any() else "눈이 쌓일 확률은 오늘 자료에 없습니다."}
    if where and n > 1:  # 며칠 가운데 비 올 확률이 가장 높은 날의 값으로 곳을 줄 세운다
        by = d.groupby(level=1)[["비", *PARTS]].max()
        return _ok(nation(by, said, when, "비", kind, asked, where, dry) + " 날마다의 확률 가운데 가장 높은 값으로 비교했습니다." + late, read, asks[:2], **more)
    if n == 1 and (where or len(said) > 1 or not said):
        return _ok(nation(d.droplevel(0), said, when + part, col, kind, asked, where, dry) + (heavy(near.droplevel(0), big, False) if kind != "눈" and not dry else "") + (slots(near.droplevel(0), False, ahead_, at) if hour and not clock and not window and not where and len(said) < 2 else "") + between + late, read, asks[:2], **more)
    name, stations = said[0] if said else ("전국", None)
    here = d[d.index.isin(stations, level=1)] if stations else d
    by = here.groupby(level=0).mean()
    if n > 1:
        pile = piled(d, said, when, None, question) if only_snow else None  # 며칠 안에 눈이 오는지 물으면 쌓일지도 함께 말한다
        if pile:
            return _ok(many(by, name, when, kind, asked).replace(FAR_DAYS, "") + " " + re.sub(rf"^{re.escape(when)}에(?:는)?(?: {re.escape(name)}에(?:는)?)? ", "", pile[0]) + late, f"눈 예상 {when}", ["내일 대관령 눈 쌓여?", "이번 주에 서울 눈 와?"], 그래프=pile[1] or [{"꼴": "막대", "제목": f"{name} 비나 눈이 올 확률", "단위": "%", "x": [f"{x:%m-%d}" for x in by.index], "값": [{"이름": "확률", "y": [int(round(v)) for v in by["비"]]}]}],
                       **{**more, "풀이": [*more["풀이"], PILED + (THICK if "깊게" in d else "")]})
        return _ok((fair(by, name, when, kind) if dry and re.search(r"날|언제", question) else many(by, name, when, kind, asked) + (heavy(by, big) if said and kind != "눈" else heavy(d["큰비"].groupby(level=1).max().to_frame() if "큰비" in d else d, True, False) if big else "")) + late, read, [f"내일 {name if said else '서울'} 비 와?"], 그래프=[{"꼴": "막대", "제목": f"{name} 비나 눈이 올 확률", "단위": "%",
                   "x": [f"{x:%m-%d}" for x in by.index], "값": [{"이름": "확률", "y": [int(round(v)) for v in by["비"]]}]}], **more)
    r = by.iloc[0]
    p = r[col]
    text = will(p, f"{when}{part} {name}에", kind)
    if asked:
        text = advice(asked, p, f"{when}{part} {name}") + f" {ga(kind)} 올 확률은 {odds(p)}입니다."
    if asked == "빨래" and p < 40:
        text += drying(data, first, stations, r)
    if window:
        text += between
    elif hour and not clock:
        text += slots(here, True, ahead_, at)
    elif clock:
        text += " 세 시간씩 나누어 예상한 값입니다." if fine else " 여섯 시간씩 나누어 예상한 값입니다."
    elif col == "비" and p >= 30:
        top = r[PARTS].astype(float).sort_values(ascending=False)
        text += f" 하루 가운데 {top.index[0]}에 올 가능성이 가장 높습니다({odds(top.iloc[0])})." if top.iloc[0] - top.iloc[-1] >= 10 else " 하루 가운데 언제든 올 수 있습니다."
    if col == "비" and p >= 40:
        text += f" 온다면 하루에 {amount(r)}쯤 내릴 것으로 봅니다{'(눈은 녹은 물의 양)' if '눈' in kind else ''}."
    text += f" 1cm 넘게 쌓일 확률은 {odds(r['쌓임'])}이고, 쌓인다면 {cm}쯤일 것으로 봅니다." if only_snow and col == "비" and r.get("쌓임", 0) >= 40 and (cm := thick(here)) else ""
    text += heavy(r.to_frame().T, big) if kind != "눈" else ""
    text += " 기온이 높아 온다면 눈이 아니라 비일 것으로 봅니다." if only_snow and kind == "비" else f" 올 만한 때의 기온이 {falling(here, at):.1f}°C쯤이라 눈보다는 비에 가깝습니다." if only_snow and kind == "비나 눈" and warm and p >= 20 else ""
    text += " " + ends(r.to_frame().T)
    chart = {"꼴": "막대", "제목": f"{name} 시간대별 비나 눈이 올 확률", "단위": "%", "x": PARTS, "값": [{"이름": "확률", "y": [int(round(r[k])) for k in PARTS]}]}
    if fine and (hour or clock or window):
        chart = {"꼴": "막대", "제목": f"{name} 세 시간마다 비나 눈이 올 확률", "단위": "%", "x": [_span(i) for i in range(8)], "값": [{"이름": "확률", "y": [int(round(r[k])) for k in THREE]}]}
    return _ok(text, read, asks[:2], 그래프=[chart] if r["비"] >= 20 else [], **more)


PILED = ("눈이 쌓일 확률은 그날 새로 쌓이는 눈이 1cm를 넘을 가능성입니다. 2024~2026년으로 시험했을 때, 하루 뒤에 50% 넘게 말한 곳의 71%에 실제로 쌓였고 "
         "쌓인 곳의 44%를 50% 넘게 말해 두었습니다. 엿새 뒤는 각각 56%와 15%로 떨어집니다.")
THICK = " 쌓인다면 몇 cm일지도 같은 겨울들로 시험했습니다. 쌓일 것으로 말한 곳에서 실제 깊이는 절반이 말한 범위 안에 들었고, 넷에 하나는 더 깊었습니다."
CM = r"얼마나|몇|많이|폭설|대설|펑펑|[2-9]\s*(?:cm|센)|\d\d\s*(?:cm|센)"


def thick(d, stations=None):
    """쌓인다면 몇 cm일지. 「2~6cm」. 그 칸이 없는 날(2027-01-02까지 낸 것)이면 빈 문자열. 여러 곳이면 평균."""
    if "깊게" not in d:
        return ""
    v = (d[d.index.isin(stations, level=1)] if stations else d)[["얕게", "깊게"]].dropna().mean()
    if v.isna().any():
        return ""
    low = max(round(v["얕게"]), 1)
    return f"{low}~{max(round(v['깊게']), low + 1)}cm"


def piled(d, said, when, where, question):
    """눈이 1cm 넘게 새로 쌓일 확률 → (답, 그래프). d는 (날짜, 지점)마다 한 줄. 값이 없으면 None."""
    if "쌓임" in d and "비" in d:
        d = d.assign(쌓임=d["쌓임"].where(~(d["쌓임"] > d["비"]), d["비"]))  # 두 모델이 따로 내어 쌓일 확률이 올 확률보다 높게 나오는 날이 있다
    if "쌓임" not in d or (v := d["쌓임"].dropna()).empty:
        return None
    n = v.index.get_level_values(0).nunique()
    place = {k: v[v.index.isin(x, level=1)] for k, x in said}
    none = [k for k, x in place.items() if x.empty]
    if said and len(none) == len(said):
        return None
    if none:
        got = piled(d, [x for x in said if x[0] not in none], when, None, question)
        return got[0] + f" {' · '.join(none)}에는 쌓인 눈을 재는 곳이 없어 값이 없습니다.", got[1]
    much, known = bool(re.search(CM, question)), "깊게" in d and d["깊게"].notna().any()
    deep = " 몇 cm가 쌓일지는 오늘 자료에 없어 1cm를 넘을지만 답합니다." if much and not where and not known else ""
    far = " 먼 날일수록 잘 맞지 않습니다." if n > 3 else ""
    if len(said) == 1 and not where:
        name, by = said[0][0], place[said[0][0]].groupby(level=0).mean()
        top, p = by.idxmax(), by.max()
        if n == 1:
            text = (f"{when} {name}에 눈이 쌓일 것으로 예상합니다." if p >= 60 else f"{when} {name}에 눈이 쌓일지 안 쌓일지 반반입니다." if p >= 40 else f"{when} {name}에 눈이 쌓일 가능성은 낮습니다." if p >= 20 else f"{when} {name}에 눈이 쌓이지 않을 것으로 예상합니다.")
            r = d[d.index.isin(said[0][1], level=1)].mean()
            text += f" 1cm 넘게 새로 쌓일 확률은 {odds(p)}입니다. 비나 눈이 올 확률은 {odds(r['비'])}이고, " + ends(r.to_frame().T)
            return text + deep + (f" 쌓인다면 {cm}쯤일 것으로 봅니다." if (p >= 40 or much and p >= 5) and (cm := thick(d, said[0][1])) else ""), []
        if p >= 40 and (cm := thick(d.loc[[top]], said[0][1])):
            deep += f" 그날 쌓인다면 {cm}쯤일 것으로 봅니다."
        text = f"{when}에 {name}에 눈이 쌓일 가능성이 가장 높은 날은 {top:%Y-%m-%d}입니다. 1cm 넘게 새로 쌓일 확률은 {odds(p)}입니다." if p >= 20 else f"{when}에 {name}에는 눈이 쌓이지 않을 것으로 예상합니다. 1cm 넘게 새로 쌓일 확률이 가장 높은 {top:%Y-%m-%d}도 {odds(p)}입니다."
        return text + deep + far, [{"꼴": "막대", "제목": f"{name} 눈이 1cm 넘게 새로 쌓일 확률", "단위": "%", "x": [f"{x:%m-%d}" for x in by.index], "값": [{"이름": "확률", "y": [int(round(x)) for x in by]}]}] if p >= 20 else []
    if len(said) > 1:
        by = pd.Series({k: x.groupby(level=0).mean().max() for k, x in place.items()}).sort_values(ascending=False)
        head = "모두 비슷합니다." if by.iloc[0] - by.iloc[-1] < 5 else f"{ga(by.index[0])} {'가장' if len(by) > 2 else '더'} 높습니다."
        return f"{when}에 눈이 1cm 넘게 새로 쌓일 확률은 {head} " + ", ".join(f"{k} {odds(x)}" for k, x in by.items()) + "입니다." + (" 날마다의 확률 가운데 가장 높은 값입니다." if n > 1 else "") + deep + (" 쌓인다면 " + ", ".join(f"{k} {thick(d, dict(said)[k])}" for k in by.index) + "쯤일 것으로 봅니다." if much and known and n == 1 and by.iloc[0] >= 20 else ""), []
    v = place[said[0][0]] if said else v
    by = v.groupby(level=1).max().sort_values(ascending=False)
    if by.iloc[0] < 20:
        return f"{when}에는 눈이 쌓일 만한 곳이 없습니다. 1cm 넘게 새로 쌓일 확률이 가장 높은 {spots.short(by.index[0])}도 {odds(by.iloc[0])}입니다." + far, []
    half = int((by >= 47.5).sum())  # odds()가 50%로 말하는 값부터
    days_ = ""
    if n > 1:
        day = v.groupby(level=0).mean()
        days_ = f" 가장 널리 쌓일 날은 {day.idxmax():%Y-%m-%d}입니다." if day.max() >= 5 else ""
    if much and known and half:  # 쌓일 만한 곳 가운데 깊이 쌓일 곳
        at = [v[v.index.get_level_values(1) == k].idxmax() for k in by.index[:half]]  # 그곳의 확률이 가장 높은 날
        top = d.loc[at, "깊게"].sort_values(ascending=False).index[:3]
        deep += " 이 가운데 쌓인다면 가장 깊을 것으로 보는 곳은 " + ", ".join(f"{spots.short(k[1])}({thick(d.loc[[k]])})" for k in top) + "입니다."
    city = "" if where or said else " 주요 도시는 " + ", ".join(f"{k} {odds(by[k])}" for k in spots.CITIES if k in by.index) + "입니다."
    return (f"{when}에 눈이 쌓일 확률이 가장 높은 곳은 {spots.short(by.index[0])}({odds(by.iloc[0])})입니다. 그다음은 " + ", ".join(f"{spots.short(k)}({odds(x)})" for k, x in by.iloc[1:5].items())
            + f" 순입니다. 1cm 넘게 새로 쌓일 확률이고, 쌓인 눈을 재는 {len(by)}곳 가운데 " + (f"{half}곳이 50% 이상입니다." if half else "50% 이상인 곳은 없습니다.") + days_ + city + deep + far), []


def heavy(d, asked, one=True):
    """하루 30mm가 넘게 올 확률 한 문장. d는 곳마다(one이면 날마다) 한 줄. 다른 예보를 섞지 못한 날에는 이 값이 없다."""
    if "큰비" not in d or d["큰비"].isna().all():
        return " 하루 30mm가 넘는 큰비가 올 확률은 오늘 자료에 없습니다." if asked else ""
    v = d["큰비"].sort_values(ascending=False)
    if v.iloc[0] < (10 if asked else 20):
        return f" 하루 30mm가 넘는 큰비가 올 가능성은 {'' if one else '어디나 '}낮습니다({'가장 높은 곳도 ' if not one and v.iloc[0] >= 5 else ''}{odds(v.iloc[0])})." if asked else ""
    if one:
        return f" 하루 30mm가 넘는 큰비가 올 확률은 {f'{v.index[0]:%Y-%m-%d}이 가장 높고, ' if len(v) > 1 else ''}{odds(v.iloc[0])}입니다."
    return " 하루 30mm가 넘는 큰비가 올 확률이 높은 곳은 " + ", ".join(f"{spots.short(k)}({odds(x)})" for k, x in v[v >= 10].iloc[:3].items()) + "입니다."


def amount(r):
    low, high = r["적게"], r["많게"]
    fmt = lambda v: f"{v:.0f}" if v >= 10 else f"{v:.1f}".removesuffix(".0")  # noqa: E731
    return f"{fmt(low)}~{fmt(high)}mm"


def advice(asked, p, name):
    p = 5 * round(p / 5)  # 바로 뒤에 적는 확률과 같은 값으로 가른다. 「40%」라고 적고 세차를 해도 된다고 하지 않게
    if asked == "우산":
        name = spots.un(name)
        return f"{name} 우산을 챙기는 것이 좋습니다." if p >= 50 else f"{name} 혹시 모르니 작은 우산을 챙기세요." if p >= 25 else f"{name} 우산이 없어도 될 것 같습니다."
    name = spots.un(name)
    if asked == "세차":
        return f"{name} 세차를 미루는 것이 좋습니다." if p >= 40 else f"{name} 세차를 해도 되지만 하늘을 살피세요." if p >= 20 else f"{name} 세차를 해도 될 것 같습니다."
    return f"{name} 빨래를 밖에 말리지 않는 것이 좋습니다." if p >= 40 else f"{name} 빨래를 밖에 말려도 되지만 하늘을 살피세요." if p >= 20 else f"{name} 빨래를 밖에 말려도 될 것 같습니다."


def drying(data, day, stations, r):
    """비가 오지 않을 날 빨래가 얼마나 잘 마를지 한 문장. 그날의 평균 기온과 습도로 공기가 물기를 더 머금을 수 있는 양(kPa)을 셈해 가른다. 0.3과 0.8은 이 프로그램이 정한 선이다."""
    from . import wind
    d = data.live.get(wind.SHEET) if data.live is not None and stations else None
    if not d or str(day) not in (d.get("날") or []):
        return ""
    got = {k: wind._mean(wind._values(d, "예상", k, [str(day)], {s: i for i, s in enumerate(d["지점"])}).get(str(day), {}), stations) for k in ("습도", "최대 바람")}
    if None in got.values():
        return ""
    t = (r["최저"] + r["최고"]) / 2
    room = .611 * math.exp(17.27 * t / (t + 237.3)) * (1 - got["습도"] / 100)
    how = "낮에도 영하라 빨래가 얼 수 있고 더디게 마릅니다" if r["최고"] <= 0 else "더디게 마를 것 같습니다" if room < .3 else "잘 마를 것 같습니다" if room > .8 else "보통으로 마를 것 같습니다"
    return f" 평균 습도는 {got['습도']:.0f}%, 가장 센 바람은 {got['최대 바람']:.0f}m/s로 예상해, {how}." + (" 바람이 세니 날아가지 않게 집어 두세요." if got["최대 바람"] >= 9 else "")


HOUR = r"몇\s*시\S*|언제\S*|그[쳐칠]\S*|그치(?:나|니|는|냐)\S*|(?<=[가-힣]\s)멈[춰출]\S*"


def _clock(q):
    """질문에 적힌 시각 하나(「오후 3시에」). 둘이 넘거나 「몇 시」면 None."""
    from .hours import OCLOCK
    got = list(re.finditer(rf"{OCLOCK}(?:에는|에|엔|까지|부터)?", q))
    return got[0] if len(got) == 1 and clock_of(got[0]) is not None else None


def _window(q, over=False):
    """「3시부터 6시까지」 「오후 2~5시」 → (첫 시각, 끝 시각, 찾은 것). 없거나 거꾸로면 None. over면 끝 시각이 이튿날 것이다(이튿날 6시는 30)."""
    from .hours import OCLOCK, clock
    last = OCLOCK.replace("(?P<때>", "(?P<때2>").replace("(?P<시>", "(?P<시2>").replace(r"(?<![가-힣\d])", "")
    m = re.search(rf"{OCLOCK.replace('시(?!간)', '(?:시(?!간))?')}\s*(?:부터|에서|~|∼|-)\s*{last}(?:\s*까지)?(?:\s*(?:사이|동안))?(?:에는|에|엔)?", q)
    if not m or (a := clock(m)) is None:
        return None
    b = clock({"때": m["때2"], "시": m["시2"]})
    if over and b is not None:
        return a, b + 24, m
    b = None if b is None else 24 if b == 0 else b + 12 if b <= a and b + 12 <= 24 else 24 if b <= a and a >= 18 else b  # 자정을 넘기면 그날까지만
    return (a, b, m) if b and b > a else None


def clock_of(m):
    from .hours import of_day
    return of_day(m)


def _fine(d):
    return THREE[0] in d and bool(d[THREE].notna().all(axis=None))


def _span(i, j=None):
    """세 시간 칸 i(부터 j까지)의 이름."""
    return f"{3 * i}~{3 * (i if j is None else j) + 3}시"


def slots(d, one, ahead_=0, at="비"):
    """「몇 시에 와?」 「언제 그쳐?」에 붙이는 말. d는 하루의 지점마다 한 줄, one은 한 곳을 물었는지, at은 오전 · 오후처럼 때를 좁혀 물었을 때 그때."""
    if _fine(d):
        on = range(8) if at == "비" else range(2 * PARTS.index(at), 2 * PARTS.index(at) + 2)
        if not one:
            n = {i: int((d[THREE[i]] >= 50).sum()) for i in on}
            top = max(n, key=n.get)
            return f" 세 시간씩 나누어 보면 {_span(top)}에 확률이 절반을 넘는 곳이 가장 많습니다({n[top]}곳)." if n[top] else " 세 시간씩 나누어 보면 어느 때에도 확률이 절반을 넘는 곳이 없습니다."
        p = {i: d[THREE[i]].mean() for i in on}
        top = max(p, key=p.get)
        high = f"{_span(top)}({odds(p[top])})"
        if p[top] < 5:
            return " 세 시간씩 나누어 보아도 모든 때가 5% 아래입니다."
        if p[top] < 20:
            return f" 세 시간씩 나누어 보면 가장 높은 때도 {high}입니다."
        runs = []
        for i in on:
            if p[i] >= 50:
                runs = [*runs[:-1], (runs[-1][0], i)] if runs and runs[-1][1] == i - 1 else [*runs, (i, i)]
        if not runs:
            return f" 세 시간씩 나누어 보면 확률이 절반을 넘는 때는 없고, 가장 높은 때는 {high}입니다."
        stop = f" {3 * runs[-1][1] + 3}시가 지나면 절반 아래로 내려갑니다." if runs[-1][1] < 7 and at == "비" else ""
        return (f" 확률이 절반을 넘는 때는 {', '.join(_span(*r) for r in runs)}이고, 가장 높은 때는 {high}입니다.{stop}"
                f" 지난 예보로 시험했을 때, 이렇게 절반이 넘는다고 한 때의 {HIT[min(ahead_, 6)]}%에 실제로 비나 눈이 왔습니다.")
    tail = " 여섯 시간씩 나누어 예상하므로 몇 시인지까지는 말하지 못합니다."
    if one:
        return " 때마다의 확률은 " + ", ".join(f"{k} {odds(d[k].mean())}" for k in PARTS) + "입니다." + tail
    n = {k: int((d[k] >= 50).sum()) for k in PARTS}
    top = max(n, key=n.get)
    return (f" 확률이 절반을 넘는 곳은 {top}에 가장 많습니다(" + ", ".join(f"{k} {v}곳" for k, v in n.items()) + ")." if n[top] else " 어느 때에도 확률이 절반을 넘는 곳이 없습니다.") + tail


def nation(d, said, when, col, kind, asked, where, dry=False):
    """하루의 여러 곳. d는 지점마다 한 줄."""
    if len(said) > 1:
        v = pd.Series({k: d.loc[d.index.isin(s), col].mean() for k, s in said}).sort_values(ascending=False)
        head = f"{when}에 {ga(kind)} 올 확률은 " + ("모두 비슷합니다." if v.iloc[0] - v.iloc[-1] < 5 else f"{ga(v.index[0])} {'가장' if len(v) > 2 else '더'} 높습니다.")
        return head + " " + ", ".join(f"{k} {odds(x)}" for k, x in v.items()) + "입니다."
    v = d.loc[d.index.isin(said[0][1])] if said else d
    v = v[col].sort_values(ascending=False)
    wet = int((v >= 50).sum())
    cities = d[col].reindex([c for c in spots.CITIES if c in d.index])
    if where and dry:
        v = v[::-1]
        place = f" {said[0][0]}에서" if said else "에"
        if v.iloc[-1] - v.iloc[0] < 5:
            return f"{when}{place} {ga(kind)} 올 확률은 어디나 비슷합니다. " + ", ".join(f"{spots.short(k)} {odds(x)}" for k, x in v.iloc[:7].items()) + "입니다."
        return (f"{when}{place} {ga(kind)} 올 확률이 가장 낮은 곳은 {spots.short(v.index[0])}({odds(v.iloc[0])})입니다. 그다음은 "
                + ", ".join(f"{spots.short(k)}({odds(x)})" for k, x in v.iloc[1:5].items()) + f" 순입니다. 확률이 가장 높은 곳은 {spots.short(v.index[-1])}({odds(v.iloc[-1])})입니다. 기상청 지점 {len(v)}곳을 비교했습니다.")
    if where:
        if v.iloc[0] < 20:
            return f"{when}에는 {ga(kind)} 올 만한 곳이 없습니다. 확률이 가장 높은 {spots.short(v.index[0])}도 {odds(v.iloc[0])}입니다."
        return (f"{when}에 {ga(kind)} 올 확률이 가장 높은 곳은 {spots.short(v.index[0])}({odds(v.iloc[0])})입니다. 그다음은 "
                + ", ".join(f"{spots.short(k)}({odds(x)})" for k, x in v.iloc[1:5].items()) + f" 순입니다. 기상청 지점 {len(v)}곳 가운데 {wet}곳에서 확률이 절반을 넘습니다.")
    share = wet / len(v)
    head = (f"{when} 전국 대부분 지역에 {ga(kind)} 올 것으로 예상합니다." if share >= .7 else f"{when} 전국 곳곳에 {ga(kind)} 올 것으로 예상합니다." if share >= .3 else
            f"{when} 일부 지역에만 {ga(kind)} 올 것으로 예상합니다." if wet else f"{when} 전국 대부분 지역에 {ga(kind)} 오지 않을 것으로 예상합니다.")
    head = head.replace(" 전국", "에는 전국", 1) if "전국" in head else head.replace(" 일부", "에는 일부", 1)
    if asked:
        head += {"우산": " 우산은 가실 곳의 확률을 보고 챙기세요.", "빨래": " 빨래는 사는 곳의 확률을 보고 정하세요.", "세차": " 세차는 사는 곳의 확률을 보고 정하세요."}[asked]
    few = f" 기상청 지점 {len(v)}곳 가운데 {wet}곳에서 확률이 절반을 넘습니다." if wet else ""
    same = {odds(x) for x in cities}
    city = f"주요 도시 {len(cities)}곳의 확률은 모두 {same.pop()}입니다." if len(cities) > 2 and len(same) == 1 else "확률은 " + ", ".join(f"{k} {odds(x)}" for k, x in cities.items()) + "입니다."
    return f"{head}{few} {city} 다른 곳은 「내일 춘천 비 와?」처럼 지역을 넣어 물어보세요."


def fair(by, name, when, kind):
    """「비 안 오는 날」. 확률이 20%보다 낮은 날과, 그 가운데 가장 따뜻한 날."""
    dry = by[by["비"] < 20]
    say = lambda t: ", ".join(f"{x:%Y-%m-%d}({odds(v)})" for x, v in t["비"].items())  # noqa: E731
    place = "" if name == "전국" else f" {name}에"
    if len(dry):
        head = f"{when}에{place} {ga(kind)} 오지 않을 것으로 예상하는 날은 {say(dry)}입니다."
        head += f" 그 가운데 낮에 가장 따뜻한 날은 {dry['최고'].idxmax():%Y-%m-%d}로, 최고기온이 {dry['최고'].max():.1f}°C쯤입니다." if len(dry) > 1 else ""
    else:
        low = by["비"].idxmin()
        head = f"{when}에{place} {ga(kind)} 올 확률이 가장 낮은 날은 {low:%Y-%m-%d}({odds(by.at[low, '비'])})입니다. 비 걱정이 없는 날은 보이지 않습니다."
    head += " 전국 지점을 평균한 값이라, 사는 곳을 함께 적으면 그곳의 예상으로 답합니다." if name == "전국" else ""
    return head + (" 먼 날일수록 잘 맞지 않습니다." if len(by) > 3 else "")


def many(by, name, when, kind, asked):
    """여러 날. by는 날짜마다 한 줄."""
    wet, half = by[by["비"] >= 60], by[(by["비"] >= 40) & (by["비"] < 60)]  # 하루를 물었을 때(will)와 같은 갈래
    say = lambda t: ", ".join(f"{x:%Y-%m-%d}({odds(v)})" for x, v in t["비"].items())  # noqa: E731
    top = by["비"].idxmax()
    if name == "전국":
        head = f"{when}에 비나 눈이 가장 널리 올 날은 {top:%Y-%m-%d}입니다. 전국 지점의 확률을 평균하면 {odds(by.at[top, '비'])}입니다."
    elif len(wet):
        head = f"{name}에 {ga(kind)} 올 것으로 예상하는 날은 {say(wet)}입니다. {when}의 예상을 살펴봤습니다." + (f" {say(half)}은 반반쯤입니다." if len(half) else "")
    elif len(half):
        head = f"{when}에 {name}에 {ga(kind)} 올 가능성이 반반쯤인 날은 {say(half)}입니다." + (" 나머지 날은 그보다 낮습니다." if len(half) < len(by) else "")
    else:
        head = f"{when}에 {name}에는 {ga(kind)} 올 것으로 예상하는 날이 없습니다. 확률이 가장 높은 날은 {top:%Y-%m-%d}({odds(by.at[top, '비'])})입니다."
    if asked == "우산" and name != "전국":
        head = (f"{when} {name}에서는 우산이 필요한 날이 있을 것 같습니다. " if len(wet) or len(half) else f"{when} {name}에서는 우산이 없어도 될 것 같습니다. ") + head
    return head + (" 먼 날일수록 잘 맞지 않습니다." if len(by) > 3 else "")
