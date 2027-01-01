"""잠깐 쓰는 것. KOSIS 표의 꼴을 본다. 합치기 전에 지운다."""
import json, os, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
K = os.environ["KOSIS_KEY"]
def get(path, **q):
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://kosis.kr/openapi/{path}?" + urllib.parse.urlencode({"apiKey": K, "format": "json", "jsonVD": "Y"} | q), headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            err = type(e).__name__
            time.sleep(1)
    return {"err": err}
if isinstance(get("statisticsList.do", method="getList", vwCd="MT_GTITLE01", parentListId=""), dict):
    raise SystemExit("안 닿음")
for org, t, o in (("101", "DT_1YL20881E", {}), ("101", "DT_1YL20881E", {"objL2": "ALL"}), ("101", "DT_1YL20881E", {"objL2": "ALL", "objL3": "ALL"}), ("408", "DT_PLCAHTUSE", {"objL2": "ALL"})):
    for se in ("M", "Y"):
        d = get("Param/statisticsParameterData.do", method="getList", orgId=org, tblId=t, objL1="ALL", itmId="ALL", prdSe=se, newEstPrdCnt=1, **o)
        print("===", org, t, se, list(o), str(d)[:150].replace(K, "") if isinstance(d, dict) else len(d), flush=True)
        if isinstance(d, list):
            for r in d[:14] + d[100:140] + d[-6:]:
                print(" | ".join(f"{k}={v}" for k, v in r.items() if v and k not in ("TBL_NM", "TBL_ID", "ORG_ID") and "ENG" not in k and "OBJ" not in k))
for org, t in (("101", "DT_1YL20881E"), ("408", "DT_PLCAHTUSE")):
    d = get("statisticsData.do", method="getMeta", type="ITM", orgId=org, tblId=t)
    print("== 분류", t, len(d))
    for r in d[:60] + d[-30:] if isinstance(d, list) else [str(d)[:200].replace(K, "")]:
        print(" | ".join(str(r.get(k)) for k in ("OBJ_ID", "OBJ_NM", "ITM_ID", "ITM_NM", "UP_ITM_ID", "UNIT_NM")) if isinstance(r, dict) else r)
