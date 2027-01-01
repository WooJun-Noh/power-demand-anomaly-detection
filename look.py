import os, json, urllib.parse
from facts import stats
K = os.environ["KOSIS_KEY"]
for w in ("경로당", "노인여가복지시설", "시군구 혼인건수", "시군구 이혼", "조이혼율 시군구", "미분양 시군구", "사회복지시설 시군구", "조혼인율 시군구"):
    try:
        d = stats.fetch("https://kosis.kr/openapi/statisticsSearch.do?" + urllib.parse.urlencode({"method": "getList", "apiKey": K, "searchNm": w, "format": "json", "jsonVD": "Y", "resultCount": 20}), tries=2)
        print("==", w)
        for r in d if isinstance(d, list) else [d]:
            print({k: r.get(k) for k in ("ORG_ID", "TBL_ID", "TBL_NM", "STRT_PRD_DE", "END_PRD_DE")} if "TBL_ID" in r else str(r)[:200])
    except Exception as e:
        print(w, type(e).__name__)
for org, t, q in (("101", "DT_1YL20941", {"prdSe": "Y"}), ("101", "DT_1B83A35", {"prdSe": "Y"}), ("116", "DT_MLTM_2082", {"prdSe": "M"}), ("101", "DT_1YL20961", {"prdSe": "Y"}), ("101", "DT_1B85033", {"prdSe": "Y"}), ("101", "DT_1YL20951", {"prdSe": "Y"})):
    for lv in ({"objL1": "ALL"}, {"objL1": "ALL", "objL2": "ALL"}, {"objL1": "ALL", "objL2": "ALL", "objL3": "ALL"}):
        try:
            d = stats.table(K, t, org=org, itmId="ALL", newEstPrdCnt=1, **q, **lv)
        except Exception as e:
            print(t, lv, type(e).__name__, str(e)[:120].replace(K, "*"))
            continue
        print("##", t, d[0].get("TBL_NM"), len(d), d[0]["PRD_DE"], {r["ITM_ID"]: (r["ITM_NM"], r.get("UNIT_NM")) for r in d})
        for n in (2, 3):
            print({r[f"C{n}"]: r[f"C{n}_NM"] for r in d if f"C{n}" in r})
        for r in d[:12] + d[-3:]:
            print(r["C1"], r["C1_NM"], r.get("C2_NM"), r["ITM_NM"], r["DT"])
        break
