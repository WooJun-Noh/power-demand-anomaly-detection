"""잠깐 쓰는 것. 새로 더한 표를 받아 본다. 합치기 전에 지운다."""
import json, os, sys
sys.path.insert(0, ".")
from facts import stats
K = os.environ["KOSIS_KEY"]
stats.fetch.__defaults__ = (2, 20)
stats.LIFE = {k: v for k, v in stats.LIFE.items() if k in ("인구", "교통사고", "음주운전 사고", "화재", "사업체", "유치원", "쓰레기")}
for name, f in (("land", stats.land), ("towns", stats.towns)):
    try:
        d = f(K, {})
    except Exception as e:
        print("실패", name, type(e).__name__, str(e)[:300].replace(K, "")); continue
    t = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    print("===", name, len(t))
    if name == "land":
        print(d["때"])
        for k in ("전국", "인천", "경기 평택시", "경기 고양시 덕양구", "광주", "전남", "광주 동구", "전남 순천시"):
            print(k, d["값"].get(k))
        print(sorted(k for k in d["값"] if k.startswith("인천") or k.startswith("경기 부천") or k.startswith("경기 화성") or " " not in k or k.startswith("강원")))
        print("짧음", [(k, sum(x is not None for x in v)) for k, v in d["값"].items() if None in v])
    else:
        for k, v in d["값"].items():
            print(k, v["해"], v["값"]["전국"], v["값"]["인천 부평구"], v["값"].get("세종"))
