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
if sys.argv[1] == "ecos":
    print("기준금리", ecos("StatisticSearch/1/5/722Y001/M/202608/202612/0101000")[:900], flush=True)
    for t in ("121Y002", "121Y006", "901Y009"):
        print(t, ecos(f"StatisticItemList/1/2/{t}")[:600], flush=True)
    d = json.loads(ecos("StatisticItemList/1/300/121Y006"))
    for r in d.get("StatisticItemList", {}).get("row", []):
        print(r["ITEM_CODE"], r["ITEM_NAME"], r["CYCLE"], r["START_TIME"], r["END_TIME"], r["DATA_CNT"])
else:
    for w in ("품목별 소비자물가지수", "시군구 출생"):
        print("찾기", w, kosis("statisticsSearch.do", method="getList", searchNm=w, resultCount=20)[:7000], flush=True)
