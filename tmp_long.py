import json, os, re, urllib.request, urllib.parse
from analyst.sources.base import fetch_all_pages, find_key, http_get_json, service_key
from facts.stats import fetch
K = os.environ["ECOS_KEY"]
def clean(e): return re.sub(re.escape(K), "KEY", str(e))[:150]
try:
    t = fetch(f"https://ecos.bok.or.kr/api/StatisticTableList/{K}/json/kr/1/1000", 2, 20)["StatisticTableList"]["row"]
    hit = [r for r in t if re.search("주가|주식|증권", r["STAT_NAME"])]
    for r in hit: print("표", r["STAT_CODE"], r["STAT_NAME"], r["CYCLE"], r["SRCH_YN"], r["ORG_NAME"])
    for r in hit:
        if r["SRCH_YN"] != "Y": continue
        i = fetch(f"https://ecos.bok.or.kr/api/StatisticItemList/{K}/json/kr/1/300/{r['STAT_CODE']}", 2, 20).get("StatisticItemList", {}).get("row", [])
        for x in i: print("  ", r["STAT_CODE"], x["ITEM_CODE"], x["ITEM_NAME"], x["CYCLE"], x["START_TIME"], x["END_TIME"], x["DATA_CNT"])
except Exception as e: print("ECOS 안 됨", type(e).__name__, clean(e))
key = service_key()
B = "https://apis.data.go.kr/1160100/"
for name, u, ask in [("주식", B + "GetStockSecuritiesInfoService_V3/getStockPriceInfo_V3", {"itmsNm": "삼성전자"}), ("지수", B + "GetMarketIndexInfoService_V3/getStockMarketIndex_V3", {"idxNm": "코스피"}), ("옛 주식", B + "service/GetStockSecuritiesInfoService/getStockPriceInfo", {"itmsNm": "삼성전자"})]:
    for end in ("20200101", "20200110"):
        try:
            r = http_get_json(u, {"serviceKey": key, "resultType": "json", "numOfRows": 3, "pageNo": 1, "endBasDt": end, **ask}, timeout=15, retries=1)
            print(name, end, "모두", find_key(r, "totalCount"), json.dumps(find_key(r, "item"), ensure_ascii=False)[:500])
        except Exception as e: print(name, end, "안 됨", type(e).__name__, str(e).replace(key, "KEY")[:80])
