import json, sys
from analyst.sources.base import service_key
from part5_money.realty_fetch import http_get, scrub
B="https://apis.data.go.kr/1240000/IndicatorService/"
key=service_key()
rows,page=[],1
def call(op,**k):
    return json.loads(http_get(B+op,{"serviceKey":key,"format":"json"}|k))["response"]
try:
    while True:
        d=call("IndListSearchRequest",pageNo=page,numOfRows=1000)
        it=d["body"]["items"]["item"]
        if page==1: print(d["header"],d["body"]["totalCount"],it[0])
        rows+=it; page+=1
        if len(rows)>=int(d["body"]["totalCount"]) or not it: break
except Exception as e: print(scrub(repr(e)[:400],key))
print(len(rows))
for r in rows: print("|".join(str(v) for k,v in r.items() if len(str(v))<90))
