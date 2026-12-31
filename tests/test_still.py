"""큰 값의 글자: 숫자는 크게, 숫자에 붙은 이름과 단위는 작게, 크기는 어느 갈래에서나 하나인지 본다(우준 12/31). 화면에서의 자리와 크기는 tests/still.cjs가 잰다."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "index.html").read_text(encoding="utf-8")


class StillTest(unittest.TestCase):
    def test_answer_buttons_keep_their_shape(self):
        """답 아래 「이어서 물을 것」(div.next)이 카드의 앞날 줄(p.next) 모양을 물려받아 좁은 두 칸으로 찌그러졌다(1월 1일). 이름만 적은 규칙이 다시 생기면 잡는다."""
        self.assertIn('<div class="next">', (ROOT / "site" / "answer.js").read_text(encoding="utf-8"))
        for name in ("base.css", "home.css", "finds.css"):
            css = (ROOT / "site" / name).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"(?:^|[\s,>+~(}])\.next\b", css, re.M), name)

    def test_one_size_for_the_big_value(self):
        """갈래나 값의 길이에 따라 큰 값의 글자를 따로 줄이지 않는다"""
        css = "".join((ROOT / "site" / n).read_text(encoding="utf-8") for n in ("base.css", "home.css", "answer.css", "finds.css"))
        self.assertEqual(re.findall(r"\.big[^{},]*\{[^}]*font-size: ([^;]+);", css), ["var(--big)", ".42em"])
        self.assertTrue(all(who.strip() == ".head" for who in re.findall(r"([^{}]*)\{[^{}]*--big:", re.sub(r"/\*.*?\*/", "", css, flags=re.S))))
        self.assertNotRegex(PAGE, r"\.style\.fontSize|class=\"big ")

    @unittest.skipUnless(shutil.which("node"), "node 없음")
    def test_numbers_big_words_small(self):
        code = "\n".join(re.search(p, PAGE, re.M | re.S)[0] for p in (r"^const esc = .*?$", r"^const tie = .*?$", r"^const soft = .*?$", r"^const COUNT = .*?$", r"^function figure\(.*?^}"))
        want = {
            "77,521MW": "77,521[MW]", "5,238.44": "5,238.44", "-4.5°C": "-4.5[°C]", "+2.6%": "+2.6[%]", "-11.1~-4.7°C": "-11.1~-4.7[°C]", "5~11분": "5~11[분]",
            "서울 10억 9,000만 원": "[서울] 10[억] 9,000[만 원]", "삼성전자 181,100원": "[삼성전자] 181,100[원]", "삼성전자 254.2조 원": "[삼성전자] 254.2[조 원]", "2.6%쯤 오름": "2.6[%쯤] [오름]",
            "1리터 1,803원": "[1리터] 1,803[원]", "서울 오전 7시 47분": "[서울 오전] 7[시] 47[분]", "200kWh, 400kWh": "200[kWh,] 400[kWh]", "미국이 1.00%p 높음": "[미국이] 1.00[%p] [높음]", "서울 7µg/m³": "[서울] 7[µg/m³]",
            "강남역": "강남역", "서울 강남구": "서울 강남구", "곳곳에 옴": "곳곳에 옴", "홍대입구역(2호선)": "홍대입구역(2호선)", "4·19민주묘역역": "4·19민주묘역역",
        }
        run = f"{code};console.log(JSON.stringify({json.dumps(list(want), ensure_ascii=False)}.map(figure)))"
        got = json.loads(subprocess.run(["node", "-e", run], capture_output=True, text=True, check=True, encoding="utf-8").stdout)
        plain = lambda s: re.sub(r"[\u2060\u200b]", "", s.replace("\u00a0", " ").replace("<small>", "[").replace("</small>", "]").replace("<span>", "").replace("</span>", ""))
        self.assertEqual({k: plain(g) for k, g in zip(want, got)}, want)


if __name__ == "__main__":
    unittest.main()
