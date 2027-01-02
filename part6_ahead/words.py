"""목록에 없던 낱말이 기사에 나타나 늘어나는 것을 잡는다. 흐름의 목록(flows.py)은 이미 아는 것만 재므로, 처음 보는 일은 여기서 잡는다.

    python -m part6_ahead.words count --titles 폴더 --out 폴더        # words_연월.parquet: 날 × 낱말의 제목 수
    python -m part6_ahead.words alarms --out 폴더 --save alarms.parquet   # 한 주마다 「새로 늘어나는 말」

새로 늘어나는 말이란
- 앞의 아홉 주 동안 거의 없었는데(만 개 가운데 QUIET개 아래) 지난 한 주에 제목이 LEAST개를 넘었고, 그 앞 주보다 늘었으며, 그 주에 나흘 넘게 나온 말.
- 한 말은 울리고 나서 반년 동안 다시 울리지 않는다.
코로나처럼 정말 커진 것도 잡지만 별일 없이 지나간 것도 잡는다. 몇 번 울려 몇 번 맞았는지를 늘 함께 본다.
"""

import argparse
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import pairwise
from pathlib import Path

import pandas as pd

WORD = re.compile(r"[가-힣]{2,}|[A-Za-z]{3,}")
TAIL = re.compile(r"(?:에서는|에서도|으로는|으로도|에서|에게|으로|까지|부터|보다|처럼|이라|라며|이나|에도|에는|와의|과의|은|는|이|가|을|를|의|에|로|와|과|도|만)$")
LEAST, QUIET, PAST = 40, 1., 63


def split(title):
    """제목의 낱말들(조사를 뗀 것)과 이웃한 두 낱말. 「우한 폐렴」처럼 둘이 붙어야 뜻이 생기는 말이 있다."""
    w = []
    for x in WORD.findall(title):
        y = TAIL.sub("", x) if len(x) > 2 else x
        w.append((y if len(y) > 1 else x).lower())
    return set(w) | {f"{a} {b}" for a, b in pairwise(w)}


def count(f, least=15):
    """그달의 날 × 낱말. 한 달에 least번이 안 되는 말은 뺀다."""
    d, days = pd.read_parquet(f, columns=["때", "제목"]), {}
    for day, t in zip(d["때"].str[:10], d["제목"], strict=True):
        days.setdefault(day, Counter()).update(split(t))
    total = Counter()
    for c in days.values():
        total.update(c)
    rows = [(day, w, n) for day, c in days.items() for w, n in c.items() if total[w] >= least]
    return pd.concat([pd.DataFrame(rows, columns=["날", "말", "수"]), pd.DataFrame({"날": list(days), "말": "", "수": [int(n) for n in d["때"].str[:10].value_counts().reindex(list(days))]})], ignore_index=True)


def save(f, out):
    g = Path(out) / f"words_{f.stem[3:]}.parquet"
    d = count(f)
    d.astype({"수": "int32"}).to_parquet(g, compression="zstd", index=False)
    return f"{g.stem} 낱말 {d['말'].nunique():,}"


def alarms(d, step=7):
    """(날, 말, 지난 한 주의 수, 그 앞 주의 수, 앞선 아홉 주의 만 개 가운데 몇 개)."""
    d = d.assign(날=pd.to_datetime(d["날"]))
    whole = d[d["말"] == ""].groupby("날")["수"].sum()
    d = d[d["말"] != ""]
    end, out, last = whole.index[-1], [], {}
    at = d["날"].searchsorted if d["날"].is_monotonic_increasing else None
    if at is None:
        d = d.sort_values("날")
        at = d["날"].searchsorted
    for t in pd.date_range(whole.index[0] + pd.Timedelta(days=PAST + 13), end, freq=f"{step}D"):
        part = lambda a, b, t=t: d.iloc[at(t - pd.Timedelta(days=a - 1)):at(t - pd.Timedelta(days=b) + pd.Timedelta(days=1))]
        week = part(7, 0).groupby("말")["수"].agg(["sum", "size"])
        week = week[(week["sum"] >= LEAST) & (week["size"] >= 4)]
        before = part(14, 7).groupby("말")["수"].sum().reindex(week.index).fillna(0)
        old = part(PAST + 14, 14)
        base = old[old["말"].isin(week.index)].groupby("말")["수"].sum().reindex(week.index).fillna(0) / max(whole[t - pd.Timedelta(days=PAST + 13):t - pd.Timedelta(days=14)].sum(), 1) * 1e4
        for w in week.index[(base < QUIET) & (week["sum"] > before)]:
            if w not in last or (t - last[w]).days > 183:
                out.append((t, w, int(week.at[w, "sum"]), int(before[w]), round(float(base[w]), 2)))
            last[w] = t
    return pd.DataFrame(out, columns=["날", "말", "이번 주", "지난주", "평소"])


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["count", "alarms"])
    p.add_argument("--titles", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--save", type=Path)
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    if a.what == "count":
        files = [f for f in sorted(a.titles.glob("ko_*.parquet")) if not (a.out / f"words_{f.stem[3:]}.parquet").exists()]
        with ProcessPoolExecutor() as ex:
            for s in ex.map(save, files, [a.out] * len(files)):
                print(s, flush=True)
    else:
        d = pd.concat([pd.read_parquet(f) for f in sorted(a.out.glob("words_*.parquet"))], ignore_index=True)
        x = alarms(d)
        x.to_parquet(a.save, index=False)
        print("새로 늘어난 말", len(x), "번, 한 주에", round(len(x) / max(x["날"].nunique(), 1), 1))


if __name__ == "__main__":
    main()
