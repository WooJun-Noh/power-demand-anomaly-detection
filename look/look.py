"""잠깐 쓰는 것. KOSIS 표의 목록과 꼴을 본다. 합치기 전에 지운다."""
import json, os, time, urllib.parse, urllib.request
K = os.environ["KOSIS_KEY"]
def get(path, **q):
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://kosis.kr/openapi/{path}?" + urllib.parse.urlencode({"apiKey": K, "format": "json", "jsonVD": "Y"} | q), headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            err = type(e).__name__
            time.sleep(2)
    return {"err": err}
def walk(vw, up, deep=0, path=""):
    d = get("statisticsList.do", method="getList", vwCd=vw, parentListId=up)
    if not isinstance(d, list):
        print("?", vw, up, str(d)[:150].replace(K, "")); return
    for r in d:
        if r.get("TBL_ID"):
            print("표", path, r["ORG_ID"], r["TBL_ID"], r["TBL_NM"], sep=" | ")
        elif deep < 4:
            walk(vw, r["LIST_ID"], deep + 1, path + "/" + r["LIST_NM"])
if isinstance(get("statisticsList.do", method="getList", vwCd="MT_GTITLE01", parentListId=""), dict):
    raise SystemExit("안 닿음")
walk("MT_GTITLE01", "")
for w in ("지가변동률 시군구", "국민기초생활보장 수급자 시군구", "교통사고 시군구", "사업체수 시군구", "노인요양시설 시군구", "상수도 요금 시군구", "재정자립도 시군구", "주차장 시군구", "범죄 시군구"):
    d = get("statisticsSearch.do", method="getList", searchNm=w, resultCount=12)
    for r in d if isinstance(d, list) else [d]:
        print("찾음", w, r.get("ORG_ID"), r.get("TBL_ID"), r.get("TBL_NM"), r.get("STRT_PRD_DE"), r.get("END_PRD_DE"), sep=" | ")
