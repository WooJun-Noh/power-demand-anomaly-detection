"""흐름(flows.py)을 바로 재는 수치와, 회사마다 무슨 사업을 하는지 적은 글을 받는다. 비공개 저장소(business-data)의 clues 브랜치와 릴리스 news-titles에 쌓는다.

    python -m part6_ahead.flows_nums index --out 폴더            # index_days.parquet: 국내 ETF가 따라가는 지수들의 날마다의 값(2020년부터)
    python -m part6_ahead.flows_nums bank --out 폴더             # bank_months.parquet: 한국은행의 품목별 수출 물가 · 수출액, 통화량
    python -m part6_ahead.flows_nums home --out 폴더             # home_months.parquet: 시군구마다의 이사, 미분양, 착공과 준공, 집을 산 사람의 사는 곳(KOSIS). --words 착공처럼 하나만 받을 수도 있다
    python -m part6_ahead.flows_nums about --stocks 폴더 --out 폴더 --year 2025 --part 0/4   # about_2025_0.parquet: 사업보고서의 「사업의 내용」 앞부분

자료와 이용 조건
- ETF의 기초지수: 금융위원회 증권상품시세정보(공공데이터포털). 지수에는 제3자 권리가 있어 공개 저장소와 실행 기록에 값을 내지 않는다. 미국 지수는 같은 날짜의 줄에 그날 밤 끝나는 미국 장의 값이 들어 있으므로, 쓸 때 하루 늦춘다.
- 한국은행 경제통계시스템(ECOS), 금융감독원 OPEN DART: 출처를 밝히고 쓴다.
- 세인트루이스 연은의 FRED는 쓰지 않는다. 이용 조건이 기계를 배우게 하는 데 쓰는 것을 막는다.
"""

import argparse
import io
import os
import re
import signal
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from itertools import pairwise
from pathlib import Path

import pandas as pd

from analyst.sources.base import fetch_all_pages, find_key, now_kst, service_key

KEEP = 7000  # 사업의 내용에서 남길 글자 수
TABLES = {"수출물가": ("402Y014", "M"), "수출금액": ("403Y001", "M"), "수입물가": ("401Y015", "M"), "통화량": ("161Y005", "M"), "생산자물가": ("404Y014", "M")}

WORLD = {  # 환율을 볼 때(won.py) 쓰는 나라 사이의 달 자료. 1995년부터
    "달러에 견준 값": "731Y005", "원화 값": "731Y006", "국제수지": "301Y013", "경상수지": "301Y017", "외환보유액": "732Y001", "나라마다 외환보유액": "902Y014", "정책금리": "902Y006", "국제금리": "902Y023", "시장금리": "721Y001", "나라마다 주가": "902Y002", "해외 투자": "901Y060", "주식 산 사람": "901Y055", "교역조건": "403Y005", "원자재": "902Y003",
}
EARLY = {  # 무엇이 먼저 움직이는지 볼 때(early.py) 쓰는 나라 전체의 달 자료. 2000년부터
    "경기지수": "901Y067", "소비자동향": "511Y002", "기업경기": "512Y013", "기업경기 전망": "512Y014", "경제심리": "513Y001", "연체율": "901Y054", "새 연체율": "901Y124", "주식시장": "901Y014", "증시 둘레 돈": "901Y056", "주식 산 사람": "901Y055", "카드": "601Y002",
    "소매판매": "901Y100", "가게 종류별 판매": "901Y098", "서비스업": "901Y038", "전산업": "901Y033", "가동률": "901Y025", "재고율": "901Y026", "설비투자": "901Y066", "기계수주": "901Y018", "건설수주": "901Y020", "건설기성": "901Y104", "건축착공": "901Y103", "건축허가": "901Y037", "주택인허가": "901Y105", "미분양": "901Y074",
    "집값": "901Y062", "전세값": "901Y063", "실거래가": "901Y089", "경제활동": "901Y027", "고용보험": "901Y083", "실업급여": "901Y084", "자동차": "901Y099", "전력": "901Y019", "원자재": "902Y003", "다른 나라 주가": "902Y002", "다른 나라 금리": "902Y023", "교역조건": "403Y005", "업권별 가계대출": "151Y002", "쓰임별 가계대출": "151Y005", "지역 연체율": "141Y005", "새 회사": "901Y126", "비은행 대출금리": "121Y007",
}

# 흐름을 날마다 재는 지수: 흐름 → (지수 이름이나 그 지수를 따라가는 국내 ETF의 코드, 오르면 그 흐름이 강해지는가). 지수에 몇 해씩 빈 곳이 있으면 ETF의 값을 쓴다. 미국 · 유럽 지수는 쓸 때 하루 늦춘다(HERE가 아닌 것)
GAUGE = {
    "AI · 데이터센터 투자": ("NASDAQ 100 Technology Sector Index", 1), "엔비디아와 AI 칩": ("381180", 1), "파운드리 경쟁": ("381180", 1), "로봇과 자동화": ("ROBO Global Robotics & Automation UCITS Price Return Index", 1), "소프트웨어와 클라우드": ("381170", 1),
    "자율주행": ("390400", 1), "전기차 수요": ("390400", 1), "국제 유가": ("S&P GSCI Crude Oil Index ER", 1), "중동 정세": ("S&P GSCI Crude Oil Index ER", 1), "자원 개발과 큰 사업": ("S&P Oil & Gas Exploration & Production Select Industry Index(PR)", 1), "구리와 비철금속": ("138910", 1), "전력망과 변압기": ("200030", 1),
    "금과 은": ("139320", 1), "곡물과 식품 원료": ("S&P GSCI Agriculture Enhanced Index(ER)", 1), "미국 금리": ("S&P Ultra T-Bond Futures Index(ER)", -1), "미국 재정과 정치": ("S&P 10-Year U.S. Treasury Note Futures(ER)", -1), "한국 금리": ("10년국채선물지수", -1), "보험 업황": ("10년국채선물지수", -1), "환율": ("미국달러선물지수", 1), "엔화와 일본 금리": ("엔선물지수", 1),
    "중국 경기와 부양책": ("FTSE China A50 Index", 1), "중국인 관광과 한한령": ("FnGuide 중국내수테마 지수", 1), "유럽 경기와 정치": ("EURO STOXX 50 Index", 1), "신흥국 생산 기지": ("VN30 Index(PR)", 1), "미국 소비": ("354350", 1), "경기와 성장": ("FTSE Russell 2000 Index", 1), "증시로 드는 돈": ("코스피", 1), "신약 허가와 기술 수출": ("185680", 1), "바이오시밀러와 위탁 생산": ("NASDAQ Biotechnology 지수(시장가격지수)", 1),
    "비만약": ("S&P Global 1200 Health Care Index", 1), "화장품 수출": ("WISE 화장품 지수", 1), "K팝과 드라마": ("WISE 미디어컨텐츠 지수", 1), "게임 규제와 새 게임": ("FnGuide 게임 산업 지수", 1), "여행과 항공": ("WISE 여행레저 지수", 1), "철강 값과 수요": ("KRX 철강", 1), "석유화학 업황": ("KRX 에너지화학", 1), "해운 운임": ("KRX 운송", 1), "은행과 빚의 위험": ("KRX 은행", -1), "부동산 PF와 건설 위기": ("KRX 건설", -1),
    "태양광과 풍력": ("377990", 1), "수소": ("367770", 1), "통신망 투자": ("367740", 1), "리튬과 니켈 값": ("WISE 2차전지 테마 지수", 1), "메모리 값": ("KRX 반도체", 1), "자동차 판매": ("KRX 자동차", 1),
}
HERE = re.compile(r"^(?:\d{6}$|KRX|코스피|코스닥|FnGuide|WISE|10년국채|미국달러선물|엔선물|FTSE China|VN30)")  # 우리 장이 닫힐 때 이미 정해진 것


def gauges(f, etf, days):
    """날 × 흐름: 그날 우리 장이 닫힐 때까지 알 수 있던 지수의 로그 값. 부호는 흐름이 강해지는 쪽."""
    import numpy as np
    d = pd.read_parquet(f)
    d = d[d["지수"].isin([v[0] for v in GAUGE.values()])].pivot(index="날", columns="지수", values="값")
    e = pd.read_parquet(etf, columns=["날", "코드", "종가"])
    e = e[e["코드"].isin([v[0] for v in GAUGE.values()])].pivot(index="날", columns="코드", values="종가")
    d = np.log(d.join(e, how="outer").reindex(days, method="ffill", limit=5))
    return pd.DataFrame({k: d[n].shift(0 if HERE.match(n) else 1) * sign for k, (n, sign) in GAUGE.items() if n in d})


def index(key, begin):
    """날 × 지수 이름. 지수마다 그것을 따라가는 ETF 가운데 아무것이나의 줄에서 값을 읽는다."""
    from part5_money.etf import ROWS, URL
    now = pd.Timestamp(now_kst().date()) + pd.Timedelta(days=1)
    cut = [*pd.date_range(begin, now, freq="30D"), now]

    def part(ab, tries=5):
        for n in range(tries):
            try:
                out = []
                for p in fetch_all_pages(URL, {"serviceKey": key, "resultType": "json", "beginBasDt": f"{ab[0]:%Y%m%d}", "endBasDt": f"{ab[1]:%Y%m%d}"}, rows=ROWS):
                    items = find_key(p, "item") or []
                    out += [(x["basDt"], (x.get("bssIdxIdxNm") or "").strip(), x.get("bssIdxClpr")) for x in (items if isinstance(items, list) else [items])]
                return out
            except RuntimeError:
                if n == tries - 1:
                    raise
                time.sleep(20 * (n + 1))

    with ThreadPoolExecutor(5) as ex:
        d = pd.DataFrame([x for g in ex.map(part, [(a, b) for a, b in pairwise(cut) if a < b]) for x in g], columns=["날", "지수", "값"])
    d["값"] = pd.to_numeric(d["값"], errors="coerce")
    d = d[(d["값"] > 0) & (d["지수"] != "")]
    return d.assign(날=pd.to_datetime(d["날"])).groupby(["날", "지수"])["값"].median().reset_index()


def bank(key, tables=None, begin="201501"):
    """(표, 항목, 기준, 달, 값). 항목마다 물으면 한국은행이 잠시 막으므로 표를 통째로 받는다."""
    from facts.stats import ECOS, fetch
    out = []
    for name, (table, cycle) in (tables or TABLES).items():
        start, total = 1, 1
        while start <= total:
            try:
                d = fetch(f"{ECOS}/{key}/json/kr/{start}/{start + 2999}/{table}/{cycle}/{begin}/{now_kst():%Y%m}", wait=60)
            except (OSError, ValueError) as e:  # 한 표가 안 된다고 이미 받은 것까지 버리지 않는다. 덜 받은 표는 쓰지 않는다
                print(f"::warning::{name} 못 받음 {type(e).__name__}", flush=True)
                out = [r for r in out if r[0] != name]
                break
            if "StatisticSearch" not in d:
                print(name, "못 받음", d.get("RESULT"), flush=True)
                break
            rows, total = d["StatisticSearch"]["row"], int(d["StatisticSearch"]["list_total_count"])
            out += [(name, (r["ITEM_NAME1"] or "").strip(), " / ".join((r.get(f"ITEM_NAME{n}") or "").strip() for n in (2, 3) if r.get(f"ITEM_NAME{n}")), r["TIME"], float(r["DATA_VALUE"])) for r in rows if r["DATA_VALUE"] not in (None, "", "-")]
            start += len(rows)
            time.sleep(1.5)
        print(name, "줄", total, flush=True)
    return pd.DataFrame(out, columns=["표", "항목", "기준", "달", "값"])


MOST = 20000  # 줄이 이보다 많은 표는 업종 · 지역마다의 것을 빼고 전체만 받는다
WHOLE = re.compile(r"^(?:전체|전산업|전 산업|총지수|총계|합계|계|전국|원지수|원계열|모두|전 ?업종|예금은행)$")


def narrow(rows):
    """StatisticItemList의 줄 → 주소 뒤에 붙일 항목. 첫 갈래는 모두(?), 나머지 갈래는 전체를 뜻하는 것 하나. 갈래가 하나뿐이면 좁히지 않는다."""
    groups = {}
    for r in rows:
        groups.setdefault(r["GRP_CODE"], {})[r["ITEM_CODE"]] = (r["ITEM_NAME"] or "").strip()
    codes = ["%3F"]
    for g in sorted(groups)[1:]:
        codes.append(next((c for c, n in groups[g].items() if WHOLE.search(n)), next(iter(groups[g]))))
    return "/" + "/".join(codes) if len(codes) > 1 else ""


@contextmanager
def hold(seconds):
    """이 안의 일이 seconds를 넘기면 TimeoutError로 끊는다."""
    def ring(*_):
        raise TimeoutError(f"{seconds}초")
    old = signal.signal(signal.SIGALRM, ring)
    signal.setitimer(signal.ITIMER_REAL, seconds, seconds)  # 안에서 다시 하는 부름도 끊게 되풀이한다
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def early(key, out, minutes=100, pause=1.5):
    """EARLY의 표를 하나씩 받아 저마다 파일로 둔다(early_번호.parquet). 받다가 끊겨도 받은 표는 남고, 이미 있는 표는 건너뛴다. 3분에 300번을 넘기지 않게 쉰다.
    urlopen의 timeout은 조금씩이라도 오는 답을 끊지 않으므로 한 번의 부름을 통째로 잰다(hold)."""
    from facts.stats import ECOS, fetch
    stop = time.time() + minutes * 60

    def ask(url):
        time.sleep(pause)
        with hold(90):
            return fetch(url, tries=3, wait=60)
    for name, code in EARLY.items():
        f = out / f"early_{code}.parquet"
        if f.exists():
            continue
        if time.time() > stop:
            print("시간이 다 됨", flush=True)
            break
        url, span, began = f"{ECOS}/{key}/json/kr", f"{code}/M/200001/{now_kst():%Y%m}", time.time()
        try:
            try:
                total = int(ask(f"{url}/1/1/{span}")["StatisticSearch"]["list_total_count"])
            except OSError:  # 줄이 너무 많으면 세는 것만으로도 답이 오지 않는다
                total = MOST + 1
            full, item = total, ""
            if total > MOST:
                item = narrow(ask(f"{url.replace('StatisticSearch', 'StatisticItemList')}/1/3000/{code}")["StatisticItemList"]["row"])
                total = int(ask(f"{url}/1/1/{span}{item}")["StatisticSearch"]["list_total_count"])
            got = []
            while len(got) < total:
                rows = ask(f"{url}/{len(got) + 1}/{len(got) + 3000}/{span}{item}")["StatisticSearch"].get("row") or []
                if not rows:  # 알려 준 수보다 실제로 주는 줄이 적은 표가 있다. 그대로 두면 끝없이 되묻는다
                    break
                got += rows
        except (OSError, ValueError, KeyError) as e:  # 한 표가 안 되면 넘어가고 다음에 다시 받는다
            print(f"::warning::{name} 못 받음 {type(e).__name__}", flush=True)
            continue
        rows = [(name, *((r.get(f"ITEM_NAME{n}") or "").strip() for n in (1, 2, 3)), r["TIME"], float(r["DATA_VALUE"])) for r in got if r["DATA_VALUE"] not in (None, "", "-")]
        pd.DataFrame(rows, columns=["표", "항목", "둘째", "셋째", "달", "값"]).to_parquet(f, compression="zstd", index=False)
        print(name, f"모두 {full:,}줄 가운데 {len(rows):,}줄, {time.time() - began:.0f}초", flush=True)


TOWN = {  # KOSIS 통계표: 이름 → (기관, 표, 고르는 것(None이면 나눈 갈래의 수를 스스로 찾는다), 한 번에 받을 달 수, 첫 달)
    "이동": ("101", "DT_1B26001_A01", {"objL1": "ALL", "itmId": "T10+T31+T32+T40+T50"}, 12, "201301"),
    "미분양": ("116", "DT_MLTM_2082", {"objL1": "ALL", "objL2": "ALL", "itmId": "ALL"}, 6, "201301"),
    "준공 뒤 미분양": ("116", "DT_MLTM_5328", {"objL1": "ALL", "objL2": "ALL", "objL3": "13102871088C.0001", "objL4": "13102871088D.0001", "itmId": "ALL"}, 6, "201301"),
    "착공": ("116", "DT_MLTM_5386", None, 6, "201101"),
    "준공": ("116", "DT_MLTM_5372", None, 6, "201101"),
    "매입자 거주지": ("408", "DT_408_2006_S0065", None, 6, "201301"),
    "거래 주체": ("408", "DT_408_2006_S0066", None, 6, "201301"),
    "매입자 나이": ("408", "DT_408_2006_S0077", None, 6, "201901"),
}


def shape(key, org, code):
    """그 표를 모두 달라고 할 때의 물음. 갈래가 몇 개인지 하나씩 늘려 가며 찾는다."""
    from facts.stats import fetch, table
    for n in range(1, 5):
        q = {f"objL{k}": "ALL" for k in range(1, n + 1)} | {"itmId": "ALL"}
        try:
            table(key, code, lambda u: fetch(u, tries=5, wait=120), org=org, prdSe="M", newEstPrdCnt=1, **q)
            return q
        except ValueError as e:
            said = str(e)[:120]
    print(code, said, flush=True)
    return None


def home(key, only=None):
    """집값에 쓸 시군구마다의 달 자료: (표, 지역 번호, 지역, 둘째 이름, 항목, 달, 값)."""
    from facts.stats import fetch, num, shift, table
    now, out = f"{now_kst():%Y%m}", []
    for name, (org, code, q, step, first) in TOWN.items():
        if only and name not in only or not (q := q or shape(key, org, code)):
            continue
        t, got = first, 0
        while t <= now:
            try:
                rows = table(key, code, lambda u: fetch(u, tries=5, wait=120), org=org, prdSe="M", startPrdDe=t, endPrdDe=min(shift(t, step - 1), now), **q)
            except ValueError as e:
                if "30" not in str(e)[:80]:  # 30은 그때의 자료가 없다는 뜻
                    print(name, t, str(e)[:120], flush=True)
                rows = []
            out += [(name, r["C1"], r["C1_NM"].strip(), " / ".join(r[c].strip() for c in ("C2_NM", "C3_NM", "C4_NM") if r.get(c)), r.get("ITM_NM", "").strip(), r["PRD_DE"], float(v)) for r in rows if (v := num(r["DT"])) is not None]
            got += len(rows)
            t = shift(t, step)
            time.sleep(.5)
        print(name, got, flush=True)
    return pd.DataFrame(out, columns=["표", "번호", "지역", "둘째", "항목", "달", "값"])


def look(key, words):
    """KOSIS에서 통계표를 찾는다. 이름과 번호, 기간만 찍는다."""
    import urllib.parse

    from facts.stats import fetch
    for w in words:
        d = fetch("https://kosis.kr/openapi/statisticsSearch.do?" + urllib.parse.urlencode({"method": "getList", "apiKey": key, "format": "json", "jsonVD": "Y", "searchNm": w, "resultCount": 12}))
        for r in d if isinstance(d, list) else []:
            print(w, "|", r.get("ORG_ID"), r.get("TBL_ID"), r.get("TBL_NM"), r.get("STRT_PRD_DE"), r.get("END_PRD_DE"), r.get("REC_TBL_SE"), flush=True)


def shelf(key):
    """한국은행 ECOS의 통계표 이름. 다달이 나오는 것만 번호와 함께 찍는다. 새 지표를 고를 때 쓴다."""
    from facts.stats import ECOS, fetch
    rows = fetch(f"{ECOS.replace('StatisticSearch', 'StatisticTableList')}/{key}/json/kr/1/2000")["StatisticTableList"]["row"]
    for r in rows:
        if r.get("SRCH_YN") == "Y" and "M" in (r.get("CYCLE") or "M"):
            print(r["STAT_CODE"], r["STAT_NAME"], flush=True)


def plain(body):
    """보고서 묶음 → 「사업의 내용」의 앞부분."""
    z = zipfile.ZipFile(io.BytesIO(body))
    raw = z.read(max(z.infolist(), key=lambda i: i.file_size).filename)
    for code in ("utf-8", "euc-kr"):
        try:
            s = raw.decode(code)
            break
        except UnicodeDecodeError:
            s = raw.decode("utf-8", "replace")
    at = [m.end() for m in re.finditer(r"<TITLE[^>]*>\s*(?:II|Ⅱ|2)\s*\.?\s*사업의\s*내용\s*</TITLE>", s)]
    if not at:
        at = [m.end() for m in re.finditer(r"사업의\s*내용\s*</", s)]
    if not at:
        return ""
    s = s[at[0]:at[0] + 400000]
    end = re.search(r"<TITLE[^>]*>\s*(?:III|Ⅲ|3)\s*\.?\s*재무에\s*관한", s)
    s = s[:end.start()] if end else s
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"&[a-z#0-9]+;", " ", s)).strip()[:KEEP]


def about(key, stocks, year, part):
    """그 회계연도의 사업보고서마다 [접수번호, 코드, 글]. 처음 낸 보고서를 쓴다."""
    from facts.dart import http_get
    f = pd.read_parquet(Path(stocks) / "filings.parquet")
    f = f[f["report_nm"].str.contains(rf"^사업보고서 \({year}\.") & (f["stock_code"].str.strip() != "")].sort_values("rcept_dt").drop_duplicates("stock_code").reset_index(drop=True)
    n, of = map(int, part.split("/"))
    f = f[f.index % of == n]

    def one(r):
        for n in range(4):
            try:
                return r.rcept_no, r.stock_code.strip(), plain(http_get("document.xml", key, rcept_no=r.rcept_no))
            except (RuntimeError, zipfile.BadZipFile, KeyError):
                time.sleep(5 * (n + 1))
        return r.rcept_no, r.stock_code.strip(), ""
    with ThreadPoolExecutor(6) as ex:
        return pd.DataFrame(list(ex.map(one, f.itertuples())), columns=["접수", "코드", "글"])


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["index", "bank", "about", "home", "look", "shelf", "early", "world"])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--stocks", type=Path)
    p.add_argument("--year", type=int)
    p.add_argument("--part", default="0/1")
    p.add_argument("--words", nargs="*")
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    if a.what == "index":
        f = a.out / "index_days.parquet"
        old = pd.read_parquet(f) if f.exists() else None
        d = index(service_key(), "2020-01-01" if old is None else old["날"].max() - pd.Timedelta(days=10))
        if old is not None:
            d = pd.concat([old, d]).drop_duplicates(["날", "지수"], keep="last")
        d.sort_values(["지수", "날"], ignore_index=True).to_parquet(f, compression="zstd", index=False)
        print("지수", d["지수"].nunique(), "날", d["날"].nunique())
    elif a.what == "bank":
        bank(os.environ["ECOS_KEY"].strip()).to_parquet(a.out / "bank_months.parquet", compression="zstd", index=False)
    elif a.what == "early":
        early(os.environ["ECOS_KEY"].strip(), a.out)
    elif a.what == "world":
        bank(os.environ["ECOS_KEY"].strip(), {k: (v, "M") for k, v in WORLD.items()}, "199501").to_parquet(a.out / "world_months.parquet", compression="zstd", index=False)
    elif a.what == "home":
        home(os.environ["KOSIS_KEY"].strip(), a.words).to_parquet(a.out / (f"home_{list(TOWN).index(a.words[0])}.parquet" if a.words else "home_months.parquet"), compression="zstd", index=False)
    elif a.what == "shelf":
        shelf(os.environ["ECOS_KEY"].strip())
    elif a.what == "look":
        look(os.environ["KOSIS_KEY"].strip(), a.words)
    else:
        d = about(os.environ["DART_KEY"].strip(), a.stocks, a.year, a.part)
        d.to_parquet(a.out / f"about_{a.year}_{a.part[0]}.parquet", compression="zstd", index=False)
        print(a.year, a.part, "회사", len(d), "글이 있는 곳", int((d["글"].str.len() > 300).sum()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
