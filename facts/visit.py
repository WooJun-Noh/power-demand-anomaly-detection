"""축제 일정, 오일장이 서는 날, 도서관과 박물관이 여는 시간, 자연휴양림, 관광지를 ask/visit.json(축제 · 시장)과 ask/culture.json(도서관 · 박물관 · 휴양림 · 관광지)으로 낸다. .github/workflows/visit.yml이 부른다.

    python -m facts.visit --spots facts.json --old . --out .

모두 공공데이터포털의 전국 표준데이터라 로그인이나 활용신청 없이 받는다(받는 법은 facts/around.py의 standard). 축제와 도서관, 박물관은 지자체가 적어 올린 것이라 늦게 고치거나 틀린 줄이 있다.
말이 안 되는 줄(끝이 시작보다 앞, 넉 달이 넘는 축제)은 버리고, 같은 축제를 두 기관이 올렸으면 늦게 고친 쪽을 쓴다.
"""

import argparse
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from analyst.sources.base import now_kst
from facts.around import edited, placed, sphere, standard
from places import portal

PK = {"축제": "15013104", "시장": "15012894", "도서관": "15013109", "박물관": "15017323", "휴양림": "15013111", "관광지": "15021141"}
FEWEST = {"축제": 700, "시장": 1200, "도서관": 3000, "박물관": 850, "휴양림": 150, "관광지": 700}
LONGEST = 120  # 일. 「1월 1일~12월 31일」은 날을 아직 정하지 않고 적은 것이다
SIDO = {"전라남도": "전남광주", "광주광역시": "전남광주", "충청북도": "충북", "충청남도": "충남", "전라북도": "전북", "경상북도": "경북", "경상남도": "경남"}
OLD_GU = {"중구", "동구", "서구"}  # 2026년 7월에 없어진 인천의 구. 주소로는 새 구를 알 수 없어 자리로 정한다
DAYS = "월화수목금토일"


def where(address):
    """「경기도 수원시 장안구 송죽동 …」을 「경기 수원시 장안구」로. 시군구를 모르면 빈 글."""
    w = str(address).split()
    if not w:
        return ""
    side = SIDO.get(w[0]) or w[0][:4 if w[0].startswith("전남광주") else 2]
    if side == "세종":
        return "세종"
    if len(w) < 2 or not re.fullmatch(r"[가-힣]+[시군구]", w[1]):
        return ""
    return f"{side} {w[1]}" + (f" {w[2]}" if len(w) > 2 and w[1].endswith("시") and re.fullmatch(r"[가-힣]{1,4}구", w[2]) else "")


def new_gu(name, text):
    """자리를 적지 않은 옛 인천의 구를 이름과 길 이름으로. 동구는 모두 제물포구가 됐고, 중구에서는 영종도가, 서구에서는 검단이 따로 나왔다."""
    return "" if not name else "인천 " + {"동구": "제물포구", "중구": "영종구" if re.search(r"영종|하늘|찬들로|은하수로|용유|운서", text) else "제물포구",
                                        "서구": "검단구" if re.search(r"검단|마전|원당|완정로|오동로|왕길|불로|당하", text) else "서해구"}[name.split()[1]]


def settle(names, d, spots):
    """주소로 시군구를 모르는 것과 옛 인천의 구를, 자리에서 가장 가까운 동네의 시군구로 채운다."""
    keys, home = list(spots), sphere(pd.DataFrame(list(spots.values()), columns=["경도", "위도"]))
    out = []
    for n, (_, r) in zip(names, d.iterrows()):
        if not n or n.startswith("인천 ") and n.split()[1] in OLD_GU:
            at_ = placed(pd.DataFrame([{"경도": r["경도"], "위도": r["위도"]}]))
            n = where(keys[int(np.argmin(((home - sphere(at_)) ** 2).sum(1)))].replace("|", " ")) if len(at_) else new_gu(n, " ".join(map(str, r)))
        out.append(n)
    return out


def at(r):
    """자리 [경도, 위도]. 우리나라 밖이거나 비었으면 None 둘."""
    p = placed(pd.DataFrame([{"경도": r["경도"], "위도": r["위도"]}]))
    return [round(float(p["경도"].iloc[0]), 3), round(float(p["위도"].iloc[0]), 3)] if len(p) else [None, None]


def clean(s, most=60):
    s = re.sub(r"\s+", " ", str(s).replace("+", ", ")).strip(" ,")
    s = s.replace("<", "「").replace(">", "」")
    return s if len(s) <= most else s[:most].rsplit(" ", 1)[0].rstrip(" ,") + "…"


def count(x):
    x = pd.to_numeric(x, errors="coerce")
    return 0 if pd.isna(x) else int(x)


def same(name):
    """해마다 바뀌는 말을 뗀 이름. 「제8회 수성빛예술제」 「2026 수성빛예술제」는 같은 축제다."""
    return re.sub(r"제?\s*\d+\s*회|20\d\d\s*년?|[^가-힣A-Za-z\d]", "", name)


def festivals(d, spots, today):
    d = d.assign(시작=pd.to_datetime(d["FSTVL_START_DATE"], errors="coerce"), 끝=pd.to_datetime(d["FSTVL_END_DATE"], errors="coerce"))
    d = d[(d["끝"] >= d["시작"]) & ((d["끝"] - d["시작"]).dt.days <= LONGEST) & (d["시작"] >= pd.Timestamp(today.year - 2, 1, 1))].copy()
    d["곳"] = settle([where(a) or where(b) or where(c) for a, b, c in zip(d["RDNMADR"], d["LNMADR"], d["INSTT_NM"])], d, spots)
    d["뿌리"] = d["FSTVL_NM"].map(same)
    d["시도"] = [k.split()[0] if k else n[:2] for k, n in zip(d["곳"], d["INSTT_NM"])]
    d = d.sort_values(["REFERENCE_DATE", "곳"]).drop_duplicates(["뿌리", "시도", "시작"], keep="last")
    late = d[d["끝"] >= pd.Timestamp(today - timedelta(days=400))]
    d = pd.concat([late, d.sort_values("시작").drop_duplicates(["뿌리", "시도"], keep="last")]).loc[lambda x: ~x.index.duplicated()]
    # 이름만 조금 다르고 날과 곳이 같은 것(「해넘이 축제」와 「왜목마을 해넘이 축제」)은 남긴다. 다른 행사일 수 있다
    return [[clean(r["FSTVL_NM"], 40), f"{r['시작']:%Y-%m-%d}", f"{r['끝']:%Y-%m-%d}", r["곳"] or r["시도"], clean(r["OPAR"], 40), clean(r["FSTVL_CO"], 70), clean(r["PHONE_NUMBER"], 30).split(",")[0]]
            for _, r in d.sort_values(["시작", "끝", "FSTVL_NM"]).iterrows()]


def markets(d, spots):
    """시장마다 [이름, 곳, 동까지의 주소, 서는 날의 끝자리(「27」은 2일과 7일, 늘 열면 빈 글), 가게 수, 주차장, 경도, 위도, 늘 여는 가게도 있는지]."""
    d = d.assign(곳=settle([where(a) or where(b) for a, b in zip(d["LNMADR"], d["RDNMADR"])], d, spots))
    out = []
    for _, r in d.iterrows():
        nums = sorted({int(x) % 10 for x in re.findall(r"\d+", r["MRKT_ESTBL_CYCLE"])})
        town = next((x for x in r["LNMADR"].split()[1:] if re.fullmatch(r"[가-힣\d]+(?:동|읍|면|가|리)", x)), "")
        out.append([clean(r["MRKT_NM"], 30), r["곳"], town, "".join(map(str, nums)), count(r["STOR_NUMBER"]), int(r["PRKPLCE_YN"] == "Y"), *at(r), int("상설" in r["MRKT_TYPE"])])
    return sorted(out, key=lambda x: (x[1], x[0]))


def shut(text):
    """쉬는 날 글을 요일 번호로. 「월+법정공휴일」 → 「0H」. H는 공휴일, N은 새해 첫날, M은 설과 추석, ?는 여기서 못 가리는 것(「둘째 월요일」 「전시마다 다름」). 휴관하고 있으면 「X」."""
    raw = str(text).strip()
    t = " ".join(re.sub(r"\([^()]*\)|\[[^\[\]]*\]", " ", re.sub(r"(?<!\d)\d\)", " ", raw)).split())
    if re.fullmatch(r"(?:현재\s*|임시\s*|장기\s*)?(?:휴관|휴무|폐관|폐쇄)\s*중?", t) or re.search(r"휴관\s*중|폐관|공사로", t):
        return "X"
    out = set()
    if re.search(r"(?<!\d)1\s*[월.]\s*1\s*일?(?!\d)|신정|새해", raw):
        out.add("N")
    if re.search(r"설|추석|명절", raw):
        out.add("M")
    if re.search(r"공휴일|국경일", re.sub(r"일요일\s*[을를]?\s*제외한?\s*", "", t)) and not re.search(r"공휴일\s*(?:은|에는)?\s*(?:정상|개관|운영|제외)", t):
        out |= {"H", "N", "M"}
    t = re.sub(r"\d+\s*월\s*\d+\s*일|\d+\s*월", " ", t)
    some = re.findall(rf"(?:첫|둘|셋|넷|다섯|\d|격|마지막|홀수|짝수)\S*\s*(?:주|째)?\s*\S*?([{DAYS}])요일", t)  # 「매월 둘째, 넷째 월요일」은 매주가 아니다
    for w in re.split(r"[+,/·ㆍ、&\s]+|및|와|과", re.sub(r"매주\s*", " ", t)):
        w = w if re.fullmatch(rf"[{DAYS}]{{1,3}}|[{DAYS}]요일", w) else re.sub(r"(?:은|는|에|마다)?\s*(?:정기)?(?:휴관|휴무|휴실)?(?:일)?$", "", w)
        if re.fullmatch(rf"[{DAYS}]{{1,3}}(?:요일)?", w) and w != "월일":
            out |= {str(DAYS.index(c)) for c in w.removesuffix("요일")}
        elif w == "주말":
            out |= {"5", "6"}
    if some:
        out = out - {str(DAYS.index(c)) for c in some} | {"?"}
    if not out and not re.search(r"무휴|상시|없음", raw):
        out.add("?")
    return "".join(sorted(out))


def span(a, b):
    """「09:00」 「18:00」 → 「0900-1800」. 적지 않았거나(00:00~00:00) 말이 안 되면 빈 글."""
    a, b = (re.sub(r"\D", "", str(x)).zfill(4)[:4] for x in (a, b))
    b = "2400" if b in ("2359", "0000") and a != "0000" else b
    return f"{a}-{b}" if a < b <= "2400" else ""


def libraries(d, spots):
    """도서관마다 [이름, 곳, 갈래(공 · 작 · 어 · 다른 것), 평일, 토요일, 일요일과 공휴일, 쉬는 날, 쉬는 날의 글, 자리 수, 전화, 경도, 위도, 고친 달]."""
    d = d.assign(곳=settle([where(a) or where(f"{b} {c}") for a, b, c in zip(d["RDNMADR"], d["CTPRVN_NM"], d["SIGNGU_NM"])], d, spots))
    d["LBRRY_NM"] = d["LBRRY_NM"].str.replace(r"^(?:\S*교육청\s*)+(?=\S{3})", "", regex=True)  # 「인천광역시교육청 인천광역시교육청부평도서관」
    d = d[~d["LBRRY_SE"].str.startswith("학교") & ~d["LBRRY_NM"].str.contains(r"(?:초등|중|고등)학교")].copy()  # 영동군만 학교 도서관을 올렸고, 주민이 쓰는 곳이 아니다
    d.loc[d["LBRRY_NM"].str.contains("작은"), "LBRRY_SE"] = "작은도서관"  # 「공공도서관」으로 올린 작은도서관이 예순 곳쯤 있다
    d = d.sort_values("REFERENCE_DATE").assign(뿌리=d["LBRRY_NM"].str.replace(r"\s", "", regex=True)).drop_duplicates(["뿌리", "곳"], keep="last")
    return sorted(([clean(r["LBRRY_NM"], 30), r["곳"], r["LBRRY_SE"][:1], span(r["WEEKDAY_OPER_OPEN_HHMM"], r["WEEKDAY_OPER_COLSE_HHMM"]), span(r["SAT_OPER_OPER_OPEN_HHMM"], r["SAT_OPER_CLOSE_HHMM"]), span(r["HOLIDAY_OPER_OPEN_HHMM"], r["HOLIDAY_CLOSE_OPEN_HHMM"]),
                    shut(r["CLOSE_DAY"]), clean(r["CLOSE_DAY"], 50), count(r["SEAT_CO"]), clean(r["PHONE_NUMBER"], 20), *at(r), r["REFERENCE_DATE"][:7]] for _, r in d.iterrows()), key=lambda x: (x[1], x[0]))


def museums(d, spots):
    """박물관과 미술관마다 [이름, 곳, 갈래(국립 · 공립 · 사립 · 대학), 평일, 공휴일, 쉬는 날, 쉬는 날의 글, 어른 요금(따로 적었으면 None), 전화, 경도, 위도, 고친 달]."""
    d = d.assign(곳=settle([where(a) or where(b) for a, b in zip(d["RDNMADR"], d["LNMADR"])], d, spots))
    d = d.sort_values("REFERENCE_DATE").assign(뿌리=d["FCLTY_NM"].str.replace(r"\s", "", regex=True)).drop_duplicates(["뿌리", "곳"], keep="last")
    out = []
    for _, r in d.iterrows():
        fee = pd.to_numeric(r["ADULT_CHRGE"], errors="coerce")
        unsure = fee == 0 and re.search(r"상이|다름|별도|유료|변동|\d{3,}\s*원|전시", r["ETC_CHRGE_INFO"])
        out.append([clean(r["FCLTY_NM"], 30), r["곳"], r["FCLTY_TYPE"], span(r["WEEKDAY_OPER_OPEN_HHMM"], r["WEEKDAY_OPER_COLSE_HHMM"]), span(r["HOLIDAY_OPER_OPEN_HHMM"], r["HOLIDAY_CLOSE_OPEN_HHMM"]), shut(r["RSTDE_INFO"]), clean(r["RSTDE_INFO"], 50),
                    None if pd.isna(fee) or unsure else int(fee), clean(r["OPER_PHONE_NUMBER"] or r["PHONE_NUMBER"], 20), *at(r), r["REFERENCE_DATE"][:7]])
    return sorted(out, key=lambda x: (x[1], x[0]))


def entry(text):
    """휴양림이 적은 입장료 글에서 어른 한 사람의 값. 방값만 적었거나 알 수 없으면 None."""
    t = re.sub(r"[\s,]", "", str(text))
    if re.fullmatch(r"\d{1,5}원?", t):
        return int(t.rstrip("원"))
    if m := re.search(r"(?:어른|성인|일반인?|관람객|입장료)[^\d]{0,8}(\d{3,5})(?!\d)", t):
        return int(m[1])
    return 0 if re.match(r"무료|없음|무$|별도입장료없음", t) else None


def woods(d, spots):
    """자연휴양림마다 [이름, 곳, 갈래(국유림 · 공유림 · 사유림), 어른 입장료(모르면 None), 숙박되는지, 갖춘 것, 전화, 경도, 위도, 고친 달]. 쉬고 있다고 적은 곳은 뺀다."""
    d = d[~d["RCRFRST_NM"].str.contains("휴장|미운영|폐장|산림욕장$")].copy()
    d["RCRFRST_NM"] = d["RCRFRST_NM"].str.replace(r"\s*\([^()]*\)$", "", regex=True).str.replace(r"\s+(?=자연|휴양림)", "", regex=True).str.strip()
    d["곳"] = settle([where(a) for a in d["RDNMADR"]], d, spots)
    d = d.sort_values("REFERENCE_DATE").assign(뿌리=d["RCRFRST_NM"].str.replace(r"\s", "", regex=True)).drop_duplicates(["뿌리", "곳"], keep="last")
    return sorted(([clean(r["RCRFRST_NM"], 30), r["곳"], r["RCRFRST_TYPE"], entry(r["ADMFEE"]), int(r["STAYNG_POSBL_YN"] == "Y"), clean(r["MAIN_FCLTY_NM"], 90), clean(r["TELEPHONE_NUMBER"], 20), *at(r), r["REFERENCE_DATE"][:7]] for _, r in d.iterrows()), key=lambda x: (x[1], x[0]))


def intro(text):
    """지자체가 적은 소개에서 앞의 한두 문장. 「박물관」처럼 갈래만 적은 것은 버린다."""
    t = clean(re.sub(r"\([^()]*[一-龥][^()]*\)", "", str(text)), 400)
    if len(t) < 8:
        return ""
    if len(t) > 70 and (m := re.match(r".{12,70}?(?:다\.|(?<=[가-힣])\.(?=\s))", t)):
        return m[0]
    return clean(t, 70)


def sights(d, spots):
    """관광지마다 [이름, 곳, 갈래(관광지 · 관광단지), 소개, 전화, 경도, 위도, 고친 달]. 같은 곳을 두 번 올렸으면 늦게 고친 쪽을 쓴다.
    주차할 수 있는 수는 광양시가 모든 곳을 1,000대로 적는 등 믿기 어려워 담지 않는다."""
    d = d[~d["TRRSRT_NM"].str.contains("육교$|캠퍼스$|공동어시장$")].copy()
    d["TRRSRT_NM"] = d["TRRSRT_NM"].str.replace("구)", "옛 ", regex=False).str.replace(r"(?<=[가-힣])\s+(?=(?:국민)?관광지$)", "", regex=True).str.strip()
    d["곳"] = settle([where(a) or where(b) or where(c) for a, b, c in zip(d["RDNMADR"], d["LNMADR"], d["INSTT_NM"])], d, spots)
    d = d.sort_values("REFERENCE_DATE").assign(뿌리=d["TRRSRT_NM"].str.replace(r"[^가-힣A-Za-z\d]", "", regex=True)).drop_duplicates(["뿌리", "곳"], keep="last")
    return sorted(([clean(r["TRRSRT_NM"], 30), r["곳"], r["TRRSRT_SE"], intro(r["TRRSRT_INTRCN"]), clean(r["PHONE_NUMBER"], 20), *at(r), r["REFERENCE_DATE"][:7]] for _, r in d.iterrows()), key=lambda x: (x[1], x[0]))


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--spots", type=Path, required=True, help="data 브랜치의 ask/facts.json. 동네의 자리를 읽는다")
    p.add_argument("--old", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    old = {n: json.loads(f.read_text(encoding="utf-8")) if (f := a.old / f"{n}.json").exists() else {} for n in ("visit", "culture")}
    today = now_kst().date()
    if not portal.reachable():
        late = (today - date.fromisoformat(old["visit"]["날"])).days if old["visit"].get("날") else 0
        print(f"::warning::이 기계에서는 포털에 닿지 않음(마지막으로 받은 지 {late}일)")
        return 1
    spots = json.loads(a.spots.read_text(encoding="utf-8"))["동"]["곳"]
    make = {"축제": lambda d: festivals(d, spots, today), "시장": lambda d: markets(d, spots), "도서관": lambda d: libraries(d, spots), "박물관": lambda d: museums(d, spots), "휴양림": lambda d: woods(d, spots), "관광지": lambda d: sights(d, spots)}
    bad, out = 0, {"visit": {"날": today.isoformat(), "판": {}}, "culture": {"날": today.isoformat(), "판": {}}}
    for k, pk in PK.items():
        side = "visit" if k in ("축제", "시장") else "culture"
        was = old[side]
        try:
            rows = make[k](standard(pk))
            if len(rows) < FEWEST[k]:
                raise ValueError(f"{k}이 {len(rows)}곳뿐")
            lost = sum(not r[3 if k == "축제" else 1] for r in rows)
            if lost > .03 * len(rows):
                raise ValueError(f"{k} {lost}곳이 어느 시군구인지 모름")
            out[side][k], out[side]["판"][k] = rows, edited(pk)
            print(k, f"{len(rows):,}곳, 곳을 모르는 것 {lost}")
        except Exception as e:  # noqa: BLE001 — 하나가 막히면 그것만 옛것을 쓴다
            bad += 1
            print(f"::warning::{k}: {type(e).__name__} {e}"[:300])
            if k in was:
                out[side][k], out[side]["판"][k] = was[k], was["판"].get(k, "")
    for n, d in out.items():
        if len(d) > 2:
            d["실행"] = os.environ.get("GITHUB_RUN_ID", "")  # 다음 기계가 이 실행에서 이미 받았는지 본다. 날짜로 보면 같은 날 손으로 다시 돌린 것이 건너뛰어진다
            (a.out / f"{n}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print(n, f"{(a.out / f'{n}.json').stat().st_size:,}바이트")
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main())
