"""매일 한 번: 시도마다 새 실거래가를 받고, 다 받은 시도의 요약을 낸다. 못 받은 지역은 하루 한도만큼씩 채워 전국으로 넓힌다.

    python part5_money/nation.py --out out        # GitHub Actions에서(gh 필요)

거래 원자료는 전국이면 수백 MB라 git에 넣지 않고, 릴리스 realty-data에 시도마다 묶음 파일 하나로 올려 매번 바꿔 끼운다.
순서는 regions.py에 적은 대로(인천 → 수도권 → 그 밖). 이미 다 받은 시도는 최근 넉 달만 다시 받아 요청을 거의 쓰지 않는다.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tarfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyst.sources.base import service_key  # noqa: E402
from part5_money import realty  # noqa: E402
from part5_money.realty_fetch import DAILY, SPARE, complete, read, update  # noqa: E402
from part5_money.regions import REGIONS, store_name  # noqa: E402

TAG = "realty-data"
HOURS = 4.5  # 작업 하나의 최대 여섯 시간 안에 요약과 올리기까지 끝내려고


def gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True)


def asset(code):
    return f"{code}.tar"  # 릴리스 파일 이름에는 한글을 쓸 수 없어 시도 코드로 적는다


def down(code, store, tag=TAG):
    """릴리스에서 묶음을 받아 푼다. 아직 없으면 빈 폴더로 시작하고, 받기에 실패하면 멈춘다(빈 것으로 덮어쓰지 않게)."""
    shutil.rmtree(store, ignore_errors=True)
    store.mkdir(parents=True)
    names = gh("release", "view", tag, "--json", "assets", "--jq", ".assets[].name")
    if names.returncode:
        raise RuntimeError(f"릴리스를 읽지 못함: {names.stderr[:200]}")
    if asset(code) not in names.stdout.split():
        return
    got = gh("release", "download", tag, "--pattern", asset(code), "--dir", str(store.parent), "--clobber")
    if got.returncode:
        raise RuntimeError(f"{asset(code)} 받기 실패: {got.stderr[:200]}")
    with tarfile.open(store.parent / asset(code)) as t:
        t.extractall(store, filter="data")


def up(code, store, tag=TAG):
    path = store.parent / asset(code)
    with tarfile.open(path, "w") as t:
        for f in sorted(store.rglob("*")):
            if f.is_file():
                t.add(f, f.relative_to(store))
    for wait in (10, 60, 0):  # --clobber는 앞의 것을 먼저 지우므로, 한 번 실패하고 그만두면 그 시도의 묶음이 통째로 없어진다(2027-01-02 대구)
        put = gh("release", "upload", tag, str(path), "--clobber")
        if not put.returncode or not wait:
            break
        time.sleep(wait)
    if put.returncode:
        raise RuntimeError(f"{asset(code)} 올리기 실패: {put.stderr[:200]}")


def slim(s):
    """질문 화면이 전국을 한 번에 받을 수 있게 줄인 요약. 지수는 석 달에 하나씩만 남긴다(마지막 달은 늘 남김)."""
    def thin(index):
        keys = sorted(index)
        return {k: index[k] for i, k in enumerate(keys) if (len(keys) - 1 - i) % 3 == 0}
    return {**s, "지수": thin(s["지수"]), **{k: [{**g, "지수": thin(g["지수"])} for g in s.get(k, [])] for k in ("구", "시")}}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--work", type=Path, default=Path("work"))
    p.add_argument("--old", type=Path, help="지난번 nation.json. 이번에 새로 못 낸 시도는 이것을 이어 쓴다")
    p.add_argument("--limit", type=int, default=DAILY, help="서비스마다 부를 최대 횟수")
    a = p.parse_args(argv)
    key = service_key()
    if key is None:
        print("건너뜀 — 인증키 없음")
        return 0
    today = datetime.now(timezone(timedelta(hours=9)))
    until, left, failed = time.monotonic() + HOURS * 3600, {"sale": a.limit, "rent": a.limit}, []
    nation = json.loads(a.old.read_text(encoding="utf-8")) if a.old and a.old.exists() else {}
    a.out.mkdir(parents=True, exist_ok=True)
    for sido, codes in REGIONS.items():
        if (left["sale"] <= 0 and left["rent"] <= 0) or time.monotonic() > until:
            print(f"{sido}부터는 다음 실행에서(남은 요청 {left})")
            break
        code, store = store_name(sido), a.work / "store"
        try:
            down(code, store)
            bad = update(store, codes, key, today, left=left, until=until)
            # 하루 한도에 닿은 것(429)은 넓혀 가는 동안 늘 있는 일이라 실패가 아니다. 쪽이 여럿인 달이 있어 --limit보다 일찍 닿기도 한다
            for b in [b for b in bad if "HTTP 429" in b]:
                bad.remove(b)
                print(f"오늘 한도까지 받음: {sido} {b[:30]}")
            # 몇 달만 못 받은 것은 다음 실행이 채우므로 실패로 치지 않고 적어만 둔다. 거절(「sale: …」)은 늘 실패다
            if len(bad) <= SPARE and not any(b.startswith(("sale:", "rent:")) for b in bad):
                for b in bad:
                    print(f"다음에 다시 받을 달: {sido} {b[:60]}")
            else:
                failed += [f"{sido} {b}" for b in bad]
            if (store / "months.json").exists() and not any(len(read(store, "rent", c)) or len(read(store, "sale", c)) for c in codes):
                failed.append(f"{sido}: 거래가 한 건도 없음. 지역 코드가 바뀌었는지 볼 것")  # 행정구역이 바뀌면 옛 코드는 오류 없이 0건을 준다
                continue
            if (store / "months.json").exists():
                up(code, store)
            if not complete(store, codes, today):
                print(f"{sido}: 아직 다 받지 못함")
                continue
            s = realty.summary(store, sido)
            empty = [g["구"] for g in s["구"] if not g["지수"]]
            print(f"{sido}: 매매 {s['매매']:,} · 전세 {s['전세']:,} · 1년 {s['1년(%)']}% · 지수 없는 곳 {empty}", flush=True)
            nation[sido] = slim(s)
            if sido == "인천":
                (a.out / "realty.json").write_text(json.dumps(s, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        except Exception as e:  # noqa: BLE001 — 한 시도가 실패해도 나머지는 한다
            failed.append(f"{sido}: {type(e).__name__} {e}")
    if nation:
        text = json.dumps(nation, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        (a.out / "nation.json").write_text(text, encoding="utf-8")
    for f in failed[:30]:
        print("실패:", f, file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
