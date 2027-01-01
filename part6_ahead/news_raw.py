"""지난 기사를 훑어 회사 이름이 제목에 든 것만 골라, 기사의 말투와 함께 비공개 저장소(business-data)의 stocks 브랜치에 쌓는다. 주가를 예측할 때 배우는 자료다.

    python -m part6_ahead.news_raw --stocks 폴더 --out 폴더                                          # 쌓아 둔 것에 이어 받기
    python -m part6_ahead.news_raw --stocks 폴더 --out 폴더 --begin 2026-12-01 --end 2026-12-31   # news_202612.parquet, all_202612.parquet

자료: GDELT Project의 GKG 2.0 번역판(part5_money/articles.py와 같은 파일). 한국어 기사의 제목은 2019년 10월부터 들어 있다.
말투: GDELT가 본문을 영어로 옮겨 낱말을 센 것이다. 좋은 말과 나쁜 말의 비율, 그리고 금융 글에 맞춘 사전(Loughran-McDonald)으로 센 좋은 말, 나쁜 말, 불확실하다는 말의 비율이다. 본문은 받지 않는다.
all_*.parquet은 날마다 한국어 기사 전체의 수와 말투다. GDELT가 훑는 언론사가 해마다 달라, 회사의 기사 수는 이것으로 나눠 봐야 한다.
날은 GDELT가 잡은 때(한국 시각)다. 언론사가 적은 때보다 늦을 수 있지만, 그 기사를 실제로 알 수 있던 때에 가깝다.
"""

import argparse
import html
import io
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from analyst.sources.base import now_kst
from part5_money.articles import TAIL, TITLE, URL, finder

FINANCE = {"나쁨": re.compile(r"(?:^|,)c6\.4:(\d+)"), "좋음": re.compile(r"(?:^|,)c6\.5:(\d+)"), "불확실": re.compile(r"(?:^|,)c6\.6:(\d+)")}
COLUMNS = ["때", "언론사", "제목", "회사", "말투", "낱말", "나쁨", "좋음", "불확실"]
WHOLE = ["날", "기사", "말투", "증시기사", "증시말투", "나쁨", "좋음"]
find = None


def start(names):
    global find
    find = quick(names)


def quick(names):
    """articles.finder와 같은 답을 빨리 낸다. 이름의 앞 두 글자가 제목에 없으면 그 이름은 보지 않는다."""
    by = {}
    for n in names:
        if len(n) > 1:
            by.setdefault(n[:2], []).append(n)
    made = {}

    def look(title):
        near = tuple(sorted({n for i in range(len(title) - 1) for n in by.get(title[i:i + 2], ()) if n in title}))
        if not near:
            return []
        if near not in made:
            if len(made) > 20000:
                made.clear()
            made[near] = finder(near)
        return made[near](title)
    return look


def read(t, tries=4):
    for n in range(tries):
        try:
            with urllib.request.urlopen(URL.format(t), timeout=60) as r:
                z = zipfile.ZipFile(io.BytesIO(r.read()))
                return z.read(z.namelist()[0])
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b""
        except (OSError, zipfile.BadZipFile):
            pass
        time.sleep(2 * 2 ** n)
    return None


def line(s):
    """한 줄 → (언론사, 제목, 말투, 낱말 수, 금융 낱말 비율 셋, 증시 기사인가)."""
    p = s.split("\t")
    m = TITLE.search(p[-1]) or TITLE.search(s)
    if not m or len(p) < 18:
        return None
    tone = p[15].split(",")
    words = int(tone[6]) if len(tone) > 6 and tone[6].isdigit() else 0
    share = [round(int(f[1]) / words * 100, 3) if words and (f := r.search(p[17])) else 0. for r in FINANCE.values()]
    return p[3], TAIL.sub("", html.unescape(m[1]).replace("\xa0", " ").strip()).strip(), round(float(tone[0] or 0), 3), words, *share, "ECON_STOCKMARKET" in p[7]


def quarter_hour(t):
    """그 15분의 (회사 기사들, [날, 기사 수, 말투 합, 증시 기사 수, 증시 말투 합, 나쁨 합, 좋음 합]). 못 받으면 None."""
    body = read(t)
    if body is None:
        return None
    day, out, whole = (t + pd.Timedelta(hours=9)).strftime("%Y-%m-%d"), [], [0, 0., 0, 0., 0., 0.]
    for raw in body.split(b"\n"):
        if b"srclc:kor" not in raw or not (x := line(raw.decode("utf-8", "replace"))):
            continue
        press, title, tone, words, bad, good, unsure, market = x
        whole = [whole[0] + 1, whole[1] + tone, whole[2] + market, whole[3] + tone * market, whole[4] + bad, whole[5] + good]
        for n in find(title)[:3] if len(title) >= 8 else ():
            out.append((f"{t + pd.Timedelta(hours=9):%Y-%m-%d %H:%M}", press, title, n, tone, words, bad, good, unsure))
    return out, [day, *whole]


def month(names, begin, end, workers=4):
    """begin부터 end까지(한국 날짜)의 회사 기사와 날마다의 전체."""
    times = pd.date_range(pd.Timestamp(begin) - pd.Timedelta(hours=9), pd.Timestamp(end) + pd.Timedelta(hours=14, minutes=45), freq="15min")
    times = times[times <= pd.Timestamp.now(tz="UTC").tz_localize(None)]
    with ProcessPoolExecutor(workers, initializer=start, initargs=(names,)) as ex:
        got = list(ex.map(quarter_hour, times, chunksize=4))
    lost = sum(g is None for g in got)
    if lost > len(times) * .02:
        raise SystemExit(f"{len(times)}개 가운데 {lost}개를 못 받음")
    got = [g for g in got if g]
    news = pd.DataFrame([r for g in got for r in g[0]], columns=COLUMNS).drop_duplicates(["제목", "회사", "언론사"])
    d = pd.DataFrame([g[1] for g in got], columns=WHOLE).groupby("날").sum()
    for a, b in (("말투", "기사"), ("증시말투", "증시기사"), ("나쁨", "기사"), ("좋음", "기사")):
        d[a] = (d[a] / d[b].where(d[b] > 0)).round(4)
    return news.sort_values(["회사", "때"], ignore_index=True), d.reset_index(), lost


def names_of(folder, year):
    """그해와 이듬해 초까지 상장해 있던 회사 이름. 우선주와 스팩은 뺀다."""
    have = sorted(int(f.stem[-4:]) for f in Path(folder).glob("price_*.parquet"))
    year = min(max(year, have[0]), have[-1])
    n = pd.read_parquet(Path(folder) / f"price_{year}.parquet", columns=["이름"])["이름"].unique()
    return sorted(x for x in n if not re.search(r"\d?우[A-C]?$|스팩", x))


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--stocks", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--begin", help="안 적으면 쌓아 둔 것의 마지막 날부터")
    p.add_argument("--end", help="안 적으면 오늘까지")
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    had = sorted(a.out.glob("all_*.parquet"))
    a.begin = a.begin or (pd.read_parquet(had[-1], columns=["날"])["날"].max() if had else None)
    a.end = a.end or f"{now_kst():%Y-%m-%d}"
    if not a.begin:
        raise SystemExit("쌓아 둔 기사가 없음. --begin을 적을 것")
    for m in pd.period_range(a.begin, a.end, freq="M"):
        begun = time.monotonic()
        b, e = max(pd.Timestamp(a.begin), m.start_time.normalize()), min(pd.Timestamp(a.end), m.end_time.normalize())
        news, whole, lost = month(names_of(a.stocks, m.year), b, e)
        for name, d, key in (("news", news, ["제목", "회사", "언론사"]), ("all", whole, ["날"])):
            f = a.out / f"{name}_{m.strftime("%Y%m")}.parquet"
            if f.exists():  # 이어 받은 것은 새것으로 바꾼다
                d = pd.concat([pd.read_parquet(f), d]).drop_duplicates(key, keep="first" if name == "news" else "last")
            d.to_parquet(f, compression="zstd", index=False)
        print(f"{m}: 한국어 기사 {int(whole['기사'].sum()):,}개, 회사 기사 {len(news):,}개, 회사 {news['회사'].nunique():,}곳, 못 받은 파일 {lost}, {time.monotonic() - begun:.0f}초", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
