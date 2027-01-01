"""달이 끝나기 전의 수출과 수입. 관세청이 21일쯤 내는 「1일~20일 수출입 현황」에서 그 달 전체를 어림한다.

    python -m part6_ahead.customs --store store        # 새로 나온 것을 받아 learn/앞날/customs.csv와 trade.csv에 잇는다

2017년부터의 값은 part6_ahead/customs.csv에 옮겨 두었다(관세청 보도자료, 정책브리핑 korea.kr, 공공누리 제1유형). 숫자는 보도자료에 붙은 한글 파일의 글에서 뽑는다.
산업통상부가 다음 달 1일에 내는 「수출입 동향」의 한 달 값도 함께 받는다(trade.csv). 한국은행 통계에 실리기 전 보름 동안 이것을 그 달의 값으로 쓴다.
어림하는 법은 둘의 가운데다. 얼마나 맞는지는 README.md에 있다.
- 20일까지의 하루치에 그 달의 일하는 날을 곱하고, 지난 열두 달에 늘 어긋나던 만큼을 더한다
- 20일까지의 하루치가 한 해 전보다 늘어난 만큼 지난해 그 달을 늘리고, 일하는 날의 차이를 셈한다
"""

import argparse
import html
import io
import re
import struct
import sys
import time
import urllib.parse
import urllib.request
import zlib
from pathlib import Path

import holidays
import numpy as np
import pandas as pd

from analyst.sources.base import now_kst

SITE = "https://www.korea.kr"
COLS = ["달", "수출", "수입", "번호"]
SEED = Path(__file__).with_name("customs.csv")
TITLE = re.compile(r"(?:20)?(\d\d)\s?년\s*(\d+)월\s*1일?\s*[~∼～-]\s*(?:\d+월\s*)?(\d+)일")

MONTH = re.compile(r"^(20\d\d)년\s*(\d+)\s*월\s*(?:및\s*연간\s*)?수출입\s*동향")


def get(url, tries=4):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                return r.read()
        except OSError:
            if n == tries - 1:
                raise
            time.sleep(5 * (n + 1))


def words(got):
    """붙임 파일(한글 · PDF)의 글. 다른 꼴이면 빈 글."""
    if got[:4] == b"%PDF":
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(got)).pages[:3])
    if got[:4] != b"\xd0\xcf\x11\xe0":
        return ""
    import olefile
    out = []
    with olefile.OleFileIO(io.BytesIO(got)) as o:
        packed = o.openstream("FileHeader").read()[36] & 1
        for name in sorted("/".join(x) for x in o.listdir() if x[0] == "BodyText")[:1]:
            d = o.openstream(name).read()
            d, at = zlib.decompress(d, -15) if packed else d, 0
            while at + 4 <= len(d):  # 기록마다 [종류 10비트, 깊이 10비트, 크기 12비트]. 67번이 문단의 글이다
                head, at = struct.unpack("<I", d[at:at + 4])[0], at + 4
                size = head >> 20
                if size == 0xFFF:
                    size, at = struct.unpack("<I", d[at:at + 4])[0], at + 4
                if head & 0x3FF == 67:
                    t, i = d[at:at + size].decode("utf-16-le", "replace"), 0
                    line = []
                    while i < len(t):  # 32보다 작은 글자는 표나 그림의 자리. 줄바꿈 따위를 빼면 여덟 글자를 차지한다
                        c = ord(t[i])
                        if c >= 32:
                            line.append(t[i])
                        i += 8 if c < 32 and c not in (0, 10, 13, 24, 25, 26, 27, 28, 29, 30, 31) else 1
                    out.append("".join(line))
                at += size
    return "\n".join(out)


def read(text):
    """보도자료의 글 → (수출, 수입) 억 달러. 못 찾은 것은 None."""
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", re.sub(r"\s+", "", text))
    return tuple(next((float(m[1]) for m in re.finditer(w + r"[^가-힣\d]{0,12}[은는이가]?(\d+(?:\.\d+)?)억(?:달러|불)", t)), None) for w in ("수출", "수입"))


def month(text):
    """「수출입 동향」의 글 → 그 달의 (수출, 수입) 억 달러. 쌓아 온 값과 헷갈리지 않게 두 값이 나란히 적힌 문장만 본다."""
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", re.sub(r"\s+", "", text))
    m = re.search(r"월수출은(?:전년동월대비)?[\d.]+%(?:증가|감소)한([\d.]+)억달러,수입은(?:전년동월대비)?[\d.]+%(?:증가|감소)한([\d.]+)억달러", t) or re.search(r"월\)?수출(\d+)억달러\([^)]*\),수입(\d+)억달러\(", t)
    return (float(m[1]), float(m[2])) if m else (None, None)


def titles(body):
    """보도자료 목록의 화면 → {번호: 제목}."""
    found = {}
    for n, text in re.findall(r"pressReleaseView\.do\?newsId=(\d+)[^>]*>(.*?)</a>", body, re.S):
        if t := " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split()):
            found.setdefault(n, t)
    return found


def fresh(had, today, ask, when, numbers):
    """최근 석 달의 보도자료에서 아직 없는 달의 값을 받는다. when은 제목에서 달을, numbers는 글에서 두 값을 읽는다."""
    ask = {"pageIndex": 1, "startDate": f"{today - pd.Timedelta(days=90):%Y-%m-%d}", "endDate": f"{today:%Y-%m-%d}"} | ask
    found = titles(get(f"{SITE}/briefing/pressReleaseList.do?{urllib.parse.urlencode(ask)}").decode("utf-8", "replace"))
    if not found:
        raise ValueError("보도자료 목록이 비었음")
    rows = []
    for n, t in found.items():
        m = when(t)
        if not m or m in had:
            continue
        body = get(f"{SITE}/briefing/pressReleaseView.do?newsId={n}").decode("utf-8", "replace")
        for f in dict.fromkeys(re.findall(r"/common/download\.do\?fileId=\d+&(?:amp;)?tblKey=\w+", body)):
            out, into = numbers(words(get(SITE + html.unescape(f))))
            if out and into and 50 < out < 3000 and 50 < into < 3000:
                rows.append([m, out, into, n])
                break
        else:
            print(f"::warning::{m} 수출입의 숫자를 찾지 못함({n})")
    return pd.DataFrame(rows, columns=COLS).drop_duplicates("달")


def part_of(title):
    m = TITLE.search(title[:60])
    return f"20{m[1]}-{int(m[2]):02d}" if m and m[3] == "20" else None


def month_of(title):
    m = MONTH.search(title)
    return f"{m[1]}-{int(m[2]):02d}" if m else None


def kept(f):
    return pd.read_csv(f, dtype={"번호": str}) if f.exists() else pd.DataFrame(columns=COLS)


def announced(store, name, s):
    """통계에 아직 없는 달을 산업통상부가 발표한 값으로 잇는다."""
    d = kept(Path(store) / "learn" / "앞날" / "trade.csv").set_index("달")[name].to_dict()
    s = s.dropna()
    while (v := d.get(str(s.index[-1] + 1))) is not None:
        s = pd.concat([s, pd.Series([float(v)], pd.period_range(s.index[-1] + 1, periods=1, freq="M"))])
    return s


def load(store):
    """{수출: 20일까지의 값, 수입: …}. 달마다의 줄."""
    made = Path(store) / "learn" / "앞날" / "customs.csv"
    d = pd.concat([pd.read_csv(f, dtype={"번호": str}) for f in (SEED, made) if f.exists()]).drop_duplicates("달").sort_values("달")
    d.index = pd.PeriodIndex(d["달"], freq="M")
    return d.reindex(pd.period_range(d.index[0], d.index[-1], freq="M"))[["수출", "수입"]]


def days(months, upto=31):
    """달마다 일하는 날. 관세청이 세는 대로 토요일은 반나절, 일요일과 쉬는 날, 노동절은 뺀다."""
    off = holidays.country_holidays("KR", years=range(months[0].year, months[-1].year + 1))
    one = lambda d: 0 if d in off or d.weekday() == 6 or (d.month, d.day) == (5, 1) else .5 if d.weekday() == 5 else 1  # noqa: E731
    return pd.Series([sum(one(pd.Timestamp(m.year, m.month, n).date()) for n in range(1, min(upto, m.days_in_month) + 1)) for m in months], months, dtype=float)


def whole(x, part):
    """달 전체의 값 x와 20일까지의 값 part(모두 로그) → 달마다 20일에 어림했을 그 달 전체(로그). 그 달의 x는 쓰지 않는다."""
    t = part.index
    full, daily = np.log(days(t)), part - np.log(days(t, 20))
    a = daily + full
    a += (x.reindex(t) - a).shift(1).rolling(12, min_periods=6).median()
    b = x.reindex(t - 12).set_axis(t) + daily - daily.shift(12) + full - full.shift(12)
    return (a + b) / 2


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--store", type=Path, required=True)
    a = p.parse_args(argv)
    today, bad, folder = pd.Timestamp(now_kst().date()), 0, a.store / "learn" / "앞날"
    folder.mkdir(parents=True, exist_ok=True)
    for name, file, seed, ask, when, numbers in (
            ("20일까지", "customs.csv", kept(SEED), {"srchWord": "수출입 현황", "repCodeType": "외청", "repCode": "B00003"}, part_of, read),
            ("한 달", "trade.csv", kept(Path("없음")), {"srchWord": "월 수출입 동향"}, month_of, month)):
        old = kept(folder / file)
        try:
            new = fresh({*seed["달"], *old["달"]}, today, ask, when, numbers)
        except (OSError, ValueError) as e:
            bad += 1
            print(f"::warning::수출입 {name}: {type(e).__name__} {e}")
            continue
        print("수출입", name, new.drop(columns="번호").to_numpy().tolist() or "새로 나온 것 없음")
        if len(new):
            pd.concat([old, new] if len(old) else [new], ignore_index=True).sort_values("달").to_csv(folder / file, index=False, encoding="utf-8")
    return bad


if __name__ == "__main__":
    sys.exit(main())
