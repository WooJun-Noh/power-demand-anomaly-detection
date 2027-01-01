import json, os, time, urllib.parse, urllib.request
E="https://ecos.bok.or.kr/api"; K=os.environ["ECOS_KEY"]; D=os.environ["DART_KEY"]
UA={"User-Agent":"Mozilla/5.0"}
def raw(u,t=60):
    try:
        with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=t) as r: return r.read().decode("utf-8","replace")
    except Exception as e: return "ERR "+type(e).__name__+" "+str(getattr(e,"code",""))
def j(u):
    s=raw(u)
    try: return json.loads(s)
    except Exception: return {"raw":s[:300].replace(K,"*").replace(D,"*")}
print("## ECOS 표")
t=j(f"{E}/StatisticTableList/{K}/json/kr/1/2000/").get("StatisticTableList",{}).get("row",[])
print(len(t))
want=[r for r in t if any(w in r["STAT_NAME"] for w in ("뉴스","심리","소비자동향","기업경기","경제심리"))]
for r in want: print(r["STAT_CODE"],r["STAT_NAME"],r["CYCLE"],r["SRCH_YN"])
for r in want:
    if r["SRCH_YN"]!="Y": continue
    it=j(f"{E}/StatisticItemList/{K}/json/kr/1/400/{r['STAT_CODE']}").get("StatisticItemList",{}).get("row",[])
    print("--",r["STAT_CODE"],r["STAT_NAME"],len(it))
    for x in it[:60]: print("  ",x["GRP_NAME"],x["ITEM_CODE"],x["ITEM_NAME"],x["CYCLE"],x["START_TIME"],x["END_TIME"],x["DATA_CNT"])
print("## GDELT DOC")
for q,m in (('(환율 OR 달러) sourcelang:korean','timelinetone'),('theme:ECON_HOUSING_PRICES sourcelang:korean','timelinetone'),('"oil price"','timelinevolraw'),('theme:ECON_INTEREST_RATES sourcelang:korean','timelinevolraw')):
    s=raw("https://api.gdeltproject.org/api/v2/doc/doc?"+urllib.parse.urlencode(dict(query=q,mode=m,format="json",startdatetime="20170101000000",enddatetime="20261231000000")))
    print(q,m,len(s),s[:200].replace("\n"," "),"...",s[-200:].replace("\n"," ")); time.sleep(8)
print("## DART 목록")
for ty in "ABCDEFGHIJ":
    for c in "YK":
        d=j("https://opendart.fss.or.kr/api/list.json?"+urllib.parse.urlencode(dict(crtfc_key=D,bgn_de="20261101",end_de="20261130",pblntf_ty=ty,corp_cls=c,page_count=100)))
        from collections import Counter
        n=Counter(x["report_nm"].strip() for x in d.get("list",[]))
        print(ty,c,d.get("status"),d.get("total_count"),d.get("total_page"),n.most_common(8))
for p in ("elestock","majorstock"):
    d=j(f"https://opendart.fss.or.kr/api/{p}.json?crtfc_key={D}&corp_code=00126380")
    l=d.get("list",[]); print(p,d.get("status"),len(l),l[:1],l[-1:])
print("## korea.kr")
for u in ("https://www.korea.kr/briefing/pressReleaseList.do?"+urllib.parse.urlencode(dict(srchWord="수출입 현황",pageIndex=1,startDate="2026-09-01",endDate="2026-12-31")),"https://www.korea.kr/briefing/pressReleaseView.do?newsId=156788682","https://www.customs.go.kr/kcs/na/ntt/selectNttList.do?mi=2891&bbsId=1362"):
    s=raw(u); print(u[:120],len(s)); 
    import re
    print(re.findall(r'newsId=(\d+)[^>]*>(?:\s|<[^>]+>)*([^<]{5,80})',s)[:12]); print(re.findall(r'(?:href|data-[a-z]+)="([^"]*(?:down|file)[^"]*)"',s,re.I)[:6])
