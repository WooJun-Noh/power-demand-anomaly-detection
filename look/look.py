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
def look(t):
    L = [f"=== {t}"]
    for o in ({}, {"objL2": "ALL"}):
        d = get("Param/statisticsParameterData.do", method="getList", orgId="101", tblId=t, objL1="ALL", itmId="ALL", prdSe="Y", newEstPrdCnt=1, **o)
        if isinstance(d, list):
            break
    if not isinstance(d, list):
        return L + [str(d)[:200].replace(K, "")]
    for r in d:
        if r["C1"] in ("00", "11", "23", "23090", "31010", "39", "39010", "11010") or len(d) < 30:
            L.append(" | ".join(str(r.get(k, "")) for k in ("PRD_DE", "C1", "C1_NM", "C2_NM", "ITM_ID", "ITM_NM", "UNIT_NM", "DT")))
    for it in sorted({(r["ITM_ID"], r.get("C2", "")) for r in d}):
        v = [(r["C1"], r["DT"]) for r in d if (r["ITM_ID"], r.get("C2", "")) == it]
        num = lambda x: float(x) if x.replace(".", "").replace("-", "").isdigit() else 0
        L.append(f"{it} 곳 {len(v)} 5자리 {sum(len(c) == 5 for c, _ in v)} 합 {sum(num(x) for c, x in v if len(c) == 5):,.1f} 딸린구 {sum(len(c) == 5 and c[2] in '01' and c[4] != '0' for c, _ in v)} 빈값 {sum(not num(x) for _, x in v)} 마지막 {d[0].get('LST_CHN_DE')}")
    return L
T = ["DT_1YL20881E", "DT_1YL20832", "DT_1YL20842", "DT_1YL21051", "DT_1YL21081", "DT_1YL20921", "DT_1YL21321", "DT_1YL202105E", "DT_1YL21201", "DT_1YL20741", "DT_1YL14001", "DT_1YL202108"]
with ThreadPoolExecutor(4) as ex:
    for L in ex.map(look, T):
        print("\n".join(L), flush=True)
