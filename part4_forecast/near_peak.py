"""15분 사용량 파일로 「앞으로 한 시간 안에 최대수요 목표를 넘을까」를 미리 알릴 수 있는지 잰다.

    python part4_forecast/near_peak.py 내파일.csv     # 15분 값 1년치, 약 1분

- 목표: 1~3월 요금 대상 최대의 80 · 85 · 90%. 넘은 적이 앞 두 시간 동안 없다가 처음 넘은 때를 「사건」 하나로 센다.
- 알림: 한 번 울리면 두 시간 쉰다. 뒤 한 시간 안에 사건이 없으면 헛알림이다.
- 모델은 달마다 그 전 자료로만 배운다. 알림 기준은 4~7월에서 헛알림이 주 3번을 넘지 않게 고르고, 8~12월로 한 번 잰다.
- 간단한 규칙(지금 값이 기준을 넘으면 울림)도 같은 방법으로 기준을 골라 견준다.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "part3_tool"))

import detect  # noqa: E402
import peak  # noqa: E402

AHEAD, REST, WEEK = 4, 8, 672  # 한 시간 · 두 시간 · 한 주를 15분 칸으로 센 수
FALSE_PER_WEEK = 3


def hints(s: pd.Series) -> pd.DataFrame:
    """지금까지의 값만 쓴다. 지난주들의 값은 「한 주 전 이 시각 뒤의 한 시간」이라 이미 지난 값이다."""
    f = pd.DataFrame({f"l{k}": s.shift(k) for k in range(8)}, index=s.index)
    f["d1"], f["d4"], f["m4"] = s.diff(), s.diff(4), s.rolling(4).mean()
    f["x16"], f["today"] = s.rolling(16).max(), s.groupby(s.index.normalize()).cummax()
    past = [f"w{w}_{k}" for w in (1, 2, 3) for k in range(1, AHEAD + 1)]
    for w in (1, 2, 3):
        for k in range(1, AHEAD + 1):
            f[f"w{w}_{k}"] = s.shift(WEEK * w - k)
    f["past"], f["yesterday"] = f[past].max(axis=1), s.shift(96).rolling(96).max()
    f["slot"], f["dow"] = s.index.hour * 4 + s.index.minute // 15, s.index.dayofweek
    return f


def learn_and_guess(f, y, use) -> np.ndarray:
    p, year = np.full(len(f), np.nan), f.index[0].year
    for m in range(4, 13):
        old = (f.index < pd.Timestamp(year, m, 1) - pd.Timedelta(hours=2)) & use
        now = f.index.month == m
        p[now] = np.mean([HistGradientBoostingClassifier(
            max_iter=150, learning_rate=0.05, max_leaf_nodes=8, min_samples_leaf=30, l2_regularization=5,
            max_features=0.5, random_state=r).fit(f[old], y[old]).predict_proba(f[now])[:, 1] for r in range(3)], 0)
    return p


def score(value, limit, when, events) -> tuple:
    """(사건 수, 시작 전에 울린 사건, 15분 넘게 앞서 울린 사건, 헛알림). 칸이 끝나야 값을 아니 바로 다음 칸의 사건은 0분 앞이다."""
    rings, last = [], -REST
    for i in np.flatnonzero(when & (np.nan_to_num(value, nan=-1) >= limit)):
        if i - last >= REST:
            rings.append(i)
            last = i
    rings, ev = np.array(rings, int), events[when[events - 1]]
    lead = [max(((j - i - 1) * 15 for i in rings if 1 <= j - i <= AHEAD), default=-1) for j in ev]
    wrong = sum(not ((ev - i >= 1) & (ev - i <= AHEAD)).any() for i in rings)
    return len(ev), sum(x >= 0 for x in lead), sum(x >= 15 for x in lead), wrong


def main():
    s, per_hour, is_kw = detect.read_values(detect.read_any(Path(sys.argv[1])))
    if per_hour != 4:
        sys.exit("15분 값이어야 합니다.")
    s = s.asfreq("15min") * (1 if is_kw else 4)
    f, bill, month = hints(s), peak.billing_mask(s.index), s.index.month
    v, n = s.to_numpy(), len(s)
    top = np.nanmax(v[bill & (month <= 3)])
    for share in (0.8, 0.85, 0.9):
        over = (v > top * share) & bill
        events = np.array([i for i in np.flatnonzero(over) if not over[max(0, i - REST):i].any()])
        y = np.zeros(n, bool)
        for k in range(1, AHEAD + 1):
            y[:-k] |= over[k:]
        quiet = np.array([not over[max(0, i - REST + 1):i + 1].any() for i in range(n)]) & np.r_[bill[1:], False]
        pick, test = quiet & (month >= 4) & (month <= 7), quiet & (month >= 8)
        print(f"\n목표 {top * share:.0f}kW(1~3월 최대의 {share:.0%})")
        for name, value in (("지금 값만 보기", v), ("모델", learn_and_guess(f, y, quiet))):
            tried = [(score(value, c, pick, events), c) for c in np.unique(np.nanquantile(value[pick], np.linspace(0.5, 1, 300)))]
            fine = [t for t in tried if t[0][3] <= FALSE_PER_WEEK * 122 / 7]
            limit = max(fine, key=lambda t: (t[0][1], -t[0][3]))[1]
            count, before, early, wrong = score(value, limit, test, events)
            print(f"  {name}: 사건 {count}번 가운데 시작 전 {before}번, 15분 넘게 앞서 {early}번 · 헛알림 주 {wrong / (153 / 7):.1f}번")


if __name__ == "__main__":
    main()
