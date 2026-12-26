"""다시 받을 수 없는 자료의 사본을 GitHub 밖(Hugging Face의 비공개 자료 저장소)에 둔다.

    python -m guard.copy --live live --power data.tar.gz   # snapshots.yml이 부른다. 세 시간에 한 번만 일한다
    python -m guard.copy --restore 2026-12-26 --into out   # 사본에서 하루치를 되살린다

days/<달>/<원천>_<날짜>.jsonl.gz  릴리스에 올라간 하루 묶음 그대로
recent/<때>.tar                   아직 묶이지 않은 오늘 회차. 하루 묶음이 모두 옮겨지면 지운다
power/raw.tar.gz                  전력 원자료(data 브랜치의 raw/). 하루 한 번 새로 씀
"""

import argparse
import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
NAME = "business-data-copy"
EVERY = timedelta(hours=3)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Store:
    """사본 저장소. 비공개가 아니면 아무것도 올리지 않는다."""

    def __init__(self, api, create=True):
        self.api = api
        self.repo = f"{api.whoami()['name']}/{NAME}"
        if create:
            api.create_repo(self.repo, repo_type="dataset", private=True, exist_ok=True)
        if api.repo_info(self.repo, repo_type="dataset").private is not True:
            raise RuntimeError("사본 저장소가 비공개가 아님 — 올리지 않음")

    def files(self):
        return self.api.list_repo_files(self.repo, repo_type="dataset")

    def get(self, name, folder):
        return Path(self.api.hf_hub_download(self.repo, name, repo_type="dataset", local_dir=folder, force_download=True))

    def put(self, pairs, message, delete=()):
        """올린 다음 도로 내려받아 같은지 본다. 지우기는 모두 같을 때만 따로 한다."""
        from huggingface_hub import CommitOperationAdd, CommitOperationDelete
        for i in range(0, len(pairs), 50):
            self.api.create_commit(self.repo, [CommitOperationAdd(n, str(p)) for n, p in pairs[i:i + 50]],
                                   commit_message=message, repo_type="dataset")
        with tempfile.TemporaryDirectory() as back:
            for n, p in pairs:
                if digest(self.get(n, back)) != digest(p):
                    raise RuntimeError(f"{n}: 사본이 원본과 다름")
        if delete:
            self.api.create_commit(self.repo, [CommitOperationDelete(n) for n in delete],
                                   commit_message="하루 묶음으로 옮겨진 회차 지움", repo_type="dataset")


def assets(gh):
    """릴리스에 있는 하루 묶음. [(태그, 파일 이름)]"""
    tags = [r["tagName"] for r in json.loads(gh("release", "list", "--limit", "500", "--json", "tagName"))]
    out = []
    for tag in sorted(t for t in tags if t.startswith("snapshots-")):
        out += [(tag, a["name"]) for a in json.loads(gh("release", "view", tag, "--json", "assets"))["assets"]]
    return out


def rounds(live):
    """[(때 "20261226-170800", 파일)] 오늘 회차."""
    return sorted((f"{f.parent.name.replace('-', '')}-{f.name[:6]}", f) for f in (Path(live) / "live").glob("*/*/*.jsonl.gz"))


def copy(store, live, power, gh, now=None):
    now = now or datetime.now(KST)
    have = store.files()
    recent = sorted(n for n in have if n.startswith("recent/"))
    since = Path(recent[-1]).stem if recent else ""
    days = {Path(n).name for n in have if n.startswith("days/")}
    new_days = [(t, n) for t, n in assets(gh) if n not in days]
    if since and not new_days and now - datetime.strptime(since, "%Y%m%d-%H%M%S").replace(tzinfo=KST) < EVERY:
        return "아직 때가 아님"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        pairs = []
        for tag, name in new_days:
            gh("release", "download", tag, "--pattern", name, "--dir", str(tmp))
            pairs.append((f"days/{tag[-7:]}/{name}", tmp / name))
        fresh = [(s, f) for s, f in rounds(live) if s > since]
        if fresh:
            tar = tmp / f"{fresh[-1][0]}.tar"
            with tarfile.open(tar, "w") as t:
                for _, f in fresh:
                    t.add(f, f.relative_to(live).as_posix())
            pairs.append((f"recent/{tar.name}", tar))
        if power and Path(power).exists():
            pairs.append(("power/raw.tar.gz", Path(power)))
        # 아직 묶이지 않은 가장 이른 날보다 앞선 회차 꾸러미만 지운다. 꾸러미는 마지막 회차의 때를 이름으로 쓴다
        waiting = min((s[:8] for s, _ in rounds(live)), default=f"{now:%Y%m%d}")
        old = [n for n in recent if Path(n).stem[:8] < waiting]
        if pairs:
            store.put(pairs, f"사본 {now:%Y-%m-%d %H:%M}", old)
    return f"하루 묶음 {len(new_days)} · 회차 {len(fresh)} · 지운 꾸러미 {len(old) if pairs else 0}"


def restore(store, day, into):
    """사본만으로 하루치를 되살린다. 묶음이 없는 날은 회차 꾸러미에서 꺼낸다."""
    into = Path(into)
    names = [n for n in store.files() if n.startswith("days/") and n.endswith(f"_{day}.jsonl.gz")]
    got = [store.get(n, into) for n in names]
    if not got:
        for n in (n for n in store.files() if n.startswith("recent/")):
            with tarfile.open(fileobj=io.BytesIO(store.get(n, into).read_bytes())) as t:
                for m in t.getmembers():
                    if f"/{day}/" in m.name:
                        t.extract(m, into, filter="data")
                        got.append(into / m.name)
    return got


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--live", default="live")
    p.add_argument("--power")
    p.add_argument("--restore")
    p.add_argument("--into", default="restored")
    a = p.parse_args(argv)
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        print("::notice::HF_TOKEN이 없어 사본을 만들지 않음")
        return
    from huggingface_hub import HfApi
    store = Store(HfApi(token=token), create=not a.restore)
    if not a.restore:
        print("사본:", copy(store, a.live, a.power, gh))
        return
    got = restore(store, a.restore, a.into)
    if not got:
        raise SystemExit(f"{a.restore}: 사본에 없음")
    same = 0
    with tempfile.TemporaryDirectory() as tmp:  # 원본(릴리스)이 있으면 견준다
        for f in (f for f in got if f.name.endswith(f"_{a.restore}.jsonl.gz")):
            gh("release", "download", f"snapshots-{a.restore[:7]}", "--pattern", f.name, "--dir", tmp)
            if digest(Path(tmp) / f.name) != digest(f):
                raise SystemExit(f"{f.name}: 원본과 다름")
            same += 1
    print(f"{a.restore}: 되살린 파일 {len(got)} · 원본과 같음 {same}")


if __name__ == "__main__":
    main()
