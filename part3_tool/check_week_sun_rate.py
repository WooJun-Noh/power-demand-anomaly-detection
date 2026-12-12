"""일조가 적었던 날과 많았던 날에서, 낮 시간에 W 「이상 · 높음」이 걸린 날의 비율을 견준다.

24 ~ 26일차는 W로 걸린 날에서 출발해 그날 일조를 봤다(걸린 날 → 일조). 25일차 이유 문구 「그날 일조가 평소보다
적음」이 얼마나 가려내는지 보려면 반대 방향(일조 → 걸렸나)도 세야 한다. 일조가 적었던 날이 2025년에 많다면,
그중 W가 실제로 낮에 높게 건 날은 일부일 것이다. 그래서 2025년 모든 날을 일조가 적었던 날과 많았던 날로 나눠,
낮(8 ~ 16시)에 W 「이상 · 높음」이 걸린 날의 비율을 두 묶음에서 낸다.

방법
- 1편 데이터에 방법 W(detect.weekly_ratio → detect.classify)를 돌린다
- 날씨 자료와 비교는 check_weather.read_asos · check_weather.compare를 그대로 쓴다
  (모든 지점 단순 평균 · 앞뒤 4주 같은 요일 날들의 평균과의 차이)

미리 정한 판정(결과를 보기 전에 적음 · 2026-12-12)
- 대상 날: 2025년 날 가운데 비교 날이 3개 이상이고, 공휴일 달력에 없는 날이며, 8 ~ 16시 9시간 중
  「판정 불가」가 아닌 시간이 하나 이상인 날. 공휴일은 「이상」이 나올 수 없으므로 뺀다
- 걸린 날 = 그날 8 ~ 16시 안에 W 「이상 · 높음」 시간이 하나 이상 있는 날
- 일조가 적었던 날 = 일조차 < 0 · 많았던 날 = 일조차 > 0 (check_week_sun · check_week_sun_low와 같은 문턱).
  일조차가 정확히 0인 날은 어느 쪽에도 넣지 않는다
- 아래 하나만 붙인다
  같은 방향. 적었던 날의 걸린 비율 > 많았던 날의 걸린 비율
  같은 방향 아님. 그렇지 않음
  셀 수 없음. 두 묶음 중 하나라도 0일
- 보조(판정에 쓰지 않음): 두 비율의 비 · 걸린 날 가운데 일조가 적었던 날의 몫 · 묶음 표시를 2만 번 섞었을 때
  (seed 0) 관측한 비율 차 이상이 나온 횟수(새 문턱을 만들지 않으려고 출력만 한다)
- 이 스크립트는 셈 · 출력만 하고 detect.py와 진단 화면은 바꾸지 않는다

한계: 일조시간은 하루 합계라 그 시각에 맑았는지는 모른다. 전국 단순 평균이다. 발전실적과 직접 대조한 것이 아니다.

    python check_week_sun_rate.py kpx2025.csv ASOS_2025_일자료.csv   # 둘 다 저장소에 넣지 않음
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

import check_weather
import detect

DAY_FROM, DAY_TO = 8, 16


def day_table(x: pd.Series, day: pd.DataFrame) -> pd.DataFrame:
    w = detect.classify(detect.weekly_ratio(x), "KR")
    w = w[(w.index.hour >= DAY_FROM) & (w.index.hour <= DAY_TO)]
    rows = []
    for d, g in w.groupby(w.index.normalize()):
        if d not in day.index or d.year != 2025:
            continue
        if (g["공휴일"] != "").all():
            continue
        if (g["분류"] == "판정 불가").all():
            continue
        ds, _, n = check_weather.compare(day, d)
        if n < 3:
            continue
        hit = bool(((g["분류"] == "이상") & (g["방향"] == "높음")).any())
        rows.append({"날짜": d, "일조차": float(ds), "걸림": hit})
    return pd.DataFrame(rows)


def main(power: Path, asos: Path) -> None:
    x = detect.to_series(detect.read_any(power))
    day, n_st = check_weather.read_asos(asos)
    t = day_table(x, day)

    less, more = t[t["일조차"] < 0], t[t["일조차"] > 0]
    print(f"기상: {n_st}개 지점 평균 · {day.index.min().date()} ~ {day.index.max().date()}")
    print(f"대상 날 {len(t)}일 · 일조 적음 {len(less)}일 · 많음 {len(more)}일 · 0 {len(t) - len(less) - len(more)}일")
    print(f"낮({DAY_FROM}~{DAY_TO}시)에 W 「이상 · 높음」이 걸린 날 {int(t['걸림'].sum())}일\n")

    if less.empty or more.empty:
        print("판정: 셀 수 없음")
        return

    a, b = less["걸림"].mean(), more["걸림"].mean()
    print(f"일조 적었던 날: 걸림 {int(less['걸림'].sum())}/{len(less)}일 = {a:.1%}")
    print(f"일조 많았던 날: 걸림 {int(more['걸림'].sum())}/{len(more)}일 = {b:.1%}")
    print(f"판정: {'같은 방향' if a > b else '같은 방향 아님'}")

    both = pd.concat([less, more])
    hit = both[both["걸림"]]
    obs = a - b
    rng = np.random.default_rng(0)
    y = both["걸림"].to_numpy()
    nl = len(less)
    sims = np.empty(20000)
    for i in range(20000):
        p = rng.permutation(y)
        sims[i] = p[:nl].mean() - p[nl:].mean()
    ratio = f"{a / b:.2f}배" if b > 0 else "많았던 날 0%라 셀 수 없음"
    print(f"\n보조(판정에 쓰지 않음) — 비율의 비 {ratio} · 걸린 날 {len(hit)}일 중 일조 적었던 날 "
          f"{int((hit['일조차'] < 0).sum())}일 · 섞기에서 관측 차 이상 {(sims >= obs).sum()}/20000회")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
