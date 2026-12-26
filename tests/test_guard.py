"""guard/ — 가짜 저장소로 시험."""
import gzip
import json
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

try:
    from huggingface_hub import CommitOperationAdd
except ImportError:
    CommitOperationAdd = None

from guard import copy, health

KST = copy.KST


class Hub:
    """올린 파일을 사전에 두는 가짜 Hugging Face."""

    def __init__(self, private=True, broken=False):
        self.box, self.private, self.broken = {}, private, broken

    def whoami(self):
        return {"name": "me"}

    def create_repo(self, *a, **k):
        assert k["private"] is True

    def repo_info(self, *a, **k):
        return SimpleNamespace(private=self.private)

    def list_repo_files(self, *a, **k):
        return list(self.box)

    def create_commit(self, repo, ops, **k):
        for o in ops:
            if isinstance(o, CommitOperationAdd):
                self.box[o.path_in_repo] = Path(o.path_or_fileobj).read_bytes() + (b"x" if self.broken else b"")
            else:
                del self.box[o.path_in_repo]

    def hf_hub_download(self, repo, name, local_dir, **k):
        p = Path(local_dir) / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(self.box[name])
        return str(p)


def put(root, day, hms, src="bike"):
    f = Path(root) / "live" / src / day / f"{hms}.jsonl.gz"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(gzip.compress(f"{day}{hms}".encode()))


@unittest.skipUnless(CommitOperationAdd, "huggingface_hub 없음")
class Copy(unittest.TestCase):
    def setUp(self):
        self.live = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.live)
        self.release = {}

    def gh(self, *a):
        if a[:2] == ("release", "list"):
            return json.dumps([{"tagName": "snapshots-2026-12"}])
        if a[:2] == ("release", "view"):
            return json.dumps({"assets": [{"name": n} for n in self.release]})
        Path(a[6], a[4]).write_bytes(self.release[a[4]])

    def at(self, *t):
        return datetime(2026, 12, *t, tzinfo=KST)

    def test_day_moves_from_rounds_to_bundle_and_comes_back(self):
        hub = Hub()
        store = copy.Store(hub)
        put(self.live, "2026-12-26", "100000")
        copy.copy(store, self.live, None, self.gh, self.at(26, 10, 5))
        self.assertEqual(list(hub.box), ["recent/20261226-100000.tar"])
        put(self.live, "2026-12-26", "110000")
        self.assertEqual(copy.copy(store, self.live, None, self.gh, self.at(26, 11)), "아직 때가 아님")
        copy.copy(store, self.live, None, self.gh, self.at(26, 13, 1))
        with tempfile.TemporaryDirectory() as d:
            got = copy.restore(store, "2026-12-26", d)
            self.assertEqual(sorted(p.name for p in got), ["100000.jsonl.gz", "110000.jsonl.gz"])
        # 자정 뒤 묶이면 묶음이 옮겨지고 꾸러미는 지워진다
        shutil.rmtree(Path(self.live) / "live")
        self.release["bike_2026-12-26.jsonl.gz"] = b"day"
        put(self.live, "2026-12-27", "000500")
        copy.copy(store, self.live, None, self.gh, self.at(27, 0, 6))
        self.assertEqual(sorted(hub.box), ["days/2026-12/bike_2026-12-26.jsonl.gz", "recent/20261227-000500.tar"])

    def test_rounds_stay_while_a_day_is_not_bundled(self):
        hub = Hub()
        put(self.live, "2026-12-26", "230000")
        copy.copy(copy.Store(hub), self.live, None, self.gh, self.at(26, 23, 5))
        self.release["parking_2026-12-26.jsonl.gz"] = b"day"  # 한 원천만 묶임
        put(self.live, "2026-12-27", "000500")
        copy.copy(copy.Store(hub), self.live, None, self.gh, self.at(27, 0, 6))
        self.assertIn("recent/20261226-230000.tar", hub.box)

    def test_public_or_broken_copy_is_an_error(self):
        with self.assertRaises(RuntimeError):
            copy.Store(Hub(private=False))
        put(self.live, "2026-12-26", "100000")
        with self.assertRaises(RuntimeError):
            copy.copy(copy.Store(Hub(broken=True)), self.live, None, self.gh, self.at(26, 10, 5))


class Health(unittest.TestCase):
    now = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)

    def judge(self, ago=0, ends=None, **seen):
        fresh = {w: self.now for w in ["collect.yml", *health.DAILY]}
        status = {"bike": {"last_ok": (self.now - timedelta(hours=ago)).isoformat()}}
        return health.judge(status, True, {**fresh, **seen}, ends, self.now)

    def test_judge(self):
        self.assertFalse(any(self.judge().values()))
        self.assertTrue(self.judge(ago=3)["snapshots"])
        self.assertIn("places.yml", self.judge(**{"places.yml": None})["daily"])
        self.assertTrue(self.judge(ends=self.now + timedelta(days=10))["keys"])
        self.assertFalse(self.judge(ends=self.now + timedelta(days=60))["keys"])

    def test_expiry(self):
        self.assertEqual(health.expiry("HTTP/2 200\nGithub-Authentication-Token-Expiration: 2027-12-26 08:00:00 UTC\n").year, 2027)
        self.assertIsNone(health.expiry("HTTP/2 200\n"))

    def test_send_fails_loudly_only_on_problem(self):
        seen = []

        def call(url, body=None, key=None):
            seen.append(url)
            return json.dumps({"ping_url": "https://hc-ping.com/1"})
        health.send({"keys": "", "copy": "실패"}, "k", call)
        self.assertEqual(seen[1::2], ["https://hc-ping.com/1", "https://hc-ping.com/1/fail"])


if __name__ == "__main__":
    unittest.main()
