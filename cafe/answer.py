"""「이 동네에 카페를 열면 버틸까?」의 셈과 문장. 숫자는 모두 여기서 나오고, 문장은 정해진 틀에 숫자만 넣는다."""

import re

import numpy as np
import pandas as pd

from . import survival as sv

YEARS = (1, 3, 5)
BACK = 5       # 최근 몇 해의 닫는 속도를 보는가
FEW = 20       # 지켜본 카페가 이보다 적은 동은 적다고 밝힌다
PEOPLE = ["sigungu", "name", "total", "members"]


def rest(rate, ratio=1.0):
    """연 뒤 1 · 3 · 5년까지 남는 비율(%). ratio는 도시 전체보다 몇 배 빨리 닫는가."""
    got = {y: sv.left(rate * ratio, y) for y in YEARS}
    return {str(y): None if v is None else round(v * 100) for y, v in got.items()}


def summary(d, dongs, asof, city, homes=None):
    """d는 shops.prepare가 낸 표, dongs는 dong_latest(인구 · 일자리). homes는 행정동마다 최근 한 해 아파트 ㎡당 값(만 원)."""
    asof = pd.Timestamp(asof)
    start = asof - pd.DateOffset(years=BACK)
    known = d[~(d["gone"] & d["closed"].isna())]
    s = sv.spans(known, start, asof)
    rate = sv.hazard(s)
    linked = known["dong"].replace("", np.nan).dropna()
    in_dong = s[s.index.isin(linked.index)]
    t, var = sv.by_place(in_dong, linked.reindex(in_dong.index), np.nan_to_num(rate))
    year = asof - pd.DateOffset(years=1)
    now = known[known["closed"].isna() | (known["closed"] > asof)]
    count = lambda x: x.loc[x["dong"] != "", "dong"].value_counts()
    t = t.join(pd.DataFrame({"now": count(now), "opened_1y": count(known[known["opened"] > year]),
                             "closed_1y": count(known[known["closed"] > year])}), how="outer")
    info = dongs.set_index("dong")[PEOPLE]
    t = info[info.index.isin(t.index)].join(t)
    fill = {"shops": 0, "shut": 0, "want": 0, "now": 0, "opened_1y": 0, "closed_1y": 0, "ratio": 1.0}
    t = t.fillna(fill)
    if homes is not None:
        t["home"] = homes.reindex(t.index)
    out = []
    for dong, r in t.sort_values(["sigungu", "name"]).iterrows():
        row = {"dong": dong, "구": r["sigungu"], "동": r["name"], "카페": int(r["now"]), "1년 연 곳": int(r["opened_1y"]), "1년 닫은 곳": int(r["closed_1y"]),
               "지켜본 카페": int(r["shops"]), "닫은 카페": int(r["shut"]), "닫는 속도(배)": round(r["ratio"], 2), "남는 비율": rest(rate, r["ratio"]),
               "주민": int(r["total"]), "직장인": int(r["members"])}
        if pd.notna(r["low"]):
            row["속도 범위"] = [round(r["low"], 2), round(r["high"], 2)]
            row["3년 범위"] = [rest(rate, r["high"])["3"], rest(rate, r["low"])["3"]]
        if "home" in t and pd.notna(r["home"]):
            row["아파트 ㎡당(만원)"] = round(r["home"])
        out.append(row)
    return {"도시": city, "기준일": str(asof.date()), "본 기간": [str(start.date()), str(asof.date())], "전체": rest(rate),
            "카페": len(now), "지켜본 카페": len(s), "닫은 카페": int(s["shut"].sum()), "동네 차이(분산)": round(var, 4),
            "닫은 날 모름": int(len(d) - len(known)), "이은 방법": (d["how"].value_counts(normalize=True) * 100).round(1).to_dict(), "동": out}


def find(result, shares, question):
    """질문에서 동네를 찾는다. (고른 동들, 까닭). 구 이름이 함께 있으면 그 구만 본다."""
    q = re.sub(r"\s", "", question)
    rows = result["동"]
    gu = [r for r in rows if r["구"] in q]
    rows = gu or rows
    flat = lambda s: re.sub(r"[\s.·,]", "", s)
    hit = [r for r in rows if flat(r["동"]) in flat(q)]
    if hit:
        longest = max(len(flat(r["동"])) for r in hit)
        return [r for r in hit if len(flat(r["동"])) == longest], "행정동"
    names = shares[shares["sigungu"].isin({r["구"] for r in rows})]
    last = names["bjd_name"].str.split().str[-1]
    names = names[[n in q for n in last]]
    if len(names):
        size = names["bjd_name"].str.split().str[-1].str.len()
        codes = set(names.loc[size == size.max(), "dong"])
        return [r for r in rows if r["dong"] in codes], "법정동"
    return (rows, "구") if gu else ([], "모름")


def verdict(r):
    if r["지켜본 카페"] < FEW or "속도 범위" not in r:
        return f"지켜본 카페가 {r['지켜본 카페']}곳뿐이라 이 동만의 특징은 알 수 없습니다"
    low, high = r["속도 범위"]
    if low > 1:
        return "견준 전체보다 빨리 닫는 편입니다"
    if high < 1:
        return "견준 전체보다 오래 버티는 편입니다"
    return "견준 전체와 다르다고 말하기는 어렵습니다"


def text(result, shares, question):
    rows, how = find(result, shares, question)
    city, whole = result["도시"], result["전체"]
    if not rows:
        return f"질문에서 {city}의 동네 이름을 찾지 못했습니다. 「구월1동에 카페를 열면 버틸까?」처럼 적어 주십시오. 지금은 {city}만 답합니다."
    lines = []
    if how == "법정동" and len(rows) > 1:
        lines.append(f"물으신 동네는 행정동 {len(rows)}곳에 걸쳐 있어 나눠서 답합니다.")
    for r in rows:
        s = r["남는 비율"]
        kept = " · ".join(f"{y}년 뒤 {s[y]}곳" for y in map(str, YEARS) if s[y] is not None)
        span = f"(3년 뒤는 {r['3년 범위'][0]}~{r['3년 범위'][1]}곳 사이로 봄)" if "3년 범위" in r and r["3년 범위"][0] is not None else ""
        lines.append(f"{r['구']} {r['동']}: 연 지 한 달을 넘긴 카페 100곳 가운데 {kept}이 남는 속도입니다{span}. {verdict(r)}.")
        each = lambda n: f"{n / r['카페']:,.0f}명" if r["카페"] else "-"
        lines.append(f"  지금 카페 {r['카페']}곳, 카페 하나에 주민 {each(r['주민'])} · 직장인 {each(r['직장인'])}. "
                     f"최근 1년에 {r['1년 연 곳']}곳이 열고 {r['1년 닫은 곳']}곳이 닫았습니다.")
    part = len({r["구"] for r in result["동"]})
    lines.append((f"{city}에서 자료를 받은 {part}개 구: " if result.get("아직 없는 구") else f"{city} 전체: ") + " · ".join(f"{y}년 뒤 {whole[str(y)]}곳" for y in YEARS if whole[str(y)] is not None)
                 + f". {result['본 기간'][0]}부터 {result['기준일']}까지 카페 {result['지켜본 카페']:,}곳을 지켜보았고 그중 {result['닫은 카페']:,}곳이 닫았습니다.")
    lines.append("지난 기록으로 본 비율이지 새로 열 가게의 성공 예측이 아닙니다. 자리 · 임대료 · 장사 솜씨는 들어 있지 않고, 주인이 바뀌어도 인허가가 이어지면 버틴 것으로 셉니다.")
    return "\n".join(lines)
