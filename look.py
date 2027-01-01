import os, json
from facts import stats
K = os.environ["KOSIS_KEY"]
def go(org, t, show=12, **q):
    for lv in range(1, 6):
        try:
            d = stats.table(K, t, org=org, itmId="ALL", **{f"objL{n}": "ALL" for n in range(1, lv + 1)}, **q)
            break
        except Exception as e:
            print(t, lv, type(e).__name__, str(e)[:120].replace(K, "*"))
    else:
        return
    print("##", t, lv, len(d), sorted({r["PRD_DE"] for r in d}), {r["ITM_ID"]: (r["ITM_NM"], r.get("UNIT_NM")) for r in d}, d[0].get("LST_CHN_DE"))
    for n in range(1, lv + 1):
        x = {r[f"C{n}"]: r[f"C{n}_NM"] for r in d if f"C{n}" in r}
        print(n, d[0].get(f"C{n}_OBJ_NM"), len(x), str(x)[:900])
    print("|".join(" ".join(str(r.get(f"C{n}_NM")) for n in range(1, lv + 1)) + f' {r["ITM_NM"]} {r["DT"]}' for r in d[:show]))
    return d
go("116", "DT_MLTM_5328", 260, prdSe="M", newEstPrdCnt=1)
go("101", "DT_1YL202004E", 60, prdSe="M", newEstPrdCnt=1)
for a, b in (("202605", "202607"),):
    d = stats.table(K, "DT_MLTM_2082", org="116", itmId="ALL", objL1="ALL", objL2="ALL", prdSe="M", startPrdDe=a, endPrdDe=b)
    print("SPLIT", "|".join(f'{r["PRD_DE"]} {r["C1_NM"]} {r["C2_NM"]} {r["DT"]}' for r in d if r["C1_NM"] in ("인천", "광주", "전남", "전남광주")))
d = stats.table(K, "DT_1B8000I", itmId="T40+T50", objL1="ALL", prdSe="Y", newEstPrdCnt=11)
print("OLD", len(d), {r["C1"]: r["C1_NM"] for r in d if r["PRD_DE"] == "2016" and (r["C1"][:2] in ("23", "31", "33", "37", "47") or "변" in r["C1_NM"])})
