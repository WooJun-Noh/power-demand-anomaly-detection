"""쌓이고 있는지, 노트북 백업이 되었는지를 한 줄씩 기록에 찍는다. 매일 아침 점검이 이 줄을 읽는다.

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
MARK = "백업 "  # 노트북이 비공개 저장소의 커밋에 남기는 글의 머리


def gh(*args, token=None):
    env = {**os.environ, "GH_TOKEN": token} if token else None
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True, env=env).stdout


def last_success(repo, workflow):
    runs = json.loads(gh("api", f"repos/{repo}/actions/workflows/{workflow}/runs?status=success&per_page=1"))["workflow_runs"]
    return datetime.fromisoformat(runs[0]["updated_at"].replace("Z", "+00:00")) if runs else None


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


def laptop(comments):
    """노트북이 남긴 마지막 성공 표시. {"at": 끝난 때, "through": 빠짐없이 받은 마지막 날}"""
    marks = []
    for c in comments:
        if c["body"].startswith(MARK):
            try:
                m = json.loads(c["body"][len(MARK):])
                marks.append({"at": datetime.fromisoformat(m["at"]), "through": date.fromisoformat(m["through"])})
            except (ValueError, KeyError, TypeError):
                continue
    return max(marks, key=lambda m: m["at"], default=None)


def comments(repo, token):
    out = []
    for page in range(1, 100):
        got = json.loads(gh("api", f"repos/{repo}/comments?per_page=100&page={page}", token=token))
        out += got
        if len(got) < 100:
            break
    return out


def judge(status, seen, ends, day, got, mark, now):
    """[(이름, 문제인지, 까닭)]. seen은 {워크플로: 마지막 성공}, got은 day에 묶인 원천, mark는 노트북의 마지막 표시."""
    hours = lambda t: (now - t).total_seconds() / 3600 if t else float("inf")
    late = stale(status, now, QUICK, hours=1) + stale(status, now, WEEKLY, hours=12)
    out = [("순간 자료", bool(late), " / ".join(late) or "모든 원천이 제때 들어옴")]
    miss = sorted({s.name for s in QUICK} - got) if day >= FIRST_DAY else []
    out.append(("하루 묶음", bool(miss), f"{day} {'빠짐 ' + ', '.join(miss) if miss else '모두 묶임'}"))
    if mark:
        old = now - mark["at"] > timedelta(days=3) or day - mark["through"] > timedelta(days=3)
        out.append(("노트북 백업", old, f"마지막 {mark['at'].astimezone(KST):%Y-%m-%d %H:%M} · {mark['through']}까지"))
    else:
        out.append(("노트북 백업", False, "표시가 온 적 없어 보지 않음"))
    out.append(("전력수요", hours(seen.get("collect.yml")) > 2, "마지막 성공이 두 시간 안인지"))
    slow = [w for w, h in DAILY.items() if hours(seen.get(w)) > h]
    out.append(("부동산 · 동네 · 인허가", bool(slow), "오래 성공 못 함 " + ", ".join(slow) if slow else "모두 제때 성공"))
    out.append(("STORE_TOKEN", bool(ends and ends - now < timedelta(days=30)), f"끝나는 날 {ends:%Y-%m-%d}" if ends else "만료 없음"))
    return out


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--live", default="live")
    a = p.parse_args(argv)
    repo, store, token = os.environ["GITHUB_REPOSITORY"], os.environ["STORE"], os.environ["STORE_TOKEN"]
    now = datetime.now(KST)
    day = now.date() - timedelta(days=1)
    status = json.loads((Path(a.live) / "status.json").read_text(encoding="utf-8"))
    seen = {w: last_success(repo, w) for w in ["collect.yml", *DAILY]}
    ends = expiry(gh("api", "-i", f"repos/{store}", token=token))
    for name, bad, why in judge(status, seen, ends, day, bundled(day, store, token), laptop(comments(store, token)), now):
        print(f"점검 {name}: {'문제' if bad else '정상'} · {why}")


if __name__ == "__main__":
    main()
