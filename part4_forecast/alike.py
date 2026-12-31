"""수요 예측의 또 다른 모델: 예측할 날과 조건이 닮은 지난 날들을 찾아, 닮은 만큼 무게를 두고 24시간을 한꺼번에 맞힌다(커널 회귀).

신경망(neural.py)은 시각 하나를 한 줄로 보고 40번을 되풀이해 배운다. 이 모델은 하루를 한 줄로 보고, 두 날의 힌트가 얼마나
가까운지로 답을 셈한다. 배우는 방식이 달라 다르게 틀리므로 둘을 반씩 섞으면 오차가 줄어든다(README의 「닮은 날」).

무엇이 닮아야 닮은 날인지(요일인가, 기온인가, 햇빛인가)는 자료로 정한다. 힌트를 열한 묶음으로 나누고, 하루를 빼고 나머지로
그 하루를 맞혀 보기를 모든 날에 되풀이해 오차가 가장 작아지는 묶음마다의 무게를 찾는다(--tune). 지난날을 다시 잴 때 그 뒤의
자료로 정한 무게를 쓰지 않도록 alike.csv에 두 벌을 둔다.

    OMP_NUM_THREADS=1 python part4_forecast/alike.py --tune    # 무게를 다시 정함, 약 3분
"""

import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import neural

FILE = Path(__file__).with_name("alike.csv")
EARLY, LATE = "2023년까지", "2025년 10월까지"  # 무게를 정할 때 본 자료
SWITCH = pd.Timestamp("2025-11-01")  # 이날부터의 예측에는 LATE를 쓴다
MODEL = ["곧은 몫", "닮은 폭", "흔들림"]  # 곧게 늘고 주는 관계의 몫 · 얼마나 닮아야 닮은 것으로 치나 · 우연으로 볼 몫
CLIP = 5
# 이름에 이 말이 들어간 힌트는 그 묶음. 위에서부터 본다
GROUPS = [("휴가철", "휴가"), ("요일", "^요일"), ("휴일", "휴일"), ("때", "계절|연중|흐른"), ("전국 햇빛", "많은 곳|^곳"), ("도시 햇빛", "햇빛|일사"),
          ("습도", "이슬|불쾌"), ("기온", "기온"), ("어젯밤", "밤|저녁|23시"), ("어제", "어제"), ("지난 수요", "")]


def group(name: str) -> str:
    return next(g for g, words in GROUPS if re.search(words, name))


def spread(x: pd.DataFrame, name_group) -> tuple:
    """시각마다의 힌트 표 → 하루 한 줄의 표와 칸마다의 묶음. 하루 내내 같은 힌트는 한 칸, 나머지는 두 시간 평균 열두 칸."""
    day, hour = x.index.normalize(), x.index.hour
    parts, groups = [], []
    for c in x:
        w = x[c].astype(float).groupby([day, hour]).first().unstack().reindex(columns=range(24))
        if (w.std(axis=1).fillna(0) < 1e-9).mean() > .99:
            w = w[[0]].set_axis([c], axis=1)
        else:
            w = pd.DataFrame(w.to_numpy().reshape(len(w), 12, 2).mean(axis=2), w.index, [f"{c}_{h}" for h in range(0, 24, 2)])
        w = w.loc[:, w.nunique() > 1]
        parts.append(w)
        groups += [name_group(c)] * w.shape[1]
    return pd.concat(parts, axis=1), np.array(groups)


def by_day(t: pd.DataFrame) -> tuple:
    """시각마다의 표 → 하루 한 줄의 (힌트, 수요 24칸, 나눈 크기, 힌트마다의 묶음)."""
    x = neural.prepare(t, degrees=True)
    x, groups = spread(x.drop(columns=[c for c in x if re.match(r"시각 \d", c)]), group)  # 하루를 한 줄로 보므로 시각은 힌트가 아니다
    day = t.index.normalize()
    unit = t[neural.UNIT].groupby(day).first()
    return x, t["수요"].groupby([day, t.index.hour]).first().unstack().reindex(columns=range(24)).div(unit, axis=0), unit, groups


def load(day) -> pd.Series:
    return pd.read_csv(FILE, index_col="이름")[LATE if pd.Timestamp(day) >= SWITCH else EARLY]


def _near(a, b, straight, wide, size):
    from sklearn.metrics.pairwise import rbf_kernel
    return rbf_kernel(a, b, wide / size) + straight * (a @ b.T) / size


def _scaled(x: pd.DataFrame, known) -> np.ndarray:
    k = x[known]
    return np.clip(((x - k.mean()) / k.std(ddof=0).replace(0, 1)).to_numpy(), -CLIP, CLIP)


def answer(z: np.ndarray, y: np.ndarray, now: np.ndarray, groups, w: pd.Series) -> np.ndarray:
    """z(지난 날들의 맞춘 힌트)와 y(그날의 답)로 배워 now의 답을 낸다. 커널 회귀라 식을 한 번 풀면 끝난다."""
    from scipy.linalg import cho_factor, cho_solve
    each = w[groups].to_numpy()
    size, model = (each ** 2).sum(), w[MODEL[:2]].tolist()
    z, now = z * each, now * each
    return _near(now, z, *model, size) @ cho_solve(cho_factor(_near(z, z, *model, size) + w[MODEL[2]] * np.eye(len(z))), y)


def predict_days(t: pd.DataFrame, days, step: int = 1, steady: float = 1) -> pd.Series:
    """days를 step일씩 묶어, 묶음마다 그 앞의 날로만 배워 예측한다. 힌트가 빈 날은 답이 없다. steady는 우연으로 볼 몫을 몇 배로 하나."""
    from threadpoolctl import threadpool_limits
    x, y, unit, groups = by_day(t)
    full = x.notna().all(axis=1)
    out = []
    with threadpool_limits(1):
        for i in range(0, len(days), step):
            now = full & x.index.isin(days[i:i + step])
            known = full & (x.index < days[i]) & y.notna().all(axis=1)
            if not now.any():
                continue
            z = _scaled(x, known)
            middle, size = y[known].mean(), y[known].std().mean()
            w = load(days[i])
            got = answer(z[known], ((y[known] - middle) / size).to_numpy(), z[now], groups, w.where(w.index != MODEL[2], w * steady)) * size + middle.to_numpy()
            out.append(pd.DataFrame(got, x.index[now], range(24)).mul(unit[now], axis=0).stack())
    s = pd.concat(out)
    return s.set_axis(pd.DatetimeIndex(s.index.get_level_values(0) + pd.to_timedelta(s.index.get_level_values(1), unit="h")))


def fit_predict(past: pd.DataFrame, rows: pd.DataFrame, steady: float = 1) -> pd.Series:
    """past로 배워 rows의 날들을 예측한다."""
    days = rows.index.normalize().unique()
    return predict_days(pd.concat([past, rows]), days, len(days), steady).reindex(rows.index)


# ---------- 무게 정하기 ----------

def _left_out(job) -> float:
    """하루씩 빼고 나머지로 맞힌 오차의 평균. 커널 회귀는 다시 배우지 않고도 한 번에 셈할 수 있다."""
    from threadpoolctl import threadpool_limits
    w, z, y, groups = job
    each = w[groups].to_numpy()
    with threadpool_limits(1):
        inverse = np.linalg.inv(_near(z * each, z * each, *w[MODEL[:2]], (each ** 2).sum()) + w[MODEL[2]] * np.eye(len(z)))
    return float(np.abs(inverse @ y / np.diag(inverse)[:, None]).mean())


def tune(t: pd.DataFrame, pool) -> pd.Series:
    x, y, _, groups = by_day(t)
    known = x.notna().all(axis=1) & y.notna().all(axis=1)
    y = y[known]
    return weigh(_scaled(x, known)[known], ((y - y.mean()) / y.std().mean()).to_numpy(), groups, pool)


def weigh(z, y, groups, pool, noise=.01, steps=(2, 2, 1.5, 1.5, 1.25, 1.25)) -> pd.Series:
    """무게마다 키워 보고 줄여 본다. 나아진 것을 모두 합친 것과 가장 나은 하나 가운데 좋은 쪽으로 옮긴다."""
    w = pd.Series({**{g: 1. for g in dict.fromkeys(groups)}, MODEL[0]: 1., MODEL[1]: .3, MODEL[2]: noise})
    best = first = _left_out((w, z, y, groups))
    for step in steps:
        tries = [(k, m) for k in w.index for m in (step, 1 / step)]
        moved = [w.where(w.index != k, w * m) for k, m in tries]
        got = list(pool.map(_left_out, [(v, z, y, groups) for v in moved]))
        together = w.copy()
        for (k, m), e in zip(tries, got):
            if e < best:
                together[k] = w[k] * m
        for v, e in [(together, _left_out((together, z, y, groups))), (moved[int(np.argmin(got))], min(got))]:
            if e < best:
                w, best = v, e
    print(f"하루씩 빼고 맞힌 오차 {first:.4f} → {best:.4f}")
    return w


def main():
    import sun_hints
    t = sun_hints.load_table()
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        out = pd.DataFrame({name: tune(t[t.index < end], pool) for name, end in ((EARLY, "2024-01-01"), (LATE, SWITCH))})
    out.round(4).to_csv(FILE, index_label="이름", encoding="utf-8")
    print(out.round(3).to_string())


if __name__ == "__main__" and "--tune" in sys.argv:
    main()
