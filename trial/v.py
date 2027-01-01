import re,html,sys,urllib.request
sys.path.insert(0,'.')
from part6_ahead.clues_raw import fetch,PRESS
for n in ('156308202','156360045','156411786','156520565','156655802'):
    b=fetch(f"{PRESS}View.do?newsId={n}")
    t=" ".join(html.unescape(re.sub(r"<[^>]+>"," ",re.sub(r"(?s)<(script|style).*?</\1>"," ",b))).split())
    i=t.find('수출'); print('##',n,len(b),len(t),t.count('억'),flush=True)
    print(sorted(set(re.findall(r'(?:href|src|data-[a-z]+)="([^"]*(?:download|docView|fileId|viewer|hwp|pdf)[^"]*)"',b)))[:12])
    print(re.findall(r'[^<>"]{0,60}\.(?:hwpx?|pdf|docx|odt)',b)[:8])
    for f in dict.fromkeys(re.findall(r"/common/download\.do\?fileId=\d+&(?:amp;)?tblKey=\w+",b)):
        try:
            with urllib.request.urlopen(urllib.request.Request("https://www.korea.kr"+html.unescape(f),headers={"User-Agent":"Mozilla/5.0"}),timeout=60) as r: g=r.read();print(f,len(g),g[:8],r.headers.get('content-disposition','')[:90])
        except Exception as e: print(f,type(e).__name__,e)
