"""설치하는 앱: 화면이 받는 파일이 sw.js의 목록에 다 있는지, 설치에 필요한 것이 다섯 화면에 다 있는지."""
import json
import re
import subprocess
import unittest
from pathlib import Path

from tests.test_settings import PAGES, ROOT

SITE = ROOT / "site"
read = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731


class App(unittest.TestCase):
    def test_every_screen_file_is_kept(self):
        """새 파일을 더하고 SHELL에 안 넣으면, 연결이 없을 때 그 파일만 빠져 화면이 깨진다"""
        shell = re.findall(r'"([^"]+)"', re.search(r"const SHELL = \[(.*?)\];", read("sw.js"), re.S)[1])
        self.assertEqual(len(shell), len(set(shell)))
        kinds = {".html", ".css", ".js", ".json", ".svg", ".woff2"}
        have = {str(p.relative_to(ROOT)) for d in (SITE, SITE / "fonts") for p in d.iterdir() if p.suffix in kinds} | {"index.html"}
        have.discard("site/worker.js")  # 계산 도구는 연결이 있어야 쓴다
        self.assertEqual({p + "index.html" if p.endswith("/") else p for p in shell}, {("./" + p if p == "index.html" else p) for p in have})

    def test_values_are_the_ones_the_screens_read(self):
        """첫 화면과 매일 보고가 읽는 자료의 마지막 값을 담는다"""
        kept = re.search(r"const DATA = \[(.*?)\]", read("sw.js"))[1]
        for name in ("data/dashboard/today.json", "data/dashboard/stage.json", "data/dashboard/summary.json", "data/ask/ready.json", "now/ready.json"):
            self.assertIn(f'"{name}"', kept)

    def test_every_page_can_be_installed(self):
        for page in PAGES:
            text, up, site = read(page), "" if page == "index.html" else "../", "site/" if page == "index.html" else ""
            self.assertIn(f'<link rel="manifest" href="{up}manifest.webmanifest">', text, page)
            self.assertIn(f'<link rel="apple-touch-icon" href="{site}app/apple-180.png">', text, page)
            self.assertIn(f'<script src="{site}prefs.js"></script>\n<script src="{site}app.js"></script>', text, page)

    def test_manifest(self):
        m = json.loads(read("manifest.webmanifest"))
        self.assertEqual((m["display"], m["start_url"], m["scope"], m["name"]), ("standalone", "./", "./", "Siriusnaut"))
        self.assertEqual(m["background_color"], "#ffffff")  # 앱의 첫 장면(intro.js)이 흰 바탕의 표지에서 이어진다
        for i in m["icons"]:
            size = int.from_bytes((ROOT / i["src"]).read_bytes()[16:20], "big")
            self.assertEqual(i["sizes"], f"{size}x{size}")
        self.assertEqual({(i["purpose"], i["sizes"]) for i in m["icons"]}, {(p, f"{s}x{s}") for p in ("any", "maskable") for s in (192, 512)})

    def test_old_values_say_so(self):
        """담아 둔 값은 x-kept가 붙어 오고, 화면이 그것을 읽어 밝힌다"""
        self.assertIn('h.set("x-kept", "1")', read("sw.js"))
        self.assertIn('r.headers.get("x-kept")', read("site/app.js"))
        for page in ("index.html", "site/dashboard.html"):
            self.assertIn("App.kept(r)", read(page))

    def test_no_nagging(self):
        """설치를 권하는 창은 띄우지 않고, 설정 화면의 단추로만 묻는다"""
        self.assertIn("beforeinstallprompt\", e => { e.preventDefault();", read("site/app.js"))
        self.assertEqual([p for p in PAGES if "App.prompt" in read(p)], [])
        self.assertIn('$("install").addEventListener("click", App.prompt)', read("site/settings.js"))


class Native(unittest.TestCase):
    """설치 파일로 까는 앱(app/)"""

    def test_app_carries_every_screen_and_python_file(self):
        """앱에 담는 목록은 sw.js와 worker.js에서 읽는다. 두 파일의 적는 모양이 바뀌면 앱에서 화면이나 계산이 빠진다"""
        got = json.loads(subprocess.run(["node", str(ROOT / "app/make.mjs"), "--list"], capture_output=True, check=True, text=True).stdout)
        need = set(re.findall(r'"([^"]+)"', re.search(r"const FILES = \[(.*?)\];", read("site/worker.js"), re.S)[1])) | {"index.html", "site/index.html", "site/worker.js", "site/ask.html"}
        need |= set(re.findall(r'"\.\./(part3_tool/[a-z]+\.py)"', read("site/index.html")))
        need |= {str(p.relative_to(ROOT)) for p in SITE.glob("*.js")} | {str(p.relative_to(ROOT)) for p in (ROOT / "analyst/history").glob("*.json")}
        self.assertEqual(need - set(got["files"]), set())
        self.assertEqual({p for p in got["files"] if not (ROOT / p).is_file()}, set())

    def test_versions_agree(self):
        conf, cargo = json.loads(read("app/tauri.conf.json")), read("app/Cargo.toml")
        self.assertIn(f'version = "{conf["version"]}"\nedition', cargo)
        self.assertEqual(re.search(r"const NEED = (\d+)", read("app/make.mjs"))[1], re.search(r"const LEVEL: u32 = (\d+)", read("app/src/lib.rs"))[1])

    def test_only_known_addresses_leave_the_app(self):
        """앱이 안의 것으로 바꿔 주는 주소는 둘이다. 화면이 다른 곳에서 파일을 받기 시작하면 앱에서는 연결 없이 열리지 않는다"""
        for p in [*PAGES, *(str(f.relative_to(ROOT)) for f in SITE.glob("*.js"))]:
            for url in re.findall(r"""(?:src="|fetch\(["'`]|importScripts\(["'`]|= ["'`])(https://[^"'`$]+)""", read(p)):
                self.assertTrue(url.startswith(("https://raw.githubusercontent.com/", "https://cdn.jsdelivr.net/pyodide/", "https://github.com/")), f"{p}: {url}")

    def test_no_keys_here(self):
        """공개 저장소에 서명 열쇠를 두지 않는다"""
        names = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, check=True, text=True).stdout.split("\n")
        self.assertEqual([n for n in names if re.search(r"\.(p12|jks|keystore|pfx|mobileprovision)$", n)], [])


if __name__ == "__main__":
    unittest.main()
