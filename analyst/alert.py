"""자동 알림: 수집이 멈추거나 예측이 크게 빗나가면 GitHub 이슈를 열고, 나아지면 닫는다.

    python -m analyst.alert --collected data            # 지금 걸린 것만 출력
    python -m analyst.alert --collected data --github   # 이슈까지(워크플로에서, gh와 GH_TOKEN 필요)

이슈를 저장소 주인에게 맡기므로 GitHub가 메일로 알린다. 같은 문제는 이슈 하나로만 알린다.
수집 실행 자체가 돌지 않으면 이 알림도 돌지 않는다.
"""

import argparse
import json
import os
import subprocess
from pathlib import Path

import pandas as pd

from . import store
from .dashboard import sources
from .sources.base import now_kst

LABEL = "자동 알림"
DEMAND_HOURS = 4      # 수요의 마지막 시간 값이 이보다 오래되면
FORECAST_BY = 3       # 이 시각까지 그날 예측이 없으면
BIG_ERROR = 7.0       # 하루 오차율(%). 2024~2025년 731일을 되짚으면 8일이 넘는다
DAILY = {"kma_asos": "날씨(ASOS)", "kpx_smp": "전력가격(SMP)", "kpx_gen": "발전원별 발전량"}
DAILY_DAYS = 3        # 매일 받는 원천이 이만큼 뒤처지면. 태양광은 원래 7주쯤 늦어 보지 않는다


def check(root, now):
    """걸린 문제 {제목: 설명}. now는 한국 시각(시간대 없음)."""
    out = {}
    last = store.load_demand(root).last_valid_index()
    if last is None or now - last > pd.Timedelta(hours=DEMAND_HOURS):
        when = "없습니다" if last is None else f"{last:%Y-%m-%d %H}시입니다"
        out["전력수요 수집이 멈춤"] = f"마지막으로 받은 시간 값이 {when}. 그날이 지나면 다시 받을 수 없습니다."
    forecast = Path(root) / "forecast"
    if now.hour >= FORECAST_BY and not (forecast / f"{now:%Y-%m-%d}.csv").exists():
        out["오늘 수요 예측이 없음"] = f"{now:%Y-%m-%d} 예측 파일이 {now:%H:%M}까지 만들어지지 않았습니다."
    if (forecast / "scores.csv").exists():
        s = pd.read_csv(forecast / "scores.csv").iloc[-1]
        recent = now.normalize() - pd.Timestamp(s["날짜"]) <= pd.Timedelta(days=1)
        if recent and s["모델 오차율(%)"] >= BIG_ERROR:
            out["수요 예측이 크게 빗나감"] = f"{s['날짜']} 예측의 평균 오차가 {s['모델 오차율(%)']:.1f}%({s['모델']:,.0f}MW)입니다."
    newest = sources(root)
    for name, label in DAILY.items():
        late = now.normalize() - pd.Timestamp(newest[name]) if name in newest else None
        if late is None or late > pd.Timedelta(days=DAILY_DAYS):
            out[f"{label} 수집이 멈춤"] = "받은 자료가 없습니다." if late is None else f"마지막 자료가 {newest[name]}입니다."
    return out


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def sync(problems, repo, owner, gh=gh):
    """새 문제는 이슈로 열고, 사라진 문제의 이슈는 닫는다. 한 일을 줄마다 돌려준다."""
    found = json.loads(gh("issue", "list", "-R", repo, "--label", LABEL, "--state", "open", "--json", "number,title"))
    opened = {i["title"]: str(i["number"]) for i in found}
    done = []
    new = [t for t in problems if t not in opened]
    if new:
        gh("label", "create", LABEL, "-R", repo, "--force", "--color", "D93F0B")
    page = f"https://{owner.lower()}.github.io/{repo.split('/')[1]}/site/dashboard.html"
    for title in new:
        body = f"{problems[title]}\n\n[대시보드]({page}) · 나아지면 이 이슈는 저절로 닫힙니다."
        gh("issue", "create", "-R", repo, "--title", title, "--body", body, "--label", LABEL, "--assignee", owner)
        done.append(f"알림: {title}")
    for title, number in opened.items():
        if title not in problems:
            gh("issue", "close", number, "-R", repo, "--comment", "문제가 사라져 닫습니다.")
            done.append(f"닫음: {title}")
    return done


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--collected", type=Path, required=True)
    p.add_argument("--github", action="store_true", help="이슈를 열고 닫음")
    a = p.parse_args(argv)
    problems = check(a.collected, pd.Timestamp(now_kst()).tz_localize(None))
    print("\n".join(f"{t}: {d}" for t, d in problems.items()) or "문제 없음")
    if a.github:
        print("\n".join(sync(problems, os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_REPOSITORY_OWNER"])))


if __name__ == "__main__":
    main()
