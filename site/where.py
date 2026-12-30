"""현재 위치를 시군구 이름으로 바꾸는 표(site/where.json)를 만든다. 설정에서 「현재 위치」를 고른 사람만 받고, 바꾸는 일은 그 브라우저 안에서 한다(site/where.js).

    pip install scipy
    python site/where.py <가게 표>      # facts/around.py의 shops()가 낸 표(동 · 경도 · 위도)를 to_pickle로 저장한 것

가게 250만 곳의 주소와 좌표(소상공인시장진흥공단 상가정보, 이용 제한 없음)에서 시군구의 경계를 가르는 데 필요한 점만 고른다. 가장 가까운 점의 시군구로 읽으면
가게 전체에서 시군구 98.3%, 시도 99.9%가 맞는다(2026년 9월 자료). 틀리는 곳은 대개 경계에서 100~200m 안이라, 화면은 정한 곳을 보여 주고 고칠 수 있게 한다.
시군구의 차례는 site/map.json과 같아야 한다. 시군구가 바뀌면 다시 돌린다.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SIDES = {"서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천", "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종", "경기도": "경기", "강원특별자치도": "강원", "충청북도": "충북",
         "충청남도": "충남", "전북특별자치도": "전북", "경상북도": "경북", "경상남도": "경남", "제주특별자치도": "제주", "전남광주통합특별시": "전남광주"}
FLAT = np.cos(np.radians(36.3))  # 경도 1도는 위도 1도보다 짧다. where.js도 같은 값을 쓴다


def flat(a):
    return np.column_stack([a[:, 0] * FLAT, a[:, 1]])


def cells(shops, names):
    """0.001도 칸마다 가장 많은 시군구. 이웃한 칸과 어긋나는 칸(좌표가 잘못 적힌 가게)은 뺀다."""
    from scipy.spatial import cKDTree
    at = shops["동"].str.split("|", expand=True)
    side = at[0].map(SIDES)
    g = (side + " " + at[1]).where(side != "세종", "세종").map({n: i for i, n in enumerate(names)}).to_numpy()
    xy = np.round(np.column_stack([shops["경도"].astype(float), shops["위도"].astype(float)]) * 1000).astype(int)
    n = pd.DataFrame({"x": xy[:, 0], "y": xy[:, 1], "g": g}).groupby(["x", "y", "g"]).size().rename("n").reset_index()
    c = n.sort_values("n", ascending=False).drop_duplicates(["x", "y"])
    a, g = c[["x", "y"]].to_numpy(), c["g"].to_numpy(int)
    near = cKDTree(flat(a)).query(flat(a), k=9)[1]
    ok = (g[near[:, 1:]] == g[:, None]).sum(1) >= 3
    return a[ok], g[ok]


def thin(a, g, most=14000):
    """성기게 시작해, 틀리게 읽는 자리에만 점을 더해 간다. 끝으로 안쪽의 점은 4km 칸에 하나만 남긴다."""
    from scipy.spatial import cKDTree
    rng = np.random.default_rng(1)

    def one(ids, size):
        t = pd.DataFrame({"i": ids, "a": a[ids, 0] // size, "b": a[ids, 1] // size, "g": g[ids]})
        return t.drop_duplicates(["a", "b", "g"])["i"].to_numpy()

    keep = np.unique(one(rng.permutation(len(a)), 60))
    for turn in range(14):
        bad = np.where(g[keep][cKDTree(flat(a[keep])).query(flat(a))[1]] != g)[0]
        print(turn, len(keep), f"틀린 칸 {len(bad) / len(a):.2%}")
        if len(keep) > most or len(bad) < 300:
            break
        keep = np.union1d(keep, one(rng.permutation(bad), max(1, 6 - turn)))
    a, g = a[keep], g[keep]
    near = cKDTree(flat(a)).query(flat(a), k=9)[1]
    inner = (g[near] == g[:, None]).all(1)
    keep = np.concatenate([np.where(~inner)[0], one(np.where(inner)[0], 40)])
    return a[keep], g[keep]


def main():
    here = Path(__file__).parent
    names = json.loads((here / "map.json").read_text(encoding="utf-8"))["시군구"]
    a, g = thin(*cells(pd.read_pickle(sys.argv[1]), names))
    out = []
    for i in range(len(names)):  # 시군구마다 가로 순으로 늘어놓고 앞 점과의 차이만 적는다
        p = a[g == i]
        p = p[np.lexsort((p[:, 1], p[:, 0]))]
        out.append(np.diff(p, axis=0, prepend=[[0, 0]]).ravel().tolist())
    path = here / "where.json"
    path.write_text(json.dumps({"시군구": names, "점": out}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(path.name, len(a), f"{path.stat().st_size / 1024:.0f}KB")


if __name__ == "__main__":
    main()
