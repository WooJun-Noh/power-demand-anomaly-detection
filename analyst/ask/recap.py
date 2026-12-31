"""「2026년 한 해 요약해줘」 「올해 어땠어」 「작년 정리해줘」 — 한 해를 여러 분야로 돌아본다.

분야마다 이미 있는 답(ask)의 첫 문장을 모은다. 값을 따로 계산하지 않으므로 하나씩 물었을 때의 답과 어긋나지 않는다. 답하지 못한 분야는 뺀다.
전에는 한 해의 요약을 물으면 전기 이야기만 했다(2026-12-31).
"""

import re

from .easy import finish

LOOK = r"요약|정리|결산|돌아[보봐]|되돌아|돌이켜|어땠|어떤\s*(?:해|한\s*해)|(?:무슨|어떤)\s*일|한눈에|총정리|리뷰|마무리"
YEAR = r"올해|금년|올\s*한\s*해|작년|지난해|(20\d\d)\s*년"
FILLER = (r"(?:한\s*해|1\s*년|일\s*년|한번|좀|간단\S*|짧게|전체\S*|전부|동안|우리\s*나라\S*|한국\S*|대한민국\S*|해\s*줘\S*|해\s*주\S*|해\s*봐\S*|줘|주세요|보기|볼까\S*|보자|하면|하자|할까\S*|부탁\S*|있었\S*|였\S*|이었\S*|어요|나요|니|데이터\S*|숫자\S*|통계\S*|자료\S*|로|를|을|은|는|이|가|의|에|에는|도|요|지)")
START = 2022  # 날씨와 전기, 주가를 앞 해와 견줄 수 있는 첫 해


def year(q, today):
    """돌아볼 해. 한 해를 통째로 물은 것이 아니면 None."""
    hits = list(re.finditer(YEAR, q))
    if len(hits) != 1 or not re.search(LOOK, q):
        return None
    left = re.sub(rf"(?:{LOOK})(?=(?P<뒤>[가-힣]*))(?P=뒤)", " ", q.replace(hits[0][0], " ", 1))
    if re.sub(rf"(?<![가-힣]){FILLER}+(?![가-힣])|[\s?.!,~]", "", left):  # 「올해 날씨 어땠어」는 날씨만 답한다
        return None
    return int(hits[0][1]) if hits[0][1] else today.year - bool(re.search("작년|지난해", hits[0][0]))


def reply(q, data, ask, today):
    y = year(q, today)
    if y is None or not START <= y <= today.year:
        return None
    front = ""
    if y == today.year and today.month == 1:  # 며칠뿐인 해는 돌아볼 것이 없다
        y, front = y - 1, "올해는 이제 막 시작해 지난해로 답합니다. "
    word = "올해" if y == today.year else "작년" if y == today.year - 1 else f"{y}년"
    parts, src = [], []

    def add(name, question, *starts, first=True):
        """question의 답에서 첫 문장과, starts로 시작하거나 그 말이 든 문장을 고른다."""
        r = ask(question)
        if not r.get("됨"):
            return
        body = [r["한줄"], *r["본문"]]
        said = body[:1] if first else []
        said += [s for s in body[1 if first else 0:] if any(re.search(p, s) for p in starts)]
        if said:
            parts.append((name, " ".join(said)))
            src.extend(x.strip() for x in re.split(r",\s*(?![^(]*\))", r.get("출처", "")) if x.strip())

    add("전기", f"{word} 전기 {y - 1}년보다 많이 썼어?")
    s = data.demand[str(y)].dropna() if len(data.demand) and y in data.demand.index.year else []
    if len(s) and parts:
        t = s.idxmax()
        parts[-1] = ("전기", f"{parts[-1][1]} 가장 많이 쓴 때는 {t.month}월 {t.day}일 {t.hour}시로 {s.max():,.0f}MW였습니다.")
    add("날씨", f"{word} 가장 더웠던 날은?", "평균기온")
    add("날씨", f"{word} 가장 추웠던 날은?")
    add("비와 눈", f"{word} 비 얼마나 왔어")
    if y >= today.year - (today.month == 1):  # 집값의 변화는 지금부터 한 해 앞과 견준 것뿐이다
        for city in ("서울", "인천"):
            add("집값", f"{city} 아파트값 1년 사이 얼마나 올랐어")
    add("주가", f"{word} 코스피 얼마나 올랐어")
    add("환율", f"{word} 환율 어땠어", r"달러에")
    add("물가", f"{word} 물가 얼마나 올랐어")
    add("태어난 아기", f"{word} 태어난 아기 수", "같은 때|보다")
    if len(parts) < 3:
        return None
    by = {}
    for name, text in parts:
        by[name] = f"{by[name]} {text}" if name in by else text
    head = f"{y}년을 {len(by)}가지로 돌아봅니다."
    r = {"됨": True, "답": f"{front}{head} {' '.join(by.values())}", "읽은 뜻": f"{y}년 한 해", "메모": ["출처: " + ", ".join(dict.fromkeys(src))], "줄": [], "그래프": [],
         "예시": [f"{word} 가장 많이 오른 종목은?", f"{word} 전기 가장 많이 쓴 날은?", "해마다 평균기온"]}
    return finish(r, q) | {"본문": list(by.values())}  # 분야마다 한 줄
