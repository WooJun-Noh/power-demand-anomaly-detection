import json, os, re
from facts.stats import fetch
K = os.environ["ECOS_KEY"]
def go(p):
    try: return fetch("https://ecos.bok.or.kr/api/" + p.replace("KEY", K), 2, 20)
    except Exception as e: return {"오류": type(e).__name__ + re.sub(re.escape(K), "KEY", str(e))[:100]}
for t in ("802Y001", "901Y014", "902Y002"):
    r = go(f"StatisticItemList/KEY/json/kr/1/200/{t}")
    rows = r.get("StatisticItemList", {}).get("row", [])
    if not rows: print("줄", t, json.dumps(r, ensure_ascii=False)[:400])
    for x in rows: print("줄", t, x["GRP_CODE"], x["ITEM_CODE"], x["ITEM_NAME"], x["CYCLE"], x["START_TIME"], x["END_TIME"], x["DATA_CNT"])
print("줄", json.dumps(go("StatisticSearch/KEY/json/kr/1/3/802Y001/D/19950101/20261231/0001000"), ensure_ascii=False)[:900])
print("줄", json.dumps(go("StatisticSearch/KEY/json/kr/1/3/902Y002/M/201501/202612"), ensure_ascii=False)[:900])
print("줄", json.dumps(go("StatisticMeta/KEY/json/kr/1/50/국제 주요국 주가지수".replace(" ", "%20")), ensure_ascii=False)[:1500])
