"""GitHub 예약이 빠진 수집을 깨운다. 12분마다 도는 snapshots.yml이 부른다.

    python -m guard.wake

예약만 건 수집은 하루 종일 한 번도 안 도는 날이 있다(2026-12-26). 마지막으로 시작한 지 정한 시간이 지났으면 시작시킨다.
수집 워크플로에 workflow_run을 거는 대신 여기서 시작시키는 까닭: 할 일이 없어 바로 끝난 실행까지 「성공」으로 남으면
health.py가 마지막 성공을 알아볼 수 없다.
"""

import json
import os
from datetime import datetime, timedelta, timezone

from .health import gh

# 워크플로 파일: 마지막 시작 뒤 이만큼(시간) 지나면 깨운다. 하루 한도는 자정에 새로 시작하므로 하루 서너 번이면 다 쓴다
EVERY = {"licenses.yml": 6, "places.yml": 8, "daily.yml": 4, "doors.yml": 24 * 8, "visit.yml": 24 * 8}


def due(runs, hours, now):
    """runs는 최근 것부터. 도는 중이거나 기다리는 실행이 있으면 깨우지 않는다."""
    if any(r["status"] != "completed" for r in runs):
        return False
    if runs and runs[0]["conclusion"] == "failure":  # 포털에 안 닿는 기계에 걸린 때가 많아 새 기계로 일찍 다시 한다. 이레에 한 번 하는 것은 하루 한도를 넘기지 않게 여덟 시간 뒤에
        hours = max(1, hours // 24)
    return not runs or now - datetime.fromisoformat(runs[0]["created_at"].replace("Z", "+00:00")) >= timedelta(hours=hours)


def main():
    repo, now = os.environ["GITHUB_REPOSITORY"], datetime.now(timezone.utc)
    for name, hours in EVERY.items():
        path = f"repos/{repo}/actions/workflows/{name}"
        if due(json.loads(gh("api", f"{path}/runs?per_page=5"))["workflow_runs"], hours, now):
            gh("api", "-X", "POST", f"{path}/dispatches", "-f", "ref=main")
            print(f"깨움: {name}")


if __name__ == "__main__":
    main()
