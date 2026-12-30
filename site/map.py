"""시군구 지도(site/map.json)를 만든다. 지도가 있는 갈래를 열 때만 화면이 받는다.

    npm pack @82chart/map-kr  (0.7.1, MIT) 을 풀고
    python site/map.py <package/dist> <stage.json>

경계는 통계청 SGIS(공공누리 1유형)의 행정동 경계를 vuski/admdongkor(CC BY 4.0)와 82chart가 다듬은 것이라, 자료 출처 화면(sources.html)에 적고 지도를 보이는 화면에서 그리로 잇는다. 지우지 말 것.
시군구의 차례는 dashboard/stage.json의 「시군구」와 같아야 한다(어긋나면 여기서 멈춘다). 시군구가 바뀌면 다시 돌린다.
"""

import json
import re
import sys
from pathlib import Path

# 경위도를 지도 위의 자리로 옮기는 식(가로, 세로). 시군구 256곳의 가운데 자리로 맞췄다. 기상 관측 지점을 놓을 때 쓴다
PLACE = [[201.85306, 0.4764345, -25178.9412], [-0.9831087, -247.573729, 9691.0841]]

if __name__ == "__main__":
    dist, names = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["시군구"]
    rows = re.findall(r'"\d{5}": \{ n: "([^"]+)",.*?d: "([^"]+)", label: \[([\d.]+), ([\d.]+)', (dist / "sigungu.js").read_text(encoding="utf-8"))
    assert len(rows) == len(names), (len(rows), len(names))
    for (n, *_), g in zip(rows, names):
        assert g == "세종" or g.replace(" ", "").endswith(n.replace(" ", "")), (n, g)
    text = next(t for f in (dist / "chunks").glob("*.js") if "var SIDO_GEO" in (t := f.read_text(encoding="utf-8")))
    sido = re.findall(r'"?\d\d"?: \{ [^}]*?d: "([^"]+)"', text[text.index("var SIDO_GEO"):])[:17]
    out = {"시군구": names, "길": [r[1] for r in rows], "자리": [[round(float(r[2])), round(float(r[3]))] for r in rows], "시도": sido, "식": PLACE}
    path = Path(__file__).with_name("map.json")
    path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(path.name, f"{path.stat().st_size / 1024:.0f}KB")
