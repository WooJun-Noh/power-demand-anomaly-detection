import re, html, urllib.parse, collections, io, zipfile
from part6_ahead import customs as c
def L(**k):
    return c.get(f"{c.SITE}/briefing/pressReleaseList.do?"+urllib.parse.urlencode(dict(pageIndex=1,startDate="2026-06-01",endDate="2027-01-02",**k))).decode("utf-8","replace")
for k in ({"srchWord":"수출입 동향"},{"srchWord":"연간 수출입 동향"},{"srchWord":"월 수출입 동향"}):
    b=L(**k);print(k,c.titles(b))
i=b.find("산업통상부");print(re.findall(r'value="([A-Z]\d{5})"[^>]*>\s*([^<]{2,12})<',b)[:80])
t={n:x for n,x in c.titles(L(srchWord="월 수출입 동향")).items() if re.search(r"월.{0,8}수출입\s*동향",x)}
for n in list(t)[:3]:
    b=c.get(f"{c.SITE}/briefing/pressReleaseView.do?newsId={n}").decode("utf-8","replace")
    txt=" ".join(html.unescape(re.sub(r"<[^>]+>"," ",re.sub(r"(?s)<(script|style).*?</\1>"," ",b))).split())
    for m in list(re.finditer(r"수출[^.]{0,80}억\s*달러",txt))[:5]: print("화면",n,m[0])
    for f in dict.fromkeys(re.findall(r"/common/download\.do\?fileId=\d+&(?:amp;)?tblKey=\w+",b)):
        g=c.get(c.SITE+html.unescape(f));w=c.words(g);print(n,f,g[:4],len(g),len(w),c.read(w));print(" ".join(w.split())[:900])
        if g[:2]==b"PK": print(zipfile.ZipFile(io.BytesIO(g)).namelist()[:20])
