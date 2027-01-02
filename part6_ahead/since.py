"""예측이 언제부터 맞기 시작했다고 볼 수 있는가. 갈래마다 미리 낸 예측을 「지금 값 그대로」와 겨룬 기록을 차례로 읽는다.

기준은 2027년 1월 2일, 미리 낸 예측의 결과가 하나도 나오기 전에 정했다. 결과를 본 뒤에는 바꾸지 않는다.
- 한 번의 겨룸: 같은 때를 두고 낸 예측들의 평균 오차를 그대로의 평균 오차와 견준 값 d = (그대로 - 예측) / (그대로 + 예측). -1에서 1 사이이고 0보다 크면 예측이 나은 것이다. 같은 날 낸 회사 2천 곳은 2천 번이 아니라 한 번이다.
- 서로 겹치는 기간을 내다본 예측은 한 번만 센다. 한 달 뒤를 날마다 냈으면 한 달에 하나다(apart).
- 밑천 1로 시작해 예측이 낫다는 쪽에 조금씩 건다. 예측이 그대로보다 나을 것이 없다면 밑천은 평균으로 늘지 않는다. 그러니 언제 들여다보든 20배가 될 확률은 5%를 넘지 않는다.
- 언제부터 맞기 시작했는지 모르므로 밑천을 나눠 모든 때에서 새로 시작해 본다. 맞기 시작한 때는 그 가운데 가장 많이 번 시작점이다.
- 20배면 「조짐」, 20배에 갈래의 수를 곱한 만큼이면 「맞기 시작함」. 갈래를 여럿 보면 하나쯤은 우연히 조짐을 보이기 때문이다.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

BETS, SIGN = np.array([.1, .2, .35, .5, .75]), 20.


def apart(days, gap):
    """앞의 것과 gap일 넘게 떨어진 것만 고른다."""
    keep, last = [], None
    for n, t in enumerate(pd.to_datetime(pd.Index(days))):
        if last is None or (t - last).days >= gap:
            keep.append(n)
            last = t
    return keep


def duel(model, naive):
    """-1~1. 둘 다 0이면 비긴 것."""
    m, n = np.asarray(model, float), np.asarray(naive, float)
    return np.where(m + n > 0, (n - m) / np.where(m + n > 0, m + n, 1), 0.)


def purse(d):
    """겨룸마다의 (밑천, 그때까지 가장 많이 번 시작점). s번째에서 시작하는 몫은 1/(s(s+1))이라 모두 더해 1을 넘지 않는다."""
    d, n = np.asarray(d, float), len(d)
    share = 1 / (np.arange(1, n + 1) * np.arange(2, n + 2))
    each, money, start = np.zeros((n, len(BETS))), np.empty(n), np.empty(n, int)
    for t in range(n):
        each[t] = share[t] / len(BETS)
        each[:t + 1] *= 1 + BETS * d[t]
        money[t] = each[:t + 1].sum() + 1 - share[:t + 1].sum()
        start[t] = (each[:t + 1].sum(axis=1) / share[:t + 1]).argmax()  # 나눠 준 몫이 달라 그대로 견주면 늘 맨 앞이 된다
    return money, start


def judge(rows, fields=1):
    """rows: (낸 날, 예측의 오차, 그대로의 오차)를 차례로 둔 표. → 지금의 판정. 한 번 맞기 시작했다고 본 것은 그 뒤에 무뎌져도 지우지 않고, 요즘(마지막 열두 번)의 평균을 함께 적는다."""
    if not len(rows):
        return {"겨룸": 0, "판정": "아직 결과가 없음"}
    d = duel(rows["예측"], rows["그대로"])
    money, start = purse(d)
    out = {"겨룸": len(d), "이긴 수": int((d > 0).sum()), "밑천": round(float(money[-1]), 2), "가장 컸을 때": round(float(money.max()), 2), "요즘": round(float(d[-12:].mean()), 3), "판정": "아직 모름"}
    for name, need in (("조짐", SIGN), ("맞기 시작함", SIGN * fields)):
        if (hit := np.flatnonzero(money >= need)).size:
            out |= {"판정": name, "알아본 때": str(rows["날"].iat[hit[0]])[:10], "시작한 때": str(rows["날"].iat[start[hit[0]]])[:10]}
    return out


# ── 실제로 미리 낸 예측에 대기 ─────────────────

LEARN = {"집값": ("석 달 뒤 집값", 85), "출생": ("석 달 뒤 출생아 수", 85), "기온": ("내일 기온", 1)}  # part4_forecast/learn.py가 채점하는 갈래: (이름, 겹치지 않으려면 떨어져야 하는 날)
SPAN = {"한 주": 7, "한 달": 30, "석 달": 89}


def learned(folder):
    """scores.csv에서 그때 쓰던 방법과 그대로의 오차. 되짚음까지의 것은 미리 낸 예측이 아니므로 세지 않는다."""
    s = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    d = pd.read_csv(folder / "scores.csv")
    d = d[d["날짜"] > (s.get("되짚음") or "")]
    used = pd.Series(s["지금"], index=d.index)
    if s.get("부터") and s.get("전"):
        used[d["날짜"] < s["부터"]] = s["전"]
    model = [d.at[i, w] if w in d else np.nan for i, w in used.items()]
    return pd.DataFrame({"날": d["날짜"], "예측": model, "그대로": d["그대로"]}).dropna()


def marked(path):
    """회사와 ETF: 날마다의 평균 빗나감(price.score). → {기간: 표}"""
    rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    return {k: pd.DataFrame([{"날": r["날"], "예측": r["빗나감"], "그대로": r["그대로"]} for r in rows if r["기간"] == k], columns=["날", "예측", "그대로"]) for k in SPAN}


def monthly(made, now, step=1):
    """여러 지표(lines.py): step달 뒤를 두고 낸 값과 그대로의 오차. 모델이 낸 것만 세고, 아직 끝나지 않은 달은 세지 않는다. → {이름: 표}"""
    out = {}
    for x in now["지표"]:
        if x.get("갈래") != "모델" or x.get("품목") or "앞" not in x or len(x["때"]) != 7:
            continue
        first, v = x["지난"]
        real = {str(pd.Period(first, "M") + i): b for i, b in enumerate(v) if b is not None and str(pd.Period(first, "M") + i) < now["만든 때"][:7]}
        m = made[(made["이름"] == x["이름"]) & made["가운데"].notna()].drop_duplicates(["때", "달"], keep="first")
        m = m[[a in real and b in real and pd.Period(a, "M") + step == pd.Period(b, "M") for a, b in zip(m["때"], m["달"])]]
        out[x["이름"]] = pd.DataFrame({"날": m["때"] + "-01", "예측": [abs(g - real[b]) for g, b in zip(m["가운데"], m["달"])], "그대로": [abs(real[a] - real[b]) for a, b in zip(m["때"], m["달"])]})
    return out


def gather(store):
    """{갈래: 겹치지 않게 고른 겨룸의 표}"""
    learn, out = Path(store) / "learn", {}
    for k, (name, gap) in LEARN.items():
        if (learn / k / "scores.csv").exists():
            out[name] = (learned(learn / k), gap)
    for name, path in (("주가", learn / "회사/주가/점수.json"), ("ETF", learn / "ETF/값/점수.json")):
        out |= {f"{k} 뒤 {name}": (t, SPAN[k]) for k, t in marked(path).items()}
    made, now = learn / "앞날/made.csv", Path(store) / "ask/lines_ahead.json"
    if made.exists() and now.exists():
        made, now = pd.read_csv(made, dtype={"때": str, "달": str}), json.loads(now.read_text(encoding="utf-8"))
        out |= {f"한 달 뒤 {k}": (t, 27) for k, t in monthly(made, now).items()}
        out |= {f"석 달 뒤 {k}": (t, SPAN["석 달"]) for k, t in monthly(made, now, 3).items() if k == "1달러"}
    return {k: t.sort_values("날").iloc[apart(t.sort_values("날")["날"], gap)].reset_index(drop=True) for k, (t, gap) in out.items()}


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--store", type=Path, required=True, help="data 브랜치를 받아 둔 곳")
    a = a.parse_args(argv)
    got = gather(a.store)
    out = {"본 날": f"{pd.Timestamp.now(tz='Asia/Seoul'):%Y-%m-%d}", "기준": [SIGN, SIGN * len(got)], "갈래": {k: judge(t, len(got)) for k, t in got.items()}}
    (a.store / "ask/since.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    for k, v in out["갈래"].items():
        print(k, v)


if __name__ == "__main__":
    main()
