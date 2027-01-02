"""예측 방법들이 날마다 겨루게 하고, 더 잘 맞는 것이 확실해진 방법으로 저절로 바꾼다. 나빠지면 되돌린다.

매일 지금 쓰는 방법 말고 다른 방법들도 그날보다 앞선 자료만으로 예측해 남긴다(learn_ways.py). 실제 값이 나오면
같은 날끼리 오차를 비교한다. 하루이틀 잘 맞은 것에 속지 않게, 아래를 모두 채운 때에만 바꾼다.

- 두 방법을 함께 채점한 날이 MIN_DAYS일 이상
- 오차가 LEAST 이상 줄었고, 줄어든 폭이 날마다의 들쭉날쭉함에 견줘 충분히 큼(SURE)
- 가장 크게 이긴 이틀을 빼도, 앞 절반과 뒤 절반으로 나눠도 여전히 앞섬

바꾼 뒤에는 바꾼 날부터의 점수만 새로 모아 전 방법과 비교하고, 전 방법이 나으면 되돌린다(BACK_DAYS일부터, 기준은 더 느슨하다).
기준값은 learn_check.py로 정했다.

data 브랜치 learn/<분야>/ 에 남긴다.
- <날짜>.csv: 그날의 방법별 예측. 한 번 만들면 고치지 않는다
- scores.csv: 날마다 방법별 평균 절대 오차
- state.json: 지금 쓰는 방법과 바꾼 기록. 「그만둠」은 더 겨루지 않는 방법. 「되짚음」이 있으면 그날까지의 예측은 미리 낸 것이 아니라 나중에 그날 앞선 자료만으로 다시 낸 것이다
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

WINDOW = 120     # 비교에 쓰는 가장 최근 날 수
MIN_DAYS = 42    # 바꾸려면 함께 채점한 날이 이만큼(여섯 주)
SURE = 4.0       # 바꾸려면 (평균 차이 ÷ 그 흔들림)이 이만큼
LEAST = 0.001    # 바꾸려면 오차가 이만큼(비율) 줄어야. 작은 개선도 우연만 아니면 쌓는다. 우연은 SURE가 가른다
BACK_DAYS = 14   # 바꾼 뒤 이만큼 지나면 되돌릴지 본다
BACK_SURE = 2.5
BACK_UNTIL = 90  # 바꾼 지 이만큼 지나면 되돌리기는 끝내고 보통의 비교만 한다. 끝없이 보면 언젠가는 우연에 걸린다
BACK_WINDOW = 28  # 되돌릴지는 가장 최근 네 주로 본다. 바꾼 직후에 잘 맞던 날들이 요즘 나빠진 것을 가리지 않게


def sure(gain) -> float:
    """날마다 줄어든 오차의 평균이 흔들림의 몇 배인가. 이어진 날끼리 비슷하게 움직이는 만큼(이레까지) 흔들림을 크게 잡는다."""
    g = np.asarray(gain, float)
    n, e = len(g), g - g.mean()
    alone = var = e @ e / n
    for k in range(1, min(7, n - 1) + 1):
        var += 2 * (1 - k / 8) * (e[k:] @ e[:-k]) / n
    var = max(var, alone)  # 서로 반대로 움직여 작게 나와도 믿지 않는다
    return 0.0 if var <= 0 else float(g.mean() / np.sqrt(var / (n - 1)))


def compare(scores: pd.DataFrame, now: str, other: str, first=None, window=WINDOW) -> dict:
    """other가 now보다 얼마나 나은가. first가 있으면 그날부터의 점수만 본다."""
    d = scores[[now, other]].to_numpy(float)
    d = d[(~np.isnan(d).any(axis=1)) & (True if first is None else scores.index >= pd.Timestamp(first))][-window:]
    out = {"방법": other, "날": len(d), "지금 오차": None, "오차": None, "줄어든 비율": None, "확실함": None}
    if len(d):
        mine, theirs = d.mean(axis=0)
        out |= {"지금 오차": float(mine), "오차": float(theirs), "줄어든 비율": float(1 - theirs / mine) if mine else 0.0}
    if len(d) >= BACK_DAYS:
        gain, half = d[:, 0] - d[:, 1], len(d) // 2
        out |= {"확실함": sure(gain), "이틀 빼도": bool(np.sort(gain)[:-2].mean() > 0),
                "반씩 나눠도": bool(gain[:half].mean() > 0 and gain[half:].mean() > 0)}
    return out


def why_not(c: dict) -> str | None:
    """바꾸지 않는 까닭. 바꿔도 되면 None."""
    if c["날"] < MIN_DAYS:
        return "날이 모자람"
    if c["줄어든 비율"] <= 0:
        return "낫지 않음"
    if c["줄어든 비율"] < LEAST:
        return "차이가 작음"
    if c["확실함"] < SURE or not c["이틀 빼도"] or not c["반씩 나눠도"]:
        return "우연일 수 있음"
    return None


def start(now: str) -> dict:
    return {"지금": now, "부터": None, "전": None, "기록": []}


def step(scores: pd.DataFrame, state: dict, day) -> dict:
    """day에 쓸 방법을 정한다. scores는 day보다 앞선 날의 채점(날짜 × 방법)."""
    day = pd.Timestamp(day)
    scores, state = scores[scores.index < day], {**state, "기록": list(state["기록"])}
    now, before = state["지금"], state["전"]

    def move(to, what, c, before):
        state.update({"지금": to, "부터": f"{day:%Y-%m-%d}", "전": before})
        state["기록"].append({"날짜": f"{day:%Y-%m-%d}", "일": what, "에서": now, "으로": to, "날": c["날"],
                            "전 오차": round(c["지금 오차"], 2), "새 오차": round(c["오차"], 2)})
        return state

    if before in scores and now in scores and day - pd.Timestamp(state["부터"]) <= pd.Timedelta(days=BACK_UNTIL):  # 되돌릴지는 바꾼 뒤의 점수로만 본다. 바꾸기 전 점수에는 운 좋게 뽑힌 몫이 섞여 있다
        c = compare(scores, now, before, state["부터"], BACK_WINDOW)
        if c["날"] >= BACK_DAYS and c["줄어든 비율"] >= LEAST and c["확실함"] >= BACK_SURE:
            return move(before, "되돌림", c, None)
    # 되돌린 뒤에는 새로 쌓인 점수로만 다시 고른다
    back = [r["날짜"] for r in state["기록"] if r["일"] == "되돌림"]
    others = [compare(scores, now, w, back[-1] if back else None) for w in scores.columns if w != now and now in scores and w not in state.get("그만둠", [])]
    ready = [c for c in others if why_not(c) is None]
    if ready:
        c = min(ready, key=lambda c: c["오차"] / c["지금 오차"])
        return move(c["방법"], "바꿈", c, now)
    return state


def replay(scores: pd.DataFrame, now: str) -> tuple:
    """지난 채점을 하루씩 되짚는다 → (날마다 실제로 쓰게 됐을 방법, 마지막 상태)."""
    state, used = start(now), {}
    for day in scores.index:
        state = step(scores, state, day)
        used[day] = state["지금"]
    return pd.Series(used), state


# ---------- 파일 ----------

def load_state(folder: Path, first: str) -> dict:
    path = folder / "state.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else start(first)


def save_state(folder: Path, state: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def load_scores(folder: Path) -> pd.DataFrame:
    path = folder / "scores.csv"
    return pd.read_csv(path, index_col="날짜", parse_dates=True) if path.exists() else pd.DataFrame(index=pd.DatetimeIndex([], name="날짜"))


def score(folder: Path, actual: pd.Series, least: int) -> pd.DataFrame:
    """남겨 둔 방법별 예측을 실제 값과 비교해 scores.csv에 쓴다. 실제 값이 least개 이상 들어온 날만 잰다.
    한 번 잰 날도 다시 잰다. 늦게 들어온 실제 값까지 반영하기 위해서다."""
    rows = {}
    for path in sorted(folder.glob("20*.csv")):
        p = pd.read_csv(path, index_col=0)
        p.index = pd.to_datetime(p.index) if actual.index.nlevels == 1 else [(pd.Timestamp(path.stem), s) for s in p.index]
        real = actual.reindex(p.index)
        if real.notna().sum() >= least:
            rows[pd.Timestamp(path.stem)] = p.sub(real, axis=0).abs()[real.notna()].mean()
    s = pd.DataFrame(rows).T.rename_axis("날짜")
    if len(s):
        s.round(4).to_csv(folder / "scores.csv", encoding="utf-8")
    return s if len(s) else load_scores(folder)


def turn(folder: Path, actual: pd.Series, least: int, day, first: str) -> str:
    """지난 예측을 채점하고 day에 쓸 방법을 정한다."""
    state = step(score(folder, actual, least), load_state(folder, first), day)
    save_state(folder, state)
    return state["지금"]


# ---------- 화면이 읽는 요약 ----------

BLOCKS = {"수요": ("MW", 0), "가격": ("원/kWh", 2), "기온": ("°C", 2), "집값": ("%p", 2), "출생": ("%p", 2)}
FIXED = {"출생"}  # 이어진 달의 정답이 크게 겹쳐, 점수만 쌓고 방법은 저절로 바꾸지 않는 분야(part6_ahead/births.py)
MONTHLY = {"집값", "출생"}  # 한 줄이 하루가 아니라 한 달인 분야(part6_ahead)


def summary(root, today) -> dict:
    """분야마다: 지금 쓰는 방법 · 마지막으로 배운 때 · 겨루는 방법들의 점수와 바꾸지 않은 까닭 · 바꾼 기록. 자료가 없는 분야는 뺀다."""
    out = {}
    for what, (unit, nd) in BLOCKS.items():
        folder = Path(root) / "learn" / what
        if not (folder / "state.json").exists():
            continue
        state, s = load_state(folder, ""), load_scores(folder)
        s = s[s.index < pd.Timestamp(today)]
        log = pd.read_csv(folder / "log.csv") if (folder / "log.csv").exists() else pd.DataFrame()
        now, rows = state["지금"], []
        back = [r["날짜"] for r in state["기록"] if r["일"] == "되돌림"]
        for way in s.columns:
            if way != now and now in s and way not in state.get("그만둠", []):
                c = compare(s, now, way, back[-1] if back else None)
                rows.append({"방법": way, "날": c["날"], "지금 오차": None if c["지금 오차"] is None else round(c["지금 오차"], nd),
                             "오차": None if c["오차"] is None else round(c["오차"], nd),
                             "줄어든(%)": None if c["줄어든 비율"] is None else round(c["줄어든 비율"] * 100, 1), "까닭": why_not(c)})
        out[what] = {"단위": unit, "세는 말": "달" if what in MONTHLY else "일", "안 바꿈": what in FIXED, "지금": now, "부터": state["부터"], "필요한 날": MIN_DAYS, "잰 날": len(s), "되짚은 날": int((s.index <= pd.Timestamp(state["되짚음"])).sum()) if state.get("되짚음") else 0,
                     "첫날": f"{s.index[0]:%Y-%m-%d}" if len(s) else None,
                     "배움": None if log.empty else {"시간": int(log["배운 시간"].iloc[-1]), "때": log["배운 때"].iloc[-1],
                                                 "앞": int(log["배운 시간"].iloc[-2]) if len(log) > 1 else None},
                     "겨루기": sorted(rows, key=lambda r: (r["오차"] is None, r["오차"] or 0)), "기록": state["기록"][-10:]}
    return out
