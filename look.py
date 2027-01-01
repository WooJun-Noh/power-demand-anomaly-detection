import os, json
from facts import stats
K = os.environ["KOSIS_KEY"]
def go(org, t, show=12, **q):
    try:
        d = stats.table(K, t, org=org, itmId="ALL", **q)
    except Exception as e:
        return print(t, type(e).__name__, str(e)[:120].replace(K, "*"))
    print("##", t, len(d), sorted({r["PRD_DE"] for r in d}), {r["ITM_ID"]: (r["ITM_NM"], r.get("UNIT_NM")) for r in d}, d[0].get("LST_CHN_DE"))
    for n in (2, 3):
        x = {r[f"C{n}"]: r[f"C{n}_NM"] for r in d if f"C{n}" in r}
        print(len(x), str(x)[:600])
    for r in d[:show]:
        print(r["C1"], r["C1_NM"], r.get("C2_NM"), r.get("C3_NM"), r["ITM_NM"], r["DT"])
    return d
d = go("101", "DT_1B8000I", 40, objL1="ALL", objL2="ALL", prdSe="Y", newEstPrdCnt=1) or go("101", "DT_1B8000I", 40, objL1="ALL", prdSe="Y", newEstPrdCnt=1)
if d:
    for c in ("12", "1224010", "24", "24010", "36", "23", "23010", "29", "31", "31010", "31011"):
        print(c, [(r["C1_NM"], r.get("C2_NM"), r["ITM_NM"], r["DT"]) for r in d if r["C1"] == c])
    print(len({r["C1"] for r in d}), " ".join(f'{r["C1"]}{r["C1_NM"]}' for r in {r["C1"]: r for r in d}.values()))
d = go("116", "DT_MLTM_2082", 0, objL1="ALL", objL2="ALL", prdSe="M", newEstPrdCnt=1)
if d:
    print("ALL2082", "|".join(f'{r["C1_NM"]} {r["C2_NM"]} {r["DT"]}' for r in d))
go("116", "DT_MLTM_2082", 0, objL1="ALL", objL2="ALL", prdSe="M", startPrdDe="202506", endPrdDe="202512")
go("116", "DT_MLTM_5328", 30, objL1="ALL", objL2="ALL", prdSe="M", newEstPrdCnt=1) or go("116", "DT_MLTM_5328", 30, objL1="ALL", objL2="ALL", objL3="ALL", prdSe="M", newEstPrdCnt=1)
go("101", "DT_1YL202004E", 12, objL1="ALL", prdSe="M", newEstPrdCnt=1)
