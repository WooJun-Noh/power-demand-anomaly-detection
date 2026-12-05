"""방법 W 「이상 · 높음」 중 공휴일 문구가 없고 A도 이상으로 보지 않는 구간에, 주 평균을 낮춘 까닭이 있는지 센다.

21일차(check_week_note_az.py)에 1편 데이터 W 「이상 · 높음」 구간 37개 중 문구가 안 붙은 25개가 있었고,
그중 16개는 같은 시각의 A z 중앙값이 K(2.5) 미만이었다 — A는 사용량 그대로 보면 이상이 아니라고 본다.
W는 그 시각 값을 가운데 둔 168시간 평균으로 나눈 비율이므로, 이 16개는 공휴일 달력에 없는 다른 까닭으로
그 주 평균이 낮아졌을 수 있다. 이 스크립트는 그 까닭이 있는지 구간마다 센다.

미리 정한 판정(결과를 보기 전에 적음 · 2026-12-05)
- 대상: W 「이상 · 높음」 구간 중 이유에 공휴일 문구가 없고, 구간 시간들의 A z(부호 있음) 중앙값이 K 미만인 것
- 창: 구간 첫 시각 앞 84시간부터 마지막 시각 뒤 83시간까지(weekly_ratio · note_week_holiday와 같은 범위를 구간 전체로 넓힘)
- 까닭은 아래 순서로 하나만 붙인다
  가. 달력에 없는 쉬는 날 — 창 안에 OFF_DAYS의 날짜가 있음. OFF_DAYS는 2025년 쉬는 날 가운데 holidays 라이브러리의
      KR 달력에 없는 것만 담는다: 5/1 근로자의 날. (1/27 임시공휴일 · 6/3 대통령 선거일은 라이브러리에 있음.
      10/10은 임시공휴일로 지정되지 않음)
  나. 그 주가 평소보다 낮음 — 가가 아니고, 창 안에서 값과 A 기준선이 모두 있는 시간의 Σ값 / Σ기준선 < 1
      나1. 창 안의, 구간이 걸친 날이 아닌 날 가운데 A 「이상 · 낮음」 시간이 있는 날이 하나 이상 있음
      나2. 그런 날이 없음 — 한 날이 아니라 주 전체가 고르게 낮음
  다. 까닭 못 찾음 — 가도 나도 아님(Σ값 / Σ기준선 ≥ 1)
- 새 상수를 만들지 않는다. 「낮음」의 문턱은 detect.K와 비율 1만 쓴다
- 이 스크립트는 셈 · 출력만 하고 detect.py와 진단 화면은 바꾸지 않는다

    python check_week_note_reason.py kpx2025.csv   # 1편 데이터(저장소에 넣지 않음)
"""

import sys
from pathlib import Path

import pandas as pd

import detect

SUFFIX = " · 그 주에 공휴일("
OFF_DAYS = {pd.Timestamp("2025-05-01"): "근로자의 날"}
HALF = detect.WEEK_HOURS // 2


def main(path: Path) -> None:
    x = detect.to_series(detect.read_any(path))
    a = detect.classify(x, "KR")
    w = detect.note_week_holiday(detect.classify(detect.weekly_ratio(x), "KR"))

    seg = detect.segments(w)
    seg = seg[(seg["분류"] == "이상") & (seg["방향"] == "높음")].reset_index(drop=True)
    seg = seg[~seg["이유"].str.contains(SUFFIX, regex=False)].copy()
    seg["A z 중앙값"] = [float(a.loc[r["시작"]:r["끝"], "z"].median()) for _, r in seg.iterrows()]
    seg = seg[seg["A z 중앙값"] < detect.K].reset_index(drop=True)

    low_hour = (a["분류"] == "이상") & (a["방향"] == "낮음")
    rows = []
    for _, r in seg.iterrows():
        lo = r["시작"] - pd.Timedelta(hours=HALF)
        hi = r["끝"] + pd.Timedelta(hours=HALF - 1)
        win = a.loc[lo:hi]
        days = sorted({t.normalize() for t in win.index})
        own = {t.normalize() for t in a.loc[r["시작"]:r["끝"]].index}

        both = win[["값", "기준선"]].dropna()
        ratio = both["값"].sum() / both["기준선"].sum() if len(both) else float("nan")
        day_ratio = (both.groupby(both.index.normalize())["값"].sum()
                     / both.groupby(both.index.normalize())["기준선"].sum())
        other = day_ratio[[d not in own for d in day_ratio.index]]
        lowest = other.idxmin() if len(other) else None

        off = [f"{d:%m/%d} {OFF_DAYS[d]}" for d in days if d in OFF_DAYS]
        low_days = sorted({t.normalize() for t in win.index[low_hour.loc[lo:hi].to_numpy()]} - own)

        if off:
            reason, note = "가", " · ".join(off)
        elif ratio < 1 and low_days:
            reason, note = "나1", "A 이상 · 낮음: " + " · ".join(f"{d:%m/%d}({'월화수목금토일'[d.weekday()]})" for d in low_days)
        elif ratio < 1:
            reason, note = "나2", ""
        else:
            reason, note = "다", ""

        rows.append({
            "시작": r["시작"], "끝": r["끝"], "요일": "월화수목금토일"[r["시작"].weekday()],
            "A z 중앙값": round(r["A z 중앙값"], 2),
            "창 Σ값/Σ기준선": round(ratio, 3),
            "가장 낮은 다른 날": (f"{lowest:%m/%d}({'월화수목금토일'[lowest.weekday()]}) {other[lowest]:.3f}"
                             if lowest is not None else ""),
            "까닭": reason, "근거": note,
        })

    out = pd.DataFrame(rows)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_colwidth", 60)
    print("===== 1편 데이터 W 「이상 · 높음」 · 공휴일 문구 없음 · A z 중앙값 < K 구간의 까닭 =====")
    print(f"대상 구간 {len(out)}개")
    for k, name in (("가", "달력에 없는 쉬는 날"), ("나1", "그 주가 낮음 · A 「이상 · 낮음」 날 있음"),
                    ("나2", "그 주가 고르게 낮음"), ("다", "까닭 못 찾음")):
        print(f"  {k} {name}: {int((out['까닭'] == k).sum())}")
    print()
    print(out.to_string(index=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
