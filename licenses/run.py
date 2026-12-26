"""업종 · 시군구마다 한 번 다 받고, 그 뒤로는 바뀐 가게만 받아 고친다. .github/workflows/licenses.yml이 부른다.

    python -m licenses.run --root licenses_out [--minutes 45]

<root>/<업종>/<시군구 코드>.csv.gz · flow.csv.gz(연 · 닫은 수) · survival.csv.gz(N년 남은 비율) · state.json
하루 한도에 걸리면 멈추고 다음 날 이어 받는다. 기록 화면은 누구나 보므로 수만 찍는다.
"""

import argparse
import datetime as dt
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from . import api, tables

REGIONS = json.loads((Path(__file__).parent / "regions.json").read_text(encoding="utf-8"))
FIRST = "인천"  # 동네 질문(카페 생존)을 인천부터 풀므로 인천을 먼저 채운다. 나머지는 regions.json 순서


def save(path, t):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    t.to_csv(tmp, index=False, compression={"method": "gzip", "mtime": 0})
    tmp.rename(path)


def load(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False, compression="gzip")


LOCK = threading.Lock()


def keep(root, state):
    """도중에 올려도 어디까지 받았는지 알게 그때그때 적는다."""
    with LOCK:
        tmp = root / "state.part"
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        tmp.rename(root / "state.json")


def work(root, kind, st, key, until, done=lambda: None):
    """한 업종. 오래된 시군구부터 바뀐 것을 받고, 남은 한도로 아직 없는 시군구를 채운다. st는 이 업종의 상태."""
    today = api.today()
    if st.get("day") != today.isoformat():
        st.update(day=today.isoformat(), calls=0)
    budget = api.Budget(st["calls"], api.KINDS[kind][3])
    regions = st.setdefault("regions", {})
    every = 1 if len(regions) == len(REGIONS) else 7  # 다 찰 때까지는 갱신에 한도를 덜 쓴다
    stale = sorted(r for r, at in regions.items() if (today - dt.date.fromisoformat(at)).days >= every)
    todo = [(r, regions[r]) for r in stale] + [(r, None) for r in sorted(REGIONS, key=lambda r: not REGIONS[r].startswith(FIRST)) if r not in regions]
    filled = updated = failed = 0
    note = ""
    try:
        for region, at in todo:
            if time.monotonic() > until:
                note = "시간"
                break
            q = {api.REGION: region}
            if at:  # 자료가 이틀 늦으므로 사흘 겹쳐 받는다
                q[api.UPDATED] = (dt.date.fromisoformat(at) - dt.timedelta(days=3)).strftime("%Y%m%d000000")
            try:
                rows = api.fetch_all(kind, key, budget, q)
            except api.Spent:
                note = "오늘 한도"
                break
            except (RuntimeError, ValueError, KeyError, TypeError) as err:
                failed += 1
                print(f"::warning::{kind} {region}: {type(err).__name__} {err}", flush=True)
                if failed >= 5:
                    note = "실패가 이어져 멈춤"
                    break
                continue
            path = root / kind / f"{region}.csv.gz"
            if rows:
                new = tables.table(kind, rows)
                save(path, tables.merge(load(path), new) if at and path.exists() else new)
            with LOCK:
                regions[region] = today.isoformat()
                st["calls"] = budget.used
            done()
            filled, updated = filled + (not at), updated + bool(at)
    finally:
        st["calls"] = budget.used
    print(f"{kind}: 새로 {filled} · 갱신 {updated} · 실패 {failed} · 찬 곳 {len(regions)}/{len(REGIONS)} · 오늘 호출 {budget.used} {note}", flush=True)
    return failed and not filled and not updated


def summary(root):
    flows, lives = [], []
    for kind in api.KINDS:
        files = sorted((root / kind).glob("*.csv.gz"))
        if not files:
            continue
        d = pd.concat([tables.dates(load(f)) for f in files], ignore_index=True)
        flows.append(tables.flow(d).assign(kind=kind))
        lives.append(tables.survival(d, api.today()).assign(kind=kind))
        print(f"{kind}: {len(d):,}곳 · 닫은 곳 {int(d.gone.sum()):,} · 그중 날짜 모름 {int((d.gone & d.closed.isna()).sum()):,}")
    if flows:
        save(root / "flow.csv.gz", pd.concat(flows, ignore_index=True))
        save(root / "survival.csv.gz", pd.concat(lives, ignore_index=True))


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True)
    p.add_argument("--minutes", type=int, default=45)
    a = p.parse_args(argv)
    root, key = Path(a.root), os.environ["DATA_GO_KR_KEY"]
    root.mkdir(parents=True, exist_ok=True)
    path = root / "state.json"
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for k in api.KINDS:
        state.setdefault(k, {}).setdefault("regions", {})
    until = time.monotonic() + a.minutes * 60
    with ThreadPoolExecutor(len(api.KINDS)) as pool:
        bad = list(pool.map(lambda k: work(root, k, state[k], key, until, lambda: keep(root, state)), api.KINDS))
    keep(root, state)
    summary(root)
    return 1 if all(bad) else 0


if __name__ == "__main__":
    raise SystemExit(main())
