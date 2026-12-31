"""설정 화면(site/settings.html): 모든 화면이 고른 것을 그려지기 전에 입히는지, 고를 수 있는 분야가 실제로 있는 갈래인지."""
import re
import unittest
from pathlib import Path

from analyst.ask import ready

ROOT = Path(__file__).resolve().parents[1]
PAGES = ["index.html", *(f"site/{n}.html" for n in ("ask", "dashboard", "index", "settings", "sources", "updates", "morning", "whatif"))]


class Settings(unittest.TestCase):
    def test_every_page_wears_first(self):
        """모양보다 늦게 받으면 고른 것과 다른 색이 먼저 번쩍인다"""
        for page in PAGES:
            text = (ROOT / page).read_text(encoding="utf-8")
            own = re.search(r'<script src="(?:site/)?prefs.js"></script>', text)
            self.assertTrue(own, page)
            self.assertLess(own.start(), text.index('rel="stylesheet"'), page)
            self.assertRegex(text, r'<a class="gear" href="(?:site/)?settings.html" aria-label="설정"', page)

    def test_colour_follows_the_choice(self):
        """기기 설정만 보는 자리가 남으면 어둡게를 골라도 그 자리만 밝다"""
        for path in [ROOT / "index.html", *(ROOT / "site").glob("*.*")]:
            if path.suffix in (".html", ".css", ".js") and path.name not in ("prefs.js", "motion.js"):  # motion.js에는 옛 화면이 열렸을 때의 대비만 있다
                self.assertNotIn("prefers-color-scheme", path.read_text(encoding="utf-8"), path.name)

    def test_open_fields_are_real(self):
        text = (ROOT / "site/settings.js").read_text(encoding="utf-8")
        tree = {a: re.findall(r'"([^"]+)"', b) for a, b in re.findall(r'^  "([^"]+)": \[(.*)\],?$', text.split("const TREE")[1].split("};")[0], re.M)}
        self.assertEqual(tree, {a: list(subs) for a, subs in ready.QUESTIONS.items()})

    def test_picks_have_defaults(self):
        """설정 화면의 항목은 모두 prefs.js가 아는 것이다"""
        base = (ROOT / "site/prefs.js").read_text(encoding="utf-8").split("BASE = {")[1].split("}")[0]
        page = (ROOT / "site/settings.html").read_text(encoding="utf-8")
        for key in re.findall(r'data-pick="(\w+)"', page):
            self.assertIn(f"{key}:", base)

    def test_only_save_keeps(self):
        """고르는 동안은 입어 보기만 하고, 「저장」을 눌러야 저장한다. 「뒤로」는 저장하지 않는다(우준 12/30)"""
        page, code = ((ROOT / "site" / n).read_text(encoding="utf-8") for n in ("settings.html", "settings.js"))
        self.assertRegex(page, r'id="back"[^>]*>.*뒤로</button>')
        self.assertRegex(page, r'id="save"[^>]*>저장</button>')
        self.assertLess(code.index("Prefs.draft()"), code.index("Prefs.set("))
        self.assertEqual(code.count("Prefs.save()"), 1)
        self.assertNotIn("localStorage", code)


if __name__ == "__main__":
    unittest.main()
