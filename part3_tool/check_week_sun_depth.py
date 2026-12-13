"""일조가 적었던 날 가운데, W가 낮에 「이상 · 높음」을 건 날이 안 건 날보다 더 흐렸는지 견준다.

27일차(check_week_sun_rate.py)에서 일조가 적었던 날 140일 중 37일에만 W가 낮에 높게 걸었다. 흐린 날의 넷 중
셋은 걸리지 않았으므로, 「얼마나 흐렸나」가 걸림과 안 걸림을 갈랐는지 본다. 그래서 일조가 적었던 날을 걸린 날과
안 걸린 날로 나눠 두 묶음의 일조차(그날 일조 − 앞뒤 4주 같은 요일 평균) 중앙값을 견준다.

방법
- 대상 날 · 걸림 · 일조차는 check_week_sun_rate.day_table을 그대로 쓴다(27일차와 같은 346일)
- 그중 일조차 < 0 인 날(일조가 적었던 날)만 남긴다

미리 정한 판정(결과를 보기 전에 적음 · 2026-12-13)
- 걸린 날의 일조차 중앙값 < 안 걸린 날의 일조차 중앙값이면 「같은 방향」(걸린 날이 더 흐렸음)
- 그렇지 않으면 「같은 방향 아님」
- 두 묶음 중 하나라도 0일이면 「셀 수 없음」
- 보조(판정에 쓰지 않음): 두 묶음의 사분위 · 묶음 표시를 2만 번 섞었을 때(seed 0) 중앙값 차가 관측 차 이하로
  나온 횟수(새 문턱을 만들지 않으려고 출력만 한다)
- 이 스크립트는 셈 · 출력만 하고 detect.py와 진단 화면은 바꾸지 않는다

한계: 일조시간은 하루 합계라 그 시각에 맑았는지는 모른다. 전국 단순 평균이다. 발전실적과 직접 대조한 것이 아니다.

    python check_week_sun_depth.py kpx2025.csv ASOS_2025_일자료.csv   # 둘 다 저장소에 넣지 않음
"""

import sys
from pathlib import Path

import numpy as np

import check_weather
import check_week_sun_rate
import detect


def main(power: Path, asos: Path) -> None:
    x = detect.to_series(detect.read_any(power))
    day, n_st = check_weather.read_asos(asos)
    t = check_week_sun_rate.day_table(x, day)
    less = t[t["일조차"] < 0]
    hit, miss = less[less["걸림"]], less[~less["걸림"]]

    print(f"기상: {n_st}개 지점 평균 · 대상 날 {len(t)}일 · 일조 적었던 날 {len(less)}일")
    print(f"걸린 날 {len(hit)}일 · 안 걸린 날 {len(miss)}일\n")
    if hit.empty or miss.empty:
        print("판정: 셀 수 없음")
        return

    mh, mm = hit["일조차"].median(), miss["일조차"].median()
    print(f"걸린 날 일조차 중앙값 {mh:+.2f}시간 · 안 걸린 날 {mm:+.2f}시간 · 차 {mh - mm:+.2f}시간")
    print(f"판정: {'같은 방향' if mh < mm else '같은 방향 아님'}")

    q = lambda s: " ~ ".join(f"{v:+.2f}" for v in s.quantile([0.25, 0.75]))
    obs = mh - mm
    rng = np.random.default_rng(0)
    y = less["일조차"].to_numpy()
    nh = len(hit)
    sims = np.empty(20000)
    for i in range(20000):
        p = rng.permutation(y)
        sims[i] = np.median(p[:nh]) - np.median(p[nh:])
    print(f"\n보조(판정에 쓰지 않음) — 사분위(25 ~ 75%) 걸린 날 {q(hit['일조차'])} · 안 걸린 날 "
          f"{q(miss['일조차'])} · 섞기에서 관측 차 이하 {(sims <= obs).sum()}/20000회")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
