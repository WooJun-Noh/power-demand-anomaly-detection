"""업데이트 기록을 만든다. main에 PR이 합쳐질 때마다 .github/workflows/updates.yml이 돌려 updates 브랜치에 올린다. 손으로 적는 것은 없다.

    python site/updates.py out     # GITHUB_TOKEN이 있으면 쓴다. 커밋마다의 파일을 보므로 저장소를 처음부터 받아 두어야 한다

글은 PR의 제목 그대로다. 제목을 고치면 다음에 돌 때 기록도 바뀐다. 누구나 보는 화면(site/updates.html)에 나가므로 PR 제목은 쉬운 말로 짓고, 밝히지 않을 것은 적지 않는다.
내는 것: updates.json(화면이 읽음, 최근 30일), README.md(깃허브에서 보는 같은 기록), 2026-12.md처럼 달마다의 전체 기록.
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

REPO = os.environ.get("GITHUB_REPOSITORY", "WooJun-Noh/power-demand-anomaly-detection")
KST, DAYS = timezone(timedelta(hours=9)), 30
KINDS = ["달라진 것", "고친 것", "뒤에서 한 것"]
# 이 파일이 하나도 바뀌지 않았으면 쓰는 사람에게는 보이지 않는 일이다
SEEN = re.compile(r"(index\.html|site/|analyst/|part\d_\w+/|app/|asked/|cafe/|facts/|figures/|places/|oil/)(?!.*\.md$)(?!updates\.py$)")
BACK = re.compile(r"(기록|적기|적는다|결과)$|시험\(|^(수집|facts|README|bell-try)\b|포털(이|에) |요청 (주소|간격|한도)|로그|실행 기계|시험을 한꺼번에|수집 실패|시간 초과|원천 플러그인|받기 실패|0건이면|다시 시도|세 번 시도")
FIX = re.compile(r"고치|고침|고친 |고친다|바로잡|다듬|던 것")
MARK = re.compile(r"([\\`*_<>~|\[\]])")  # 마크다운에서 뜻이 있는 글자


def kind(title, files):
    """0 달라진 것, 1 고친 것, 2 뒤에서 한 것(자료 수집과 시험, 재 보고 버린 방법의 기록)."""
    if BACK.search(title) or not any(SEEN.match(f) for f in files):
        return 2
    return 1 if FIX.search(title) else 0


def build(pulls, files):
    """pulls: 깃허브가 준 PR, files: 커밋마다 바뀐 파일. 날마다 새것부터 묶는다."""
    days = defaultdict(list)
    for p in sorted((p for p in pulls if p["merged_at"]), key=lambda p: p["merged_at"], reverse=True):
        at = datetime.fromisoformat(p["merged_at"].replace("Z", "+00:00")).astimezone(KST)
        title = " ".join(p["title"].split()).replace(" · ", ", ")
        days[at.date().isoformat()].append([p["number"], title, kind(p["title"].strip(), files.get(p["merge_commit_sha"], ["site/"])), at.strftime("%H:%M")])
    return {"마지막": next((f"{d} {v[0][3]}" for d, v in days.items()), ""), "수": sum(map(len, days.values())), "날": dict(days)}


def recent(book, today):
    """화면이 읽는 것. 기록이 늘어도 커지지 않게 최근 30일만 담는다."""
    first = min(book["날"], default=today.isoformat())
    since = max(first, (today - timedelta(days=DAYS - 1)).isoformat())
    return book | {"처음": first, "날": {d: v for d, v in book["날"].items() if d >= since}}


def plain(title):
    return MARK.sub(r"\\\1", title)


def listed(days):
    out = []
    for d, items in days.items():
        t = date.fromisoformat(d)
        out.append(f"\n## {t.year}년 {t.month}월 {t.day}일 {'월화수목금토일'[t.weekday()]}요일, {len(items)}번\n")
        for k, name in enumerate(KINDS):
            some = [i for i in items if i[2] == k]
            if some:
                out += [f"**{name}**\n", *(f"- {plain(title)} ([#{n}](https://github.com/{REPO}/pull/{n}))" for n, title, _, _ in some), ""]
    return "\n".join(out) + "\n"


def write(book, out, today):
    out.mkdir(parents=True, exist_ok=True)
    short = recent(book, today)
    (out / "updates.json").write_text(json.dumps(short, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    months = Counter()
    for d, items in book["날"].items():
        months[d[:7]] += len(items)
    for m in months:
        (out / f"{m}.md").write_text(f"# {int(m[:4])}년 {int(m[5:])}월 업데이트 {months[m]}번\n{listed({d: v for d, v in book['날'].items() if d[:7] == m})}", encoding="utf-8")
    links = ", ".join(f"[{int(m[:4])}년 {int(m[5:])}월 {n}번]({m}.md)" for m, n in months.items())
    (out / "README.md").write_text(f"""# 업데이트 기록

[Siriusnaut](https://www.siriusnaut.com/)에서 달라진 것을 날마다 모읍니다. 지금까지 {book['수']}번 업데이트했고, 마지막은 {book['마지막']}입니다. 변경이 합쳐질 때마다 저절로 쌓입니다.

달마다 보기: {links}

아래는 최근 {DAYS}일입니다. 사이트에서는 [업데이트 기록](https://www.siriusnaut.com/site/updates.html)에서 볼 수 있습니다.
{listed(short['날'])}""", encoding="utf-8")


def fetch(page):
    head = {"Accept": "application/vnd.github+json"} | ({"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"} if os.environ.get("GITHUB_TOKEN") else {})
    with urllib.request.urlopen(urllib.request.Request(f"https://api.github.com/repos/{REPO}/pulls?state=closed&base=main&per_page=100&page={page}", headers=head), timeout=60) as r:
        return json.load(r)


def pulls():
    got, page = {}, 1
    while some := fetch(page):
        got |= {p["number"]: p for p in some}
        page += 1
    return list(got.values())


def commits():
    """커밋마다 바뀐 파일과, 맨 위 커밋이 들여온 PR 번호."""
    log = subprocess.run(["git", "-c", "core.quotepath=off", "log", "--name-only", "--no-renames", "--format=%x00%H%x01%s"], capture_output=True, check=True, text=True, encoding="utf-8").stdout.split("\0")[1:]
    parts = [(*block.split("\n", 1)[0].split("\x01"), block.split("\n")[1:]) for block in log]
    last = re.search(r"\(#(\d+)\)$", parts[0][1])
    return {sha: [f for f in names if f] for sha, _, names in parts}, int(last[1]) if last else None


if __name__ == "__main__":
    files, last = commits()
    for _ in range(6):  # 막 합쳐진 PR은 목록에 조금 늦게 뜬다
        got = pulls()
        if last is None or any(p["number"] == last and p["merged_at"] for p in got):
            break
        time.sleep(10)
    now = datetime.now(KST)
    book = build(got, files)
    if not book["수"]:
        sys.exit("합쳐진 PR을 하나도 받지 못했습니다. 있던 기록을 지우지 않고 그만둡니다.")
    write(book, Path(sys.argv[1]), now.date())
    print(f"{book['수']}번, {len(book['날'])}일")
