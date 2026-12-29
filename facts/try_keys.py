import time
from concurrent.futures import ThreadPoolExecutor
import io, json, os, re, urllib.parse, urllib.request, zipfile
K = {k: os.environ.get(k, "").strip() for k in ("DART_KEY", "LOFIN_KEY", "KEPCO_KEY")}
for k, v in K.items():
    print(k, "있음" if v else "없음", "길이", len(v), "영숫자만", bool(re.fullmatch(r"[A-Za-z0-9]+", v)), flush=True)
def hide(s):
    for v in K.values():
        if v: s = s.replace(v, "***")
    return s
def get(url, **q):
    r = urllib.request.Request(url + ("?" + urllib.parse.urlencode(q) if q else ""), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(r, timeout=12) as f: return f.read()
EX = ThreadPoolExecutor(12)
def show(name, f, n=1800): EX.submit(_show, name, f, n)
def _show(name, f, n):
    t = time.time()
    try: x = f()
    except Exception as e: x = f"오류 {type(e).__name__} {e}"
    print("\n==", name, f"{time.time()-t:.1f}초", "\n", hide(x if isinstance(x, str) else x.decode("utf-8", "replace"))[:n], flush=True)
D = "https://opendart.fss.or.kr/api/"
def corp():
    b = get(D + "corpCode.xml", crtfc_key=K["DART_KEY"])
    if b[:2] != b"PK": return b
    t = zipfile.ZipFile(io.BytesIO(b)).read("CORPCODE.xml").decode()
    return f"{len(t)} 상장 {len(re.findall(r'<stock_code>[0-9A-Z]{6}</stock_code>', t))} " + t[:400]
show("corpCode", corp)
show("배당 삼성전자", lambda: get(D + "alotMatter.json", crtfc_key=K["DART_KEY"], corp_code="00126380", bsns_year=2025, reprt_code=11011), 6000)
show("배당 한전", lambda: get(D + "alotMatter.json", crtfc_key=K["DART_KEY"], corp_code="00159193", bsns_year=2025, reprt_code=11011), 5000)
show("주요계정 여럿", lambda: get(D + "fnlttMultiAcnt.json", crtfc_key=K["DART_KEY"], corp_code="00126380,00159193", bsns_year=2025, reprt_code=11011), 6000)
show("주요계정 3분기", lambda: get(D + "fnlttMultiAcnt.json", crtfc_key=K["DART_KEY"], corp_code="00126380", bsns_year=2026, reprt_code=11014), 5000)
L = "https://www.lofin365.go.kr/lf/hub/"
for c in ("JEDHI", "AIDFA", "BEDDH", "JFIED", "HEDFC", "QWGJK", "CDDFA", "GGNSE", "FIACRV"):
    for y in (2026, 2025):
        show(f"{c} {y}", lambda c=c, y=y: get(L + c, Key=K["LOFIN_KEY"], Type="json", pIndex=1, pSize=2, fyr=y))
show("DART 약관", lambda: re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", get("https://opendart.fss.or.kr/intro/terms.do").decode("utf-8", "replace"), flags=re.S)), 14000)
show("지방재정365 첫 화면", lambda: "\n".join(sorted(set(re.findall(r"""(?:href|onclick)=["'][^"']*(?:api|hub|copy|terms|LF)[^"']*["'][^>]*>[^<]{0,40}""", get("https://www.lofin365.go.kr/").decode("utf-8", "replace"), flags=re.I)))), 9000)
