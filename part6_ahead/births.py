"""앞으로 열두 달 동안 태어날 아기가 지난 열두 달보다 얼마나 늘거나 줄지 예측한다. 전국과 시도마다, 다달이 새로 배우고 지난 예측을 채점한다.

    python part6_ahead/births.py --store store        # store는 data 브랜치를 받아 둔 곳

배우는 것: 1981년부터의 달마다 출생과 혼인(facts/births_long.json, facts/openapi.py가 받음). 혼인이 늘고 한두 해 뒤에 아기가 늘어나는 것을 쓴다.
열두 달을 한꺼번에 보는 까닭: 1월에 많고 12월에 적은 철의 차이가 섞이지 않는다.

data 브랜치에 내는 것
- learn/출생/<기준 달>-01.csv: 방법마다의 예측(%). 한 번 만들면 고치지 않는다. 한 줄이 한 달인 scores.csv는 part4_forecast/learn.py와 같은 꼴이다
- ask/births_ahead.json: 질문 화면이 읽는 것

방법을 저절로 바꾸지는 않는다. 이어진 달의 정답이 열한 달씩 겹쳐, 날마다의 예측에 맞춘 learn.step의 기준으로는 우연에 속기 쉽다.
"""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
import learn  # noqa: E402

FIRST = pd.Period("2008-01", "M")  # 되짚어 채점하는 첫 기준 달
LEAST = 10                         # 채점하려면 정답이 나온 곳이 이만큼
WED, HALF, YEAR, QUARTER, SAME = "혼인과 출생의 흐름", "최근 석 달의 절반만큼", "지난 한 해만큼 또", "최근 석 달만큼 또", "그대로"


def table(rows):
    """{곳: {「202610」: 수}} → 달 × 곳."""
    t = pd.DataFrame({k: pd.Series(v, dtype=float) for k, v in rows.items()})
    t.index = pd.PeriodIndex([f"{m[:4]}-{m[4:]}" for m in t.index], freq="M")
    return t.sort_index().asfreq("M").reindex(pd.period_range(t.index.min(), t.index.max(), freq="M"))


def hints(b, m):
    """(기준 달, 곳)마다 배우는 것. 모두 한 해 전 같은 때와 비교한 로그 변화이고 기준 달까지의 값만 쓴다."""
    grow = lambda x, k: (lambda s: s - s.shift(12))(np.log(x.rolling(k, min_periods=k).sum()))  # noqa: E731
    wed = grow(m, 12)
    f = {"혼인 한 해": wed, "혼인 석 달": grow(m, 3), "혼인 반년 앞": wed.shift(6), "혼인 한 해 앞": wed.shift(12), "혼인 두 해 앞": wed.shift(24), "출생 한 해": grow(b, 12), "출생 석 달": grow(b, 3)}
    return pd.concat({k: v.stack() for k, v in f.items()}, axis=1).dropna().rename_axis(["달", "곳"])


def answers(b):
    """기준 달 뒤 열두 달의 출생이 앞 열두 달보다 변한 만큼(로그)."""
    s = np.log(b.rolling(12, min_periods=12).sum())
    return (s.shift(-12) - s).stack().rename_axis(["달", "곳"])


def predict(x, y, day):
    """기준 달 day의 방법별 예측(로그). day까지 결과가 다 나온 달로만 배운다."""
    now = x.xs(day, level="달")
    old = x[x.index.get_level_values("달") <= day - 12]
    old = old[old.index.isin(y.index)]
    size = old.std(ddof=0)
    a = np.c_[np.ones(len(old)), old / size]
    pull = np.eye(a.shape[1]) * len(old) * .05
    pull[0, 0] = 0
    w = np.linalg.solve(a.T @ a + pull, a.T @ y.reindex(old.index))
    return pd.DataFrame({WED: np.c_[np.ones(len(now)), now / size] @ w, HALF: now["출생 석 달"] / 2, YEAR: now["출생 한 해"], QUARTER: now["출생 석 달"], SAME: 0.0}, index=now.index)


def percent(v):
    return (np.exp(v) - 1) * 100


def run(long, folder):
    """빠진 달의 예측을 남기고 채점한다 → (기준 달, 그 예측, 실제 변화, 출생 표)."""
    b, m = (table(long[k]) for k in ("출생아", "혼인"))
    x, y = hints(b, m), answers(b)
    day = b["전국"].last_valid_index()
    folder.mkdir(parents=True, exist_ok=True)
    new = [d for d in pd.period_range(FIRST, day, freq="M") if not (folder / f"{d}-01.csv").exists()]
    for d in new:
        percent(predict(x, y, d)).round(3).to_csv(folder / f"{d}-01.csv", index_label="곳")
    if not (folder / "state.json").exists():
        learn.save_state(folder, learn.start(WED) | {"되짚음": f"{day - 1}-01"})
    real = percent(y)
    real.index = pd.MultiIndex.from_arrays([real.index.get_level_values("달").to_timestamp(), real.index.get_level_values("곳")])
    learn.score(folder, real, LEAST)
    return day, pd.read_csv(folder / f"{day}-01.csv", index_col="곳"), real, b


def sheet(folder, day, guess, real, b, now):
    """질문 화면이 읽는 것."""
    way = learn.load_state(folder, WED)["지금"]
    scores = learn.load_scores(folder).tail(learn.WINDOW)
    off, past = {"전국": [], "시도": []}, []
    for d in scores.index:
        got = pd.read_csv(folder / f"{d:%Y-%m-%d}.csv", index_col="곳")[way]
        true = real[d].reindex(got.index).dropna()
        gap = (got[true.index] - true).abs()
        off["전국"].append(gap["전국"])
        off["시도"] += list(gap.drop("전국"))
        if d.month == day.month:
            past.append([f"{d:%Y-%m}", round(float(got["전국"]), 1), round(float(true["전국"]), 1)])
    year = b.rolling(12, min_periods=12).sum()
    out = {}
    for k, v in guess[way].items():
        have, before = float(year.loc[day, k]), float(year.loc[day - 12, k])
        out[k] = {"예상(%)": round(float(v), 1), "지난 열두 달": round(have), "앞으로 열두 달": round(have * (1 + v / 100)), "지난 변화(%)": round((have / before - 1) * 100, 1)}
    return {"만든 때": now.isoformat(timespec="minutes"), "출처": "국가데이터처 인구동향조사(KOSIS)", "기준": str(day), "끝": str(day + 12), "방법": way, "잰 달": len(scores), "첫 달": f"{scores.index[0]:%Y-%m}",
            "오차": {k: round(float(v), 2) for k, v in scores.mean().items()}, "폭": {k: round(float(np.quantile(v, .9)), 1) for k, v in off.items()}, "지난 예측": past[-6:], "곳": out}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True, help="data 브랜치를 받아 둔 곳")
    a = ap.parse_args(argv)
    folder = a.store / "learn" / "출생"
    day, guess, real, b = run(json.loads((a.store / "facts" / "births_long.json").read_text(encoding="utf-8")), folder)
    s = sheet(folder, day, guess, real, b, datetime.now(timezone(timedelta(hours=9))))
    out = a.store / "ask" / "births_ahead.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"기준 {s['기준']} · 잰 달 {s['잰 달']} · 오차 {s['오차']} · 폭 {s['폭']} · 전국 {s['곳']['전국']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
