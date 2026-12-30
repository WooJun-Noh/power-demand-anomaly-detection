"""지금 값을 받아 쌓는다. .github/workflows/snapshots.yml이 부른다.

    python -m snapshots.run collect --root live      # 받을 때가 된 원천을 받음
    python -m snapshots.run archive --root live      # 지난 날을 릴리스에 올리고 회차 파일을 지움(gh 필요)
    python -m snapshots.run alert --root live        # 오래 멈춘 원천을 이슈로 알림(gh 필요)
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import store
from .sources import SOURCES, NotApproved, reached

KST = timezone(timedelta(hours=9))


def collect(root, env, now=None, sources=SOURCES):
    """status.json에 원천마다 마지막 성공 · 마지막 문제를 남긴다. 한 원천이 실패해도 나머지는 받는다."""
    path = Path(root) / "status.json"
    status = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for src in sources:
        t = now or datetime.now(KST)
        st = status.setdefault(src.name, {})
        st["title"] = src.title
        last = st.get("last_ok")
        if last and t - datetime.fromisoformat(last) < timedelta(minutes=src.gap) and not (src.eager and st.get("problem")):
            continue
        # 매주 받는 큰 목록이 실패했을 때 12분마다 다시 받다 하루 요청 한도를 다 쓰지 않게 6시간 쉰다
        if src.gap > 1440 and st.get("problem_at") and t - datetime.fromisoformat(st["problem_at"]) < timedelta(hours=6):
            continue
        key = (env.get(src.key) or "").strip()
        if not key and not src.key_optional:
            st["problem"] = "인증키 없음"
            continue
        try:
            rows, errors = src.fetch(key, st.setdefault("memo", {})) if src.eager else src.fetch(key)
            if not rows and (errors or not src.may_be_empty):
                raise RuntimeError(errors[0] if errors else "0줄")
        except NotApproved as err:
            st["problem"] = str(err)
            print(f"{src.name}: {err}")
            continue
        except Exception as err:  # 응답 모양이 달라진 것까지 포함해 다음 원천으로 넘어간다
            st["problem"] = f"{type(err).__name__}: {err}"[:200]
            st["problem_at"] = t.isoformat(timespec="seconds")
            print(f"::warning::{src.name}: {st['problem']}")
            continue
        if rows:
            st["last_rows"] = t.isoformat(timespec="seconds")
        else:
            st.update(last_ok=t.isoformat(timespec="seconds"), rows=0, bytes=0, problem="")
            print(f"{src.name}: 0줄(닫힌 시간)")
            continue
        file = store.write(root, src, t, rows, errors)
        st.update(last_ok=t.isoformat(timespec="seconds"), rows=len(rows), bytes=file.stat().st_size,
                  problem=f"일부 실패 {len(errors)}건: {errors[0]}"[:200] if errors else "")
        print(f"{src.name}: {len(rows)}줄 · {file.stat().st_size:,}B{' · ' + st['problem'] if errors else ''}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(status, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return status


def stale(status, now, sources=SOURCES, hours=6):
    """받아 오던 원천 가운데 받을 때를 6시간 넘게 지난 것. 한 번도 못 받은 원천(활용신청 전)은 보지 않는다."""
    out = []
    for s in sources:
        st = status.get(s.name, {})
        if st.get("last_ok") and now - datetime.fromisoformat(st["last_ok"]) > timedelta(minutes=s.gap, hours=hours):
            out.append(f"- {s.title}: 마지막 {st['last_ok'][:16]} · {st.get('problem') or '까닭 모름'}")
        elif s.may_be_empty and st.get("last_rows") and now - datetime.fromisoformat(st["last_rows"]) > timedelta(days=8):
            # 가장 긴 연휴보다 오래 0줄이면 닫힌 것이 아니라 주소나 응답이 바뀐 것
            out.append(f"- {s.title}: {st['last_rows'][:10]} 뒤로 줄곧 0줄")
    return out


ISSUE = "순간 자료 수집이 멈춤"


def alert(root, gh=None, now=None, sources=SOURCES):
    """멈춘 원천이 있으면 이슈를 하나만 열고, 모두 나아지면 닫는다."""
    gh = gh or globals()["gh"]
    lines = stale(json.loads((Path(root) / "status.json").read_text(encoding="utf-8")), now or datetime.now(KST), sources)
    found = [i["number"] for i in json.loads(gh("issue", "list", "--state", "open", "--limit", "200", "--json", "number,title"))
             if i["title"] == ISSUE]
    if lines and not found:
        gh("issue", "create", "--title", ISSUE, "--assignee", os.environ.get("GITHUB_REPOSITORY_OWNER", ""),
           "--body", "멈춘 동안의 값은 다시 받을 수 없습니다.\n\n" + "\n".join(lines))
    if found and not lines:
        gh("issue", "close", str(found[0]), "--comment", "다시 받고 있습니다.")
    return lines


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def archive(root, today=None, gh=gh):
    """하루 파일을 릴리스 snapshots-YYYY-MM에 올리고, 내려받아 같은지 본 다음에만 회차 파일을 지운다."""
    today = today or f"{datetime.now(KST):%Y-%m-%d}"
    done = 0
    for name, day, folder in store.past_days(root, today):
        tag, asset = f"snapshots-{day[:7]}", f"{name}_{day}.jsonl.gz"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / asset
            rows = store.bundle(folder, out)
            try:
                gh("release", "view", tag)
            except subprocess.CalledProcessError:
                gh("release", "create", tag, "--latest=false", "--title", f"순간 자료 {day[:7]}", "--notes",
                   "지난 값을 다시 받을 수 없는 공개 자료를 받은 그대로 하루씩 묶은 파일. 출처와 이용 조건은 회차마다 첫 줄(meta)에 있습니다.")
            # 같은 이름이 이미 있으면 올리다 만 것일 수 있어 덮는다. 원본 회차 파일이 아직 있으므로 잃지 않는다
            gh("release", "upload", tag, str(out), "--clobber")
            back = Path(tmp) / "back"
            gh("release", "download", tag, "--pattern", asset, "--dir", str(back))
            digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
            if digest(back / asset) != digest(out):
                raise RuntimeError(f"{asset}: 올린 파일이 다름 — 회차 파일을 지우지 않음")
        shutil.rmtree(folder)
        print(f"{asset}: {rows}줄 올림")
        done += 1
    return done


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["collect", "archive", "alert"])
    p.add_argument("--root", default="live")
    a = p.parse_args(argv)
    if a.mode == "collect":
        collect(a.root, os.environ)
        if os.environ.get("GITHUB_OUTPUT") and not reached():  # 워크플로가 새 서버에서 다시 시작한다
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write("blocked=true\n")
    elif a.mode == "archive":
        archive(a.root)
    else:
        alert(a.root)


if __name__ == "__main__":
    main()
