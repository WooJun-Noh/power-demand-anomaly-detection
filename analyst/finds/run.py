"""날마다의 발견을 고른다. collect가 돌 때마다(12분쯤) 부르고, 하루에 셋까지만 새로 말한다. 찾은 것이 없으면 없다고 둔다.

    python -m analyst.finds.run --store store

data 브랜치에 남기는 것
- finds/<해-달>.json: 말한 발견 모두(말한 날 순서). 자료가 고쳐져 더는 맞지 않으면 「거둠」을 적고 화면에서 내린다
- finds/seen.json: 줄마다 마지막 값과 처음 본 때. 처음 온 값은 한 시간 뒤에도 그대로일 때부터 쓴다. 지난 값이 크게 바뀐 줄은 사흘 동안 쉰다
- dashboard/finds.json: 화면이 읽는 것. {"날", "만든 때", "훑은 수", "오늘": [], "요즘": [], "동네": {"서울 성동구": []}, "소식": []}
- finds/news.json: 지난 이레의 하루 소식(news.py)
"""

import argparse
import json
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from ..sources.base import now_kst
from . import news, words
from .judge import look, slack
from .lines import OLD, Room

A_DAY = 3        # 하루에 새로 말하는 수. 하나는 낮에 들어오는 자료를 위해 비워 둔다
EARLY = 2
KEEP = 14        # 「요즘」에 두는 날수
WAIT = 60        # 처음 온 값을 믿기까지(분)
REST = 3         # 지난 값이 바뀐 줄이 쉬는 날수
TAIL = 12        # 바뀌었는지 보는 지난 값의 수
AGAIN = {"M": 365, "D": 30}  # 같은 말을 다시 하기까지의 날수. 기록이 한 배 반 넘게 길어졌으면 석 달(하루 자료는 이레) 뒤부터 다시 말한다
SOON = {"M": 90, "D": 7}


def stamp(t):
    return str(t) if isinstance(t, pd.Period) else f"{t:%Y-%m-%d}"


def age(line, today):
    """마지막 값이 얼마나 지났는지(달 또는 날)."""
    t = line.x.index[-1]
    return (pd.Period(today, "M") - t).n if line.freq == "M" else (today - t.date()).days


def judge(line, i=None):
    v = line.x.to_numpy(float)
    i = len(v) - 1 if i is None else i
    if abs(v[i]) < line.least:
        return None
    noise = None if line.noise is None else line.noise.reindex(line.x.index).to_numpy(float)
    return look(v, i, line.need, line.far, noise, line.steady, line.skip)


def score(line, f, today):
    """어느 것부터 말할지. 오래된 기록을 깰수록, 갓 나온 값일수록 앞에 둔다."""
    long = math.log2(max(f.back / line.far, 1)) + (.3 if f.first else 0)
    fresh = 1.5 if line.freq == "D" else .5 if age(line, today) <= 1 else 0
    return min(long, 2) + fresh + line.weight


def told(line, f, log, today):
    """이미 말한 것과 같은 말인지, 같은 묶음을 요즘 말했는지."""
    for x in log:
        days = (today - date.fromisoformat(x["날"])).days
        if x["열쇠"] == f"{line.key}|{'위' if f.up else '아래'}":
            if x["때값"] == stamp(line.x.index[f.at]) or days < SOON[line.freq] or days < AGAIN[line.freq] and f.back < 1.5 * x["칸"]:
                return True
        elif x["묶음"] == line.group and days < KEEP:
            return True
    return False


def make(line, f, today):
    title, text = words.write(line, f, today)
    return {"열쇠": f"{line.key}|{'위' if f.up else '아래'}", "묶음": line.group, "갈래": line.tab, "날": str(today), "때": words.when(line.x.index[f.at]), "때값": stamp(line.x.index[f.at]), "칸": f.back,
            "제목": title, "짧게": words.brief(line, f), "글": text, "지역": line.place, "그래프": words.chart(line, f), "물음": line.ask, "출처": line.source}


def watch(lines, seen, now):
    """줄마다 본 것을 새로 적고, 지금 써도 되는 줄만 돌려준다."""
    good, new = [], {}
    for x in lines:
        v, t = x.x.to_numpy(float), stamp(x.x.index[-1])
        tail = {stamp(a): round(float(b), 3) for a, b in x.x.iloc[-TAIL - 1:-1].items()}
        old = seen.get(x.key)
        first, changed = now.isoformat(timespec="minutes"), old and old.get("바뀐 날")
        if old:
            if old["때"] == t and abs(old["값"] - v[-1]) < 1e-3 + 1e-6 * abs(v[-1]):
                first = old["처음"]
            room = slack(v, len(v) - 1)
            same = [abs(tail[k] - b) for k, b in old["앞"].items() if k in tail]
            if same and np.quantile(same, .8) > max(room, 1e-2):  # 지난 값 여럿이 보통 움직임보다 크게 바뀌었다. 세는 법이나 자료가 바뀐 것이다
                changed = str(now.date())
        if changed and (now.date() - date.fromisoformat(changed)).days >= REST:
            changed = None
        new[x.key] = {"때": t, "값": round(float(v[-1]), 6), "처음": first, "앞": tail} | ({"바뀐 날": changed} if changed else {})
        waited = (now - pd.Timestamp(first).to_pydatetime()).total_seconds() / 60
        if not changed and waited >= WAIT and age(x, now.date()) <= OLD[x.freq]:
            good.append(x)
    return good, new


def check(log, lines, today):
    """이미 말한 것 가운데 자료가 고쳐져 틀리게 된 것은 거둔다. 새 값이 나온 것은 「지남」으로 적는다."""
    at = {x.key: x for x in lines}
    for x in log:
        if x.get("거둠") or (today - date.fromisoformat(x["날"])).days > KEEP:
            continue
        line = at.get(x["열쇠"].rsplit("|", 1)[0])
        if line is None:
            continue
        days = [stamp(t) for t in line.x.index]
        if x["때값"] not in days:
            continue
        i = days.index(x["때값"])
        f = judge(line, i)
        x["물음"] = line.ask  # 이어 묻는 질문이나 짧은 제목의 틀을 고치면 이미 말한 것도 새것으로 보인다
        if f is not None:
            x["짧게"] = words.brief(line, f)
        if f is None or ("위" if f.up else "아래") != x["열쇠"].rsplit("|", 1)[1]:
            x["거둠"] = str(today)
        else:
            x["지남"] = i < len(days) - 1


def choose(lines, log, now):
    """오늘 새로 말할 것. 하루에 셋까지, 큰 갈래마다 하나씩."""
    today = now.date()
    mine = [x for x in log if x["날"] == str(today)]
    room = (EARLY if now.hour < 9 else A_DAY) - len(mine)
    big = {x["갈래"].split("/")[0] for x in mine}
    out = []
    for line, f in sorted(((a, b) for a in lines if a.front and (b := judge(a))), key=lambda r: -score(*r, today)):
        if len(out) >= room:
            break
        if line.tab.split("/")[0] in big or told(line, f, log, today):
            continue
        out.append(make(line, f, today))
        big.add(line.tab.split("/")[0])
    return out


def local(lines, today):
    """동네마다 지금 맞는 발견. 매매와 전세에 하나씩, 더 오랜만인 것부터."""
    out = {}
    for line in lines:
        if line.near and age(line, today) <= OLD[line.freq] and (f := judge(line)):
            out.setdefault(line.place, []).append((f.back, make(line, f, today)))
    return {k: [x for _, x in sorted(v, key=lambda r: -r[0])] for k, v in sorted(out.items())}


def read(path, empty):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else empty


def save(path, x):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def show(x):
    """화면에 줄 것. 고를 때만 쓰는 칸은 뺀다."""
    return {k: v for k, v in x.items() if k not in ("묶음", "때값", "칸")}


def run(root, now):
    folder, today = Path(root) / "finds", now.date()
    room = Room(root, today)
    lines, ms = room.lines(), news.moves(room)
    good, seen = watch([*lines, *news.lines(ms)], read(folder / "seen.json", {}), now)
    fine, good = {x.key[3:] for x in good if x.key.startswith("소식|")}, [x for x in good if not x.key.startswith("소식|")]
    months = sorted(folder.glob("20??-??.json"))[-13:]  # 한 해 안에 한 말을 다시 하지 않으려고
    books = {p.stem: read(p, []) for p in months}
    log = [x for v in books.values() for x in v]
    check(log, lines, today)
    new = choose(good, log, now)
    books.setdefault(f"{today:%Y-%m}", []).extend(new)
    log += new
    ok = [x for x in log if not x.get("거둠")]
    near = [x for x in ok if x["날"] != str(today) and (today - date.fromisoformat(x["날"])).days <= KEEP and not x.get("지남")]
    out = {"날": str(today), "만든 때": now.isoformat(timespec="minutes"), "훑은 수": len({x.key.rsplit("|", 1)[0] if x.key.startswith("집값|") else x.key for x in lines}),
           "오늘": [show(x) for x in ok if x["날"] == str(today)], "요즘": [show(x) for x in near[::-1]], "동네": {k: [show(x) for x in v] for k, v in local(good, today).items()}}
    out["소식"], diary = news.run(ms, fine, read(folder / "news.json", []), today)
    save(folder / "news.json", diary)
    for k, v in books.items():
        if v:
            save(folder / f"{k}.json", v)
    save(folder / "seen.json", seen)
    save(Path(root) / "dashboard" / "finds.json", out)
    return out, new


def main(argv=None):
    p = argparse.ArgumentParser(description="오늘의 발견")
    p.add_argument("--store", type=Path, required=True)
    a = p.parse_args(argv)
    out, new = run(a.store, now_kst())
    print(f"훑은 줄 {out['훑은 수']} · 오늘 {len(out['오늘'])}(새로 {len(new)}) · 요즘 {len(out['요즘'])} · 동네 {len(out['동네'])}곳")
    for x in new:
        print(f"- [{x['갈래']}] {x['제목']}. {x['글']}")


if __name__ == "__main__":
    main()
