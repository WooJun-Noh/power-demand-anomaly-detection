"""상장회사의 배당과 실적을 작은 표로 줄여 ask/dart.json에 낸다. .github/workflows/dart.yml이 부른다.

    python -m facts.dart --stocks stocks.json --codes codes.json --old old.json --out dart.json

자료: 금융감독원 전자공시시스템 OPEN DART의 사업보고서와 분기 · 반기보고서. 인증키(DART_KEY)가 있어야 한다.
배당은 회사마다 한 번씩 불러야 하고(상장 2,800곳쯤) 실적은 100곳씩 묶어 부른다. 어느 쪽이든 이미 받은 보고서는 다시 받지 않는다. 처음부터 새로 받으려면 data 브랜치의 ask/dart.json을 지우고 돌린다.
주가 자료(stocks.py)에는 종목 코드가 없다. 포털에서 그날의 코드를 받아 이름과 잇고, 포털에 안 닿으면 지난번에 받은 것(--codes)을 쓴다.
"""

import argparse
import gzip
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from analyst.sources.base import now_kst, service_key
from part5_money.stocks import day

API = "https://opendart.fss.or.kr/api/"
SOURCE = "금융감독원 전자공시시스템(DART)의 사업보고서와 분기 · 반기보고서"
YEAR = "11011"
PARTS = (("11014", "3분기", "9월"), ("11012", "반기", "6월"), ("11013", "1분기", "3월"))  # 새 것부터. 값은 그해 첫날부터 쌓인 것
WANT = {"매출액": 0, "영업이익": 1, "당기순이익": 2}
NAMES = {"매출액": ("매출액", "수익(매출액)", "영업수익", "매출"), "영업이익": ("영업이익", "영업이익(손실)"), "당기순이익": ("당기순이익", "당기순이익(손실)")}


class Stop(RuntimeError):
    """하루 한도를 넘었거나 인증키가 막혔다. 더 불러도 소용없다."""


def http_get(path, key, tries=4, **ask):
    full, last = API + path + "?" + urllib.parse.urlencode({"crtfc_key": key} | ask), ""
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(full, headers={"Accept-Encoding": "gzip"}), timeout=60) as r:  # 나라 밖에서는 1초에 100KB쯤이라 줄여 받는다
                body = r.read()
                return gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body
        except (urllib.error.URLError, OSError) as e:
            last = f"{type(e).__name__} {e}".replace(key, "***")
        time.sleep(2 * 2 ** i)
    raise RuntimeError(f"{path}: {last}")


def rows(path, key, get=http_get, **ask):
    """목록. 아직 내지 않은 보고서면 빈 목록."""
    d = json.loads(get(path, key, **ask))
    if d["status"] == "013":
        return []
    if d["status"] != "000":
        raise (Stop if d["status"] in ("010", "011", "012", "020", "901") else RuntimeError)(f"{path}: {d['status']} {d.get('message', '')}".replace(key, "***"))
    return d["list"]


def corps(key, get=http_get):
    """{종목 코드: DART 회사 번호}."""
    root = ET.fromstring(zipfile.ZipFile(io.BytesIO(get("corpCode.xml", key))).read("CORPCODE.xml"))
    return {s: x.findtext("corp_code").strip() for x in root.iter("list") if (s := (x.findtext("stock_code") or "").strip())}


def num(s):
    s = re.sub(r"[,\s]", "", s or "")
    return float(s) if re.fullmatch(r"-?\d+(\.\d+)?", s) else None


def tidy(v, digits=0):
    return None if v is None else int(v) if v == int(v) else round(v, digits) if digits else round(v)


def dividend(items):
    """[결산월, [주당 배당(보통주) 올해 · 지난해 · 그러께], [총액(억 원) 셋], 배당성향(%), [우선주 주당 셋]]. 배당이 없으면 0, 적지 않은 해는 None."""
    if not items:
        return None
    three = lambda r: [num(r.get(k)) for k in ("thstrm", "frmtrm", "lwfr")]  # noqa: E731
    per, both, pref, whole, ratio = None, None, None, None, None
    for r in items:
        se, kind = r["se"].replace(" ", ""), (r.get("stock_knd") or "").replace(" ", "")
        if se.startswith("주당현금배당금"):
            if "우선" in kind or "종류" in kind:
                pref = pref or three(r)
            elif "보통" in kind:
                per = per or three(r)
            else:
                both = both or three(r)
        elif se.startswith("현금배당금총액"):
            whole = [None if v is None else v / 100 for v in three(r)]  # 백만 원 → 억 원
        elif "현금배당성향" in se and (ratio is None or se.startswith("(연결)")):
            ratio = num(r.get("thstrm"))
    per = per or both or [None] * 3
    whole = whole or [None] * 3
    for i in range(3):  # 배당을 안 한 해는 칸이 「-」이다. 총액도 비었을 때만 안 한 것으로 본다
        if per[i] is None and not whole[i]:
            per[i], whole[i] = 0.0, 0.0
    return [int(items[0]["stlm_dt"][5:7]), [tidy(v, 2) for v in per], [tidy(v, 1) for v in whole], tidy(ratio, 1), [tidy(v, 2) for v in pref] if pref and any(pref) else None]


def sane(p):
    """회사가 잘못 적은 칸을 비운다. 한 주의 배당 칸에 총액을 적은 곳과, 총액의 단위를 틀린 곳(주식이 80억 주를 넘는 셈이 됨)이 있다."""
    if not p:
        return p
    y, end, per, whole, *rest = p
    per, whole = list(per), list(whole)
    for i in range(3):
        if per[i] and whole[i]:
            shares = whole[i] * 1e8 / per[i]
            per[i], whole[i] = (None if shares < 1000 else per[i]), (None if shares > 8e9 else whole[i])
    return [y, end, per, whole, *rest]


def account(items, fields):
    """회사 번호 → {칸: 값(억 원)}. 연결재무제표가 있으면 그것을, 없으면 회사 하나만의 것을 쓴다."""
    by = {}
    for r in items:
        by.setdefault((r["corp_code"], r["fs_div"]), []).append(r)
    out = {}
    for code in {c for c, _ in by}:
        r = by.get((code, "CFS")) or by[code, "OFS"]
        cell = {}
        for name, alike in NAMES.items():
            x = next((i for i in r if i["sj_div"] in ("IS", "CIS") and i["account_nm"].replace(" ", "") in alike), None)
            cell[name] = [tidy(None if (v := num(x.get(f))) is None else v / 1e8, 1) for f in fields] if x and (x.get("currency") or "KRW") == "KRW" else [None] * len(fields)
        for name in ("자본총계", "부채총계"):
            x = next((i for i in r if i["account_nm"].replace(" ", "") == name), None)
            cell[name] = tidy(num(x.get("thstrm_amount")) / 1e8, 1) if x and num(x.get("thstrm_amount")) is not None and (x.get("currency") or "KRW") == "KRW" else None
        out[code] = cell
    return out


def many(key, codes, year, report, get=http_get, workers=8):
    begin, some = time.monotonic(), [codes[i:i + 100] for i in range(0, len(codes), 100)]
    with ThreadPoolExecutor(workers) as ex:
        got = list(ex.map(lambda c: rows("fnlttMultiAcnt.json", key, get, corp_code=",".join(c), bsns_year=year, reprt_code=report), some))
    print(f"실적 {year} {report}: {sum(map(len, got)):,}줄, {time.monotonic() - begin:.0f}초", flush=True)
    return [r for g in got for r in g]


def codes_now(stocks, old, key, get=None):
    """이름 → 종목 코드. 포털에 안 닿으면 지난번 것."""
    try:
        got = {x["itmsNm"]: c for c, x in (day(pd.Timestamp(stocks["날"]), key, get) if get else day(pd.Timestamp(stocks["날"]), key)).items()}
        if len(got) > 2000:
            return got
        print("::warning::종목 코드가 덜 옴", len(got))
    except Exception as e:  # noqa: BLE001
        print("::warning::종목 코드는 지난번 것을 씀:", type(e).__name__)
    return old


def build(key, stocks, codes, old, today, get=http_get, workers=6, rest=.1, minutes=40):
    who = corps(key, get)
    named = {n: who[c] for n in stocks["종목"] if (c := codes.get(n)) in who}  # 우선주는 DART에 따로 없어 빠진다
    if len(named) < 2000:
        raise RuntimeError(f"이름을 이은 회사가 적음: {len(named)}")
    ids = sorted(set(named.values()))
    print(f"이름을 이은 회사 {len(named)}곳", flush=True)
    this = today.year if today.month >= 4 else today.year - 1  # 사업보고서는 이듬해 3월 말까지 낸다. 그 전에는 앞선 해의 3분기까지가 가장 새 것이다
    year = this - 1
    was = {v[0]: v for v in (old.get("회사") or {}).values()} if old else {}
    cell = lambda v: dict(zip(("매출액", "영업이익", "당기순이익", "자본총계", "부채총계"), v[1:]))  # noqa: E731
    annual = {c: cell(v[2]) | {"해": year} for c in ids if (v := was.get(c)) and v[2] and v[2][0] == year}
    if need := [c for c in ids if c not in annual]:
        annual |= {c: v | {"해": year} for c, v in account(many(key, need, year, YEAR, get), ("thstrm_amount", "frmtrm_amount", "bfefrmtrm_amount")).items()}
    annual = {c: cell(v[2]) | {"해": v[2][0]} for c, v in was.items() if v[2]} | annual  # 아직 내지 않은 회사는 앞의 해 것
    part, order = {}, [name for _, name, _ in PARTS]
    for k, (report, name, _) in enumerate(PARTS):
        have = {c: v[3] for c in ids if (v := was.get(c)) and v[3] and old.get("올해") == this}
        part |= {c: (v[0], cell(v)) for c, v in have.items() if c not in part and order.index(v[0]) == k}
        if need := [c for c in ids if c not in part]:
            fields = ("thstrm_add_amount", "frmtrm_add_amount") if report != "11013" else ("thstrm_amount", "frmtrm_amount")
            part |= {c: (name, v) for c, v in account(many(key, need, this, report, get), fields).items()}
    pay, until, stop = {c: v[1] for c, v in was.items() if v[1]}, time.monotonic() + minutes * 60, []

    def one(c):
        if stop or time.monotonic() > until or (pay.get(c) or [0])[0] >= annual.get(c, {}).get("해", year):
            return
        try:
            time.sleep(rest)
            for y in dict.fromkeys((annual.get(c, {}).get("해", year), year - 1)) if pay.get(c) is None else (year,):
                if d := dividend(rows("alotMatter.json", key, get, corp_code=c, bsns_year=y, reprt_code=YEAR)):
                    pay[c] = [y, *d]
                    return
        except Stop as e:
            stop.append(str(e))
        except Exception as e:  # noqa: BLE001 — 한 회사를 못 받아도 이어서 한다
            print("::warning::", c, str(e)[:200])

    print(f"배당: {len(ids)}곳 가운데 {len(pay)}곳은 받아 둔 것이 있음", flush=True)
    with ThreadPoolExecutor(workers) as ex:
        for i, _ in enumerate(ex.map(one, ids), 1):
            if i % 500 == 0:
                print(f"  {i}곳, 남은 시간 {(until - time.monotonic()) / 60:.0f}분", flush=True)
    out = {}
    for n, c in named.items():
        a, p = annual.get(c), part.get(c)
        out[n] = [c, sane(pay.get(c)),
                  [a.get("해", year), a["매출액"], a["영업이익"], a["당기순이익"], a["자본총계"], a["부채총계"]] if a else None,
                  [p[0], p[1]["매출액"], p[1]["영업이익"], p[1]["당기순이익"], p[1]["자본총계"], p[1]["부채총계"]] if p else None]
    return {"만든 때": now_kst().isoformat(timespec="minutes"), "출처": SOURCE, "해": year, "올해": this, "회사": out}, stop


def check(out):
    """누구나 아는 회사로 값의 크기를 본다."""
    n = len(out["회사"])
    s = out["회사"]["삼성전자"]
    paid, sales = sum(bool(v[1]) for v in out["회사"].values()), sum(bool(v[2]) for v in out["회사"].values())
    print({"회사": n, "배당 자료": paid, "한 해 실적": sales, "올해 실적": sum(bool(v[3]) for v in out["회사"].values()), "배당한 곳": sum(bool(v[1] and v[1][2][0]) for v in out["회사"].values())})
    print("삼성전자", s)
    if n < 2000 or sales < .8 * n or not (s[2] and 1e6 < s[2][1][0] < 2e7):
        raise ValueError("회사나 값이 모자람")


def main(argv=None):
    p = argparse.ArgumentParser()
    for k in ("stocks", "codes", "old", "out"):
        p.add_argument(f"--{k}", type=Path, required=k in ("stocks", "out"))
    p.add_argument("--minutes", type=float, default=40)
    a = p.parse_args(argv)
    key = os.environ.get("DART_KEY", "").strip()
    if not key:
        print("건너뜀 — DART_KEY 없음")
        return 0
    read = lambda f: json.loads(f.read_text(encoding="utf-8")) if f and f.exists() else {}  # noqa: E731
    stocks = read(a.stocks)
    codes = codes_now(stocks, read(a.codes), service_key())
    if a.codes and codes:
        a.codes.write_text(json.dumps(codes, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    out, stop = build(key, stocks, codes, read(a.old), now_kst().date(), minutes=a.minutes)
    check(out)
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(a.out.stat().st_size, "바이트", stop)
    return 0


if __name__ == "__main__":
    sys.exit(main())
