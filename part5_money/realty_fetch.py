"""국토교통부 아파트 매매 · 전월세 실거래가를 시군구 × 달로 받아 시군구마다 파일 하나로 쌓는다.

    python part5_money/realty_fetch.py --probe                     # 옛 · 새 지역 코드가 무엇을 돌려주는지 확인
    python part5_money/realty_fetch.py --store realty --region 인천  # 없는 달 전부 + 최근 넉 달 다시

파일: <store>/<sale|rent>/<코드>.csv.gz · 받은 달은 <store>/months.json.
신고 기한이 계약 뒤 30일이고 해제 신고도 뒤늦게 들어오므로 최근 달은 늘 다시 받는다.
매매 자료는 2006년, 전월세 자료는 2011년부터 있다.
"""

import argparse
import gzip
import io
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyst.sources.base import service_key  # noqa: E402
from part5_money.regions import OLD_INCHEON, REGIONS  # noqa: E402

BASE = "https://apis.data.go.kr/1613000/"
URL = {"sale": BASE + "RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
       "rent": BASE + "RTMSDataSvcAptRent/getRTMSDataSvcAptRent"}
FIRST = {"sale": "200601", "rent": "201101"}
AGAIN = 4          # 이번 달을 포함해 다시 받는 달 수
SPARE = 3  # 다 받았다고 볼 때 비어도 되는 옛 달의 수
DAILY = 9000       # 한 번에 부르는 상한(개발 계정은 서비스마다 하루 10,000번)
ROWS = 1000
# 분석에 쓰는 칸은 이름을 줄여 앞에 둔다. 나머지 칸은 지금 안 쓰더라도 API 이름 그대로 뒤에 남긴다
# (나중에 다른 분석에 다시 쓰려고. 매도 · 매수자의 개인 · 법인 구분, 등기일, 중개사 지역, 갱신요구권, 종전 보증금 따위).
COLS = {"sale": ["ymd", "dong", "jibun", "apt", "area", "floor", "price", "built", "cancel", "how"],
        "rent": ["ymd", "dong", "jibun", "apt", "area", "floor", "deposit", "monthly", "built", "contract"]}
USED = {"sggCd", "dealYear", "dealMonth", "dealDay", "umdNm", "jibun", "aptNm", "excluUseAr", "floor", "dealAmount", "buildYear",
        "cdealType", "dealingGbn", "deposit", "monthlyRent", "contractType"}


class Refused(RuntimeError):
    """인증 · 활용신청 · 하루 한도 문제. 다시 불러도 같으므로 전부 멈춘다."""


def scrub(text, key):
    """오류 글에 인증키가 섞여 공개 로그에 남지 않게 한다."""
    for k in {key, urllib.parse.quote(key, safe=""), urllib.parse.quote_plus(key)}:
        text = text.replace(k, "***")
    return re.sub(r"serviceKey=[^&\s'\"]+", "serviceKey=***", text)


def http_get(url, params, tries=4):
    full = url + "?" + urllib.parse.urlencode(params)
    last = ""
    for i in range(tries):
        try:
            with urllib.request.urlopen(full, timeout=30) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code} " + e.read().decode("utf-8", "replace")[:200]
            if e.code < 500:
                raise Refused(scrub(last, params["serviceKey"])) from None
        except OSError as e:
            last = f"{type(e).__name__}: {e}"
        time.sleep(2 * 2 ** i)
    raise RuntimeError(scrub(last, params["serviceKey"]))


def parse(text):
    """(줄 목록, 전체 건수). 정상이 아닌 응답이면 Refused."""
    root = ET.fromstring(text)
    code = root.findtext(".//resultCode") or root.findtext(".//returnReasonCode")
    if code is None or code.strip().strip("0") != "":
        msg = root.findtext(".//resultMsg") or root.findtext(".//returnAuthMsg") or text[:200]
        raise Refused(f"API 오류 {code}: {msg}")
    items = [{c.tag: (c.text or "").strip() for c in it} for it in root.iter("item")]
    return items, int(root.findtext(".//totalCount") or len(items))


def tidy(kind, items):
    out = []
    more = sorted({k for it in items for k in it} - USED)
    for it in items:
        g = lambda k: it.get(k, "")  # noqa: E731
        num = lambda k: g(k).replace(",", "")  # noqa: E731
        ymd = f"{int(g('dealYear')):04d}{int(g('dealMonth')):02d}{int(g('dealDay')):02d}"
        head = [ymd, g("umdNm"), g("jibun"), g("aptNm"), num("excluUseAr"), g("floor")]
        if kind == "sale":
            out.append(head + [num("dealAmount"), g("buildYear"), g("cdealType"), g("dealingGbn")] + [g(k) for k in more])
        else:
            out.append(head + [num("deposit"), num("monthlyRent"), g("buildYear"), g("contractType")] + [g(k) for k in more])
    return pd.DataFrame(out, columns=COLS[kind] + more, dtype=str)


def month(kind, code, ym, key, get=http_get):
    items, page = [], 1
    while True:
        got, total = parse(get(URL[kind], {"serviceKey": key, "LAWD_CD": code, "DEAL_YMD": ym,
                                           "pageNo": page, "numOfRows": ROWS}))
        items += got
        if len(items) >= total:
            return tidy(kind, items)
        if not got:  # 덜 받은 달을 「받음」으로 적지 않는다
            raise RuntimeError(f"{code} {ym}: {total}건 중 {len(items)}건만 옴")
        page += 1


def months(first, last):
    return [p.strftime("%Y%m") for p in pd.period_range(pd.Period(first, "M"), pd.Period(last, "M"), freq="M")]


def read(store, kind, code):
    path = Path(store) / kind / f"{code}.csv.gz"
    if not path.exists():
        return pd.DataFrame(columns=COLS[kind], dtype=str)
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def write(store, kind, code, df):
    path = Path(store) / kind / f"{code}.csv.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    df.fillna("").sort_values(COLS[kind]).to_csv(buf, index=False)
    path.write_bytes(gzip.compress(buf.getvalue().encode("utf-8"), mtime=0))


def complete(store, codes, today):
    """모든 시군구 · 모든 달을 받았으면 True. 1년 넘게 지난 달은 SPARE개까지 비어도 된다.

    포털이 특정한 달에만 며칠씩 오류를 내기도 해서, 한 달 때문에 그 시도 전체를 못 내지 않게 한다. 빈 달은 실행마다 다시 받는다.
    """
    book = Path(store) / "months.json"
    done = json.loads(book.read_text()) if book.exists() else {}
    last = (pd.Period(today.strftime("%Y%m"), "M") - 1).strftime("%Y%m")
    gaps = [m for k in FIRST for c in codes for m in set(months(FIRST[k], last)) - set(done.get(f"{k}/{c}", []))]
    old = (pd.Period(last, "M") - 12).strftime("%Y%m")
    return len(gaps) <= SPARE and all(m < old for m in gaps)


def update(store, codes, key, today, get=http_get, left=None, workers=6, until=None):
    """빠진 달과 최근 달을 받는다. 돌려주는 것: 실패 문구 목록.

    left: {"sale": 남은 요청 수, "rent": …}. 부른 만큼 줄여 두므로 여러 시도를 이어 부를 때 함께 쓴다.
    until: 이 시각(time.monotonic)이 지나면 새 시군구를 시작하지 않는다.
    """
    left = {"sale": DAILY, "rent": DAILY} if left is None else left
    book = Path(store) / "months.json"
    book.parent.mkdir(parents=True, exist_ok=True)
    done = json.loads(book.read_text()) if book.exists() else {}
    now, failed = today.strftime("%Y%m"), []
    recent = set(months((pd.Period(now, "M") - (AGAIN - 1)).strftime("%Y%m"), now))
    for kind in ("sale", "rent"):
        stop = None
        for code in codes:
            have = set(done.get(f"{kind}/{code}", []))
            # 새 달부터 받는다. 하루 한도에 걸려도 최근 자료는 먼저 채워진다
            want = [m for m in reversed(months(FIRST[kind], now)) if m not in have or m in recent][:max(left[kind], 0)]
            if not want or stop or (until and time.monotonic() > until):
                continue
            left[kind] -= len(want)
            fresh = {}

            def one(m):
                nonlocal stop
                if stop:
                    return
                try:
                    fresh[m] = month(kind, code, m, key, get)
                except Refused as e:
                    stop = str(e)
                except Exception as e:  # noqa: BLE001 — 한 달이 실패해도 나머지는 받는다. 다음 실행이 채운다
                    failed.append(f"{kind} {code} {m}: {e}")

            before = len(failed)
            with ThreadPoolExecutor(workers) as ex:
                list(ex.map(one, want))
            if len(failed) > before and not stop:  # 서버가 끊은 달만 한 번 더
                del failed[before:]
                again = [m for m in want if m not in fresh]
                left[kind] -= len(again)
                with ThreadPoolExecutor(2) as ex:
                    list(ex.map(one, again))
            if fresh:
                old = read(store, kind, code)
                old = old[~old["ymd"].str[:6].isin(fresh)]
                write(store, kind, code, pd.concat([old, *fresh.values()], ignore_index=True))
                done[f"{kind}/{code}"] = sorted(have | set(fresh))
                book.write_text(json.dumps(done, ensure_ascii=False))
            print(f"{kind} {code}: {len(fresh)}/{len(want)}달 · {sum(map(len, fresh.values())):,}건", flush=True)
        if stop:  # 한도 · 인증 문제는 다음 시도에서도 같다
            left[kind] = 0
            failed.append(f"{kind}: {stop}")
    return failed


def probe(key, get=http_get):
    """옛 코드와 새 코드에 같은 달을 물어 건수를 견준다."""
    for kind in ("sale", "rent"):
        for ym in ("201503", "202506", "202608"):
            for code, name in {**OLD_INCHEON, **REGIONS["인천"]}.items():
                try:
                    df = month(kind, code, ym, key, get)
                    print(kind, ym, code, name, len(df), df["dong"].value_counts().head(4).to_dict(), flush=True)
                    if len(df) and code == "28185":
                        filled = {c: df[c][df[c].str.strip() != ""].head(1).tolist() for c in df}
                        print(kind, ym, "칸:", filled, flush=True)
                except Refused as e:
                    print(kind, "거절:", e)
                    break
                except Exception as e:  # noqa: BLE001
                    print(kind, ym, code, name, "실패", e)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--store", default="realty")
    p.add_argument("--region", default="인천", choices=list(REGIONS))
    p.add_argument("--probe", action="store_true")
    a = p.parse_args(argv)
    key = service_key()
    if key is None:
        print("건너뜀 — 인증키 없음")
        return 0
    if a.probe:
        probe(key)
        return 0
    failed = update(a.store, REGIONS[a.region], key, datetime.now(timezone(timedelta(hours=9))))
    for f in failed[:20]:
        print("실패:", f, file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
