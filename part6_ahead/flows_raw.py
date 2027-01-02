"""모든 분야의 기사 제목을 모아 둔다. 회사 이름이 없는 기사도 받는다. 세상의 흐름(flows.py)을 기사로 재는 바탕이다.

    python -m part6_ahead.flows_raw --out 폴더 --lang ko --begin 2020-01-01 --end 2020-06-30   # ko_202001.parquet ...
    python -m part6_ahead.flows_raw --out 폴더 --lang en --begin 2020-01-01 --end 2020-06-30   # en_202001.parquet ...

자료: GDELT Project의 GKG 2.0. 우리말 기사는 번역판에서 모두, 영어 기사는 영어판에서 세계 경제 · 산업 · 안보에 관한 말이 제목에 든 것(WORLD)만 받는다.
같은 날 같은 제목은 한 줄로 묶고 몇 번 실렸는지를 센다. 때는 GDELT가 처음 잡은 때(한국 시각)이고, 그 기사를 실제로 알 수 있던 때에 가깝다. 본문은 받지 않는다.
제목에는 언론사의 권리가 있을 수 있어 비공개 저장소(business-data)의 릴리스 news-titles에만 둔다.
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

from part5_money.articles import TAIL, TITLE

URL = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/{:%Y%m%d%H%M%S}{}.gkg.csv.zip"
PART = {"ko": ".translation", "en": ""}
BAD, GOOD = re.compile(r"(?:^|,)c6\.4:(\d+)"), re.compile(r"(?:^|,)c6\.5:(\d+)")
COLUMNS = ["때", "언론사", "제목", "번", "말투", "낱말", "나쁨", "좋음"]
WORLD = re.compile(r"""\b(?:nvidia|amd|tsmc|asml|micron|intel|qualcomm|broadcom|openai|anthropic|hynix|samsung|hyundai|kia|lg|korean?|kospi|semiconductors?|chips?|chipmakers?|foundry|hbm|dram|nand|memory\ (?:chip|price|maker|market|shortage)\w*
|data\ cent(?:er|re)s?|hyperscalers?|ai|artificial\ intelligence|cloud\ (?:computing|spending)|capex|servers?|export\ (?:controls?|curbs?|ban)|tariffs?|trade\ (?:war|deal|talks|deficit)|sanctions?|section\ 232|chips\ act|inflation\ reduction\ act|ira\ tax|rare\ earths?|critical\ minerals?
|opec\+?|oil|crude|brent|gasoline|diesel|refiners?|natural\ gas|lng|coal|uranium|nuclear|reactors?|smrs?|power\ (?:grid|demand|prices?|plants?)|electricity|blackouts?|transformers?\ shortage|solar|wind\ (?:farm|power|turbine)s?|offshore\ wind|hydrogen|carbon\ (?:price|tax|market)|renewables?
|copper|lithium|nickel|cobalt|graphite|aluminum|aluminium|zinc|steel|iron\ ore|gold\ price|silver\ price|commodit(?:y|ies)|polysilicon|petrochemicals?|ethylene|naphtha|cement|lumber
|batter(?:y|ies)|evs?|electric\ (?:vehicle|car)s?|tesla|byd|catl|automakers?|auto\ (?:sales|industry|parts)|self-driving|autonomous|robotaxis?|robots?|humanoids?
|shipbuild\w*|shipyards?|shipping|freight|container\ (?:rates?|ships?)|tankers?|red\ sea|suez|panama\ canal|hormuz|port\ strike|supply\ chains?
|fed|federal\ reserve|fomc|powell|interest\ rates?|rate\ (?:cut|hike)s?|inflation|cpi|ppi|payrolls?|jobless|unemployment|recession|gdp|treasury\ yields?|bond\ yields?|bonds|dollar|yen|yuan|boj|bank\ of\ japan|ecb|pboc|stimulus|stocks?|wall\ street|nasdaq|s&p\ 500|ipos?|bubble|bank(?:ing)?\ (?:crisis|collapse|failure)s?|credit\ rating|default|evergrande|debt\ ceiling|shutdown
|china(?:'s)?|chinese|taiwan|beijing|xi|ukraine|russia|putin|israel|iran|gaza|houthis?|middle\ east|north\ korea|pyongyang|nato|missiles?|defen[cs]e\ (?:spending|budget|contract|stocks?)|arms\ (?:deal|sales?)|howitzers?|fighter\ jets?|tanks|war|ceasefire
|fda|obesity|wegovy|ozempic|glp-1|biosimilars?|drug\ (?:price|trial|approval)s?|clinical\ trial|cancer\ drug|alzheimer's|vaccines?|covid|coronavirus|pandemic|bird\ flu|avian\ flu|mpox|biotech|pharma
|k-pop|bts|blackpink|k-beauty|k-drama|squid\ game|netflix|box\ office|video\ games?|gaming|iphone|apple|smartphones?|oled|displays?|foldable|pcs?\ (?:sales|shipments)|xr|vr\ headset
|bitcoin|crypto\w*|stablecoins?|ethereum|blockchain|cyber\s?attacks?|ransomware|data\ breach|quantum|satellites?|spacex|starlink|rocket|drones?
|wheat|corn|soybeans?|grain|sugar|cocoa|coffee\ (?:price|futures)|palm\ oil|food\ prices?|fertili[sz]ers?|el\ ni[nñ]o|la\ ni[nñ]a|drought|heat\ ?waves?|hurricane|typhoon|earthquake|wildfires?
|housing\ (?:market|starts|prices?)|home\ (?:sales|prices)|mortgage|commercial\ real\ estate|construction|infrastructure\ bill|airlines?|boeing|airbus|jet\ fuel|tourism|visa-free|retail\ sales|consumer\ (?:spending|confidence)|black\ friday|layoffs?|strikes?|uaw|immigration|h-1b)\b""", re.IGNORECASE | re.VERBOSE)
ROBOT = re.compile(r"\((?:NASDAQ|NYSE|NYSEARCA|NYSEAMERICAN|OTC\w*|LON|TSE|ASX|CVE|BMV)\s?:", re.IGNORECASE)  # 종목 번호를 달고 기계가 찍어 내는 글
lang = None


def start(x):
    global lang
    lang = x


def read(t, tries=4):
    for n in range(tries):
        try:
            with urllib.request.urlopen(URL.format(t, PART[lang]), timeout=60) as r:
                z = zipfile.ZipFile(io.BytesIO(r.read()))
                return z.read(z.namelist()[0])
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b""
        except (OSError, zipfile.BadZipFile):
            pass
        time.sleep(2 * 2 ** n)
    return None


def quarter_hour(t):
    """그 15분의 기사들. 못 받으면 None."""
    body = read(t)
    if body is None:
        return None
    when, out = f"{t + pd.Timedelta(hours=9):%Y-%m-%d %H:%M}", []
    for raw in body.split(b"\n"):
        if lang == "ko" and b"srclc:kor" not in raw:
            continue
        s = raw.decode("utf-8", "replace")
        m = TITLE.search(s)
        if not m:
            continue
        title = html.unescape(m[1]).replace("\xa0", " ").strip()
        if lang == "ko":
            title = TAIL.sub("", title).strip()
        if len(title) < 8 or lang == "en" and (ROBOT.search(title) or not WORLD.search(title)):
            continue
        p = s.split("\t")
        if len(p) < 4:  # 칸이 잘린 줄이 드물게 있다
            continue
        tone = p[15].split(",") if len(p) > 17 else []
        words = int(tone[6]) if len(tone) > 6 and tone[6].isdigit() else 0
        share = [round(int(f[1]) / words * 100, 2) if words and (f := r.search(p[17])) else 0. for r in (BAD, GOOD)]
        out.append((when, p[3], title[:200], round(float(tone[0] or 0), 2) if tone else 0., words, *share))
    return out


def once(d):
    """같은 날 같은 제목을 한 줄로. 번은 그날 실린 횟수, 때는 처음 잡힌 때."""
    d = d.sort_values("때", kind="stable")
    g = d.groupby([d["때"].str[:10], "제목"], sort=False)
    out = g.first()
    out["번"] = g["번"].sum()
    return out.reset_index(level=1).reset_index(drop=True)[COLUMNS]


def month(which, begin, end, workers=4):
    times = pd.date_range(pd.Timestamp(begin) - pd.Timedelta(hours=9), pd.Timestamp(end) + pd.Timedelta(hours=14, minutes=45), freq="15min")
    times = times[times <= pd.Timestamp.now(tz="UTC").tz_localize(None)]
    with ProcessPoolExecutor(workers, initializer=start, initargs=(which,)) as ex:
        got = list(ex.map(quarter_hour, times, chunksize=8))
    lost = sum(g is None for g in got)
    if lost > max(len(times) * .02, 4):
        raise SystemExit(f"{len(times)}개 가운데 {lost}개를 못 받음")
    d = pd.DataFrame([r for g in got if g for r in g], columns=[c for c in COLUMNS if c != "번"])
    return once(d.assign(번=1)) if len(d) else pd.DataFrame(columns=COLUMNS), lost


def save(d, f):
    """있던 파일에 이어 붙인다. 겹쳐 받은 날은 새로 받은 것으로 바꾼다."""
    if f.exists() and len(d):
        old = pd.read_parquet(f)
        d = pd.concat([old[~old["때"].str[:10].isin(d["때"].str[:10].unique())], d], ignore_index=True)
    if len(d):
        d.astype({"번": "int16", "말투": "float32", "낱말": "int32", "나쁨": "float32", "좋음": "float32"}).to_parquet(f, compression="zstd", compression_level=15, index=False)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--lang", choices=list(PART), required=True)
    p.add_argument("--begin", required=True)
    p.add_argument("--end", required=True)
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    for m in pd.period_range(a.begin, a.end, freq="M"):
        begun = time.monotonic()
        d, lost = month(a.lang, max(pd.Timestamp(a.begin), m.start_time.normalize()), min(pd.Timestamp(a.end), m.end_time.normalize()))
        f = a.out / f"{a.lang}_{m.strftime("%Y%m")}.parquet"
        save(d, f)
        print(f"{m} {a.lang}: 제목 {len(d):,}개, 실린 횟수 {int(d['번'].sum()):,}, 못 받은 파일 {lost}, {time.monotonic() - begun:.0f}초", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
