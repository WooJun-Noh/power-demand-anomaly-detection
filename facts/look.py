import os
from facts import stats as s
E = os.environ["ECOS_KEY"].strip()
try:
    for t in ("121Y007", "121Y004"):
        for r in s.fetch(f"{s.ECOS.replace('StatisticSearch','StatisticItemList')}/{E}/json/kr/1/1000/{t}")["StatisticItemList"]["row"]:
            if r["CYCLE"] == "A": print("묶음", r["ITEM_CODE"], r["ITEM_NAME"], r.get("GRP_NAME"), r.get("P_ITEM_NAME"))
except Exception as e: print("실패", type(e).__name__)
