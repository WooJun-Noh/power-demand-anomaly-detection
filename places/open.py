"""비공개 표에서 질문 화면에 내보낼 것만 골라 작은 파일 하나로 만든다. places.yml이 data 브랜치 ask/places.json에 둔다.

    python -m places.open --root tables --out places.json [--homes homes] [--rooms rooms]

누구나 볼 수 있는 파일이다. 내보내는 것은 동네마다의 인구(성별 · 나이), 가게 수(업종별), 일자리 수(국민연금 가입자)뿐이다
[우준 결정 2026-12-27]. 새로 생기거나 빠진 가게, 보험료, 입사 · 퇴사, 이음표, 카페 분석은 넣지 않는다. 더 넣으려면 먼저 묻는다.
--homes를 주면 이미 공개된 아파트 실거래가를 같은 동으로 묶어 「집값」에, --rooms를 주면 오피스텔과 빌라의 전월세를 「방」에 함께 넣는다(homes.py, rooms.py).
"""

import argparse
import datetime as dt
import json
import re
from pathlib import Path

import pandas as pd

from . import homes as homes_mod
from . import rooms as rooms_mod
from .tables import AGES

OLD = AGES[:8] + ["80세이상"]  # 80대부터는 하나로
BIG = ["음식", "소매", "수리·개인", "교육", "과학·기술", "시설관리·임대", "예술·스포츠", "부동산", "숙박", "보건의료"]
MID = ["비알코올", "한식", "중식", "일식", "서양식", "동남아시아", "기타 간이", "주점", "종합 소매", "식료품 소매", "섬유·의복·신발 소매", "의약·화장품 소매", "식물 소매",
       "안경·정밀기기 소매", "애완동물·용품 소매", "연료 소매", "의원", "병원", "수의", "이용·미용", "세탁", "욕탕·신체관리", "자동차 수리·세차", "일반 교육", "기타 교육",
       "스포츠 서비스", "유원지·오락", "일반 숙박", "철물·건설자재 소매"]


def files(root, name):
    return {f.name[:7]: f for f in sorted((Path(root) / name).glob("*.csv.gz"))}


def read(f):
    return pd.read_csv(f, dtype={"dong": str}).fillna({"sigungu": ""})


def same(old, new):
    """코드가 바뀐 동 짝짓기. old · new는 한쪽 달에만 있는 동(색인 dong). (하나가 하나로 이어진 {옛: 새}, 나뉘거나 합쳐진 {옛: 새 것들})"""
    one, many, left, sidos = {}, {}, new, set(new["sido"])
    stem = lambda n: re.sub(r"제?[\d.]*[동읍면]$", "", n)  # noqa: E731
    for rule, gap in (("이름", .03), ("줄기", .03), ("수", .003), ("이름", .1)):
        for code, r in old.iterrows():
            if code in one:
                continue
            # 시군구가 바뀌었으면 이름과 사람 수로만 찾는다. 시도까지 바뀐 것(광주 · 전남)은 없어진 시도에서 온 것만
            at = left[left["sigungu"] == r["sigungu"]] if rule != "이름" else left[(left["sido"] == r["sido"]) | (r["sido"] not in sidos)]
            at = at[(at["total"] / max(r["total"], 1) - 1).abs() <= gap]
            at = at[at["name"] == r["name"]] if rule == "이름" else at[at["name"].map(stem) == stem(r["name"])] if rule == "줄기" else at
            if len(at):
                one[code] = (at["total"] - r["total"]).abs().idxmin()
                left = left.drop(one[code])
    for code, r in old.iterrows():
        if code not in one:
            at = left[(left["sigungu"] == r["sigungu"]) & (left["name"].map(stem) == stem(r["name"]))]
            many[code] = list(at.index)
    return one, many


def trace(pops):
    """앞 달부터 지금까지 동 코드를 따라간다. pops는 달 순서의 인구 표(색인 dong).

    ({지난 코드: 지금 코드}, 나뉘거나 합쳐져 앞뒤를 견줄 수 없는 지금 코드들)
    """
    to, broken = {}, set()
    for before, now in zip(pops, pops[1:]):
        old, new = before.loc[before.index.difference(now.index)], now.loc[now.index.difference(before.index)]
        one, many = same(old, new)
        step = one | {k: v[0] for k, v in many.items() if v}
        fresh = [c for c in new.index if c not in one.values()]
        for c in fresh:  # 새로 생긴 동과, 같은 시군구에서 그 달에 사람이 크게 준 동은 견주지 않는다
            kin = now[(now["sigungu"] == now.at[c, "sigungu"]) & now.index.isin(before.index) & (now.index.str[:5] == c[:5])].index
            broken |= {c} | {k for k in kin if now.at[k, "total"] < before.at[k, "total"] * .8}
        to = {k: step.get(v, v) for k, v in to.items()} | step
        broken = {step.get(c, c) for c in broken}
    return to, broken


def parent(name):
    """「해룡면신대출장소」 → 「해룡면」. 출장소의 가게는 본 읍 · 면으로 잡혀 있어 합쳐야 맞다."""
    if name == "삼랑진임천출장소":
        return "삼랑진읍"
    m = re.match(r"(.+?[읍면])[가-힣]+출장소$", name)
    return m[1] if m else name


def tidy(name):
    """「이문제1동」 → 「이문1동」, 「숭의1.3동」 → 「숭의1·3동」."""
    return re.sub(r"제(?=\d)", "", name).replace(".", "·")


def build(root, homes=None, today=None, rooms=None):
    pop, store, job = (files(root, n) for n in ("population", "stores", "work"))
    month = max(pop)
    ago = f"{int(month[:4]) - 1}{month[4:]}"
    span = [m for m in pop if min(ago, max(store), max(job)) <= m <= month]
    tables = {m: read(pop[m]).set_index("dong") for m in span}
    now = tables[month]
    to, broken = trace(list(tables.values()))
    out = now[["sido", "sigungu", "name", "total", "male"]].copy()
    for a in OLD:
        cols = [a] if a in AGES else AGES[8:]
        out[a] = sum(now[f"{s}_{c}"] for s in "mf" for c in cols)
    code = lambda t: t["dong"].map(lambda c: to.get(c, c))  # noqa: E731
    if ago in tables:
        old = tables[ago].reset_index()
        out["prev"] = old.groupby(code(old))["total"].sum()
    else:
        out["prev"] = float("nan")
    s, j = read(store[max(store)]), read(job[max(job)])
    s["dong"], j["dong"], s["mid"] = code(s), code(j), s["mid"].str.strip()
    if gone := (set(BIG) - set(s["big"])) | (set(MID) - set(s["mid"])):  # 업종 이름이 바뀌면 그 업종이 모두 0곳으로 나온다
        raise ValueError(f"가게 표에 없는 업종: {sorted(gone)}")
    kinds = pd.concat([s.groupby("dong")["stores"].sum().rename("가게"),
                       s.pivot_table(index="dong", columns="big", values="stores", aggfunc="sum").reindex(columns=BIG),
                       s.pivot_table(index="dong", columns="mid", values="stores", aggfunc="sum").reindex(columns=MID)], axis=1).fillna(0)
    jobs = j.groupby("dong")["members"].sum().rename("일자리")

    # 출장소를 본 읍 · 면에 합친다
    out["name"] = out["name"].map(parent)
    head = out.reset_index().groupby(["sido", "sigungu", "name"], sort=False)["dong"].transform("min")
    home = dict(zip(out.index, head))
    out = out.assign(dong=head.values, bad=[c in broken for c in out.index])
    num = ["total", "male", *OLD, "prev"]
    late_all = set()
    out = out.reset_index(drop=True).groupby("dong", sort=False).agg({"sido": "first", "sigungu": "first", "name": "first", **{c: "sum" for c in num}, "bad": "any"})
    gu = {c[:5]: (r["sido"], r["sigungu"]) for c, r in out.iterrows()}
    extra = {}
    for t, cols in ((kinds, ["가게", *BIG, *MID]), (jobs.to_frame(), ["일자리"])):
        t = t.groupby(t.index.map(lambda c: home.get(c, c))).sum()
        # 새로 나뉜 동은 가게 · 일자리 자료가 아직 옛 동으로 잡혀 있다. 그런 동은 비우고 시군구 합계에만 넣는다
        late = {c for c in out.index[out["bad"]] if t.get(cols[0], pd.Series(dtype=float)).get(c, 0) == 0}
        late |= {c for c in out.index[out["bad"]] if any(c[:5] == x[:5] for x in late)}
        for c, r in t.iterrows():
            if c not in out.index or c in late:
                e = extra.setdefault(gu.get(c[:5]), {})
                for k in cols:
                    e[k] = e.get(k, 0) + r[k]
        out = out.join(t[cols])
        out[cols] = out[cols].fillna(0)
        out.loc[list(late), cols] = float("nan")
        late_all |= late
    extra.pop(None, None)  # 어느 시군구인지 모르는 것

    where = list(dict.fromkeys(zip(out["sido"], out["sigungu"])))
    val = lambda v: None if pd.isna(v) else int(v)  # noqa: E731
    cols = ["total", "male", *OLD, "prev", "가게", *BIG, *MID, "일자리"]
    rows = [[where.index((r["sido"], r["sigungu"])), tidy(r["name"]), *(val(r[c]) for c in cols)] for _, r in out.iterrows()]
    rows += [[where.index(k), "", *(0 for _ in range(len(num))), *(int(v.get(c, 0)) for c in ["가게", *BIG, *MID, "일자리"])] for k, v in extra.items()]
    raw = {"달": {"인구": month, "앞인구": ago if ago in tables else "", "가게": max(store), "일자리": max(job)},
           "시군구": [[a, b.strip()] for a, b in where], "칸": ["인구", "남자", *OLD, "앞인구", "가게", *BIG, *MID, "일자리"],
           "못견줌": [i for i, b in enumerate(out["bad"]) if b], "동": rows}
    # 이음표도 상가 목록에서 나와, 가게가 옛 동으로 잡힌 동은 집값과 월세도 나눌 수 없다
    row_of = {c: i for i, c in enumerate(out.index) if c not in late_all}
    now_code = lambda c: home.get(to.get(c, c), to.get(c, c))  # noqa: E731
    for name, mod, folder in (("집값", homes_mod, homes), ("방", rooms_mod, rooms)):
        if folder and (got := mod.build(root, folder, today, now_code, row_of)):
            raw[name] = got
    return raw


def main(argv=None):
    p = argparse.ArgumentParser(description="질문 화면에 내보낼 동네 표")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--homes", type=Path, help="아파트 실거래가 폴더. <시도 코드>/마다 릴리스 realty-data의 묶음을 푼 것")
    p.add_argument("--rooms", type=Path, help="오피스텔 · 빌라 전월세 폴더. <이름>/마다 릴리스 rent-data의 묶음을 푼 것")
    a = p.parse_args(argv)
    if not all(files(a.root, n) for n in ("population", "stores", "work")):
        print("표가 아직 모자람")
        return 0
    d = build(a.root, a.homes, dt.datetime.now(dt.timezone(dt.timedelta(hours=9))), a.rooms)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"내보낼 동네 표: {len(d['동']):,}줄, {a.out.stat().st_size / 1024:.0f}KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
