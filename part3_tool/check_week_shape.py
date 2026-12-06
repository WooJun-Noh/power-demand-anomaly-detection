"""방법 W에서만 높게 걸리고 그 주가 평소보다 낮지도 않았던 구간이, 그날 하루 모양이 달라져서 걸린 것인지 센다.

22일차(check_week_note_reason.py)에 1편 데이터 W 「이상 · 높음」 구간 중 공휴일 문구가 없고 A z 중앙값이
K 미만인 16개를 까닭별로 셌고, 그중 9개(「다」)는 그 주 Σ값 / Σ기준선이 1 이상이었다 — 그 주가 평소보다
낮지 않았는데도 W에서 「높음」이었다. W 값은 그 시각 값을 가운데 둔 168시간 평균으로 나눈 비율이므로,
그 비율을 두 몫으로 나눠 어느 쪽이 평소(앞뒤 4주 같은 요일 · 시각)보다 컸는지 본다.

    W 값 r = x / 주 평균 = (x / 그날 평균) × (그날 평균 / 주 평균) = 모양 몫 s × 수준 몫 l

- 모양 몫 s — 그 시각이 그날 하루 평균에 견줘 얼마나 높은가(그날 하루 모양)
- 수준 몫 l — 그날 하루 평균이 그 주 평균에 견줘 얼마나 높은가(그 주 안에서 그날의 높이)
- 각 몫의 평소 값은 detect.how_baseline(앞뒤 4주 같은 요일 · 같은 시각의 중앙값 · 자기 주 제외)으로 낸다
- 평소 대비 = log(s / s 평소) · log(l / l 평소). 중앙값끼리라 둘을 더한 값이 log(r / W 기준선)과 꼭 같지는 않다
  — 그 차이는 출력만 하고 판정에 쓰지 않는다

미리 정한 판정(결과를 보기 전에 적음 · 2026-12-06)
- 대상: 22일차와 같은 방식으로 고른 16개 중 까닭이 「다」(창 Σ값 / Σ기준선 ≥ 1)인 구간
- 구간마다 대표값 = 구간 시간들의 log(s / s 평소) 중앙값 · log(l / l 평소) 중앙값
- 아래 순서로 하나만 붙인다
  모양. 모양 몫 대표값 > 0이고 모양 몫 대표값 ≥ 수준 몫 대표값 — 그날 하루 모양이 평소와 달라서 높게 보임
  수준. 수준 몫 대표값 > 0이고 수준 몫 대표값 > 모양 몫 대표값 — 그날 전체가 그 주 안에서 평소보다 높아서 높게 보임
  못 가름. 두 대표값이 모두 0 이하
- 새 상수를 만들지 않는다. 0과 두 몫의 크기 비교만 쓴다
- 보조(판정에 쓰지 않음): 「다」가 아닌 7개(가 · 나2)도 같은 두 몫을 출력해 견준다
- 이 스크립트는 셈 · 출력만 하고 detect.py와 진단 화면은 바꾸지 않는다

    python check_week_shape.py kpx2025.csv   # 1편 데이터(저장소에 넣지 않음)
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

import detect

SUFFIX = " · 그 주에 공휴일("
HALF = detect.WEEK_HOURS // 2


def targets(x: pd.Series, a: pd.DataFrame) -> pd.DataFrame:
    """22일차와 같은 16개 구간과 창 Σ값 / Σ기준선."""
    w = detect.note_week_holiday(detect.classify(detect.weekly_ratio(x), "KR"))
    seg = detect.segments(w)
    seg = seg[(seg["분류"] == "이상") & (seg["방향"] == "높음")].reset_index(drop=True)
    seg = seg[~seg["이유"].str.contains(SUFFIX, regex=False)].copy()
    seg["A z 중앙값"] = [float(a.loc[r["시작"]:r["끝"], "z"].median()) for _, r in seg.iterrows()]
    seg = seg[seg["A z 중앙값"] < detect.K].reset_index(drop=True)
    ratios = []
    for _, r in seg.iterrows():
        win = a.loc[r["시작"] - pd.Timedelta(hours=HALF):r["끝"] + pd.Timedelta(hours=HALF - 1)]
        both = win[["값", "기준선"]].dropna()
        ratios.append(both["값"].sum() / both["기준선"].sum())
    seg["창 Σ값/Σ기준선"] = ratios
    seg["까닭"] = np.where(seg["창 Σ값/Σ기준선"] >= 1, "다", "가·나")
    return seg


def main(path: Path) -> None:
    x = detect.to_series(detect.read_any(path))
    a = detect.classify(x, "KR")
    seg = targets(x, a)

    week = x.rolling(detect.WEEK_HOURS, center=True,
                     min_periods=detect.WEEK_HOURS - detect.WEEK_GAP).mean()
    day = x.groupby(x.index.normalize()).transform("mean")
    r = x / week
    s = x / day
    l = day / week
    rb, sb, lb = detect.how_baseline(r), detect.how_baseline(s), detect.how_baseline(l)
    lr, ls, ll = np.log(r / rb), np.log(s / sb), np.log(l / lb)

    rows = []
    for _, g in seg.iterrows():
        sl = slice(g["시작"], g["끝"])
        ms, mlv, mr = float(ls[sl].median()), float(ll[sl].median()), float(lr[sl].median())
        if ms > 0 and ms >= mlv:
            verdict = "모양"
        elif mlv > 0 and mlv > ms:
            verdict = "수준"
        else:
            verdict = "못 가름"
        d0 = g["시작"].normalize()
        rows.append({
            "시작": g["시작"], "끝": g["끝"], "요일": "월화수목금토일"[g["시작"].weekday()],
            "22일차": g["까닭"],
            "log(W/기준선)": round(mr, 4),
            "모양 몫": round(ms, 4), "수준 몫": round(mlv, 4),
            "합−W": round(ms + mlv - mr, 4),
            "그날 평균/평소": round(float(day[d0] / detect.how_baseline(day).loc[sl].median()), 3),
            "판정": verdict,
        })

    out = pd.DataFrame(rows)
    pd.set_option("display.width", 220)
    main_ = out[out["22일차"] == "다"]
    print("===== 22일차 「다」 구간: W에서 높게 걸린 것이 그날 하루 모양 때문인가 =====")
    print(f"대상 구간 {len(main_)}개")
    for k in ("모양", "수준", "못 가름"):
        print(f"  {k}: {int((main_['판정'] == k).sum())}")
    print()
    print(main_.to_string(index=False))
    print()
    print("===== 보조: 「다」가 아닌 구간(판정에 쓰지 않음) =====")
    print(out[out["22일차"] != "다"].to_string(index=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
