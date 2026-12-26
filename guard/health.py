"""수집 장치 밖(Healthchecks.io)에 살아 있다는 신호를 보낸다. 신호가 끊기거나 「문제」를 보내면 그쪽에서 메일이 간다.

    python -m guard.health --live live

이 코드가 아예 돌지 않아도 알림이 가는 것이 요점이다. 신호에는 자료를 싣지 않고 멈춘 것의 이름만 적는다.
"""

import argparse
import json
import os
import re
import subprocess
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from snapshots.run import stale
from snapshots.sources import SOURCES

API = "https://healthchecks.io/api/v3/checks/"
HOUR = 3600
# 이름: (제목, 이만큼 신호가 없으면 늦은 것, 더 기다려 주는 시간)
CHECKS = {
    "snapshots": ("순간 자료 수집", 1 * HOUR, 1 * HOUR),
    "collect": ("전력수요 수집", 2 * HOUR, 1 * HOUR),
    "copy": ("순간 자료 사본", 6 * HOUR, 3 * HOUR),
    "keys": ("열쇠 만료일", 24 * HOUR, 12 * HOUR),
    "daily": ("부동산 · 동네 · 인허가 수집", 24 * HOUR, 12 * HOUR),
}
# 워크플로 파일: 마지막 성공이 이보다 오래되면 문제
DAILY = {"money.yml": 48, "places.yml": 48, "licenses.yml": 36}


def call(url, body=None, key=None):
    data = None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(url, data, {"X-Api-Key": key} if key else {})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode()


def last_success(gh, repo, workflow):
    runs = json.loads(gh("api", f"repos/{repo}/actions/workflows/{workflow}/runs?status=success&per_page=1"))["workflow_runs"]
    return datetime.fromisoformat(runs[0]["updated_at"].replace("Z", "+00:00")) if runs else None


def expiry(head):
    """GitHub 응답 머리말에서 열쇠의 끝나는 날. 없으면(만료 없음) None."""
    m = re.search(r"(?im)^github-authentication-token-expiration:\s*(\d{4}-\d\d-\d\d)", head)
    return datetime.fromisoformat(m[1]).replace(tzinfo=timezone.utc) if m else None


def judge(status, copied, seen, ends, now):
    """{이름: 문제 글(없으면 "")}. seen은 {워크플로: 마지막 성공}."""
    hours = lambda t: (now - t).total_seconds() / 3600 if t else float("inf")
    quick, weekly = [s for s in SOURCES if s.gap <= 1440], [s for s in SOURCES if s.gap > 1440]
    out = {"snapshots": "\n".join(stale(status, now, quick, hours=1) + stale(status, now, weekly, hours=12)),
           "collect": "" if hours(seen.get("collect.yml")) <= 2 else "전력수요 수집이 두 시간 넘게 성공하지 못함"}
    if copied is not None:  # 사본 열쇠를 아직 안 넣었으면 묻지 않는다
        out["copy"] = "" if copied else "사본 만들기 실패"
    late = [w for w, h in DAILY.items() if hours(seen.get(w)) > h]
    out["daily"] = "오래 성공하지 못함: " + ", ".join(late) if late else ""
    out["keys"] = f"STORE_TOKEN이 {ends:%Y-%m-%d}에 끝남 — 새로 만들어 넣어야 함" if ends and ends - now < timedelta(days=30) else ""
    return out


def send(problems, key, call=call):
    for name, problem in problems.items():
        title, timeout, grace = CHECKS[name]
        c = json.loads(call(API, {"name": title, "slug": name, "timeout": timeout, "grace": grace, "channels": "*", "unique": ["slug"]}, key))
        call(c["ping_url"] + ("/fail" if problem else ""), problem.encode())


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--live", default="live")
    p.add_argument("--copy", default="", help="사본 단계의 결과(success · failure)")
    a = p.parse_args(argv)
    repo = os.environ["GITHUB_REPOSITORY"]
    head = subprocess.run(["gh", "api", "-i", f"repos/{os.environ['STORE']}"], check=True, capture_output=True, text=True,
                          env={**os.environ, "GH_TOKEN": os.environ["STORE_TOKEN"]}).stdout
    ends = expiry(head)
    print(f"STORE_TOKEN 끝나는 날: {ends:%Y-%m-%d}" if ends else "STORE_TOKEN 끝나는 날: 없음")
    status = json.loads((Path(a.live) / "status.json").read_text(encoding="utf-8"))
    seen = {w: last_success(gh, repo, w) for w in ["collect.yml", *DAILY]}
    copied = a.copy == "success" if os.environ.get("HF_TOKEN") else None
    problems = judge(status, copied, seen, ends, datetime.now(timezone.utc))
    print("상태:", " · ".join(f"{CHECKS[n][0]} {'문제' if x else '정상'}" for n, x in problems.items()))
    key = os.environ.get("HC_API_KEY", "").strip()
    if key:
        send(problems, key)
    else:
        print("::notice::HC_API_KEY가 없어 신호를 보내지 않음")


if __name__ == "__main__":
    main()
