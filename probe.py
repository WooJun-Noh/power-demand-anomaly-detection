import json, os, time, urllib.parse, urllib.request
E, K = (os.environ.get(k, "").strip() for k in ("ECOS_KEY", "KOSIS_KEY"))
print("ECOS_KEY", "있음" if E else "없음", "| KOSIS_KEY", "있음" if K else "없음", flush=True)


def get(url, n=2):
    for i in range(n):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=12) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            why = f"{type(e).__name__} {e}"
            time.sleep(2)
    return "실패 " + why


def hide(t):
    for k in (E, K):
        if k:
            t = t.replace(k, "***").replace(urllib.parse.quote(k, safe=""), "***")
    return t


def ecos(path):
    svc, rest = path.split("/", 1)
    return hide(get(f"https://ecos.bok.or.kr/api/{svc}/{E}/json/kr/{rest}"))


def kosis(path, **q):
    return hide(get(f"https://kosis.kr/openapi/{path}?" + urllib.parse.urlencode({"apiKey": K, "format": "json", "jsonVD": "Y"} | q)))


import socket, sys
t0 = time.time()
for h in ("ecos.bok.or.kr", "kosis.kr", "apis.data.go.kr"):
    try:
        t = time.time()
        socket.create_connection((h, 443), 8).close()
        print(h, "닿음", round(time.time() - t, 2), flush=True)
    except OSError as e:
        print(h, "안 닿음", type(e).__name__, flush=True)
def table(tbl, org="101", tries=2, **q):
    t = kosis("Param/statisticsParameterData.do", method="getList", orgId=org, tblId=tbl, itmId="ALL", **q)
    try:
        return json.loads(t)
    except ValueError:
        return t[:300]


def meta(tbl, kind="ITM", org="101"):
    t = kosis("statisticsData.do", method="getMeta", type=kind, orgId=org, tblId=tbl)
    try:
        return json.loads(t)
    except ValueError:
        return t[:300]


if sys.argv[1] == "ecos":
    for t in ("121Y002", "121Y004", "121Y013", "121Y015", "722Y001", "817Y002"):
        d = json.loads(ecos(f"StatisticItemList/1/400/{t}")).get("StatisticItemList", {}).get("row", [])
        print("\n표", t, d[0]["STAT_NAME"] if d else "")
        for r in d:
            if r["CYCLE"] in ("M", "D"):
                print(" ", r["ITEM_CODE"], r["ITEM_NAME"], r["CYCLE"], r["START_TIME"], r["END_TIME"], flush=True)
else:
    for w in ("시군구 출생", "시군구별 출생아수", "시군구 합계출산율"):
        for r in json.loads(kosis("statisticsSearch.do", method="getList", searchNm=w, resultCount=20)):
            print(w, "|", r["ORG_NM"], r["TBL_ID"], r["TBL_NM"], r["STRT_PRD_DE"], r["END_PRD_DE"], flush=True)
    m = meta("DT_1M25112")
    print("항목 수", len(m), m[:3] if isinstance(m, list) else m)
    if isinstance(m, list):
        print(" · ".join(f"{r.get('OBJ_NM')}/{r.get('ITM_ID')}/{r.get('ITM_NM')}" for r in m))
    d = table("DT_1M25112", objL1="T10", objL2="ALL", prdSe="M", newEstPrdCnt=1)
    print("값", len(d), d[:3])
    t = time.time()
    d = table("DT_1M25112", objL1="T10", objL2="ALL", prdSe="M", newEstPrdCnt=24)
    print("스물네 달", len(d), d if isinstance(d, str) else d[-1], round(time.time() - t, 1))
