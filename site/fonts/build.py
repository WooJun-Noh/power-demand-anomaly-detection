"""화면 글꼴을 두 조각으로 자른다. 앞 조각(core)만 화면을 열 때 받고, 뒤 조각(more)은 거기 없는 글자가 나올 때만 브라우저가 받는다.

    pip install fonttools brotli
    python site/fonts/build.py <PretendardVariable.ttf>

원본은 npm의 pretendard 1.3.9(dist/public/variable). 라이선스(OFL)가 고친 글꼴에 「Pretendard」라는 이름을 못 쓰게 해 「Sirius Sans」로 바꿔 담는다.
화면 글에 새 글자가 많아져 more까지 자주 받게 되면 다시 돌린다.
"""

import re
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

HERE = Path(__file__).parent
ROOT = HERE.parents[1]


def used():
    """화면과 답 문장을 만드는 코드에 나오는 글자."""
    files = [ROOT / "index.html", *(ROOT / "site").glob("*.html"), *(ROOT / "site").glob("*.js"), *(ROOT / "analyst").rglob("*.py"), ROOT / "snapshots" / "sources.py"]  # 마지막은 서울 121곳의 이름
    return {ord(c) for f in files for c in f.read_text(encoding="utf-8")}


def common():
    """KS X 1001 한글 2,350자."""
    return {ord(bytes((a, b)).decode("euc-kr")) for a in range(0xB0, 0xC9) for b in range(0xA1, 0xFF)}


def cut(src, chars, out):
    font = TTFont(src)
    opt = subset.Options(flavor="woff2", layout_features=["kern", "liga", "calt", "ccmp", "tnum", "case"], hinting=False, name_IDs=[0, 1, 2, 3, 4, 6, 13, 14])
    s = subset.Subsetter(opt)
    s.populate(unicodes=chars)
    s.subset(font)
    instantiateVariableFont(font, {"wght": (400, 800)}, inplace=True)
    for n in font["name"].names:
        n.string = re.sub(r"Pretendard( ?Variable)?", "Sirius Sans" if n.nameID < 256 and n.nameID != 6 else "SiriusSans", n.toUnicode()) if n.nameID not in (0, 13) else n.toUnicode()
    font.flavor = "woff2"
    font.save(out)
    print(out.name, len(chars), f"{out.stat().st_size / 1024:.0f}KB")


def ranges(chars):
    out, run = [], []
    for c in [*sorted(chars), None]:
        if run and c != run[-1] + 1:
            out.append(f"U+{run[0]:X}" + (f"-{run[-1]:X}" if len(run) > 1 else ""))
            run = []
        run.append(c)
    return ",".join(out)


if __name__ == "__main__":
    has = set(TTFont(sys.argv[1]).getBestCmap())
    core = (used() | set(range(0x20, 0x7F))) & has
    more = (common() & has) - core
    face = "@font-face {{ font-family: \"Sirius Sans\"; font-weight: 400 800; font-display: swap; src: url({}) format(\"woff2\"); unicode-range: {}; }}\n"
    css = "/* build.py가 만든다. 손으로 고치지 않는다 */\n"
    for name, chars in (("core", core), ("more", more)):
        cut(sys.argv[1], chars, HERE / f"{name}.woff2")
        css += face.format(f"{name}.woff2", ranges(chars))
    (HERE / "fonts.css").write_text(css, encoding="utf-8")
