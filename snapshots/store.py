"""저장 꼴 · 읽기 · 하루치 묶기.

한 회차 = 파일 하나: <root>/live/<원천>/<날짜>/<시각>.jsonl.gz
  첫 줄  {"meta": {source, fetched_at, provider, license, page, rows, errors, partial}}
  다음 줄부터 받은 행 그대로
gzip 파일은 이어 붙여도 읽히므로, 지난 날은 회차 파일을 이어 붙여 하루 파일 하나로 만들어 릴리스에 올린다.
"""

import gzip
import json
from pathlib import Path


def write(root, src, now, rows, errors=()):
    d = Path(root) / "live" / src.name / f"{now:%Y-%m-%d}"
    d.mkdir(parents=True, exist_ok=True)
    meta = {"source": src.name, "fetched_at": now.isoformat(timespec="seconds"), "provider": src.provider,
            "license": src.license, "page": src.page, "rows": len(rows), "errors": list(errors)[:20]}
    lines = [json.dumps({"meta": meta}, ensure_ascii=False)]
    lines += [json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows]
    path = d / f"{now:%H%M%S}.jsonl.gz"
    path.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode(), 9, mtime=0))
    return path


def read(path):
    """(받은 때, 행) 을 차례로. 회차 파일과 하루 파일을 모두 읽는다. 줄 수가 첫 줄에 적힌 것과 다르면 멈춘다."""
    meta, left = None, 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            if left == 0:
                if set(rec) != {"meta"}:
                    raise ValueError(f"{path}: 회차 첫 줄이 아님")
                meta = rec["meta"]
                left = meta["rows"]
                continue
            left -= 1
            yield meta["fetched_at"], rec
    if left:
        raise ValueError(f"{path}: {left}줄 모자람")


def past_days(root, today):
    """오늘보다 앞선 (원천, 날짜, 폴더)."""
    return [(d.parent.name, d.name, d) for d in sorted((Path(root) / "live").glob("*/*")) if d.is_dir() and d.name < today]


def bundle(folder, out):
    """한 날의 회차 파일을 이어 붙이고, 다시 읽어 회차마다 줄 수가 맞는지 확인한다."""
    files = sorted(Path(folder).glob("*.jsonl.gz"))
    want = sum(1 for f in files for _ in read(f))
    Path(out).write_bytes(b"".join(f.read_bytes() for f in files))
    got = sum(1 for _ in read(out))
    if want != got:
        raise ValueError(f"{folder}: {want}줄이 {got}줄이 됨")
    return got
