import re,html,urllib.parse,sys,time
sys.path.insert(0,'.')
from part6_ahead.clues_raw import fetch,PRESS,TITLE
def titles(b):
    o={}
    for n,t in re.findall(r'newsId=(\d+)[^>]*>(.*?)</a>',b,re.S):
        t=" ".join(html.unescape(re.sub(r"<[^>]+>"," ",t)).split())
        if t: o.setdefault(n,t[:70])
    return o
base=dict(srchWord="수출입 현황",pageIndex=1,startDate="2024-01-01",endDate="2024-06-30")
for add in ({},{"repCode":"B00003","repCodeType":"정부기관"},{"repCode":"B00003","repCodeType":"외청"},{"srchKeyword":"title"},{"period":"direct"},{"srchWord":"1일 ~ 수출입 현황 잠정치"},{"srchWord":"수출입 현황 [잠정치]","repCode":"B00003","repCodeType":"외청"}):
    b=fetch(PRESS+"List.do?"+urllib.parse.urlencode(base|add)); o=titles(b); k=[t for t in o.values() if TITLE.search(t)]
    m=re.search(r'(?:총|전체)\s*(?:<[^>]+>\s*)*([\d,]+)\s*(?:<[^>]+>\s*)*건',b)
    print(add,len(o),len(k),m and m[1],list(o.values())[:4],k[:3]); time.sleep(1)
i=b.find('name="repCode'); print(b[i-300:i+900])
print(re.findall(r'<option[^>]*value="(B0000\d)"[^>]*>([^<]+)',b)[:20])
v=fetch(PRESS+"View.do?newsId=156788682"); j=v.find('수출 '); 
t=" ".join(html.unescape(re.sub(r"<(script|style).*?</\1>|<[^>]+>"," ",v,flags=re.S)).split()); j=t.find('11월 10일'); print(len(t),t[j-100:j+1800])
