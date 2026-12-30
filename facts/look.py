import os, collections
from facts import stats as s
from part5_money.realty_fetch import scrub
E, K = os.environ["ECOS_KEY"].strip(), os.environ["KOSIS_KEY"].strip()
def run(f):
    try: f()
    except Exception as e: print(scrub(scrub(f"실패 {type(e).__name__} {e}"[:300], E), K), flush=True)
def items(t):
    d = s.fetch(f"https://ecos.bok.or.kr/api/StatisticItemList/{E}/json/kr/1/1000/{t}")
    for r in d.get("StatisticItemList", {}).get("row", []) or [d]:
        print(t, r.get("ITEM_CODE"), r.get("P_ITEM_CODE"), r.get("ITEM_NAME"), r.get("CYCLE"), r.get("START_TIME"), r.get("END_TIME"), r.get("DATA_CNT"), r.get("RESULT", ""), flush=True)
for t in ("902Y006", "121Y007", "121Y004"): run(lambda: items(t))
def sido():
    r = s.table(K, s.PRICES, objL1="ALL", objL2="0", itmId="T", prdSe="M", newEstPrdCnt=1)
    for x in r: print(x["C1"], x["C1_NM"], x["PRD_DE"], x["DT"])
run(sido)
def many():
    r = s.table(K, s.PRICES, objL1="ALL", objL2="ALL", itmId="T", prdSe="M", startPrdDe="202611", endPrdDe="202611")
    c = collections.Counter(x["C1_NM"] for x in r); print(len(r), c)
    r = s.table(K, s.PRICES, objL1="ALL", objL2="ALL", itmId="T", prdSe="M", startPrdDe="201611", endPrdDe="201611")
    print(len(r), collections.Counter(x["C1_NM"] for x in r))
run(many)
