"""집값과 주식을 묻는 질문에 답한다. 숫자는 part5_money가 미리 낸 dashboard/realty.json · market.json에서만 가져온다.

앞으로 오를지, 무엇을 살지는 답하지 않는다. 그런 질문에는 그렇게 말하고 지난 기록만 보인다.
맞는 질문이 아니면 None을 돌려주고, 그때는 전력 질문으로 읽는다.
"""

import re

HOME = r"집값|전세|월세|부동산|아파트|실거래|매매|(?:집|주택)(?:을|은|이|이나)?\s*(?:사|샀|살|값|팔)"
STOCK = r"코스피|코스닥|증시|주가|주식|투자|재테크|돈\s*(?:을\s*)?벌"
POWER = r"전기|전력|수요|사용량|SMP|smp|발전|요금"  # 「아파트 전기 사용량」은 전력 질문으로 둔다
AHEAD = r"오를|내릴|떨어질|전망|예측|내년|내후년|앞으로|미래|추천|사야|살까|사도|사면|어디(?:에|를|가)?\s*(?:사|살)|뭐\s*(?:사|살)|벌\s*수|(?:다음|이번)\s*(?:주|달|해)"
GENERAL = r"요즘|요새|최근|지금|현재|오늘|어제|올해|작년|한국|국내|우리나라|나라|전체|코스피|코스닥|내|나|돈|그냥|왜"
ELSE = r"서울|부산|대구|광주|대전|울산|세종|경기|강원|충청|충북|충남|전라|전북|전남|경상|경북|경남|제주|수도권|전국"
NOT_AHEAD = "앞으로 오를지 내릴지는 이 자료로 말할 수 없습니다. 지난 기록만 답합니다. "
CREDIT = {"집": "국토교통부 실거래가(공공데이터포털)", "주식": "금융위원회 지수시세정보(한국거래소), 공공데이터포털"}


def pct(v):
    return "자료 부족" if v is None else f"{v:+.1f}%"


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
    if money.get("realty"):
        r = money["realty"]
        out.append(f"- {r['지역']} 아파트 실거래가(매매 {r['처음']}부터 · 전세 2011년부터): {r['마지막 거래']}까지")
    if money.get("market"):
        out.append(f"- 코스피 · 코스닥 · 코스피 200(2020년부터): {money['market']['지수']['코스피']['날']}까지")
    return "\n".join(out)


def place(q, r):
    """질문에 나온 구나 동. (「구」·「동」, 줄) 또는 (None, None)."""
    for d in sorted(r["동"], key=lambda d: -len(d["동"])):
        name = d["동"]
        if name in q or (name.endswith("동") and len(name) > 2 and re.search(name[:-1] + r"(?!\w*구)", q)):
            return "동", d
    for g in r["구"]:
        if g["구"] in q or re.search(g["구"][:-1] + r"(?!동)", q):
            return "구", g
    return None, None


def bought(r, years=None):
    """샀을 때와 전세로 살았을 때."""
    t = [x for x in r["샀으면"] if x["굴린 이자"] == 0.03]
    if not t:
        return _no("산 값 · 전세금 · 판 값이 모두 있는 거래가 모자라 견주지 못했습니다.")
    x = next((x for x in t if x["해"] == years), None) or min(t, key=lambda x: abs(x["해"] - (years or 4)))
    y5 = next((v for v in r["샀으면"] if v["해"] == x["해"] and v["굴린 이자"] == 0.05), None)
    text = (f"{r['지역']}에서 대출 없이 아파트를 사서 {x['해']}년 뒤 판 경우와 같은 집에 전세로 산 경우를 견주면, "
            f"산 쪽이 나았던 비율은 {x['산 쪽이 나은 비율(%)']:.0f}%입니다({x['처음']}~{x['끝']}에 산 {x['견준 수']:,}건, 남는 돈의 이자는 한 해 3%로 가정). ")
    if y5:
        text += f"이자를 5%로 치면 {y5['산 쪽이 나은 비율(%)']:.0f}%입니다. "
    text += "언제 샀느냐에 따라 크게 달랐습니다."
    rows = [(f"{v['해']}년", f"{v['굴린 이자']:.0%}", f"{v['산 쪽이 나은 비율(%)']:.0f}%", pct(v["차이 가운데(%)"]),
             f"{pct(v['나쁜 10%'])} ~ {pct(v['좋은 10%'])}") for v in r["샀으면"]]
    lines = _table(["보유", "이자", "산 쪽이 나음", "차이 가운데", "나쁜 10% ~ 좋은 10%"], rows)
    lines += ["", "- 차이는 처음 집값의 몇 %만큼 산 쪽 재산이 더 많은가입니다.",
              "- 산 쪽에는 취득세 · 중개보수 · 재산세(어림) · 수리비(어림)를 넣었습니다. 대출 이자와 양도세는 뺐습니다."]
    q = {f"{k[:4]}-{int(k[-1]) * 3 - 2:02d}": v for k, v in x["분기별"].items()}
    return _out(text, f"{r['지역']} 아파트, 샀을 때와 전세로 살았을 때", lines,
                [_line(f"산 때마다, {x['해']}년 뒤 산 쪽이 더 번 정도(처음 집값 대비)", "%", {"산 쪽": q})], "집")


def keeps(r):
    p = r["이어짐"]
    if not p:
        return _no("견줄 동이 모자라 셈하지 못했습니다.")
    text = (f"지난 2년에 많이 오른 {r['지역']}의 동(위 20%)은 그다음 2년에 평균 {p['많이 오른 동의 다음 2년(%)']:+.1f}%, "
            f"모든 동은 평균 {p['모든 동의 다음 2년(%)']:+.1f}% 움직였습니다. 앞뒤 순위의 상관은 평균 {p['상관 평균']:.2f}입니다"
            "(1이면 그대로 이어짐, 0이면 관계없음, 음수면 뒤집힘).")
    return _out(text, f"{r['지역']}에서 많이 오른 동이 계속 올랐는지",
                [f"- 견준 분기 {p['분기 수']}개, 상관이 양수였던 분기 {p['상관이 양인 분기(%)']}%", "- 분기끼리 기간이 겹쳐 서로 독립은 아닙니다."],
                [_line("앞 2년과 다음 2년 순위의 상관", "", {"상관": {f"{v['분기'][:4]}-{int(v['분기'][-1]) * 3 - 2:02d}": v["상관"] for v in p["분기별"]}})], "집")


def home(q, r):
    if re.search(ELSE, q):
        return _no(f"집값은 지금 {r['지역']}만 있습니다. 다른 지역은 차례로 넓히는 중입니다.")
    ahead = NOT_AHEAD if re.search(AHEAD, q) else ""
    years = re.search(r"(\d+)\s*년\s*(?:뒤|후|살|보유|들고|전에\s*샀)", q)
    if re.search(r"샀으면|샀다면|샀을|사는\s*(?:게|것)|나았|나아|유리|벌었|벌\s*수|이득|손해", q):
        a = bought(r, int(years[1]) if years else None)
    elif re.search(r"계속|이어|많이\s*오른\s*(?:곳|동|데)", q):
        a = keeps(r)
    else:
        kind, p = place(q, r)
        if kind == "동":
            a = _dong(p, r)
        elif kind == "구":
            a = _gu(p, r)
        elif re.search(r"\w+(?:동|구|군|읍|면)(?=\s|의|은|는|이|$)", re.sub(r"부동산|어느\s*구|구별|어느\s*동|동별|변동|동안", "", q)):
            return _no(f"{r['지역']}에서 그 이름의 구나 동을 찾지 못했거나, 최근 한 해 거래가 20건이 안 됩니다.")
        elif re.search(r"어느\s*동|동별|동네", q):
            a = _dongs(r)
        else:
            a = _all(r)
    if ahead and a["됨"]:
        a["답"] = ahead + a["답"]
    return a


def _dong(d, r):
    won = f"84㎡ 안팎은 가운데값이 {eok(d['84㎡(만원)'])}이고, " if d["84㎡(만원)"] else ""
    text = (f"{d['구']} {d['동']} 아파트는 같은 단지끼리 견줘 1년 사이 {pct(d['1년(%)'])}, 3년 사이 {pct(d['3년(%)'])} 움직였습니다. "
            f"{won}1㎡에 {d['㎡당(만원)']:,}만 원입니다(최근 1년 거래 {d['거래']:,}건).")
    if d["전세가율(%)"] is not None:
        text += f" 전세금은 매매가의 {d['전세가율(%)']:.0f}%쯤입니다."
    peers = [x for x in r["동"] if x["구"] == d["구"] and x["1년(%)"] is not None]
    rows = sorted(((x["동"].split()[-1], x["1년(%)"]) for x in peers), key=lambda x: -x[1])[:12]
    return _out(text, f"{d['구']} {d['동']} 아파트 집값", _dong_table(peers), [_bar(f"{d['구']} 동마다 1년 변화", "%", rows)] if rows else [], "집")


def _dong_table(ds):
    return _table(["동", "1년 거래", "㎡당(만 원)", "84㎡", "1년", "3년", "전세가율"],
                  [(f"{d['구']} {d['동']}", f"{d['거래']:,}", f"{d['㎡당(만원)']:,}", eok(d["84㎡(만원)"]) if d["84㎡(만원)"] else "-",
                    pct(d["1년(%)"]), pct(d["3년(%)"]), "-" if d["전세가율(%)"] is None else f"{d['전세가율(%)']:.0f}%") for d in ds])


def _dongs(r):
    ds = sorted((d for d in r["동"] if d["1년(%)"] is not None), key=lambda d: -d["1년(%)"])
    if not ds:
        return _no("동마다 견줄 거래가 모자랍니다.")
    a, z = ds[0], ds[-1]
    return _out(f"{r['지역']}에서 1년 사이 가장 많이 오른 동은 {a['구']} {a['동']}({pct(a['1년(%)'])}), 가장 많이 내린(덜 오른) 동은 "
                f"{z['구']} {z['동']}({pct(z['1년(%)'])})입니다. 거래가 적은 동은 값이 크게 흔들립니다.",
                f"{r['지역']} 동마다 1년 변화", _dong_table(ds),
                [_bar("많이 오른 동 12곳, 1년 변화", "%", [(d["동"].split()[-1], d["1년(%)"]) for d in ds[:12]])], "집")


def _gu(g, r):
    text = (f"{g['구']} 아파트는 같은 단지끼리 견줘 3달 사이 {pct(g['3달(%)'])}, 1년 사이 {pct(g['1년(%)'])}, 5년 사이 {pct(g['5년(%)'])} 움직였습니다. "
            f"같은 1년 동안 전세는 {pct(g['전세 1년(%)'])}입니다.")
    if g["전세가율(%)"] is not None:
        text += f" 전세금은 매매가의 {g['전세가율(%)']:.0f}%쯤입니다."
    return _out(text, f"{g['구']} 아파트 집값", _gu_table(r), [_line("집값 지수(마지막 달 = 100)", "", {g["구"]: g["지수"], r["지역"]: r["지수"]})], "집")


def _gu_table(r):
    return _table(["구", "1년 거래", "㎡당(만 원)", "3달", "1년", "3년", "5년", "10년", "전세 1년", "전세가율"],
                  [(g["구"], f"{g['1년 거래']:,}", "-" if g["㎡당(만원)"] is None else f"{g['㎡당(만원)']:,}",
                    *(pct(g[k]) for k in ("3달(%)", "1년(%)", "3년(%)", "5년(%)", "10년(%)", "전세 1년(%)")),
                    "-" if g["전세가율(%)"] is None else f"{g['전세가율(%)']:.0f}%") for g in r["구"]])


def _all(r):
    gs = sorted((g for g in r["구"] if g["1년(%)"] is not None), key=lambda g: -g["1년(%)"])
    if not gs:
        return _no("구마다 견줄 거래가 모자랍니다.")
    text = (f"{r['지역']} 아파트값은 {r['마지막 거래']}까지의 거래로 보면 3달 사이 {pct(r['3달(%)'])}, 1년 사이 {pct(r['1년(%)'])}, "
            f"5년 사이 {pct(r['5년(%)'])}입니다. 1년 사이 가장 많이 오른 구는 {gs[0]['구']}({pct(gs[0]['1년(%)'])}), "
            f"가장 덜 오른(내린) 구는 {gs[-1]['구']}({pct(gs[-1]['1년(%)'])})입니다.")
    return _out(text, f"{r['지역']} 아파트 집값", _gu_table(r),
                [_line("집값 지수(마지막 달 = 100)", "", {r["지역"]: r["지수"]}), _bar("구마다 1년 변화", "%", [(g["구"], g["1년(%)"]) for g in gs])], "집")


def stock(q, m):
    one = re.search(r"(\w+?)(?:의|은|는|이|가)?\s*(?:주가|주식)", q)
    if (one and not re.fullmatch(GENERAL, one[1])) or re.search(r"종목|미국|일본|중국|나스닥|S&P|비트코인|코인", q):
        return _no("주식은 코스피 · 코스닥 · 코스피 200 지수만 있습니다. 종목마다의 값이나 무엇을 살지는 답하지 않습니다.")
    ahead = NOT_AHEAD if re.search(AHEAD, q) else ""
    name = "코스닥" if "코스닥" in q and "코스피" not in q else "코스피"
    x = m["지수"][name]
    if re.search(r"규칙|사고\s*팔|단타|들고|보유|타이밍|벌\s*수|벌어|수익|투자|재테크|벌", q):
        ru = {k: v for k, v in x["규칙"].items() if isinstance(v, dict)}
        hold = ru.pop("사서 들고 있기")
        text = (f"{name}를 {x['규칙']['처음']}~{x['규칙']['끝']}에 사서 들고 있었으면 한 해 {pct(hold['한 해(%)'])}였고, 흔한 사고팔기 규칙은 "
                + ", ".join(f"「{k}」 {pct(v['한 해(%)'])}" for k, v in ru.items())
                + "였습니다(배당 빼고, 거래 비용 0.25%씩). 몇 해뿐인 짧은 기록이라 이것만으로 어느 쪽이 낫다고 할 수 없습니다. "
                "미국 1926~2026년 기록에서는 세 규칙 모두 들고 있기보다 못 벌었습니다.")
        return _out(ahead + text, f"{name}를 사고팔 때와 들고 있을 때", _table(["방법", "한 해", "옮긴 횟수"],
                    [("사서 들고 있기", pct(hold["한 해(%)"]), hold["옮긴 횟수"])] + [(k, pct(v["한 해(%)"]), v["옮긴 횟수"]) for k, v in ru.items()]),
                    [_bar("한 해 수익률", "%", [("보유", hold["한 해(%)"])] + [(k[:4], v["한 해(%)"]) for k, v in ru.items()])], "주식")
    text = (f"{name}는 {x['날']}에 {x['종가']:,.2f}로 마쳤습니다. 하루 {x['하루(%)']:+.2f}%, 한 달 {pct(x['1달(%)'])}, 1년 {pct(x['1년(%)'])}이고, "
            f"지난 1년 최고({x['1년 최고']:,.2f})보다 {abs(x['최고에서(%)']):.1f}% 낮습니다. 자료는 영업일로 하루 늦습니다.")
    rows = [(k, f"{v['종가']:,.2f}", *(pct(v[c]) for c in ("1달(%)", "3달(%)", "올해(%)", "1년(%)", "3년(%)"))) for k, v in m["지수"].items()]
    return _out(ahead + text, f"{name} 흐름", _table(["지수", "종가", "1달", "3달", "올해", "1년", "3년"], rows),
                [_line(f"{name} 달 끝 값", "", {name: x["달마다"]})], "주식")


def reply(question, money):
    """집값 · 주식 질문이면 답, 아니면 None. money: {"realty": …, "market": …}(없을 수 있음)."""
    if re.search(POWER, question):
        return None
    if re.search(HOME, question):
        r = (money or {}).get("realty")
        return home(question, r) if r else _no("집값 자료를 아직 받지 못했습니다.")
    if re.search(STOCK, question):
        m = (money or {}).get("market")
        return stock(question, m) if m else _no("주가지수 자료를 아직 받지 못했습니다.")
    return None
