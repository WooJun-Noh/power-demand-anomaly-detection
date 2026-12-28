"""오피스텔과 빌라(연립 · 다세대)의 전월세 실거래가를 받아 시군구와 동마다 중간값을 낸다. .github/workflows/rent.yml이 부른다.

    python part5_money/small.py --out rent.json        # GitHub Actions에서(gh 필요)

국토교통부 자료다. 활용신청이 아파트와 따로라 하루 한도(서비스마다 10,000번)도 따로다.
원자료는 릴리스 rent-data에 시도마다 묶음 파일 하나로 모든 칸을 남긴다. 순서는 regions.py에 적은 대로다.
"""

import argparse
import json
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyst.sources.base import service_key  # noqa: E402
from part5_money import nation  # noqa: E402
from part5_money.realty_fetch import ROWS, Refused, http_get, months, parse  # noqa: E402
from part5_money.regions import REGIONS, store_name  # noqa: E402

BASE = "https://apis.data.go.kr/1613000/"
URL = {"오피스텔": BASE + "RTMSDataSvcOffiRent/getRTMSDataSvcOffiRent", "빌라": BASE + "RTMSDataSvcRHRent/getRTMSDataSvcRHRent"}
FILE = {"오피스텔": "offi", "빌라": "villa"}
NAME = {"오피스텔": "offiNm", "빌라": "mhouseNm"}
FIRST = "202501"
AGAIN = 4      # 이번 달을 포함해 다시 받는 달 수. 신고 기한이 계약 뒤 30일이다
DAILY = 9500
TAG = "rent-data"
SIZES = {"작은": (0, 40), "큰": (40, 85)}  # 전용 ㎡. 원룸이나 투룸 크기와 그보다 큰 집
NEED = 10      # 계약이 이보다 적으면 중간값을 내지 않는다
CHEAP = 25     # 월세 중간값이 이보다 싼 건물(만 원)은 공공임대로 보고 뺀다(realty.small_rent와 같음)
COLS = ["월세 수", "월세", "월세 보증금", "전세 수", "전세"]


def month(kind, code, ym, key, get=http_get):
    items, page = [], 1
    while True:
        got, total = parse(get(URL[kind], {"serviceKey": key, "LAWD_CD": code, "DEAL_YMD": ym, "pageNo": page, "numOfRows": ROWS}))
        items += got
        if len(items) >= total:
            return items, page
        if not got:
            raise RuntimeError(f"{code} {ym}: {total}건 중 {len(items)}건만 옴")
        page += 1


def update(store, codes, key, today, left, get=http_get, until=None):
    """빠진 달과 최근 달을 받는다. left[종류]는 부른 만큼 줄어든다. 돌려주는 것: 실패 문구 목록."""
    book = store / "months.json"
    done = json.loads(book.read_text()) if book.exists() else {}
    now, failed = today.strftime("%Y%m"), []
    recent = set(months((pd.Period(now, "M") - (AGAIN - 1)).strftime("%Y%m"), now))
    for kind in URL:
        for code in codes:
            have = set(done.get(f"{kind}/{code}", []))
            want = [m for m in reversed(months(FIRST, now)) if m not in have or m in recent]
            fresh, fails, stop = {}, {}, []

            def one(m):
                if stop or left[kind] <= 0 or (until and time.monotonic() > until):
                    return
                left[kind] -= 1
                try:
                    fresh[m], pages = month(kind, code, m, key, get)
                    left[kind] -= pages - 1
                    fails.pop(m, None)
                except Refused as e:
                    stop.append(str(e))
                except Exception as e:  # noqa: BLE001 — 한 달이 실패해도 나머지는 받는다. 다음 실행이 채운다
                    fails[m] = f"{kind} {code} {m}: {e}"

            with ThreadPoolExecutor(6) as ex:
                list(ex.map(one, want))
            if fails and not stop:  # 포털이 이따금 연결을 끊는다. 한 달만 비어도 그 시도 전체가 하루 밀리므로 한 번 더 받는다
                with ThreadPoolExecutor(2) as ex:
                    list(ex.map(one, sorted(fails)))
            failed += fails.values()
            if fresh:
                path = store / f"{FILE[kind]}_{code}.csv.gz"
                old = pd.read_csv(path, dtype=str, keep_default_na=False) if path.exists() else pd.DataFrame(columns=["ym"])
                new = pd.DataFrame([{"ym": m, **i} for m, v in fresh.items() for i in v], dtype=str)
                all_ = pd.concat([old[~old["ym"].isin(fresh)], new], ignore_index=True).fillna("")
                all_.sort_values(sorted(all_.columns)).to_csv(path, index=False, compression={"method": "gzip", "mtime": 0})
                done[f"{kind}/{code}"] = sorted(have | set(fresh))
                book.write_text(json.dumps(done, ensure_ascii=False))
            if stop:
                left[kind] = 0
                if "429" not in stop[0] and "LIMITED" not in stop[0]:  # 하루 한도는 넓혀 가는 동안 늘 있는 일이다
                    failed.append(f"{kind}: {stop[0]}")
                break
    return failed


def complete(store, codes, today):
    """최근 한 해의 달을 모두 받았으면 True. 답은 최근 한 해로만 낸다."""
    book = store / "months.json"
    done = json.loads(book.read_text()) if book.exists() else {}
    last = pd.Period(today.strftime("%Y%m"), "M") - 1
    return all(m in done.get(f"{k}/{c}", []) for k in URL for c in codes for m in months((last - 11).strftime("%Y%m"), last.strftime("%Y%m")))


def load(store, kind, codes, since):
    parts = [pd.read_csv(p, dtype=str, keep_default_na=False).assign(code=c) for c in codes if (p := store / f"{FILE[kind]}_{c}.csv.gz").exists()]
    parts = [p for p in parts if len(p) and "umdNm" in p]
    if not parts:
        return pd.DataFrame(columns=["code", "dong", "m2", "won", "deposit"])
    d = pd.concat(parts, ignore_index=True)
    num = lambda c: pd.to_numeric(d[c].str.replace(",", ""), errors="coerce")  # noqa: E731
    d = pd.DataFrame({"code": d["code"], "ym": d["ym"], "dong": d["umdNm"].str.strip(), "unit": d["code"] + "|" + d["umdNm"] + "|" + d["jibun"] + "|" + d[NAME[kind]], "m2": num("excluUseAr"), "won": num("monthlyRent"), "deposit": num("deposit"), "again": d["contractType"] == "갱신"})
    d = d[(d["ym"] >= since) & ~d["again"]].dropna()  # 갱신 계약은 올림폭이 묶여 시세보다 싸다
    cheap = d[d["won"] > 0].groupby("unit")["won"].median()
    return d[~d["unit"].isin(cheap.index[cheap < CHEAP])]


def stats(d):
    """월세는 보증금 5,000만 원 이하만 본다. 보증금이 크면 월세가 싸 보인다. 단위는 만 원."""
    m, j = d[(d["won"] > 0) & (d["deposit"] <= 5000)], d[(d["won"] == 0) & (d["deposit"] > 0)]
    mid = lambda s: int(round(s.median())) if len(s) >= NEED else None  # noqa: E731
    return [len(m), mid(m["won"]), mid(m["deposit"]), len(j), mid(j["deposit"])]


def summary(store, codes, today):
    since = (pd.Period(today.strftime("%Y%m"), "M") - 12).strftime("%Y%m")
    out = {"모두": {}, "구": {}, "동": {}}
    got = {kind: load(store, kind, codes, since) for kind in URL}
    for kind, d in [*got.items(), ("모두", pd.concat(got.values(), ignore_index=True))]:
        for size, (lo, hi) in SIZES.items():
            v, k = d[(d["m2"] > lo) & (d["m2"] <= hi)], f"{kind} {size}"
            out["모두"][k] = stats(v)
            for c, g in v.groupby("code"):
                out["구"].setdefault(codes[c], {})[k] = stats(g)
            for (c, n), g in v.groupby(["code", "dong"]):
                if (s := stats(g))[1] or s[4]:
                    out["동"].setdefault(codes[c], {}).setdefault(n, {})[k] = s
    return out


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--work", type=Path, default=Path("work"))
    p.add_argument("--old", type=Path)
    p.add_argument("--limit", type=int, default=DAILY)
    a = p.parse_args(argv)
    key = service_key()
    if key is None:
        print("건너뜀 — 인증키 없음")
        return 0
    today = datetime.now(timezone(timedelta(hours=9)))
    out = json.loads(a.old.read_text(encoding="utf-8")) if a.old and a.old.exists() else {}
    out = {"본 날": today.date().isoformat(), "칸": COLS, "시도": out.get("시도", {})}  # 「본 날」은 워크플로의 다음 차례가 보고 건너뛴다
    save = lambda: a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")  # noqa: E731
    left, failed, until = dict.fromkeys(URL, a.limit), [], time.monotonic() + 4 * 3600
    for sido, codes in REGIONS.items():
        if max(left.values()) <= 0 or time.monotonic() > until:
            print(f"{sido}부터는 다음 실행에서")
            break
        code, store = store_name(sido), a.work / "store"
        try:
            nation.down(code, store, TAG)
            bad = update(store, codes, key, today, left, until=until)
            failed += bad if len(bad) > 3 or any(b.startswith(tuple(f"{k}:" for k in URL)) for b in bad) else []
            print(f"{sido}: 못 받은 달 {len(bad)} · 남은 요청 {left}", flush=True)
            if (store / "months.json").exists():
                nation.up(code, store, TAG)
            if not complete(store, codes, today):
                print(f"{sido}: 아직 다 받지 못함")
                continue
            s = summary(store, codes, today)
            if not s["모두"]["빌라 작은"][0]:
                failed.append(f"{sido}: 계약이 한 건도 없음. 지역 코드가 바뀌었는지 볼 것")
                continue
            out["시도"][sido] = {"날": today.date().isoformat(), **s}
            print(sido, s["모두"], flush=True)
            save()
        except (RuntimeError, OSError, ValueError, KeyError, tarfile.TarError) as e:
            failed.append(f"{sido}: {type(e).__name__} {e}")
    save()
    for f in failed[:30]:
        print("실패:", f, file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
