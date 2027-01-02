"""쌓이고 있는지를 한 줄씩 기록에 찍는다. 매일 아침 점검이 이 줄을 읽는다.

    python -m guard.health --live live     # snapshots.yml이 실행마다 부른다

기록 화면은 누구나 보므로 자료는 찍지 않고 정상 · 문제와 때만 적는다.
"""

import argparse
import json
import os
import re
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from snapshots.run import stale
from snapshots.sources import SOURCES

KST = timezone(timedelta(hours=9))
QUICK = [s for s in SOURCES if s.gap <= 1440]
WEEKLY = [s for s in SOURCES if s.gap > 1440]
FIRST_DAY = date(2026, 12, 26)  # 순간 자료를 쌓기 시작한 날
# 워크플로 파일: 마지막 성공이 이보다(시간) 오래되면 문제
DAILY = {"money.yml": 48, "places.yml": 48, "licenses.yml": 36}


def gh(*args, token=None):
    env = {**os.environ, "GH_TOKEN": token} if token else None
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True, env=env).stdout


def last_success(repo, workflow):
    runs = json.loads(gh("api", f"repos/{repo}/actions/workflows/{workflow}/runs?status=success&per_page=1"))["workflow_runs"]
    return datetime.fromisoformat(runs[0]["updated_at"].replace("Z", "+00:00")) if runs else None


def money_success(repo):
    """money.yml은 할 일이 없는 실행도 성공으로 남아, 실제로 받은 날을 data 브랜치에서 읽는다."""
    try:
        body = gh("api", "-H", "Accept: application/vnd.github.raw", f"repos/{repo}/contents/dashboard/money_day.json?ref=data")
        return datetime.fromisoformat(json.loads(body)["날"]).replace(hour=15, tzinfo=KST)
    except (subprocess.CalledProcessError, KeyError, ValueError):
        return None


def expiry(head):
    """GitHub 응답 머리말에서 열쇠의 끝나는 날. 없으면(만료 없음) None."""
    m = re.search(r"(?im)^github-authentication-token-expiration:\s*(\d{4}-\d\d-\d\d)", head)
    return datetime.fromisoformat(m[1]).replace(tzinfo=timezone.utc) if m else None


def bundled(day, repo, token):
    """그날 묶음이 릴리스에 올라간 원천."""
    try:
        got = json.loads(gh("release", "view", f"snapshots-{day:%Y-%m}", "-R", repo, "--json", "assets", token=token))
    except subprocess.CalledProcessError:  # 그달 릴리스가 아직 없음
        return set()
    end = f"_{day}.jsonl.gz"
    return {a["name"][:-len(end)] for a in got["assets"] if a["name"].endswith(end)}


def judge(status, seen, ends, day, got, now):
    """[(이름, 문제인지, 까닭)]. seen은 {워크플로: 마지막 성공}, got은 day에 묶인 원천."""
    hours = lambda t: (now - t).total_seconds() / 3600 if t else float("inf")
    late = stale(status, now, QUICK, hours=1) + stale(status, now, WEEKLY, hours=12)
    out = [("순간 자료", bool(late), " / ".join(late) or "모든 원천이 제때 들어옴")]
    miss = sorted({s.name for s in QUICK if not s.may_be_empty and s.born < str(day)} - got) if day >= FIRST_DAY else []
    out.append(("하루 묶음", bool(miss), f"{day} {'빠짐 ' + ', '.join(miss) if miss else '모두 묶임'}"))
    out.append(("전력수요", hours(seen.get("collect.yml")) > 2, "마지막 성공이 두 시간 안인지"))
    slow = [w for w, h in DAILY.items() if hours(seen.get(w)) > h]
    out.append(("부동산 · 동네 · 인허가", bool(slow), "오래 성공 못 함 " + ", ".join(slow) if slow else "모두 제때 성공"))
    out.append(("STORE_TOKEN", bool(ends and ends - now < timedelta(days=30)), f"끝나는 날 {ends:%Y-%m-%d}" if ends else "만료 없음"))
    return out


def now_values(folder, now):
    """공개 now 브랜치의 지금 값이 새것인가. (이름, 문제인지, 까닭)"""
    def read(path):
        try:
            return json.loads((Path(folder) / path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    seoul, ev = read("seoul.json"), read("ev/state.json")
    times = [("서울 혼잡도", 2, max((p[4] for p in seoul["곳"]), default=None) if seoul else None), ("충전기", 2, ev and ev["때"]), ("충전기 전체 목록", 12, ev and ev["전체"])]
    times += [(n, 3, (read(f) or {}).get("때")) for n, f in (("주차장", "parking.json"), ("도서관", "library.json"), ("민원실", "office.json"), ("출국장", "airport.json"), ("자전거", "bike.json"), ("미세먼지", "air.json"))]
    age = lambda t: (now - (d if (d := datetime.fromisoformat(t)).tzinfo else d.replace(tzinfo=KST))).total_seconds() / 3600 if t else float("inf")  # noqa: E731
    bad = [n for n, limit, t in times if age(t) > limit]
    for n, f, k in (("주차장", "parking.json", 7), ("도서관", "library.json", 5)):  # 끊기면 어림한 값을 내므로 때만 보면 멀쩡해 보인다
        spots = (read(f) or {}).get("곳", [])
        if n not in bad and (rough := sum(len(r) > k for r in spots)) * 2 > len(spots):
            bad.append(f"{n}(값이 안 와 {len(spots):,}곳 가운데 {rough:,}곳을 어림)")
    return "지금 값", bool(bad), "늦음 " + ", ".join(bad) if bad else "서울 혼잡도, 충전기, 주차장, 도서관, 민원실, 출국장, 자전거, 미세먼지 모두 새것"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--live", default="live")
    p.add_argument("--now", default="now", help="공개 now 브랜치에 낸 폴더")
    a = p.parse_args(argv)
    repo, store, token = os.environ["GITHUB_REPOSITORY"], os.environ["STORE"], os.environ["STORE_TOKEN"]
    now = datetime.now(KST)
    day = now.date() - timedelta(days=1)
    status = json.loads((Path(a.live) / "status.json").read_text(encoding="utf-8"))
    seen = {w: last_success(repo, w) for w in ["collect.yml", *DAILY]}
    seen["money.yml"] = money_success(repo)
    ends = expiry(gh("api", "-i", f"repos/{store}", token=token))
    for name, bad, why in [*judge(status, seen, ends, day, bundled(day, store, token), now), now_values(a.now, now)]:
        print(f"점검 {name}: {'문제' if bad else '정상'} · {why}")


if __name__ == "__main__":
    main()
