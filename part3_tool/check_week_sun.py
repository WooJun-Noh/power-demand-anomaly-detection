"""W에서만 높게 걸리고 하루 모양 몫이 컸던 구간의 날이, 앞뒤 4주 같은 요일보다 일조시간이 적었던 날인지 센다.

23일차(check_week_shape.py)에 1편 데이터 W 「이상 · 높음」 중 공휴일 문구가 없고 A z 중앙값이 K 미만인
16개 구간(22일차 「다」 9 · 가 · 나2 7)을 모양 몫과 수준 몫으로 나눴고, 16개 모두 모양 몫이 더 컸다 —
그날 하루 안에서 낮 시간이 평소보다 높았다. 걸린 시각은 모두 8시 ~ 15시다. 태양광은 계량기 뒤에서 낮 수요를
깎으므로, 흐린 날이면 낮 시간이 그날 평균에 견줘 높아진다. 1편(check_weather.py)에서 본 일조 관계와 같은
방향인지, 그 날들의 일조를 앞뒤 4주 같은 요일과 견준다.

방법
- 날씨 자료와 비교는 check_weather.read_asos · check_weather.compare를 그대로 쓴다
  (모든 지점 단순 평균 · 앞뒤 4주 같은 요일 날들의 평균과의 차이)
- 구간이 걸친 날(구간마다 하루)의 일조차 = 그날 일조 − 비교 날들의 평균 일조

미리 정한 판정(결과를 보기 전에 적음 · 2026-12-07)
- 대상: check_week_shape.targets가 고른 16개 구간이 걸친 날
- 일조가 적었던 날 = 일조차 < 0 (check_weather와 같은 문턱)
- 대조군 = 2025년 날 중 대상 날이 아니고 비교 날이 3개 이상인 모든 날(요일 · 공휴일을 가리지 않음 —
  대상에 주말과 5/1이 섞여 있어서). 대조군에서 대상 날 수만큼 2만 번 뽑아(seed 0 · check_weather와 같음)
  일조가 적었던 날 수의 평균을 낸다
- 아래 하나만 붙인다
  같은 방향. 대상 날 중 일조가 적었던 날 수 > 대조군 뽑기 평균
  같은 방향 아님. 그렇지 않음
- 대조군에서 관측값 이상이 나온 횟수는 출력만 하고 판정에 쓰지 않는다(새 문턱을 만들지 않으려고)
- 보조(판정에 쓰지 않음): 「다」 9개만 따로 센 수 · 기온차
- 이 스크립트는 셈 · 출력만 하고 detect.py와 진단 화면은 바꾸지 않는다

한계: 일조시간은 하루 합계라 그 시각에 흐렸는지는 모른다. 전국 단순 평균이다. 발전실적과 직접 대조한 것이 아니다.

    python check_week_sun.py kpx2025.csv ASOS_2025_일자료.csv   # 둘 다 저장소에 넣지 않음
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

import check_weather
import check_week_shape
import detect


def main(power: Path, asos: Path) -> None:
    x = detect.to_series(detect.read_any(power))
    a = detect.classify(x, "KR")
    seg = check_week_shape.targets(x, a)
    day, n_st = check_weather.read_asos(asos)

    rows = []
    for _, g in seg.iterrows():
        d = g["시작"].normalize()
        assert g["끝"].normalize() == d, "구간이 이틀에 걸침"
        ds, dt, n = check_weather.compare(day, d)
        rows.append({"날짜": d.date(), "요일": "월화수목금토일"[d.weekday()],
                     "시각": f"{g['시작'].hour}~{g['끝'].hour}시", "22일차": g["까닭"],
                     "일조(h)": round(float(day.loc[d, "일조"]), 2),
                     "일조차(h)": round(float(ds), 2), "기온차(°C)": round(float(dt), 1),
                     "비교 날 수": n, "일조 적음": bool(ds < 0)})
    r = pd.DataFrame(rows)
    dates = {pd.Timestamp(v) for v in r["날짜"]}

    ctl = []
    for d in day.index:
        if d in dates:
            continue
        ds, _, _ = check_weather.compare(day, d)
        if not np.isnan(ds):
            ctl.append(ds)
    ctl = np.array(ctl)

    k, obs = len(r), int(r["일조 적음"].sum())
    rng = np.random.default_rng(0)
    sims = np.array([(rng.choice(ctl, k, replace=False) < 0).sum() for _ in range(20000)])
    verdict = "같은 방향" if obs > sims.mean() else "같은 방향 아님"

    pd.set_option("display.width", 200)
    print(f"기상: {n_st}개 지점 평균 · {day.index.min().date()} ~ {day.index.max().date()}")
    print(f"대상: {k}개 구간 · {len(dates)}일\n")
    print(r.to_string(index=False))
    print(f"\n일조가 적었던 날(일조차 < 0): {obs}/{k}일 · 일조차 중앙값 {r['일조차(h)'].median():+.2f}시간")
    dd = r[r["22일차"] == "다"]
    print(f"  보조 — 「다」 9개 중 {int(dd['일조 적음'].sum())}/{len(dd)}일 · "
          f"가·나 중 {int(r[r['22일차'] != '다']['일조 적음'].sum())}/{k - len(dd)}일")
    print(f"대조군({len(ctl)}일): 일조가 적었던 날 비율 {(ctl < 0).mean() * 100:.1f}% · "
          f"일조차 중앙값 {np.median(ctl):+.2f}시간")
    print(f"대조군에서 {k}일을 2만 번 뽑음: 평균 {sims.mean():.2f}일 · "
          f"{obs}일 이상 나온 횟수 {int((sims >= obs).sum())}번")
    print(f"\n판정: {verdict}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
