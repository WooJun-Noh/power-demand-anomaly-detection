"""흐름(flows.py)을 바로 재는 수치와, 회사마다 무슨 사업을 하는지 적은 글을 받는다. 비공개 저장소(business-data)의 clues 브랜치와 릴리스 news-titles에 쌓는다.

    python -m part6_ahead.flows_nums index --out 폴더            # index_days.parquet: 국내 ETF가 따라가는 지수들의 날마다의 값(2020년부터)
    python -m part6_ahead.flows_nums bank --out 폴더             # bank_months.parquet: 한국은행의 품목별 수출 물가 · 수출액, 통화량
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
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from pathlib import Path

import pandas as pd

from analyst.sources.base import fetch_all_pages, find_key, now_kst, service_key

KEEP = 7000  # 사업의 내용에서 남길 글자 수
TABLES = {"수출물가": ("402Y014", "M"), "수출금액": ("403Y001", "M"), "수입물가": ("401Y015", "M"), "통화량": ("161Y005", "M"), "생산자물가": ("404Y014", "M")}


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


def bank(key):
    """(표, 항목, 기준, 달, 값). 항목마다 물으면 한국은행이 잠시 막으므로 표를 통째로 받는다."""
    from facts.stats import ECOS, fetch
    out = []
    for name, (table, cycle) in TABLES.items():
        start, total = 1, 1
        while start <= total:
            d = fetch(f"{ECOS}/{key}/json/kr/{start}/{start + 9999}/{table}/{cycle}/201501/{now_kst():%Y%m}")
            if "StatisticSearch" not in d:
                print(name, "못 받음", d.get("RESULT"), flush=True)
                break
            rows, total = d["StatisticSearch"]["row"], int(d["StatisticSearch"]["list_total_count"])
            out += [(name, (r["ITEM_NAME1"] or "").strip(), (r.get("ITEM_NAME2") or "").strip(), r["TIME"], float(r["DATA_VALUE"])) for r in rows if r["DATA_VALUE"] not in (None, "", "-")]
            start += len(rows)
            time.sleep(3)
        print(name, "줄", total, flush=True)
    return pd.DataFrame(out, columns=["표", "항목", "기준", "달", "값"])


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
    p.add_argument("what", choices=["index", "bank", "about"])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--stocks", type=Path)
    p.add_argument("--year", type=int)
    p.add_argument("--part", default="0/1")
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
    else:
        d = about(os.environ["DART_KEY"].strip(), a.stocks, a.year, a.part)
        d.to_parquet(a.out / f"about_{a.year}_{a.part[0]}.parquet", compression="zstd", index=False)
        print(a.year, a.part, "회사", len(d), "글이 있는 곳", int((d["글"].str.len() > 300).sum()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
