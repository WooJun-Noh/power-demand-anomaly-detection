"""많이 흐렸는데도 W가 낮에 「이상 · 높음」을 걸지 않은 날이, 걸린 날과 계절이나 요일에서 갈리는지 센다.

28일차(check_week_sun_depth.py)에서 일조가 적었던 140일 중 걸린 37일의 일조차 중앙값은 −5.08시간이었지만,
안 걸린 103일 중 12일은 그보다 더 흐렸다. 29일차(check_week_sun_temp.py)에서 기온은 걸림을 가르지 않았다.
그래서 그 12일과 걸린 37일을 달 · 요일로 나눠, 계절이나 요일이 걸림을 갈랐는지 본다.

방법
- 대상 날 · 걸림 · 일조차는 check_week_sun_rate.day_table을 그대로 쓴다(27 ~ 29일차와 같은 346일)
- 걸린 날 = 일조차 < 0 이고 걸린 날(37일)
- 많이 흐렸는데 안 걸린 날 = 일조차 < 0 이고 안 걸렸으며, 일조차가 걸린 날의 일조차 중앙값보다 낮은 날
- 계절은 29일차와 같다: 여름 6 ~ 9월 · 겨울 11 ~ 3월 · 나머지 4 · 5 · 10월
- 요일은 평일(월 ~ 금) · 토 · 일로 묶는다(공휴일은 day_table에서 이미 빠짐)

미리 정한 판정(결과를 보기 전에 적음 · 2026-12-16)
- 축(계절 · 요일)마다 따로 판정한다
- 그 축에서 안 걸린 날이 가장 많이 든 칸을 고르고(같으면 앞 칸), 안 걸린 날 가운데 그 칸의 비율이
  걸린 날 가운데 그 칸의 비율의 2배 이상이면 「그 축이 갈랐을 수 있음」, 아니면 「그 축은 안 보임」
- 걸린 날에서 그 칸이 0일이고 안 걸린 날에서 1일 이상이면 2배 이상으로 본다
- 두 묶음 중 하나라도 0일이면 「셀 수 없음」
- 보조(판정에 쓰지 않음): 두 묶음의 달별 · 요일별 날 수, 안 걸린 날 목록(날짜 · 요일 · 일조차),
  두 묶음을 합친 날에서 묶음 표시를 2만 번 섞었을 때(seed 0) 고른 칸의 비율 배수가 관측 이상으로 나온 횟수
  (새 문턱을 만들지 않으려고 출력만 한다)
- 이 스크립트는 셈 · 출력만 하고 detect.py와 진단 화면은 바꾸지 않는다

한계: 안 걸린 날이 12일 안팎이라 한 칸에 몇 날만 몰려도 배수가 크게 나온다. 일조는 하루 합계 · 전국 단순
평균이라 그 시각에 흐렸는지는 모른다.

    python check_week_sun_when.py kpx2025.csv ASOS_2025_일자료.csv   # 둘 다 저장소에 넣지 않음
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

import check_weather
import check_week_sun_rate
import detect

WD = "월화수목금토일"
SEASONS = ("여름", "겨울", "나머지")
DAYS = ("평일", "토", "일")


def season(m: int) -> str:
    return "여름" if 6 <= m <= 9 else "겨울" if m in (11, 12, 1, 2, 3) else "나머지"


def daykind(w: int) -> str:
    return "토" if w == 5 else "일" if w == 6 else "평일"


def ratio(hit: pd.Series, miss: pd.Series, cats: tuple) -> tuple:
    """안 걸린 날이 가장 많이 든 칸, 그 칸의 두 비율, 배수(걸린 날 0이면 inf)."""
    cm = miss.value_counts()
    top = max(cats, key=lambda c: (cm.get(c, 0), -cats.index(c)))
    pm = cm.get(top, 0) / len(miss)
    ph = (hit == top).sum() / len(hit)
    k = np.inf if ph == 0 and pm > 0 else (pm / ph if ph else 0.0)
    return top, ph, pm, k


def main(power: Path, asos: Path) -> None:
    x = detect.to_series(detect.read_any(power))
    day, n_st = check_weather.read_asos(asos)
    t = check_week_sun_rate.day_table(x, day)
    less = t[t["일조차"] < 0].copy()
    d = pd.to_datetime(less["날짜"])
    less["달"] = d.dt.month
    less["요일"] = d.dt.dayofweek
    less["계절"] = less["달"].map(season)
    less["요일묶음"] = less["요일"].map(daykind)

    hit = less[less["걸림"]]
    cut = hit["일조차"].median() if len(hit) else np.nan
    miss = less[(~less["걸림"]) & (less["일조차"] < cut)]

    print(f"기상: {n_st}개 지점 평균 · 대상 날 {len(t)}일 · 일조 적었던 날 {len(less)}일")
    print(f"걸린 날 {len(hit)}일(일조차 중앙값 {cut:.2f}시간) · 그보다 흐렸는데 안 걸린 날 {len(miss)}일\n")
    if hit.empty or miss.empty:
        print("판정: 셀 수 없음")
        return

    obs = {}
    for axis, col, cats in (("계절", "계절", SEASONS), ("요일", "요일묶음", DAYS)):
        top, ph, pm, k = ratio(hit[col], miss[col], cats)
        obs[axis] = (col, cats, k)
        print(f"[{axis}] " + " · ".join(
            f"{c} 걸린 {(hit[col] == c).sum()} / 안 걸린 {(miss[col] == c).sum()}" for c in cats))
        ks = "∞" if np.isinf(k) else f"{k:.2f}"
        print(f"  안 걸린 날이 가장 많은 칸 「{top}」: 안 걸린 날 {pm:.1%} · 걸린 날 {ph:.1%} · 배수 {ks}")
        print(f"  판정: {'그 축이 갈랐을 수 있음' if k >= 2 else '그 축은 안 보임'}\n")

    print("보조(판정에 쓰지 않음)")
    for name, g in (("걸린 날", hit), ("안 걸린 날", miss)):
        m = g["달"].value_counts().sort_index()
        w = g["요일"].value_counts().sort_index()
        print(f"- {name} 달별: " + " ".join(f"{i}월 {n}" for i, n in m.items()))
        print(f"- {name} 요일별: " + " ".join(f"{WD[i]} {n}" for i, n in w.items()))
    print("- 안 걸린 날: " + ", ".join(
        f"{r['날짜']:%m-%d}({WD[r['요일']]}) {r['일조차']:.2f}" for _, r in miss.sort_values("날짜").iterrows()))

    both = pd.concat([hit, miss])
    nh = len(hit)
    rng = np.random.default_rng(0)
    for axis, (col, cats, k) in obs.items():
        v = both[col].to_numpy()
        cnt = 0
        for _ in range(20000):
            p = v[rng.permutation(len(v))]
            cnt += ratio(pd.Series(p[:nh]), pd.Series(p[nh:]), cats)[3] >= k
        print(f"- 섞기에서 {axis} 배수가 관측 이상 {cnt}/20000회")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
