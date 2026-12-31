"""시군구마다 사람이 사는 가운데 자리를 site/map.json의 「사람」에 적는다. 관측 지점이 없는 시군구의 날씨를 가까운 지점들로 채울 때 쓴다(site/view.js의 spread, analyst/morning.py의 mixes).

    python site/center.py <data 브랜치를 받은 폴더>

땅의 가운데(「자리」)로 하면 사람이 바닷가에 모여 사는 삼척이 태백산맥의 지점과 섞여 5도 낮아지고, 지도에서 옮겨 그린 울릉도가 백령도 옆에 놓인다(2026-12-31에 고침).
동의 자리는 ask/facts.json의 「동」(가게가 모인 곳), 사람 수는 ask/places.json의 인구다. 시군구가 바뀌면 site/map.py 다음에 다시 돌린다.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

LONG = {"서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천", "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종", "경기도": "경기", "강원특별자치도": "강원", "충청북도": "충북",
        "충청남도": "충남", "전북특별자치도": "전북", "경상북도": "경북", "경상남도": "경남", "제주특별자치도": "제주", "전남광주통합특별시": "전남광주"}


def centers(land, places, spots):
    """land의 시군구 차례대로 [가로, 세로]. 자료가 없는 곳은 땅의 가운데."""
    (a, b, c), (d, e, f) = land["식"]
    people, sums = places["칸"].index("인구") + 2, defaultdict(lambda: [0, 0, 0])
    for r in places["동"]:
        side, gu = places["시군구"][r[0]]
        at = spots.get("|".join((side, gu or "", r[1])))
        if at and r[people]:
            s = sums[f"{LONG[side]} {gu}" if gu and LONG[side] != "세종" else LONG[side]]
            for i, v in enumerate((at[0] * r[people], at[1] * r[people], r[people])):
                s[i] += v
    out = []
    for name, spot in zip(land["시군구"], land["자리"]):
        x, y, n = sums.get(name, (0, 0, 0))
        out.append([round(a * x / n + b * y / n + c), round(d * x / n + e * y / n + f)] if n else spot)
        if not n:
            print("사람 자리를 모름:", name)
    return out


if __name__ == "__main__":
    path, root = Path(__file__).with_name("map.json"), Path(sys.argv[1])
    read = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
    land = read(path)
    land["사람"] = centers(land, read(root / "ask" / "places.json"), read(root / "ask" / "facts.json")["동"]["곳"])
    path.write_text(json.dumps(land, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(path.name, f"{path.stat().st_size / 1024:.0f}KB")
