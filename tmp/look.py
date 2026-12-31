import json, os, urllib.parse, urllib.request
from facts.stats import fetch, table
B, K = os.environ["ECOS_KEY"].strip(), os.environ["KOSIS_KEY"].strip()
def show(*a): print(*[str(x).replace(B, "*").replace(K, "*") for x in a], flush=True)
def tryit(name, f):
    try: f()
    except Exception as e: show(name, "실패", type(e).__name__, str(e)[:200])
def items(t):
    d = fetch(f"https://ecos.bok.or.kr/api/StatisticItemList/{B}/json/kr/1/200/{t}")
    for r in d.get("StatisticItemList", {}).get("row", [])[:80]: show(t, r["ITEM_CODE"], r["ITEM_NAME"], r["CYCLE"], r["START_TIME"], r["END_TIME"], r["DATA_CNT"], r.get("UNIT_NAME"))
    if "StatisticItemList" not in d: show(t, d)
for t in ("731Y001", "901Y118", "901Y011", "403Y001", "404Y014", "901Y062", "902Y003"): tryit(t, lambda: items(t))
def search(w):
    q = urllib.parse.urlencode({"method": "getList", "apiKey": K, "searchNm": w, "format": "json", "jsonVD": "Y", "resultCount": 20, "sort": "RANK"})
    d = fetch("https://kosis.kr/openapi/statisticsSearch.do?" + q)
    for r in d if isinstance(d, list) else [d]: show(w, "|", r.get("ORG_ID"), r.get("TBL_ID"), r.get("TBL_NM"), r.get("STRT_PRD_DE"), r.get("END_PRD_DE"), r.get("STAT_NM"), r.get("err", ""))
for w in ("주민등록인구 월 시도", "전기차 등록 월별", "자동차등록 연료별", "교통사고 월별 사망", "화재 월별", "월별 지진", "소매판매 월", "수출입총괄 월", "사망자수 월별", "응급실 내원 월별", "주택매매거래 월별", "사업체 종사자 월"): tryit(w, lambda: search(w))
def pop():
    for t in ("DT_1B040A3", "DT_1B040B3"):
        d = table(K, t, objL1="00", itmId="ALL", prdSe="M", newEstPrdCnt=1); show(t, d[:3])
        d = table(K, t, objL1="00", itmId="ALL", prdSe="M", startPrdDe="199201", endPrdDe="202612"); show(t, len(d), d[0]["PRD_DE"], d[-1]["PRD_DE"])
tryit("인구", pop)
def cpi():
    d = table(K, "DT_1M25112", objL1="T10", objL2="0", itmId="T", prdSe="M", startPrdDe="196501", endPrdDe="202612"); show("CPI", len(d), d[0]["PRD_DE"])
    for a in ("198501", "200001"):
        d = table(K, "DT_1M25112", objL1="T10", objL2="ALL", itmId="T", prdSe="M", startPrdDe=a, endPrdDe=a[:4] + "02"); show("품목", a, len(d))
tryit("cpi", cpi)
