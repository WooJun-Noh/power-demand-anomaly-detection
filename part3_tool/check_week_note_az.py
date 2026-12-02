"""방법 W 「이상 · 높음」 구간을 그 주 공휴일 문구가 붙은 것과 안 붙은 것으로 나눠, 같은 시각의 방법 A z를 견준다.

20일차(check_week_note.py)에 1편 데이터 W 「이상 · 높음」 구간 37개 중 12개에
「그 주에 공휴일(…)이 있어 주 평균이 낮아졌을 수 있음」이 붙었다. 이 문구는 추측이다 —
공휴일이 낀 주는 주 평균이 내려가 그 주의 다른 날이 W에서 「높음」으로 보일 뿐, 사용량 자체는
평소와 크게 다르지 않다는 것. 그렇다면 같은 시각을 사용량 그대로 보는 방법 A는 그 시간을
덜 벗어난 것으로 볼 것이다(A의 z가 낮음).

미리 정한 판정(결과를 보기 전에 적음 · 2026-12-02)
- 구간마다 대표값 = 그 구간 시간들의 A z(부호 있음) 중앙값
1. 주 판정: 문구가 붙은 구간들의 대표값 중앙값 < 안 붙은 구간들의 대표값 중앙값이면 「추측과 맞음」,
   같거나 크면 「추측과 맞지 않음」
2. 보조(판정에 쓰지 않음): 묶음마다 대표값이 K(2.5) 미만인 구간 비율 — A가 「이상」으로 보지 않는 쪽.
   붙은 쪽이 높으면 1과 같은 방향
3. 보조(판정에 쓰지 않음): 두 묶음을 섞어 다시 나누는 순열 10,000회로 「붙은 쪽 중앙값 − 안 붙은 쪽 중앙값」이
   관측값 이하로 나오는 비율(단측). 구간이 12개 · 25개로 적어, 1이 맞아도 「주 평균 때문」이라고 단정하지 않는다
- 이 스크립트는 판정 · 출력만 하고 detect.py와 진단 화면은 바꾸지 않는다

    python check_week_note_az.py kpx2025.csv   # 1편 데이터(저장소에 넣지 않음)
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

import detect

SUFFIX = " · 그 주에 공휴일("
SEED = 20261202
N_PERM = 10_000


def main(path: Path) -> None:
    x = detect.to_series(detect.read_any(path))
    a = detect.classify(x, "KR")
    w = detect.note_week_holiday(detect.classify(detect.weekly_ratio(x), "KR"))

    seg = detect.segments(w)
    seg = seg[(seg["분류"] == "이상") & (seg["방향"] == "높음")].reset_index(drop=True)
    seg["문구"] = seg["이유"].str.contains(SUFFIX, regex=False)
    seg["A z 중앙값"] = [float(a.loc[r["시작"]:r["끝"], "z"].median()) for _, r in seg.iterrows()]
    seg["A 분류"] = [" · ".join(sorted(set(a.loc[r["시작"]:r["끝"], "분류"]))) for _, r in seg.iterrows()]

    on, off = seg.loc[seg["문구"], "A z 중앙값"], seg.loc[~seg["문구"], "A z 중앙값"]
    diff = on.median() - off.median()

    rng = np.random.default_rng(SEED)
    pool = seg["A z 중앙값"].to_numpy()
    n_on = len(on)
    cnt = 0
    for _ in range(N_PERM):
        p = rng.permutation(pool)
        if np.median(p[:n_on]) - np.median(p[n_on:]) <= diff:
            cnt += 1

    pd.set_option("display.width", 200)
    pd.set_option("display.max_colwidth", 40)
    print("===== 1편 데이터 W 「이상 · 높음」 구간과 같은 시각의 A z =====")
    print(f"구간 {len(seg)}개 · 문구 붙음 {len(on)} · 안 붙음 {len(off)}")
    for name, s in (("붙음", on), ("안 붙음", off)):
        q = s.quantile([0.25, 0.5, 0.75])
        print(f"[{name}] A z 중앙값들의 중앙값 {q[0.5]:.2f} (사분위 {q[0.25]:.2f} ~ {q[0.75]:.2f}) · "
              f"최소 {s.min():.2f} · 최대 {s.max():.2f} · K 미만 {int((s < detect.K).sum())}/{len(s)}")
    print(f"① 붙음 − 안 붙음 = {diff:+.2f} → {'추측과 맞음' if diff < 0 else '추측과 맞지 않음'}")
    print(f"② K 미만 비율 붙음 {(on < detect.K).mean():.2f} · 안 붙음 {(off < detect.K).mean():.2f}")
    print(f"③ 순열 {N_PERM:,}회 중 차이가 관측값 이하 {cnt:,}회 → 단측 p {cnt / N_PERM:.4f}")
    print("\n구간별")
    show = seg[["시작", "끝", "시간 수", "최대 |z|", "문구", "A z 중앙값", "A 분류"]].copy()
    show["A z 중앙값"] = show["A z 중앙값"].round(2)
    print(show.sort_values(["문구", "A z 중앙값"]).to_string(index=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
