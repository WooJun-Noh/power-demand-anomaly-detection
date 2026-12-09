"""방법 W에서 낮 시간에 「이상 · 낮음」으로 걸린 날이, 앞뒤 4주 같은 요일보다 일조시간이 많았던 날인지 센다.

24일차(check_week_sun.py) · 25일차(check_week_sun_note.py)에서 1편 데이터 W 「이상 · 높음」 구간 37개가 걸친 37일은
모두 앞뒤 4주 같은 요일보다 일조가 적었다. 태양광은 계량기 뒤에서 낮 수요를 깎으므로, 흐린 날이면 낮 시간이 높게
보인다는 읽기와 같은 방향이다. 같은 읽기가 맞다면 반대쪽도 성립해야 한다 — 맑은 날이면 낮 시간이 낮게 보인다.
그래서 W에서 낮 시간에 「이상 · 낮음」으로 걸린 날의 일조를 같은 방법으로 앞뒤 4주 같은 요일과 견준다.

방법
- 1편 데이터에 방법 W(detect.weekly_ratio → detect.classify)를 돌리고 detect.segments로 구간을 묶는다
- 날씨 자료와 비교는 check_weather.read_asos · check_weather.compare를 그대로 쓴다
  (모든 지점 단순 평균 · 앞뒤 4주 같은 요일 날들의 평균과의 차이)

미리 정한 판정(결과를 보기 전에 적음 · 2026-12-09)
- 대상: W 「이상 · 낮음」 구간 가운데 시작과 끝이 같은 날이고 걸린 시각이 모두 8시 ~ 16시 안에 드는 구간
  (25일차 「높음」이 걸린 시각이 모두 8시 ~ 16시였으므로 같은 창을 씀). 「이상」은 공휴일이 아닌 시간이다
- 일조가 많았던 날 = 일조차 > 0 (check_weather · check_week_sun의 「< 0」을 뒤집은 문턱)
- 대조군 = 2025년 날 중 대상 날이 아니고 비교 날이 3개 이상인 모든 날(요일 · 공휴일을 가리지 않음 —
  check_week_sun과 같음). 대조군에서 대상 날 수만큼 2만 번 뽑아(seed 0) 일조가 많았던 날 수의 평균을 낸다
- 아래 하나만 붙인다
  같은 방향. 대상 날 중 일조가 많았던 날 수 > 대조군 뽑기 평균
  같은 방향 아님. 그렇지 않음
  셀 수 없음. 대상 구간이 0개
- 대조군에서 관측값 이상이 나온 횟수는 출력만 하고 판정에 쓰지 않는다(새 문턱을 만들지 않으려고)
- 보조(판정에 쓰지 않음): 낮 창 밖에 걸친 「이상 · 낮음」 구간 수와 그 날들의 일조가 많았던 날 수 · 기온차
- 이 스크립트는 셈 · 출력만 하고 detect.py와 진단 화면은 바꾸지 않는다

한계: 일조시간은 하루 합계라 그 시각에 맑았는지는 모른다. 전국 단순 평균이다. 발전실적과 직접 대조한 것이 아니다.

    python check_week_sun_low.py kpx2025.csv ASOS_2025_일자료.csv   # 둘 다 저장소에 넣지 않음
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

import check_weather
import detect

DAY_FROM, DAY_TO = 8, 16


def low_segments(x: pd.Series) -> pd.DataFrame:
    w = detect.classify(detect.weekly_ratio(x), "KR")
    seg = detect.segments(w)
    seg = seg[(seg["분류"] == "이상") & (seg["방향"] == "낮음")].reset_index(drop=True)
    same = seg["시작"].dt.normalize() == seg["끝"].dt.normalize()
    inside = (seg["시작"].dt.hour >= DAY_FROM) & (seg["끝"].dt.hour <= DAY_TO)
    seg["낮 창 안"] = same & inside
    return seg


def day_rows(seg: pd.DataFrame, day: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, g in seg.iterrows():
        d = g["시작"].normalize()
        if d not in day.index:
            ds, dt, n = np.nan, np.nan, 0
        else:
            ds, dt, n = check_weather.compare(day, d)
        rows.append({"날짜": d.date(), "요일": "월화수목금토일"[d.weekday()],
                     "시각": f"{g['시작'].strftime('%m-%d %H')}~{g['끝'].strftime('%m-%d %H')}시",
                     "시간 수": g["시간 수"], "최대 |z|": g["최대 |z|"],
                     "일조차(h)": round(float(ds), 2) if not np.isnan(ds) else np.nan,
                     "기온차(°C)": round(float(dt), 1) if not np.isnan(dt) else np.nan,
                     "비교 날 수": n, "일조 많음": bool(ds > 0) if not np.isnan(ds) else False})
    return pd.DataFrame(rows)


def main(power: Path, asos: Path) -> None:
    x = detect.to_series(detect.read_any(power))
    seg = low_segments(x)
    day, n_st = check_weather.read_asos(asos)

    tgt, rest = seg[seg["낮 창 안"]], seg[~seg["낮 창 안"]]
    pd.set_option("display.width", 200)
    print(f"기상: {n_st}개 지점 평균 · {day.index.min().date()} ~ {day.index.max().date()}")
    print(f"W 「이상 · 낮음」 구간 {len(seg)}개 · 낮 창({DAY_FROM}~{DAY_TO}시) 안 {len(tgt)}개 · 밖 {len(rest)}개\n")

    if tgt.empty:
        print("판정: 셀 수 없음")
        return

    r = day_rows(tgt, day)
    r = r[r["비교 날 수"] >= 3].reset_index(drop=True)
    dates = {pd.Timestamp(v) for v in r["날짜"]}
    print(r.to_string(index=False))
    r = r.drop_duplicates("날짜").reset_index(drop=True)   # 판정은 날 단위 — 한 날에 구간이 여럿이면 한 번만 셈

    ctl = []
    for d in day.index:
        if d in dates:
            continue
        ds, _, _ = check_weather.compare(day, d)
        if not np.isnan(ds):
            ctl.append(ds)
    ctl = np.array(ctl)

    k, obs = len(r), int(r["일조 많음"].sum())
    rng = np.random.default_rng(0)
    sims = np.array([(rng.choice(ctl, k, replace=False) > 0).sum() for _ in range(20000)])
    verdict = "같은 방향" if obs > sims.mean() else "같은 방향 아님"

    print(f"\n일조가 많았던 날(일조차 > 0): {obs}/{k}일 · 일조차 중앙값 {r['일조차(h)'].median():+.2f}시간")
    print(f"대조군 {len(ctl)}일 중 일조가 많았던 날 {(ctl > 0).mean():.1%} · "
          f"{k}일 뽑기 평균 {sims.mean():.2f}일 · 관측값 이상 {(sims >= obs).sum()}/20000회(판정에 쓰지 않음)")
    print(f"판정: {verdict}")

    if not rest.empty:
        rr = day_rows(rest, day)
        rr = rr[rr["비교 날 수"] >= 3]
        print(f"\n보조 — 낮 창 밖 구간 {len(rest)}개(비교 가능 {len(rr)}개) · 일조가 많았던 날 {int(rr['일조 많음'].sum())}개 · "
              f"기온차 중앙값 {rr['기온차(°C)'].median():+.1f}°C")
        print(rr.to_string(index=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
