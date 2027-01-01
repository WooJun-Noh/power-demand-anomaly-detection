"""상장회사마다의 날마다 주가와, 공시된 날이 붙은 재무제표를 받아 비공개 저장소(business-data)의 stocks 브랜치에 쌓는다. .github/workflows/firms-ahead.yml이 부른다.

    python -m part6_ahead.stocks_raw prices --out 폴더            # price_연도.parquet, index.parquet
    python -m part6_ahead.stocks_raw reports --out 폴더           # filings.parquet(낸 날), accounts_연도.parquet(값)
    python -m part6_ahead.stocks_raw outside --out 폴더           # outside.parquet(날마다의 지수, 환율, 금리)

자료
- 주가: 금융위원회 주식시세정보와 지수시세정보(한국거래소), 공공데이터포털, 2020년부터. 그날 상장해 있던 회사가 모두 오므로 나중에 없어진 회사도 들어 있다.
- 재무제표: 금융감독원 OPEN DART의 정기보고서 주요 계정, 2015년부터.
- 시장 밖: 한국은행 경제통계시스템의 지수 · 환율 · 금리(1995년부터), 미국 지수는 금융위원회 증권상품시세정보에 적힌 기초지수(2020년부터).

주가 원자료에는 제3자 권리가 걸려 있어 공개 저장소에 쌓지 않는다.
재무제표의 값에는 접수번호가 붙어 온다. 앞 여덟 자리가 그 값이 공시된 날이다. 나중에 고쳐 낸 보고서는 고쳐 낸 날이 붙으므로, 그 값은 그날부터만 알 수 있는 것으로 다룬다. 처음 낸 날은 filings에 따로 있다.
"""

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from analyst.sources.base import fetch_all_pages, find_key, http_get_json, now_kst, service_key
from facts.dart import Stop, corps, http_get, rows
from part5_money.market import URL as INDEX
from part5_money.stocks import URL

ROWS = 5000
MARKETS = {"KOSPI": 0, "KOSDAQ": 1, "KONEX": 2}
COLUMNS = {"clpr": "종가", "vs": "대비", "mkp": "시가", "hipr": "고가", "lopr": "저가", "trqu": "거래량", "trPrc": "거래대금", "lstgStCnt": "주식수", "mrktTotAmt": "시가총액"}
REPORTS = {"11013": 1, "11012": 2, "11014": 3, "11011": 4}
ACCOUNTS = ("rcept_no", "corp_code", "stock_code", "bsns_year", "reprt_code", "fs_div", "sj_div", "account_nm", "thstrm_dt", "thstrm_amount", "thstrm_add_amount", "frmtrm_amount", "frmtrm_add_amount", "currency")


def items(pages):
    out = []
    for p in pages:
        x = find_key(p, "item") or []
        out += x if isinstance(x, list) else [x]
    return out


OUTSIDE = {"코스피": ("802Y001", "0001000"), "코스닥": ("802Y001", "0089000"), "외국인": ("802Y001", "0030000"), "달러": ("731Y001", "0000001"), "엔": ("731Y001", "0000002"),
           "국고채": ("817Y002", "010200000"), "국고채10": ("817Y002", "010210000"), "회사채": ("817Y002", "010300000"), "CD": ("817Y002", "010502000")}


def outside(bank, key, today):
    """날 × 이름의 표. 한 가지를 못 받으면 그 칸만 빠진다. 주소에 열쇠가 들어 있으므로 오류의 글은 찍지 않는다."""
    from facts.stats import ecos
    from part5_money import etf
    got = {}
    for name, (table, item) in OUTSIDE.items():
        try:
            s = ecos(bank, table, "D", "19950101", f"{today:%Y%m%d}", item)
            got[name] = pd.Series({pd.Timestamp(t): v for t, v in s.items()}, dtype=float)
        except Exception as e:  # noqa: BLE001
            print(name, "못 받음:", type(e).__name__, flush=True)
    for name, (code, said, *_) in etf.US.items():
        try:
            got[name] = etf.index(etf.rows(key, srtnCd=code, beginBasDt="20200101"), said)
        except Exception as e:  # noqa: BLE001
            print(name, "못 받음:", type(e).__name__, flush=True)
    return pd.DataFrame({k: v for k, v in got.items() if len(v)}).sort_index().rename_axis("날")


def patient(f, tries=5, wait=20):
    for n in range(tries):
        try:
            return f()
        except Stop:
            raise
        except RuntimeError as err:
            if n == tries - 1:
                raise
            print("다시:", str(err)[:150], flush=True)
            time.sleep(wait * (n + 1))


def prices(key, begin, end, workers=5):
    """begin부터 end 앞날까지의 모든 종목. 열흘씩 나눠 다섯 갈래로 받는다(더 많으면 포털이 끊는다)."""
    cut = [*pd.date_range(begin, end, freq="10D"), end]

    def part(ab):
        ask = {"serviceKey": key, "resultType": "json", "beginBasDt": f"{ab[0]:%Y%m%d}", "endBasDt": f"{ab[1]:%Y%m%d}"}  # endBasDt의 날은 들지 않는다
        r = items(patient(lambda: fetch_all_pages(URL, ask, rows=ROWS)))
        d = pd.DataFrame(r)
        return d if d.empty else pd.DataFrame({"날": pd.to_datetime(d["basDt"]), "코드": d["srtnCd"], "이름": d["itmsNm"].str.strip(), "시장": d["mrktCtg"].str.strip().map(MARKETS).astype("int8"),
                                               **{b: pd.to_numeric(d[a], errors="coerce") for a, b in COLUMNS.items()}})

    with ThreadPoolExecutor(workers) as ex:
        got = [x for x in ex.map(part, [(a, b) for a, b in zip(cut, cut[1:]) if a < b]) if len(x)]
    return pd.concat(got).drop_duplicates(["날", "코드"]).sort_values(["코드", "날"], ignore_index=True) if got else pd.DataFrame()


def indexes(key):
    out = []
    for name in ("코스피", "코스닥", "코스피 200", "코스닥 150"):
        r = [x for x in items(patient(lambda: fetch_all_pages(INDEX, {"serviceKey": key, "resultType": "json", "idxNm": name, "beginBasDt": "20200101"}, rows=1000))) if x.get("idxNm") == name]  # noqa: B023
        d = pd.DataFrame(r)
        out.append(pd.DataFrame({"날": pd.to_datetime(d["basDt"]), "지수": name, **{b: pd.to_numeric(d[a], errors="coerce") for a, b in {"clpr": "종가", "mkp": "시가", "hipr": "고가", "lopr": "저가", "trPrc": "거래대금"}.items()}}))
    return pd.concat(out).sort_values(["지수", "날"], ignore_index=True)


def filings(key, begin, end, workers=6):
    """정기보고서를 낸 기록 전부. 고쳐 낸 것도 따로 한 줄이다."""
    cut = [*pd.date_range(begin, end, freq="80D"), end + pd.Timedelta(days=1)]

    def part(ab):
        out, seen = [], set()
        for page in range(1, 400):
            ask = dict(bgn_de=f"{ab[0]:%Y%m%d}", end_de=f"{ab[1] - pd.Timedelta(days=1):%Y%m%d}", pblntf_ty="A", page_no=page, page_count=100)
            r = patient(lambda: rows("list.json", key, **ask))  # noqa: B023
            new = [x for x in r if x["rcept_no"] not in seen]
            out, seen = out + new, seen | {x["rcept_no"] for x in new}
            if len(r) < 100 or not new:  # 마지막 쪽이 꼭 100건이면 그다음 쪽을 물었을 때 같은 것이 다시 올 수 있다
                return out
        raise RuntimeError(f"정기보고서 목록이 끝나지 않음: {ab[0]:%Y-%m-%d}")

    with ThreadPoolExecutor(workers) as ex:
        got = [x for p in ex.map(part, list(zip(cut, cut[1:]))) for x in p]
    return pd.DataFrame(got)[["rcept_no", "rcept_dt", "corp_code", "corp_name", "stock_code", "corp_cls", "report_nm"]].drop_duplicates("rcept_no")


def accounts(key, codes, year, report, workers=6):
    some = [codes[i:i + 100] for i in range(0, len(codes), 100)]
    with ThreadPoolExecutor(workers) as ex:
        got = list(ex.map(lambda c: patient(lambda: rows("fnlttMultiAcnt.json", key, corp_code=",".join(c), bsns_year=year, reprt_code=report)), some))
    d = pd.DataFrame([r for g in got for r in g])
    if d.empty:
        return d
    d = d.reindex(columns=ACCOUNTS)
    for c in ("thstrm_amount", "thstrm_add_amount", "frmtrm_amount", "frmtrm_add_amount"):
        d[c] = pd.to_numeric(d[c].astype(str).str.replace(",", ""), errors="coerce")
    return d.assign(분기=REPORTS[report]).drop(columns="reprt_code")


def merge(path, new, keys):
    """있던 파일에 새로 받은 줄을 넣는다. 같은 줄은 새것이 이긴다."""
    old = [pd.read_parquet(path)] if path.exists() else []
    pd.concat([*old, new]).drop_duplicates(keys, keep="last").sort_values(keys).to_parquet(path, compression="zstd", index=False)


def due(new):
    """새로 낸 정기보고서가 어느 해 어느 분기의 것인지 → {(해, 보고서 종류)}. 이름은 「[기재정정]분기보고서 (2026.09)」 꼴이다."""
    out = set()
    for name in new["report_nm"].unique():
        if m := re.search(r"(사업|반기|분기)보고서 \((\d{4})\.(\d\d)\)", name):
            year, month = int(m[2]), int(m[3])
            kinds = ["11011"] if m[1] == "사업" else ["11012"] if m[1] == "반기" else ["11013"] if month <= 5 else ["11014"]
            out |= {(year, k) for k in kinds}
    return sorted(out)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=("prices", "reports", "outside"))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--since", type=int, help="이 해부터 통째로. 안 적으면 쌓아 둔 것의 끝에서 이어 받는다")
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    today, begun = pd.Timestamp(now_kst().date()), time.monotonic()
    {"prices": prices_to, "reports": reports_to, "outside": outside_to}[a.what](a.out, a.since, today, lambda *w: print(*w, f"{time.monotonic() - begun:.0f}초", flush=True))
    return 0


def outside_to(out, since, today, say):
    d, f = outside(os.environ["ECOS_KEY"].strip(), service_key(), today), out / "outside.parquet"
    if f.exists():  # 이번에 못 받은 이름은 지난번 것을 그대로 둔다
        d = d.combine_first(pd.read_parquet(f))
    d.to_parquet(f, compression="zstd")
    say("시장 밖", {c: int(n) for c, n in d.notna().sum().items()})


def prices_to(out, since, today, say):
    key, had = service_key(), sorted(out.glob("price_*.parquet"))
    begin = pd.Timestamp(since or 2020, 1, 1)
    if had and not since:  # 며칠 뒤에 고쳐 나오는 값이 있어 열흘을 겹쳐 받는다
        begin = pd.read_parquet(had[-1], columns=["날"])["날"].max() - pd.Timedelta(days=10)
    merge(out / "index.parquet", indexes(key), ["지수", "날"])
    for y in range(begin.year, today.year + 1):
        d = prices(key, max(begin, pd.Timestamp(y, 1, 1)), min(pd.Timestamp(y + 1, 1, 1), today + pd.Timedelta(days=1)))
        if len(d):
            merge(out / f"price_{y}.parquet", d, ["코드", "날"])
        say(y, len(d), "줄", d["날"].nunique() if len(d) else 0, "날")


def reports_to(out, since, today, say):
    key, f = os.environ["DART_KEY"].strip(), out / "filings.parquet"
    old = pd.read_parquet(f) if f.exists() and not since else None
    who = corps(key)
    (out / "corps.json").write_text(json.dumps(who), encoding="utf-8")
    begin = pd.Timestamp(since or 2015, 1, 1) if old is None else pd.to_datetime(old["rcept_dt"]).max() - pd.Timedelta(days=5)
    new = filings(key, begin, today)
    if old is not None:
        new = new[~new["rcept_no"].isin(old["rcept_no"])]
    say("새 정기보고서", len(new))
    # 값은 그 분기의 것을 통째로 다시 받는다. 고쳐 낸 보고서의 값은 고친 날이 붙어 온다
    want = due(new) if old is not None else [(y, r) for y in range(begin.year, today.year + 1) for r in REPORTS]
    listed = set(who.values())
    codes = sorted(listed if old is None else set(new["corp_code"]) & listed)
    for y in sorted({y for y, _ in want}):
        got = [x for r in (r for w, r in want if w == y) if codes and len(x := accounts(key, codes, y, r))]
        if got:
            merge(out / f"accounts_{y}.parquet", pd.concat(got), ["corp_code", "분기", "fs_div", "sj_div", "account_nm"])
            say(y, sum(map(len, got)), "줄")
    if len(new):  # 값을 다 받은 뒤에 적는다. 가운데에서 끊기면 다음에 다시 받는다
        merge(f, new, ["rcept_no"])


if __name__ == "__main__":
    sys.exit(main())
