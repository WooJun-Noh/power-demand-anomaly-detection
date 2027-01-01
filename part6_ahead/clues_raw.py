"""기사와 공시, 사람들의 생각을 숫자로 만든 것을 받아 비공개 저장소(business-data)의 clues 브랜치에 쌓는다. 앞날을 예측할 때 배우는 자료다.

    python -m part6_ahead.clues_raw mood --out 폴더        # mood.parquet: 한국은행 뉴스심리지수(날마다), 소비자동향 · 경제심리 · 기업경기(달마다)
    python -m part6_ahead.clues_raw topics --out 폴더      # topics.parquet: 금리 · 집값 · 유가 같은 주제마다 그날의 기사 수와 말투
    python -m part6_ahead.clues_raw filings --out 폴더     # filed_해.parquet: 모든 회사의 공시 목록(주요사항, 지분, 거래소 공시)
    python -m part6_ahead.clues_raw customs --out 폴더     # customs.parquet: 달이 끝나기 전에 나오는 10일 · 20일까지의 수출입
    python -m part6_ahead.clues_raw owners --out 폴더      # owners.parquet: 임원과 대주주가 사고판 주식 수
    python -m part6_ahead.clues_raw trades --out 폴더      # trades.parquet: 회사마다의 업종(한국표준산업분류 번호)

자료와 이용 조건
- 한국은행 경제통계시스템(ECOS): 출처를 밝히고 쓴다. 뉴스심리지수는 한국은행이 경제 기사의 문장을 골라 좋고 나쁨을 매긴 것이다. 지난 값도 새 방법으로 다시 낸 것이라 그때 그대로의 값은 아니다.
- GDELT Project의 DOC 2.0: 출처를 밝히면 쓰임에 제한이 없다. 기사의 제목이나 본문은 받지 않고 날마다의 수와 말투만 받는다. 2017년부터.
- 금융감독원 OPEN DART: 공시의 제목, 회사, 접수번호. 접수번호 앞 여덟 자리가 낸 날이고 시각은 없다.
- 관세청 보도자료(정책브리핑): 공공누리 제1유형(출처표시).
"""

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from analyst.sources.base import now_kst
from facts.dart import Stop, http_get, rows

ECOS = "https://ecos.bok.or.kr/api"
MOOD = {  # 이름: [표, 주기, 항목들]
    "뉴스심리": ("523Y001", "D", "A001"), "경제심리": ("513Y001", "M", "E1000"), "소비심리": ("511Y002", "M", "FME/99988"), "집값 전망": ("511Y002", "M", "FMFB/99988"), "옛 집값 전망": ("511Y002", "M", "FMDE/99988"),
    "금리 전망": ("511Y002", "M", "FMBG/99988"), "물가 전망": ("511Y002", "M", "FMFA/99988"), "경기 전망": ("511Y002", "M", "FMBB/99988"), "취업 전망": ("511Y002", "M", "FMBE/99988"), "옛 주식 전망": ("511Y002", "M", "FMDH/99988"),
    "업황 전망": ("512Y014", "M", "99988/BA"), "제조업 전망": ("512Y014", "M", "C0000/BA"), "수출 전망": ("512Y014", "M", "C0000/BM"), "원자재값 전망": ("512Y014", "M", "C0000/BN"), "판매값 전망": ("512Y014", "M", "C0000/BF"), "신규수주 전망": ("512Y014", "M", "C0000/BD")}
DOC = "https://api.gdeltproject.org/api/v2/doc/doc?"
TOPICS = {  # 이름: 묻는 말. 우리말 기사와 영어 기사를 따로 센다
    **{f"국내 {k}": f"{q} sourcelang:korean" for k, q in {"금리": "theme:ECON_INTEREST_RATES", "집값": "theme:ECON_HOUSING_PRICES", "물가": "theme:ECON_INFLATION", "유가": "theme:ECON_OILPRICE", "환율": "theme:ECON_CURRENCY_EXCHANGE_RATE", "증시": "theme:ECON_STOCKMARKET", "부도": "theme:ECON_BANKRUPTCY", "실업": "theme:UNEMPLOYMENT", "반도체": "semiconductor", "수출": "exports", "대출 규제": "(loan OR mortgage) regulation"}.items()},
    **{f"세계 {k}": f"{q} sourcelang:english" for k, q in {"금리": "theme:ECON_INTEREST_RATES", "물가": "theme:ECON_INFLATION", "유가": "theme:ECON_OILPRICE", "증시": "theme:ECON_STOCKMARKET", "반도체": "semiconductor", "관세": "tariffs", "금값": '"gold price"', "침체": "recession", "산유국": "OPEC"}.items()}}
KINDS = "BDEI"  # 주요사항보고, 지분공시, 기타공시, 거래소공시
PRESS = "https://www.korea.kr/briefing/pressRelease"


def fetch(url, tries=5, wait=10, head=None):
    """글. 주소에 열쇠가 들어 있을 수 있어 오류에는 종류만 적는다."""
    last = ""
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"} | (head or {})), timeout=90) as r:
                return r.read().decode("utf-8", "replace")
        except (urllib.error.URLError, OSError) as e:
            last = f"{type(e).__name__} {getattr(e, 'code', '')}"
        time.sleep(wait * (n + 1))
    raise RuntimeError(last)


def mood(key):
    """날 × 이름. 달마다의 것은 그달의 마지막 날에 적는다(조사한 달 안에 나온다. 기업경기의 전망은 앞달 말에 나오므로 앞달에 적는다)."""
    got, today = {}, now_kst()
    for name, (table, cycle, item) in MOOD.items():
        out, start = {}, 1
        first, last = ("20050101", f"{today:%Y%m%d}") if cycle == "D" else ("200301", f"{today.year + 1}12")
        while True:
            try:
                d = json.loads(fetch(f"{ECOS}/StatisticSearch/{key}/json/kr/{start}/{start + 9999}/{table}/{cycle}/{first}/{last}/{item}", wait=4)).get("StatisticSearch", {})
            except RuntimeError as e:
                print("::warning::못 받음:", name, e, flush=True)
                break
            r = d.get("row", [])
            out |= {x["TIME"]: float(x["DATA_VALUE"]) for x in r if x["DATA_VALUE"]}
            start += len(r)
            if not r or start > d["list_total_count"]:
                break
        if not out:
            print("::warning::비어 있음:", name)
            continue
        s = pd.Series(out)
        s.index = pd.to_datetime(s.index) if cycle == "D" else (pd.PeriodIndex([f"{t[:4]}-{t[4:]}" for t in s.index], freq="M") - int(table == "512Y014")).to_timestamp("M").normalize()
        got[name] = s
    return pd.DataFrame(got).sort_index().rename_axis("날")


def topics(old=None):
    """날 × (주제, 수 · 말투 · 전체). 오래 걸리므로 있던 것에는 지난 두 달만 새로 받아 잇는다."""
    end = now_kst() - pd.Timedelta(hours=9)
    begin = "20170101" if old is None else f"{old.index[-1] - pd.Timedelta(days=60):%Y%m%d}"
    got = {}
    for name, q in TOPICS.items():
        for mode, as_ in (("timelinevolraw", "수"), ("timelinetone", "말투")):
            ask = DOC + urllib.parse.urlencode(dict(query=q, mode=mode, format="json", startdatetime=begin + "000000", enddatetime=f"{end:%Y%m%d%H%M%S}"))
            try:
                body = fetch(ask, tries=8, wait=8)
                line = json.loads(body, strict=False)["timeline"][0]["data"]
            except (RuntimeError, ValueError, KeyError, IndexError) as e:
                print(f"::warning::못 받음: {name} {as_} {str(e)[:60]}", flush=True)
                continue
            t = pd.to_datetime([x["date"][:8] for x in line])
            got[f"{name} {as_}"] = pd.Series([x["value"] for x in line], t, dtype=float)
            if "norm" in line[0]:
                got["전체"] = pd.Series([x["norm"] for x in line], t, dtype=float)
            time.sleep(6)  # 다섯 초에 한 번까지만 받아 준다
    new = pd.DataFrame(got).sort_index().rename_axis("날").iloc[:-1]  # 오늘은 아직 끝나지 않았다
    return new if old is None else new.combine_first(old)


def filings(key, begin, end, workers=8):
    """begin부터 end까지의 공시 목록. 없어진 회사도 든다."""
    def part(kind_day):
        kind, a = kind_day
        out, b = {}, min(a + pd.Timedelta(days=9), end)
        for page in range(1, 400):
            for n in range(6):
                try:
                    r = rows("list.json", key, bgn_de=f"{a:%Y%m%d}", end_de=f"{b:%Y%m%d}", pblntf_ty=kind, page_no=page, page_count=100)
                    break
                except Stop:
                    raise
                except RuntimeError:
                    if n == 5:
                        raise
                    time.sleep(10 * (n + 1))
            fresh = [x for x in r if x["rcept_no"] not in out]
            out |= {x["rcept_no"]: (x["rcept_no"], x["corp_code"], x["stock_code"].strip(), x["corp_cls"], kind, " ".join(x["report_nm"].split()), x["flr_nm"]) for x in fresh}
            if len(r) < 100 or not fresh:
                return list(out.values())

    with ThreadPoolExecutor(workers) as ex:
        got = [x for p in ex.map(part, [(k, d) for d in pd.date_range(begin, end, freq="10D") for k in KINDS]) for x in p]
    d = pd.DataFrame(got, columns=["접수", "회사", "코드", "시장", "갈래", "제목", "낸 이"]).drop_duplicates("접수")
    return d.sort_values("접수", ignore_index=True)


TITLE = re.compile(r"(?:20)?(\d\d)\s?년\s*(\d+)월\s*1일?\s*[~∼～-]\s*(?:\d+월\s*)?(\d+)일")


def words(got):
    """붙임 파일(한글 · PDF)의 글. 다른 꼴이면 빈 글."""
    import io
    import struct
    import zlib
    if got[:4] == b"%PDF":
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(got)).pages[:3])
    if got[:4] != b"\xd0\xcf\x11\xe0":
        return ""
    import olefile
    out = []
    with olefile.OleFileIO(io.BytesIO(got)) as o:
        packed = o.openstream("FileHeader").read()[36] & 1
        for name in sorted("/".join(x) for x in o.listdir() if x[0] == "BodyText")[:1]:
            d = o.openstream(name).read()
            d, at = zlib.decompress(d, -15) if packed else d, 0
            while at + 4 <= len(d):  # 기록마다 [종류 10비트, 깊이 10비트, 크기 12비트]. 67번이 문단의 글이다
                head, at = struct.unpack("<I", d[at:at + 4])[0], at + 4
                size = head >> 20
                if size == 0xFFF:
                    size, at = struct.unpack("<I", d[at:at + 4])[0], at + 4
                if head & 0x3FF == 67:
                    t, i = d[at:at + size].decode("utf-16-le", "replace"), 0
                    line = []
                    while i < len(t):  # 32보다 작은 글자는 표나 그림의 자리. 줄바꿈 따위를 빼면 여덟 글자를 차지한다
                        c = ord(t[i])
                        if c >= 32:
                            line.append(t[i])
                        i += 8 if c < 32 and c not in (0, 10, 13, 24, 25, 26, 27, 28, 29, 30, 31) else 1
                    out.append("".join(line))
                at += size
    return "\n".join(out)


def customs(since, old=None, workers=6):
    """관세청이 달 안에 내는 수출입 현황의 글(붙임 파일의 글). 있던 것은 다시 받지 않는다."""
    old = None if old is None else old[old["글"] != ""]
    ids, had = {}, set() if old is None else set(old["번호"])

    def year(y):
        seen = {}
        for page in range(1, 40):
            ask = dict(srchWord="수출입 현황", pageIndex=page, startDate=f"{y}-01-01", endDate=f"{y}-12-31", repCodeType="외청", repCode="B00003")
            body, new = fetch(PRESS + "List.do?" + urllib.parse.urlencode(ask)), {}
            for n, text in re.findall(r"pressReleaseView\.do\?newsId=(\d+)[^>]*>(.*?)</a>", body, re.S):
                t = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())
                if t and n not in seen:
                    new.setdefault(n, t)
            seen |= new
            if not new:
                return seen

    def one(ntm):
        n, t, m = ntm
        body = fetch(f"{PRESS}View.do?newsId={n}")
        day, text = re.search(r"20\d\d\.\d\d\.\d\d", body), ""
        for f in dict.fromkeys(re.findall(r"/common/download\.do\?fileId=\d+&(?:amp;)?tblKey=\w+", body)):
            for tries in range(4):
                try:
                    with urllib.request.urlopen(urllib.request.Request("https://www.korea.kr" + html.unescape(f), headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                        text = words(r.read())
                    break
                except Exception as e:  # noqa: BLE001 못 읽으면 잠깐 쉬고 다시, 그래도 안 되면 다음 붙임을 본다
                    if tries == 3:
                        print("붙임을 못 읽음", n, type(e).__name__)
                    time.sleep(3 * (tries + 1))
            if text:
                break
        return 2000 + int(m[1]), int(m[2]), int(m[3]), day[0] if day else "", n, t[:400], text[:9000]

    with ThreadPoolExecutor(workers) as ex:
        for got in ex.map(year, range(since if old is None or len(old) < 100 else now_kst().year - 1, now_kst().year + 1)):
            ids |= got
        want = [(n, t, m) for n, t in ids.items() if n not in had and (m := TITLE.search(t[:60]))]
        print("보도자료", len(ids), "개 가운데 수출입 현황", len(want), flush=True)
        d = pd.DataFrame(ex.map(one, want), columns=["해", "달", "까지", "낸 날", "번호", "요약", "글"])
    return d if old is None else pd.concat([old, d], ignore_index=True)


def owners(key, codes, workers=8):
    """임원과 주요 주주, 5% 넘게 가진 이의 소유 보고. 지난 두 해쯤만 주므로 받아 둔다."""
    WHO = {"elestock": dict(repror="이름", isu_exctv_ofcps="직위", isu_main_shrholdr="주주", sp_stock_lmp_cnt="가진", sp_stock_lmp_irds_cnt="바뀐"), "majorstock": dict(repror="이름", report_tp="직위", report_resn="까닭", stkqy="가진", stkqy_irds="바뀐")}

    def one(ck):
        code, kind = ck
        try:
            return [{"접수": x["rcept_no"], "회사": code, "갈래": kind, **{b: x.get(a, "") for a, b in WHO[kind].items()}} for x in rows(kind + ".json", key, corp_code=code)]
        except Stop:
            raise
        except RuntimeError:
            return None
    with ThreadPoolExecutor(workers) as ex:
        got = list(ex.map(one, [(c, k) for c in codes for k in WHO]))
    print("못 받은 회사", sum(g is None for g in got), "/", len(got))
    d = pd.DataFrame([x for g in got if g for x in g])
    for c in ("가진", "바뀐"):
        d[c] = pd.to_numeric(d[c].str.replace(",", ""), errors="coerce")
    return d


def trades(key, codes, workers=8):
    """회사마다의 업종. 없어진 회사도 묻는다."""
    def one(c):
        for n in range(5):
            try:
                d = json.loads(http_get("company.json", key, corp_code=c))
                return [c, (d.get("stock_code") or "").strip(), d.get("induty_code", ""), d.get("corp_cls", ""), d.get("est_dt", "")] if d.get("status") == "000" else None
            except RuntimeError:
                time.sleep(5 * (n + 1))
    with ThreadPoolExecutor(workers) as ex:
        return pd.DataFrame([x for x in ex.map(one, codes) if x], columns=["회사", "코드", "업종", "시장", "세운 날"])


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["mood", "topics", "filings", "customs", "owners", "trades"])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--since", type=int, default=2020, help="처음 받을 때 시작하는 해")
    p.add_argument("--stocks", type=Path, help="owners: filings.parquet이 든 폴더")
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    today = pd.Timestamp(now_kst().date())
    if a.what == "mood":
        d = mood(os.environ["ECOS_KEY"])
        d.to_parquet(a.out / "mood.parquet")
        print("심리", d.notna().sum().to_dict())
    elif a.what == "topics":
        f = a.out / "topics.parquet"
        d = topics(pd.read_parquet(f) if f.exists() else None)
        d.to_parquet(f)
        print("주제", d.shape)
    elif a.what == "filings":
        for y in range(a.since, today.year + 1):
            f = a.out / f"filed_{y}.parquet"
            old = pd.read_parquet(f) if f.exists() else None
            if old is not None and y < today.year - (today.month == 1):
                continue
            begin = pd.Timestamp(f"{y}-01-01") if old is None or old.empty else max(pd.Timestamp(f"{y}-01-01"), pd.Timestamp(old["접수"].iloc[-1][:8]) - pd.Timedelta(days=3))
            d = filings(os.environ["DART_KEY"], begin, min(pd.Timestamp(f"{y}-12-31"), today))
            d = d if old is None else pd.concat([old, d]).drop_duplicates("접수", keep="last").sort_values("접수", ignore_index=True)
            d.to_parquet(f, compression="zstd", index=False)
            print(y, "공시", len(d), flush=True)
    elif a.what == "customs":
        f = a.out / "customs.parquet"
        d = customs(a.since, pd.read_parquet(f) if f.exists() else None)
        d.to_parquet(f, index=False)
        print("수출입 속보", len(d))
    elif a.what == "trades":
        d = trades(os.environ["DART_KEY"], sorted(pd.read_parquet(a.stocks / "filings.parquet").query("stock_code != ''")["corp_code"].unique()))
        d.to_parquet(a.out / "trades.parquet", index=False)
        print("업종", len(d))
    else:
        codes = pd.read_parquet(a.stocks / "filings.parquet")
        codes = sorted(codes.loc[codes["rcept_dt"] >= f"{today - pd.Timedelta(days=400):%Y%m%d}", "corp_code"].unique())
        d, f = owners(os.environ["DART_KEY"], codes), a.out / "owners.parquet"
        d = pd.concat([pd.read_parquet(f), d]).drop_duplicates(["접수", "갈래", "이름"], keep="last") if f.exists() else d
        d.sort_values("접수", ignore_index=True).to_parquet(f, compression="zstd", index=False)
        print("소유 보고", len(d), "첫", d["접수"].min()[:8])


if __name__ == "__main__":
    sys.exit(main())
