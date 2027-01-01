import os, json, urllib.parse
from facts import stats
K = os.environ["KOSIS_KEY"]
d = stats.fetch("https://kosis.kr/openapi/statisticsData.do?" + urllib.parse.urlencode({"method": "getMeta", "type": "ITM", "apiKey": K, "orgId": "116", "tblId": "DT_MLTM_5328", "format": "json", "jsonVD": "Y"}))
obj = {}
for r in d:
    obj.setdefault((r.get("OBJ_ID_SN"), r["OBJ_ID"], r["OBJ_NM"]), []).append((r["ITM_ID"], r["ITM_NM"]))
for k, v in obj.items():
    print("##", k, len(v), str(v)[:1500])
ks = sorted((k for k in obj if k[1] != "ITEM"), key=lambda k: int(k[0] or 0))
pick = lambda k: next((i for i, n in obj[k] if n in ("계", "합계", "소계", "전국", "총계")), obj[k][0][0])
q = {"itmId": "ALL", "prdSe": "M", "newEstPrdCnt": 1}
big = max(ks, key=lambda k: len(obj[k]))
for n, k in enumerate(ks, 1):
    q[f"objL{n}"] = "ALL" if k == big or len(obj[k]) in (16, 17, 18, 19, 20) else pick(k)
print(q)
try:
    d = stats.table(K, "DT_MLTM_5328", org="116", **q)
    print("ROWS", len(d), "|".join(" ".join(str(r.get(f"C{n}_NM")) for n in range(1, 5)) + f' {r["ITM_NM"]} {r["PRD_DE"]} {r["DT"]}' for r in d[:270]))
except Exception as e:
    print(str(e)[:200].replace(K, "*"))
