"""아직 없는 달을 최근 것부터 받아 표로 쌓는다. .github/workflows/places.yml이 부른다.

    python -m places.run --root tables [--only population]

<root>/population/<달>.csv.gz · stores/<달>.csv.gz · work/<달>.csv.gz · work_industry/<달>.csv.gz · dong_latest.csv.gz
<root>/link/shares.csv.gz · link/lots/<시도 코드>.csv.gz (법정동과 행정동을 잇는 표, 가장 최근 상가 파일로만)
원자료는 포털에서 다시 받을 수 있어 쌓지 않는다. 받은 파일 이름은 done.json에 남긴다.
기록 화면은 누구나 보므로 줄 수만 찍는다.
"""

import argparse
import datetime as dt
import json
import re
import tempfile
import time
import zipfile
from pathlib import Path

import pandas as pd

from . import link, portal, tables

# 한 번에 받을 수: 포털에 부담을 주지 않게 나눠서 채운다. since보다 앞선 파일은 꼴이나 분류가 달라 받지 않는다
POP = {"pk": "15097972", "limit": 12, "since": "20220101"}
WORK = {"pk": "15083277", "limit": 5, "since": "20230101"}
STORE = {"pk": "15083033", "limit": 2, "since": "20230301"}
ENOUGH = 50 * 60  # 초. 이만큼 돌았으면 새 파일을 시작하지 않는다. 실행 제한(90분)에 걸리면 받은 것도 못 올린다
START = time.monotonic()


def late():
    return time.monotonic() - START > ENOUGH


def stamp(name):
    m = re.search(r"_(20\d{6})$", name.strip())
    return m[1] if m else ""


def save(root, name, ym, table):
    path = Path(root) / name / f"{ym}.csv.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(path, index=False, compression={"method": "gzip", "mtime": 0})
    print(f"{name} {ym}: {len(table):,}줄 · {path.stat().st_size:,}B", flush=True)


def simple(root, done, spec, make, tmp):
    """달마다 파일 하나로 끝나는 자료(인구 · 사업장)."""
    todo = [(n, u) for n, u in portal.versions(spec["pk"]) if stamp(n) >= spec["since"] and n not in done]
    for name, uddi in todo[:spec["limit"]]:
        if late():
            break
        file = portal.download(spec["pk"], uddi, Path(tmp) / "one")
        try:
            done[name] = make(root, file)
        except (ValueError, KeyError) as err:  # 그 달만 꼴이 다르면 적어 두고 다음 달로 간다
            done[name] = f"건너뜀: {type(err).__name__} {err}"[:200]
            print(f"::warning::{name}: {done[name]}")
        file.unlink()


def make_pop(root, file):
    ym, t = tables.population(file)
    save(root, "population", ym, t)
    return ym


def make_work(root, file):
    ym, dong, ind = tables.work(file)
    save(root, "work", ym, dong)
    save(root, "work_industry", ym, ind)
    return ym


def stores(root, done, tmp):
    """앞 분기와 견줘야 하므로 이웃한 두 파일을 함께 본다. 한 파일을 두 번 받지 않게 최근 것부터 이어 간다."""
    vs = [(n, u) for n, u in portal.versions(STORE["pk"])
          if "상가(상권)정보" in n and stamp(n) >= STORE["since"] and not str(done.get(n)).startswith("건너뜀")]
    vs.sort(key=lambda v: stamp(v[0]), reverse=True)
    held = (None, None)

    def load(v):
        nonlocal held
        if held[0] != v[0]:
            file = portal.download(STORE["pk"], v[1], Path(tmp) / "store")
            try:
                held = (v[0], tables.stores(file))
            finally:
                file.unlink()
        return held[1]

    made = 0
    for i, v in enumerate(vs):
        if v[0] in done or made >= STORE["limit"] or late():
            continue
        before = vs[i + 1] if i + 1 < len(vs) else None
        try:
            ym, now = load(v)
        except (ValueError, KeyError) as err:
            done[v[0]] = f"건너뜀: {type(err).__name__} {err}"[:200]
            print(f"::warning::{v[0]}: {done[v[0]]}")
            continue
        old = None
        if before:
            try:
                prev_ym, old = load(before)
                if months_between(prev_ym, ym) != 3:  # 사이 분기가 빠졌으면 늘고 준 수를 내지 않는다
                    old = None
            except (ValueError, KeyError) as err:
                print(f"::warning::{before[0]}: 앞 분기로 못 씀 {type(err).__name__}")
        save(root, "stores", ym, tables.store_table(now, old))
        done[v[0]] = ym
        made += 1


def links(root, done, tmp):
    """가장 최근 상가 파일에서 법정동 · 행정동 이음표를 만든다. 새 분기 파일이 나오면 갈아 끼운다."""
    name, uddi = max(((n, u) for n, u in portal.versions(STORE["pk"]) if "상가(상권)정보" in n), key=lambda v: stamp(v[0]))
    if done.get("_link") == name or late():
        return
    file = portal.download(STORE["pk"], uddi, Path(tmp) / "link.zip")
    folder, parts, count = Path(root) / "link", [], 0
    (folder / "lots").mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(file) as z:
            for n in z.namelist():
                if not n.lower().endswith(".csv"):
                    continue
                with z.open(n) as f:  # 시도마다 파일 하나
                    d = tables.read_csv(f, usecols=list(link.COLS)).rename(columns=link.COLS)
                parts.append(link.shares(d))
                lots = link.lots(d)
                count += len(lots)
                write(folder / "lots" / f"{d['sido'].iloc[0]}.csv.gz", lots)
    finally:
        file.unlink()
    write(folder / "shares.csv.gz", pd.concat(parts, ignore_index=True))
    done["_link"] = name
    print(f"link: 번지 {count:,} · 법정동×행정동 {sum(map(len, parts)):,}", flush=True)


def write(path, table):
    table.to_csv(path, index=False, compression={"method": "gzip", "mtime": 0})


def months_between(a, b):
    n = lambda s: int(s[:4]) * 12 + int(s[5:])
    return n(b) - n(a)


def newest(root, name):
    files = sorted((Path(root) / name).glob("*.csv.gz"))
    return pd.read_csv(files[-1], dtype={"dong": str}) if files else None


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--root", default="tables")
    p.add_argument("--only", choices=["population", "work", "stores", "link"])
    a = p.parse_args(argv)
    root = Path(a.root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "done.json"
    done = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    jobs = {"population": lambda t: simple(root, done, POP, make_pop, t),
            "work": lambda t: simple(root, done, WORK, make_work, t),
            "stores": lambda t: stores(root, done, t),
            "link": lambda t: links(root, done, t)}
    today = dt.datetime.now(dt.timezone.utc).date()
    if not portal.reachable():  # 다음 예약은 다른 기계에서 돈다. 여러 날 이어지면 실패로 알린다
        last = done.get("_reached")
        print(f"::warning::이 기계에서는 포털에 닿지 않아 쉼(마지막으로 닿은 날 {last})")
        return 1 if not last or (today - dt.date.fromisoformat(last)).days > 3 else 0
    done["_reached"] = today.isoformat()
    failed = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, job in jobs.items():
            if a.only in (None, name):
                try:
                    job(tmp)
                except RuntimeError as err:  # 받은 것까지는 저장하고 다음 자료로 간다
                    failed.append(name)
                    print(f"::warning::{name}: {err}", flush=True)
            path.write_text(json.dumps(done, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    now = [newest(root, n) for n in ("population", "stores", "work")]
    if all(t is not None for t in now):
        t = tables.latest(*now)
        t.to_csv(root / "dong_latest.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
        print(f"dong_latest: {len(t):,}줄")
    return 1 if len(failed) == len(jobs) else 0


if __name__ == "__main__":
    raise SystemExit(main())
