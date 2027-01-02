"""「서울 어제 비 왔어?」 「제일 추운 곳은 어디야?」처럼 곳을 말한 지난 날씨. 기상청 지점 97곳의 하루 값으로 답한다.

도 이름은 그 도의 지점들을 평균한다. 화면은 최근 45일치만 처음에 받고(data.SPOT_DAYS), 그보다 앞을 물으면 그 해의 파일을 더 받는다(during).
"""

import re
from datetime import date, timedelta

import pandas as pd

from . import words
from .easy import PLACE_ASKS

CREDIT = {"메모": ["출처: 기상청 종관기상관측(ASOS)"]}
DO = {  # 도 → 지점. 특별시 · 광역시는 이름이 같은 지점 하나를 쓴다
    "서울 근교": "인천 강화 파주 동두천 양평 이천 수원", "수도권": "서울 인천 강화 동두천 파주 수원 양평 이천", "경기": "동두천 파주 수원 양평 이천",
    "강원": "속초 북춘천 철원 대관령 춘천 북강릉 강릉 동해 원주 영월 인제 홍천 태백 정선군",
    "충북": "충주 청주 추풍령 제천 보은 서청주", "충남": "서산 홍성 천안 보령 부여 금산",
    "전북": "군산 전주 고창 부안 임실 정읍 남원 장수 고창군 순창군",
    "전남": "목포 여수 흑산도 완도 순천 영광군 보성군 강진군 장흥 해남 고흥 광양시 진도군",
    "경북": "울릉도 울진 안동 상주 포항 봉화 영주 문경 청송군 영덕 의성 구미 영천 경주시",
    "경남": "창원 통영 진주 김해시 북창원 양산시 의령군 함양군 거창 합천 밀양 산청 거제 남해", "제주도": "제주 고산 성산 서귀포"}
LONG = {"충청북도": "충북", "충청남도": "충남", "전라북도": "전북", "전북특별자치도": "전북", "전라남도": "전남", "경상북도": "경북", "경상남도": "경남",
        "경기도": "경기", "강원도": "강원", "강원특별자치도": "강원", "제주특별자치도": "제주도"}
AFTER = r"(?=\s|$|[?.!,]|[은는이가의에도랑과와로]|으로|하고|보다|중|날씨|기온|비\s|눈\s)"
WHERE = r"(?:어느|어떤|무슨)?\s*(?:곳|지역|도시|지방|고장|동네|(?<![가-힣])데)(?:[은는이가의]|에서|에)?(?=\s|$|[?.!])|어디(?:가|에서|에|야|예요|였어|였지|인가요|지|일까|냐|인지)?(?=\s|$|[?.!])"
ALONE = r"(?<![가-힣])(?:비|눈)[가이은는]?(?=\s)"  # 「전주랑 군산 비 어디가 더 왔어?」
COLD, HOT = r"추[워운웠울]|춥|최저|낮", r"더[워운웠울]|덥|따뜻|따듯|최고|높"


CITIES = ["서울", "인천", "대전", "대구", "광주", "울산", "부산", "제주"]  # 「지역별」을 물으면 보여 줄 곳


def too_small(rest):
    """관측 지점보다 좁은 곳(구 · 동 · 읍 · 면 · 리)의 이름. 없으면 빈 말."""
    return next((x for x in rest.split() if re.fullmatch(r"[가-힣]{1,4}[구동읍면리]", x)), "")


def no_small(small, ask):
    return f"「{small}」 날씨는 따로 없습니다. 기상청 관측 지점이 있는 시와 군까지만 답할 수 있습니다. 예: 「{ask}」"


def during(data, a, b):
    """a~b가 든 지점별 하루 날씨. 화면이 아직 안 받은 해가 있으면 live.Missing을 내어 받게 한다."""
    if data.live is None or not data.spot_years or not len(data.spots):
        return data.spots
    from .data import unpack_spots
    first = data.spots.index.get_level_values(0).min()
    years = [y for y in data.spot_years if a.year <= y <= b.year and (a if y == a.year else date(y, 1, 1)) < first.date()]
    if hasattr(data.live, "want"):
        data.live.want([f"ask/spots_{y}.json" for y in years])
    old = [t for y in years if (d := data.live.get(f"ask/spots_{y}.json")) for t in [unpack_spots(d)] for t in [t[t.index.get_level_values(0) < first]] if len(t)]
    return pd.concat([*old, data.spots]) if old else data.spots


def short(name):
    return name[:-1] if len(name) > 2 and name[-1] in "시군" else name


def once(v):
    """순위에서 같은 이름을 한 번만 둔다. 고창에는 기상청 지점이 둘(고창 · 고창군) 있어 「고창, 고창」으로 나왔다."""
    return v[~v.index.map(short).duplicated()]


def names(data):
    if len(data.spots_ahead):
        return list(data.spots_ahead.columns)
    return list(data.spots.index.get_level_values(1).unique()) if len(data.spots) else ["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "제주"]


def find(question, names):
    """질문이 말한 곳 [(부르는 이름, 지점들), …]과 그 이름들을 뺀 질문."""
    question = re.sub(r"(?:지역|도시|시도|지방)\s*별(?:로|의)?", " " + " ".join(n for n in CITIES if n in names) + " ", question)
    known = {short(n): [n] for n in reversed(names)}
    known |= {k: [n for n in v.split() if n in names] for k, v in DO.items()} | {k: [n for n in DO[v].split() if n in names] for k, v in LONG.items()}
    pat = rf"(?<![가-힣])({'|'.join(sorted(known, key=len, reverse=True))})(?:특별자치시|특별시|광역시|시|군|도)?(?:\s*(?:지역|쪽))?{AFTER}"
    out = []
    for m in re.finditer(pat, question):
        if known[m[1]] and m[1] not in [k for k, _ in out]:
            out.append((m[1], known[m[1]]))
    return out, re.sub(pat + r"(?:이랑|랑|과|와|하고|에서는|에서|에는|에|은|는|이|가|의|도|보다|으로|로)?(?=\s|$|[?.!,]|날씨|기온)", " ", question)


def label(name, stations):
    return name + (f"({len(stations)}개 지점 평균)" if len(stations) > 1 else "")


def un(word):
    return word + ("은" if (ord(word[-1]) - 0xAC00) % 28 else "는")


def compare_ahead(question, t, said, today, end=""):
    """앞날에 어디가 더 추울지. t는 물은 날들의 지점별 기온 예상(data.spots_ahead, end가 「최저」나 「최고」면 data.sky의 그 칸)."""
    from .talk import _ok
    if t.empty:
        return {"됨": False, "답": "그날의 지역별 예상 기온은 없습니다. 엿새 뒤까지만 답할 수 있습니다. 예: 「내일 제일 추운 곳은 어디야?」"}
    when = f"{t.index[0]:%Y-%m-%d}" + (f"~{t.index[-1]:%Y-%m-%d}" if len(t) > 1 else "")
    kind = (end or "평균") + "기온"
    cold = re.search(COLD, question) or not re.search(HOT, question)
    lead, word = (f"{kind}이 ", "낮을" if cold else "높을") if end else ("", "추울" if cold else "더울" if t.mean(axis=1).mean() >= 20 else "따뜻할")
    if len(said) > 1:
        v = pd.Series({k: t[s].mean(axis=1).mean() for k, s in said}).sort_values(ascending=bool(cold))
        head = (f"{when}에는 {', '.join(v.index)}의 기온이 비슷할 것으로 예상합니다." if abs(v.iloc[0] - v.iloc[-1]) < .5 else
                f"{when}에는 {v.index[0]}{'이' if (ord(v.index[0][-1]) - 0xAC00) % 28 else '가'} {lead}{'가장' if len(v) > 2 else '더'} {word} 것으로 예상합니다.")
        text = f"{head} 예상 {kind}은 " + ", ".join(f"{k} {x:.1f}°C" for k, x in v.items()) + "입니다."
        text += f" 차이는 {abs(round(v.iloc[0], 1) - round(v.iloc[-1], 1)):.1f}°C입니다." if len(v) == 2 else ""
    else:
        v = t[said[0][1] if said else list(t.columns)].mean().sort_values(ascending=bool(cold))
        many, v = len(v), once(v)
        text = (f"{when}{f' {said[0][0]}에서' if said else '에'} {lead}가장 {word} 곳은 {short(v.index[0])}({v.iloc[0]:.1f}°C){'로' if (ord(short(v.index[0])[-1]) - 0xAC00) % 28 in (0, 8) else '으로'} 예상합니다. 그다음은 "
                + ", ".join(f"{short(k)}({x:.1f}°C)" for k, x in v.iloc[1:5].items()) + f" 순입니다. 기상청 지점 {many}곳의 하루 {kind} 예상을 비교했습니다.")
    top = v.iloc[:10]
    return _ok(text, f"지역 기온 예상 {when}", ["내일 추워?", PLACE_ASKS[1]], 그래프=[{"꼴": "막대", "제목": f"{kind} 예상", "단위": "°C", "x": [short(k) for k in top.index],
               "값": [{"이름": "예상", "y": [round(float(x), 1) for x in top]}]}], 메모=["출처: 유럽중기예보센터 예보(ECMWF, CC BY 4.0, AI 날씨 모델 AIFS 포함)와 미국 해양대기청 예보(GFS · GEFS)를 섞고 기상청 관측에 맞춰 고친 값"])


def value(d, col):
    """며칠과 몇 곳의 값 하나. 비는 더하고 나머지는 평균한다."""
    by_day = d[col].groupby(level=0).mean()
    return by_day.sum(min_count=1) if col == "강수" else by_day.mean()


def mm(v):
    return f"{v:,.0f}mm" if v >= 100 else f"{v:.1f}mm"


def rained(d):
    """비 · 눈 한 문장."""
    days, spots = d.index.get_level_values(0).nunique(), d.index.get_level_values(1).nunique()
    wet = d[d["강수"] > 0]
    deep = d["눈"].max() if d.index.get_level_values(0).min().date() >= SNOW_FROM else 0  # 자료가 있는 며칠만 보고 한 해의 눈을 말하지 않는다
    where = f" {short(d['눈'].idxmax()[1])}에" if deep > 0 and spots > 1 else ""
    snow = f"{where}는 눈이 {deep:.1f}cm까지 쌓여 있었습니다." if where else f" 눈은 {deep:.1f}cm까지 쌓여 있었습니다." if deep > 0 else ""
    if wet.empty:
        return "비나 눈은 오지 않았습니다." + snow
    if days > 1:
        most = d["강수"].groupby(level=0).mean()
        snow = f" 가장 많이 온 날은 {most.idxmax():%Y-%m-%d}({most.max():.1f}mm)입니다." + snow
        n = wet.index.get_level_values(0).nunique()
        return f"비나 눈이 온 날은 {days}일 가운데 {n}일이고, 모두 합쳐 {mm(value(d, '강수'))} 왔습니다." + snow
    if spots > 1:
        return f"{spots}개 지점 가운데 {wet.index.get_level_values(1).nunique()}곳에 비나 눈이 왔고, 평균 {value(d, '강수'):.1f}mm입니다." + snow
    return f"비나 눈이 {value(d, '강수'):.1f}mm 왔습니다." + snow


def warm(v):
    """한겨울의 가장 높은 기온을 「더웠다」고 하지 않는다."""
    return "더웠던" if v >= 20 else "따뜻했던"


def cool(v):
    """한여름의 가장 낮은 기온을 「추웠다」고 하지 않는다."""
    return "선선했던" if v >= 15 else "추웠던"


def temps(d, name, when, ask=""):
    """ask는 질문. 며칠을 묻되 가장 추웠던(더웠던) 날을 물었으면 그날부터 말한다."""
    end = next((k for k in ("최저", "최고") if k in ask), "")
    days = d[end or "기온"].groupby(level=0).mean()
    if len(days) > 1 and re.search(words.MOST, ask) and re.search(rf"{COLD}|{HOT}", ask):
        cold = end == "최저" or not end and re.search(COLD, ask)
        at = days.idxmin() if cold else days.idxmax()
        what = f"{end}기온이 가장 {'낮았던' if cold else '높았던'}" if end else f"가장 {cool(days.min()) if cold else warm(days.max())}"
        line = d["최저" if cold else "최고"].groupby(level=0).mean() if not end else None
        edge = None if line is None or line.isna().all() else line.idxmin() if cold else line.idxmax()
        more = "" if edge is None else f"기온이 가장 {'낮게 내려간' if cold else '높이 올라간'} {'것도 그날로' if edge == at else f'날은 {edge:%Y-%m-%d}로'}, {line[edge]:.1f}°C였습니다. "
        return (f"{when} {name}에서 {what} 날은 {at:%Y-%m-%d}({days[at]:.1f}°C)입니다. " + ("" if end else f"하루 평균기온으로 비교했습니다. {more}")
                + f"이 기간의 평균기온은 {d['기온'].groupby(level=0).mean().mean():.1f}°C였습니다.")
    days = d["기온"].groupby(level=0).mean()
    if len(days) == 1:
        return f"{when} {name} 평균기온은 {value(d, '기온'):.1f}°C, 최저 {value(d, '최저'):.1f}°C, 최고 {value(d, '최고'):.1f}°C였습니다."
    return (f"{when} {name} 평균기온은 {days.mean():.1f}°C였습니다. 가장 {cool(days.min())} 날은 {days.idxmin():%Y-%m-%d}({days.min():.1f}°C), "
            f"가장 {warm(days.max())} 날은 {days.idxmax():%Y-%m-%d}({days.max():.1f}°C)입니다.")


SNOW_FROM = date(2026, 11, 1)  # 매일 수집을 시작한 때. 그 전의 시간자료에는 쌓인 눈을 받지 않았다
NO_SNOW = "그때 눈이 얼마나 쌓였는지는 자료가 없습니다. 비와 눈을 합친 양은 답할 수 있습니다."


def rank(question, d, when, wet):
    """어느 곳이 가장 추웠나 · 더웠나 · 비가 많이 왔나."""
    snow = wet and re.search(r"눈|적설", question) and not re.search(r"(?<![가-힣])비|강수|강우", question)
    cold = not wet and (re.search(COLD, question) or not re.search(HOT, question))
    turned = not wet and re.search(r"최저\s*기온\S*\s*(?:제일|가장|젤)?\s*(?P<높>높)|최고\s*기온\S*\s*(?:제일|가장|젤)?\s*낮", question)  # 「최저기온이 가장 높았던 곳」은 밤에도 더운 곳이다
    cold = not turned["높"] if turned else cold
    col = "눈" if snow else "강수" if wet else "최저" if "최저" in question else "최고" if "최고" in question else "기온"
    g = d[col].groupby(level=1)
    if snow and d["눈"].isna().all() and d.index.get_level_values(0).max().date() < SNOW_FROM:
        return NO_SNOW, None
    v = (g.max() if snow else g.sum() if wet else g.mean()).dropna().sort_values(ascending=bool(cold))
    unit = "cm" if snow else "mm" if wet else "°C"
    days = d.index.get_level_values(0).nunique()
    if not wet and not turned and days > 1 and len(v) and re.search(r"최[고저]\s*기온|기온\S*\s*(?:제일|가장|젤)\s*(?:높|낮)|날\S*\s*어디|몇\s*도까지", question) and not re.search(r"평균", question):  # 「작년에 제일 더운 날 어디였어」는 한 해의 평균이 아니라 가장 높이 올라간 하루를 묻는다
        x = d["최저" if cold else "최고"].dropna()
        by = (x.groupby(level=1).min() if cold else x.groupby(level=1).max()).sort_values(ascending=bool(cold))
        on = {k: x.xs(k, level=1).idxmin() if cold else x.xs(k, level=1).idxmax() for k in by.index[:12]}
        many, by = len(by), once(by)
        one = d.index.get_level_values(0)
        one = one.min().year == one.max().year
        say = lambda k: f"{short(k)}({f'{on[k].month}월 {on[k].day}일' if one else f'{on[k]:%Y-%m-%d}'} {by[k]:.1f}°C)"  # noqa: E731
        text = (f"{when} 기온이 가장 {'낮게 내려간' if cold else '높이 올라간'} 곳은 {short(by.index[0])}입니다. {on[by.index[0]]:%Y-%m-%d}에 {by.iloc[0]:.1f}°C까지 {'내려갔' if cold else '올랐'}습니다. "
                + (f"그다음은 {', '.join(say(k) for k in by.index[1:4])} 순입니다. " if len(by) > 3 else "") + f"기상청 지점 {many}곳의 하루 {'최저' if cold else '최고'}기온을 비교했습니다."
                + (f" 평균기온으로 가장 {cool(v.iloc[0]) if cold else warm(v.iloc[0])} 곳은 {short(v.index[0])}({v.iloc[0]:.1f}°C)입니다." if col == "기온" else ""))
        return text, {"꼴": "막대", "제목": f"가장 {'낮았던' if cold else '높았던'} 기온", "단위": "°C", "x": [short(k) for k in by.index[:10]], "값": [{"이름": "지점", "y": [round(float(y), 1) for y in by.iloc[:10]]}]}
    if v.empty or wet and v.iloc[0] <= 0:
        return f"{when}는 {'눈이 쌓인' if snow else '비나 눈이 온'} 곳이 없었습니다.", None
    what = "눈이 가장 깊이 쌓인" if snow else "비나 눈이 가장 많이 온" if wet else f"{'하루 ' + col + '기온으로 ' if col != '기온' else '평균기온으로 ' if d.index.get_level_values(0).nunique() > 31 else ''}가장 {'추웠던' if cold else warm(v.iloc[0])}"
    many, v = len(v), once(v)
    text = (f"{when} {what} 곳은 {short(v.index[0])}({v.iloc[0]:.1f}{unit})입니다. 그다음은 "
            + ", ".join(f"{short(k)}({x:.1f}{unit})" for k, x in v.iloc[1:5].items() if not wet or x > 0) + " 순입니다. "
            + (f"눈이 쌓여 있던 지점은 모두 {many}곳입니다." if snow else f"기상청 지점 {many}곳을 비교했습니다.")).replace(" 그다음은  순입니다.", "")
    top = v[v > 0].iloc[:10] if wet else v.iloc[:10]
    return text, {"꼴": "막대", "제목": what.replace("가장 ", "") + " 곳", "단위": unit, "x": [short(k) for k in top.index], "값": [{"이름": "지점", "y": [round(float(x), 1) for x in top]}]}


def against(q, q_asked, ps, place, data, today, last, wet):
    """한 곳의 두 때를 견준다. 비를 물었으면 비와 눈의 양을, 아니면 기온을."""
    from .talk import ONLY_SNOW, colder, snow_only, wetter
    years = [d.year for p in ps for d in p] or [last.year]
    a = min(years) - (len(ps) < 2 and min(years) >= today.year)  # 지난 해를 말했으면 올해와, 올해를 말했으면 지난해와 견준다
    if len(ps) < 2:
        a = min(a, (last - timedelta(days=13)).year - 1)  # 때를 말하지 않으면 최근 두 주를 한 해 전과 견준다. 1월에는 그 한 해 전이 재작년 12월이다
    t = during(data, date(a, 1, 1), last if len(ps) < 2 else max(d for p in ps for d in p))
    w = t[t.index.isin(place[1], level=1)].groupby(level=0).mean()
    if wet:
        return wetter(q, ps, w, today, label(*place), ONLY_SNOW if snow_only(q_asked) else "")
    return colder(q, ps, w, today, label(*place))


def swing(question, data, today):
    """지난 일교차(하루 최고기온에서 최저기온을 뺀 것). 곳을 말하면 그곳, 아니면 전국 지점의 평균."""
    from .planner import _periods, cannot
    from .talk import OTHER, PAIR, _ok, latest
    if "일교차" not in question or re.search(f"{OTHER}|{PAIR}", question):
        return None
    names = list(data.spots.index.get_level_values(1).unique()) if len(data.spots) else []
    said, rest = find(question, names) if names else ([], question)
    where = names and re.search(WHERE, rest) and re.search(words.MOST, rest)
    local = said or where
    if len(said) > 1 or not local and not {"최저", "최고"} <= set(data.weather):
        return None
    w = data.spots if local else data.weather.dropna(subset=["최저", "최고"])
    days = w.index.get_level_values(0)
    if not len(days):
        return None
    first, last = date(min(data.spot_years), 1, 1) if local and data.spot_years else days.min().date(), days.max().date()
    hours = pd.Series(0.0, index=pd.date_range(first, last))
    q = words.plain("날씨 " + re.sub(rf"일교차\S*|{WHERE}|났\S*|나는|심[한했]\S*|벌어\S*|어땠\S*", " ", rest), today, hours, hours)
    try:
        ps = _periods(q, today, last)
    except ValueError:
        return None
    if cannot(q) or len(ps) > 1:
        return None
    a, b = ps[0] if ps else (first, last) if re.search(words.MOST, rest) and not where else (last, last)
    a, b, lead = latest(a, b, last, today)
    b = min(b, last) if a <= last else b
    d = during(data, a, b) if local else w
    at = d.index.get_level_values(0)
    d = d[(at >= pd.Timestamp(a)) & (at <= pd.Timestamp(b))].dropna(subset=["최저", "최고"])
    d = d[d.index.isin(said[0][1], level=1)] if said else d
    if d.empty:
        return {"됨": False, "답": f"그때의 최저 · 최고기온 자료는 없습니다. {first}부터 {last}까지 있습니다."}
    n = d.index.get_level_values(0).nunique()
    when, small = f"{a}~{b}" if a != b else f"{a}", re.search(r"작[은았]|적[은었]|낮", rest)
    few = f" 이 기간 {(b - a).days + 1}일 가운데 자료가 있는 {n}일로 계산했습니다." if n < (b - a).days + 1 else ""
    if where:
        v = (d["최고"] - d["최저"]).groupby(level=1).mean().sort_values(ascending=bool(small))
        text = (f"{when}{' ' + said[0][0] + '에서' if said else '에'} 일교차가 가장 {'작았던' if small else '컸던'} 곳은 {short(v.index[0])}({v.iloc[0]:.1f}°C)입니다. "
                + (f"그다음은 {', '.join(f'{short(k)}({x:.1f}°C)' for k, x in v.iloc[1:4].items())}입니다. " if len(v) > 1 else "") + f"기상청 지점 {len(v)}곳을 비교했습니다." + (" 하루하루의 일교차를 평균한 값입니다." if n > 1 else ""))
        return _ok(lead + text + few, f"일교차 순위 {when}", ["어제 일교차 얼마나 났어?"], **CREDIT)
    d = d[["최저", "최고"]].groupby(level=0).mean() if said else d
    gap, name = d["최고"] - d["최저"], label(*said[0]) if said else "전국"
    day = gap.idxmin() if small else gap.idxmax()
    on = f"{day.year}년 {day.month}월 {day.day}일" if a.year != b.year else f"{day:%Y-%m-%d}"  # 여러 해를 본 답에서는 올해 날짜에도 해를 적는다
    ends = lambda t: f"최저기온은 {d.at[t, '최저']:.1f}°C, 최고기온은 {d.at[t, '최고']:.1f}°C였습니다."  # noqa: E731
    if n == 1:
        text = f"{when} {name} 일교차는 {gap.iloc[0]:.1f}°C였습니다. {ends(day)}"
    elif re.search(words.MOST, rest):
        text = f"{when}에 {name} 일교차가 가장 {'작았던' if small else '컸던'} 날은 {on}({gap[day]:.1f}°C)입니다. 그날 {ends(day)} 이 기간의 일교차는 평균 {gap.mean():.1f}°C입니다."
    else:
        text = f"{when} {name} 일교차는 평균 {gap.mean():.1f}°C였습니다. 가장 컸던 날은 {on}({gap[day]:.1f}°C)입니다."
    text += "" if said else " 전국 지점의 값을 평균한 것이라, 한 지역만 보면 더 큰 날도 있습니다." if n > 1 else " 전국 지점의 값을 평균한 것입니다."
    return _ok(lead + text + few, f"일교차 {when}", ["어제 서울 일교차 얼마나 났어?"], **CREDIT)


def reply(question, data, today):
    from .planner import _periods, cannot
    from .talk import AHEAD, NO_FORECAST, OTHER, PAIR, RAIN, WEATHER, _ok, both_years, latest, rain_last, two_years
    question = rain_last(question)
    wet = re.search(rf"{RAIN}|{ALONE}", question)
    if not (wet or re.search(rf"{WEATHER}|따뜻|따듯|몇\s*도", question)) or re.search(OTHER.replace("|쓰|쓴|썼|써|쓸", ""), question):
        return None
    names = list(data.spots.index.get_level_values(1).unique()) if len(data.spots) else []
    said, rest = find(question, names) if names else ([], question)
    where = re.search(WHERE, rest) and re.search(rf"{words.MOST}|많이|쌓|{HOT}|{COLD}", rest)
    if not said and not (names and where):
        return None
    if re.search(rf"{AHEAD}|(?:비|눈)\S*\s*(?:오나|올|와(?:요)?\s*(?:[?.!]|$))", rest):
        return {"됨": False, "답": NO_FORECAST}
    if re.search(r"평소|평년|예년", rest):
        return {"됨": False, "답": "이 질문은 평년과 견주지 못합니다. 기온과 비의 양은 견줄 수 있습니다. 예: 「서울 이번 달 평년보다 추워?」"}
    days = data.spots.index.get_level_values(0)
    first, last = date(min(data.spot_years), 1, 1) if data.spot_years else days.min().date(), days.max().date()
    hours = pd.Series(0.0, index=pd.date_range(first, last) if data.spot_years else days.unique())
    q = words.plain(("날씨 " if wet else "") + re.sub(rf"{RAIN}|{WHERE}|따뜻\S*|따듯\S*|몇\s*도\S*|차이\S*|났\S*|쌓\S*|{ALONE}|(?<=\s)[왔온]\S*|며칠\S*|몇\s*일\S*", " ", rest), today, hours, hours)
    if cannot(q):
        small = too_small(rest)
        return {"됨": False, "답": no_small(small, f"어제 {said[0][0]} 날씨")} if said and small else None
    try:
        ps = _periods(q, today, last)
    except ValueError:
        return None
    ps = two_years(q, ps, last, today) if len(said) == 1 else ps
    if len(said) == 1 and (len(ps) == 2 or re.search(PAIR, rest) and re.search(r"작년|지난해|재작년|\d년", rest) or both_years(rest)):
        return against(q + (" 따뜻" if re.search("따뜻|따듯", rest) else ""), question, ps, said[0], data, today, last, wet)
    asks_most = re.search(rf"{words.MOST}|제일|언제", rest)
    a, b = ps[0] if ps else (last, last) if not (asks_most and re.search(r"날|언제", rest)) else (max(first, date(last.year, 1, 1)), last)
    a, b, lead = latest(a, min(b, max(a, today)), last, today)
    b = min(b, last) if a <= last else b
    spots = during(data, a, b)
    days = spots.index.get_level_values(0)
    at = spots[(days >= pd.Timestamp(a)) & (days <= pd.Timestamp(b))]
    if at.empty:
        return {"됨": False, "답": f"그때의 지역 날씨는 없습니다. 지역별 날씨는 {first}부터 {last}까지 있습니다."}
    n = at.index.get_level_values(0).nunique()
    when = f"{a}~{b}" if n > 1 or a != b else f"{a}"
    few = f" 이 기간 {(b - a).days + 1}일 가운데 자료가 있는 {n}일로 계산했습니다." if n < (b - a).days + 1 else ""
    if n > 1 and n < .8 * ((b - a).days + 1):  # 한 달 반 자료로 「올해 평균」이라 하지 않게, 자료가 있는 날로 말한다
        have = at.index.get_level_values(0)
        when = f"{have.min():%Y-%m-%d}~{have.max():%Y-%m-%d}"
    more = {"예시": [x for x in PLACE_ASKS if x != question]} | CREDIT
    if not said or where and len(said) == 1 and len(said[0][1]) > 1:
        d = at[at.index.isin(said[0][1], level=1)] if said else at
        text, chart = rank(rest, d, when + (f" {said[0][0]}에서" if said else "에"), wet)
        if text == NO_SNOW:
            return {"됨": False, "답": text}
        return _ok(lead + text + few, f"지역 날씨 {when}", 그래프=[chart] if chart else [], **more)
    got = [(k, at[at.index.isin(v, level=1)]) for k, v in said]
    got = [(k, d) for k, d in got if len(d)]
    if not got:
        return {"됨": False, "답": f"그때 {said[0][0]} 날씨 자료가 없습니다."}
    if len(got) > 1:
        cold = re.search(COLD, rest)
        col = "강수" if wet else "최저" if "최저" in rest else "최고" if "최고" in rest else "기온"
        v = sorted(((value(d, col), k) for k, d in got), reverse=not (cold and not wet))
        unit, (x, k), (y, _) = "mm" if wet else "°C", v[0], v[-1]
        if abs(x - y) < .05:
            text = f"{when} 두 곳의 {'비와 눈의 양' if wet else col + '기온'}은 같았습니다." .replace("기온기온", "평균기온")
        else:
            text = f"{when}에는 {k}{'이' if (ord(k[-1]) - 0xAC00) % 28 else '가'} {'비나 눈이 ' if wet else ''}{'가장' if len(v) > 2 else '더'} {'많이 왔' if wet else '추웠' if cold else '더웠' if y >= 20 else '따뜻했'}습니다."
        name = {"강수": "비와 눈의 양", "기온": "평균기온", "최저": "최저기온", "최고": "최고기온"}[col]
        text += f" {name}은 " + ", ".join(f"{k} {x:.1f}{unit}" for x, k in v) + "입니다."
        text += f" 차이는 {abs(round(x, 1) - round(y, 1)):.1f}{unit}입니다." if len(v) == 2 and abs(x - y) >= .05 else ""
        chart = None
    else:
        k, d = got[0]
        many = d.index.get_level_values(1).nunique()
        name = k + (f"({many}개 지점 평균)" if many > 1 else "")
        rain = rained(d)
        text = f"{when} {k}에 {rain} {temps(d, name, '').strip()}" if wet else f"{temps(d, name, when, rest)} {rain}"
        if wet and n > 1 and asks_most and not re.search(r"며칠", rest) and d["강수"].max() > 0:
            by = d["강수"].groupby(level=0).mean()
            text = f"{when} {k}에 비나 눈이 가장 많이 온 날은 {by.idxmax():%Y-%m-%d}({by.max():.1f}mm)입니다. {re.sub(r' 가장 많이 온 날은 .*?입니다[.]', '', rain)}"
        if wet and re.search(r"눈|적설", rest) and not re.search(r"(?<![가-힣])비", rest) and b < SNOW_FROM and d["강수"].max() > 0:
            text += " 눈은 따로 재지 않아 비와 합친 양입니다."
        if re.search(r"일조|햇[빛볕]", rest) and d["일조"].isna().all():
            return {"됨": False, "답": f"그때 {k}의 햇빛이 난 시간은 자료가 없습니다. {SNOW_FROM}부터 답할 수 있습니다."}
        if re.search(r"일조|햇[빛볕]", rest):
            text = f"{when} {k}에 햇빛이 난 시간은 하루 {value(d, '일조'):.1f}시간{'꼴' if n > 1 else ''}입니다. {temps(d, name, '').strip()}"
        if not wet and n >= 28 and re.search(r"추[워운웠울]|춥|더[워운웠울]|덥", rest) and not re.search(r"일조|햇[빛볕]|날|언제", rest):  # 「대관령 겨울에 많이 추워?」. 그 값만으로는 추운 편인지 알 수 없다
            every = at["기온"].groupby(level=1).mean().sort_values(ascending=bool(re.search(r"추[워운웠울]|춥", rest)))
            cold, place = "추웠" if re.search(r"추[워운웠울]|춥", rest) else "더웠", int((every < value(d, "기온")).sum() if re.search(r"추[워운웠울]|춥", rest) else (every > value(d, "기온")).sum()) + 1
            head, _, tail = text.partition("다. ")
            beside = (f" 기상청 지점 {len(every)}곳 가운데 {'가장' if place == 1 else f'{place}번째로'} {cold}습니다." if many == 1 else "") + f" 전국 평균은 {every.mean():.1f}°C입니다."
            text = f"{head}다.{beside} {tail}"
            if asks_most and many == 1:  # 「대구가 여름에 제일 더워?」는 그런지 아닌지부터 말한다
                tail = re.sub(r"하루 평균기온으로 비교했습니다\. |이 기간의 평균기온은 [-\d.]+°C였습니다\. ?", "", tail)
                front = (f"네, {k}{'이' if (ord(k[-1]) - 0xAC00) % 28 else '가'} 가장 {cold}습니다. " if place == 1 else f"{un(k)} 전국에서 {place}번째로 {cold}고, 가장 {cold}던 곳은 {short(every.index[0])}입니다. ")
                text = f"{front}{when} 평균기온은 {k} {value(d, '기온'):.1f}°C" + ("" if place == 1 else f", {short(every.index[0])} {every.iloc[0]:.1f}°C") + f"입니다. 기상청 지점 {len(every)}곳을 비교했고, 전국 평균은 {every.mean():.1f}°C입니다. {tail}"
        by = d["기온"].groupby(level=0).mean()
        chart = {"꼴": "선", "제목": f"{k} 하루 평균기온", "단위": "°C", "x": [f"{t:%Y-%m-%d}" for t in by.index], "값": [{"이름": "기온", "y": [round(float(x), 1) for x in by]}]} if len(by) > 2 else None
    return _ok(lead + text + few, f"지역 날씨 {when}", 그래프=[chart] if chart else [], **more)
