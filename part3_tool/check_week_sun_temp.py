"""일조가 적었던 날 가운데, W가 낮에 「이상 · 높음」을 건 날과 안 건 날이 기온에서도 갈리는지 견준다.

28일차(check_week_sun_depth.py)에서 걸린 37일이 안 걸린 103일보다 더 흐렸다(일조차 중앙값 −5.08 · −2.22시간).
그래도 많이 흐렸는데 안 걸린 날이 남으므로, 일조 말고 기온도 몫이 있는지 본다. 그래서 같은 140일을 같은 두
묶음으로 나눠 기온차(그날 평균기온 − 앞뒤 4주 같은 요일 평균)를 견준다.

방법
- 대상 날 · 걸림 · 일조차는 check_week_sun_rate.day_table을 그대로 쓰고(27 · 28일차와 같은 346일),
  기온차는 check_weather.compare가 같은 날들로 낸 값을 쓴다
- 그중 일조차 < 0 인 날(일조가 적었던 날)만 남긴다

미리 정한 판정(결과를 보기 전에 적음 · 2026-12-15)
- 기온차의 부호는 계절에 따라 수요에 반대로 작용한다(여름엔 더우면, 겨울엔 추우면 수요가 오른다). 그래서
  판정은 「평소와 얼마나 달랐나」인 |기온차|로 한다
- 걸린 날의 |기온차| 중앙값 > 안 걸린 날의 |기온차| 중앙값이면 「기온 몫이 있을 수 있음」
- 그렇지 않으면 「기온 몫 안 보임」
- 두 묶음 중 하나라도 0일이면 「셀 수 없음」
- 보조(판정에 쓰지 않음): 두 묶음의 기온차(부호 있음) 중앙값 · 여름(6 ~ 9월) · 겨울(11 ~ 3월) · 나머지로 나눈
  기온차 중앙값과 날 수 · 묶음 표시를 2만 번 섞었을 때(seed 0) |기온차| 중앙값 차가 관측 차 이상으로 나온 횟수
  (새 문턱을 만들지 않으려고 출력만 한다)
- 이 스크립트는 셈 · 출력만 하고 detect.py와 진단 화면은 바꾸지 않는다

한계: 기온은 하루 평균 · 전국 단순 평균이라 그 시각의 기온은 모른다. 흐린 날은 기온도 함께 달라지므로 일조와
기온의 몫을 이 셈만으로 떼어 낼 수 없다.

    python check_week_sun_temp.py kpx2025.csv ASOS_2025_일자료.csv   # 둘 다 저장소에 넣지 않음
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

import check_weather
import check_week_sun_rate
import detect


def season(m: int) -> str:
    return "여름" if 6 <= m <= 9 else "겨울" if m in (11, 12, 1, 2, 3) else "나머지"


def main(power: Path, asos: Path) -> None:
    x = detect.to_series(detect.read_any(power))
    day, n_st = check_weather.read_asos(asos)
    t = check_week_sun_rate.day_table(x, day)
    t["기온차"] = [float(check_weather.compare(day, d)[1]) for d in t["날짜"]]
    less = t[t["일조차"] < 0].copy()
    less["절대"] = less["기온차"].abs()
    hit, miss = less[less["걸림"]], less[~less["걸림"]]

    print(f"기상: {n_st}개 지점 평균 · 대상 날 {len(t)}일 · 일조 적었던 날 {len(less)}일")
    print(f"걸린 날 {len(hit)}일 · 안 걸린 날 {len(miss)}일\n")
    if hit.empty or miss.empty:
        print("판정: 셀 수 없음")
        return

    ah, am = hit["절대"].median(), miss["절대"].median()
    print(f"걸린 날 |기온차| 중앙값 {ah:.2f}℃ · 안 걸린 날 {am:.2f}℃ · 차 {ah - am:+.2f}℃")
    print(f"판정: {'기온 몫이 있을 수 있음' if ah > am else '기온 몫 안 보임'}")

    print(f"\n보조(판정에 쓰지 않음)")
    print(f"- 기온차(부호) 중앙값 걸린 날 {hit['기온차'].median():+.2f}℃ · 안 걸린 날 {miss['기온차'].median():+.2f}℃")
    less["계절"] = pd.to_datetime(less["날짜"]).dt.month.map(season)
    for s in ("여름", "겨울", "나머지"):
        g = less[less["계절"] == s]
        h, m = g[g["걸림"]], g[~g["걸림"]]
        f = lambda v: f"{v['기온차'].median():+.2f}℃" if len(v) else "-"
        print(f"- {s}: 걸린 날 {len(h)}일 {f(h)} · 안 걸린 날 {len(m)}일 {f(m)}")
    obs = ah - am
    rng = np.random.default_rng(0)
    y = less["절대"].to_numpy()
    nh = len(hit)
    sims = np.empty(20000)
    for i in range(20000):
        p = rng.permutation(y)
        sims[i] = np.median(p[:nh]) - np.median(p[nh:])
    print(f"- 섞기에서 |기온차| 중앙값 차가 관측 차 이상 {(sims >= obs).sum()}/20000회")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
