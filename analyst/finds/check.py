"""지난 자료로 되짚어, 규칙이 우연히 튄 값을 얼마나 거르는지 잰다. 규칙이나 줄을 바꾸면 다시 돌린다(1분쯤).

    python -m analyst.finds.check --store store

- 찾음: 줄마다 그때까지의 자료만 보고 찾았을 수
- 섞음: 값의 순서를 뒤섞어 아무 흐름도 없게 만든 자료에서 찾은 수. 0에 가까울수록 헛발견이 적다. 겹치는 기간을 견준 줄은 섞으면 겹침이 없어지므로 겹친 만큼 덩어리째 섞는다
- 남음: 석 달 뒤에도 움직인 폭의 절반 넘게 그대로였던 비율. 하루로 끝나는 값은 재지 않는다
- 하루: 실제로 돌렸다면 지난 두 해 동안 날마다 몇 개를 말했을지. 자료가 나오는 데 걸리는 날수를 넣는다
"""

import argparse
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from ..sources.base import now_kst
from . import news, run
from .judge import look
from .lines import Room

LATE = {"집값": 31, "거래": 31, "시도": 35, "인구": 56, "금리": 28, "지표": 35, "물가": 3, "시장금리": 1, "환율": 1, "금": 2, "지수": 2}  # 달이 끝나고 나오기까지의 날수(어림)
AHEAD = 3


def walk(v, line, noise):
    """그때까지의 자료만 보고 찾았을 것들. 같은 말은 run.py처럼 쉰다."""
    got, last = [], {}
    long, short = (12, 3) if line.freq == "M" else (30, 7)
    for i in range(line.need, len(v)):
        f = look(v, i, line.need, line.far, noise, line.steady, line.skip)
        if f is None or abs(v[i]) < line.least:
            continue
        t, back = last.get(f.up, (-999, 0))
        if i - t < short or i - t < long and f.back < 1.5 * back:
            continue
        last[f.up] = (i, f.back)
        got.append(f)
    return got


def stays(v, f):
    if f.at + AHEAD >= len(v):
        return None
    base = np.median(v[max(0, f.at - 24):f.at - 1])
    return (v[f.at + AHEAD] - base) / (v[f.at] - base) >= .5 if v[f.at] != base else None


def table(lines, seed=0):
    rng, rows = np.random.default_rng(seed), []
    for x in lines:
        v = x.x.to_numpy(float)
        noise = None if x.noise is None else x.noise.reindex(x.x.index).to_numpy(float)
        got = walk(v, x, noise)
        size = {"집값": 3, "인구": 3}.get(x.key.split("|")[0], 1) if x.kind != "석 달 변화" else 3
        blocks = [v[a:a + size] for a in range(0, len(v), size)]
        mixed = np.concatenate([blocks[k] for k in rng.permutation(len(blocks))])
        rows.append({"갈래": x.key.split("|")[0] + ("" if x.front else "(동네)"), "줄": 1, "찾음": len(got), "섞음": len(walk(mixed, x, noise)), "남음": [s for f in got if (s := stays(v, f)) is not None] if x.steady else []})
    t = pd.DataFrame(rows).groupby("갈래").agg({"줄": "sum", "찾음": "sum", "섞음": "sum", "남음": lambda s: (lambda a: round(100 * np.mean(a)) if a else None)([v for k in s for v in k])})
    return t


def days(lines, end, n=730):
    """날마다 돌렸다면 말했을 것. 그날 나와 있었을 값까지만 준다."""
    log, count = [], []
    shown = {x.key: pd.DatetimeIndex([(t.end_time.normalize() if x.freq == "M" else t) + pd.Timedelta(days=LATE.get(x.key.split("|")[0], 2) if x.freq == "M" else 1) for t in x.x.index]) for x in lines}
    have = {(x.key, i): f for x in lines if x.front for i in range(x.need, len(x.x)) if (f := run.judge(x, i))}
    for k in range(n):
        now = datetime.combine(end - timedelta(days=n - 1 - k), datetime.min.time()).replace(hour=20)
        today, cand = now.date(), []
        for x in lines:
            i = int(shown[x.key].searchsorted(pd.Timestamp(today), side="right")) - 1
            if x.front and (x.key, i) in have:
                cut = x.__class__(**{**x.__dict__, "x": x.x.iloc[:i + 1]})
                if run.age(cut, today) <= run.OLD[x.freq]:
                    cand.append((cut, have[x.key, i]))
        big, out = set(), []
        for x, f in sorted(cand, key=lambda r: -run.score(*r, today)):
            if len(out) < run.A_DAY and x.tab.split("/")[0] not in big and not run.told(x, f, log, today):
                out.append(run.make(x, f, today))
                big.add(x.tab.split("/")[0])
        log += out
        count.append(len(out))
    return log, count


def daily(ms, end, n=365):
    """하루 소식을 날마다 골랐다면. 값은 이튿날 다 나온다고 본다(시장의 값은 하루 이틀 더 걸리기도 한다)."""
    log, rows = [], []
    for k in range(n):
        today = end - timedelta(days=n - 1 - k)
        cut = [m for m in (news.replace(m, x=m.x[:pd.Timestamp(today) - pd.Timedelta(days=1)]) for m in ms) if len(m.x) and (today - m.x.index[-1].date()).days <= run.OLD["D"]]
        got = news.pick(cut, [x for x in log if (today - date.fromisoformat(x["날"])).days <= 7], today)
        log += got
        rows.append(len(got))
    return log, rows


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--store", type=Path, required=True)
    p.add_argument("--show", type=int, default=0, help="마지막에 말했을 것을 몇 개 보일지")
    a = p.parse_args(argv)
    today = now_kst().date()
    lines = Room(a.store, today).lines()
    t = table(lines)
    print(t.to_string())
    print("모두", t[["줄", "찾음", "섞음"]].sum().to_dict())
    log, count = days(lines, today)
    print("하루에 말한 수(두 해)", dict(sorted(Counter(count).items())), "큰 갈래", dict(Counter(x["갈래"] for x in log).most_common()))
    for x in log[-a.show:] if a.show else []:
        print(x["날"], f"[{x['갈래']}]", x["제목"], "|", x["글"])
    log, rows = daily(news.moves(Room(a.store, today)), today)
    print("하루 소식의 수(한 해)", dict(sorted(Counter(rows).items())), "갈래", dict(Counter(x["갈래"] for x in log).most_common()))
    for x in log[-a.show:] if a.show else []:
        print(x["날"], f"[{x['갈래']}]", x["제목"], "|", x["글"])


if __name__ == "__main__":
    main()
