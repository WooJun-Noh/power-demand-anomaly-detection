"""본문까지 읽어도 되는 글을 모은다. 기사가 아니라 정한 곳이 스스로 낸 발표라서, 일어난 일을 전하는 쪽의 자료다.

    python -m part6_ahead.texts press --begin 2020-01-01 --end 2020-12-31 --out 폴더   # press_2020.parquet: 정부 보도자료
    python -m part6_ahead.texts fed --begin 2019-10-01 --out 폴더                      # fed.parquet: 미국 연준의 발표와 연설
    python -m part6_ahead.texts ecb --begin 2019-10-01 --out 폴더                      # ecb.parquet: 유럽중앙은행의 금리 결정문과 회의 기록
    python -m part6_ahead.texts lines --texts 폴더 --out 제목 폴더                     # pr_ · cb_: 본문을 문장으로 갈라 기사 제목과 같은 꼴로 바꾼 것

- 정부 보도자료: 대한민국 정책브리핑(korea.kr). 글만 공공누리 제1유형(출처표시)이라 사진과 그림은 받지 않는다. 목록 화면에 실린 글까지만 받고 붙임 파일은 열지 않는다. 날만 있고 시각이 없어 다음 날부터 안 것으로 본다.
- 미국 연준: 따로 적힌 것이 아니면 누구나 쓸 수 있고 출처를 밝힌다(federalreserve.gov/disclaimer.htm). 본문은 정책 발표(Monetary Policy)와 연설만 받는다.
- 유럽중앙은행: 출처를 밝히고 고친 것을 알리면 누구나 쓸 수 있다. 쓴 사람의 이름이 달린 논문은 따로 허락이 있어야 해서 받지 않고, 금리 결정문과 회의 기록만 받는다.
쓰지 않는 곳(2027-01-02에 화면의 글을 읽고 정함): 빅카인즈는 모든 기사의 전재 · 복제 · 배포를 금하고, 한국은행은 제공대상 목록에 없는 글은 사전 승인이 있어야 하며, 일본은행은 써도 된다는 말을 찾지 못했다.
"""

import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

LIST = "https://www.korea.kr/briefing/pressReleaseList.do?pageIndex={}&startDate={}&endDate={}"
FED = "https://www.federalreserve.gov"
ITEM = re.compile(r'pressReleaseView\.do\?newsId=(\d+).*?<strong>(.*?)</strong>\s*<span class="lead">(.*?)</span>\s*<span class="source">\s*<span>([\d.]+)</span>\s*<span>(.*?)</span>', re.DOTALL)


def get(url, tries=4):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                return r.read().decode("utf-8-sig", "replace")
        except OSError as e:
            if isinstance(e, urllib.error.HTTPError) and e.code == 404:
                return ""
            if n == tries - 1:
                raise
            time.sleep(4 * (n + 1))


def plain(body):
    """화면의 글. 표시와 줄바꿈을 없앤다."""
    body = re.sub(r"(?is)<(script|style).*?</\1>", " ", body)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())


def items(body):
    """보도자료 목록의 화면 → [(번호, 날, 부처, 제목, 글)]."""
    return [(m[1], m[4].replace(".", "-"), plain(m[5]), plain(m[2]), plain(m[3])[:3000]) for m in ITEM.finditer(body)]


def day(t):
    """하루의 보도자료 모두. 한 쪽에 스무 개씩이고, 새 번호가 없는 쪽에서 멈춘다."""
    got = {}
    for page in range(1, 60):
        new = [x for x in items(get(LIST.format(page, t, t))) if x[0] not in got]
        got |= {x[0]: x for x in new}
        if len(new) < 20:
            break
        time.sleep(.5)
    return list(got.values())


def press(begin, end, out):
    """해마다 한 파일. 한 달씩 이어 붙여 두고, 이미 받은 달은 건너뛴다(끝 달은 늘 다시 받는다). 겹쳐 받은 날은 새것으로 바꾼다.

    정부 누리집에 무리를 주지 않게 하나씩 받는다. 여럿을 함께 받다가 응답이 끊긴 일이 있었다(2027-01-02). 끊기면 거기까지 남기고 멈추고, 다음에 이어 받는다."""
    begin, end = pd.Timestamp(begin), pd.Timestamp(end)
    for m in pd.period_range(begin, end, freq="M"):
        f = Path(out) / f"press_{m.year}.parquet"
        old = pd.read_parquet(f) if f.exists() else pd.DataFrame(columns=["번호", "날", "부처", "제목", "글"])
        days = [f"{t:%Y-%m-%d}" for t in pd.date_range(max(begin, m.start_time), min(end, m.end_time.normalize()))]
        if len(days) == m.days_in_month and m.end_time < end and old["날"].str.startswith(str(m)).sum() > 300:
            continue
        got, lost, off = [], [], 0
        for t in days:
            try:
                got, off = got + day(t), 0
            except OSError as e:
                off += 1
                lost.append(t)
                if off == min(2, len(days)):  # 이틀을 이어 못 받으면 누리집 전체가 끊긴 것으로 본다
                    print(f"::warning::{m} 보도자료를 받다가 끊김({type(e).__name__}). 여기까지 남김", flush=True)
                    return
        if lost:
            print(f"::warning::{m} 답이 오지 않는 날 {len(lost)}일은 빼고 받음: {' '.join(lost)}", flush=True)
        if len(days) > 20 and len(got) < len(days) * 10:
            raise SystemExit(f"{m} {len(days)}일에 {len(got)}건뿐. 화면의 꼴이 바뀌었는지 볼 것")
        new = pd.DataFrame(got, columns=old.columns).drop_duplicates("번호")
        new = pd.concat([old[~old["번호"].isin(new["번호"])], new], ignore_index=True).sort_values(["날", "번호"])
        new.to_parquet(f, compression="zstd", compression_level=12, index=False)
        print(m, "보도자료", len(got), flush=True)


def fed(begin, out):
    """(때, 종류, 제목, 누가, 글). 때는 미국 동부 시각을 한국 시각으로 바꾼 것."""
    f = Path(out) / "fed.parquet"
    old = pd.read_parquet(f) if f.exists() else pd.DataFrame(columns=["때", "종류", "제목", "누가", "길", "글"])
    rows = []
    for name in ("press", "speeches"):
        for x in json.loads(get(f"{FED}/json/ne-{name}.json")):
            if "d" in x and "t" in x:
                t = pd.Timestamp(x["d"]).tz_localize("America/New_York", nonexistent="shift_forward", ambiguous=True).tz_convert("Asia/Seoul")
                if t >= pd.Timestamp(begin, tz="Asia/Seoul") and x["l"] not in set(old["길"]):
                    rows.append((f"{t:%Y-%m-%d %H:%M}", x.get("pt", "연설"), html.unescape(x["t"]), x.get("s", ""), x["l"]))

    def body(r):
        if r[1] not in ("연설", "Monetary Policy") or not r[4].endswith(".htm"):
            return ""
        v = get(FED + r[4])
        m = re.search(r'(?s)<div id="article">(.*?)<div id="lastUpdate"', v) or re.search(r'(?s)<div id="article">(.*)', v)
        return plain(m[1])[:20000] if m else ""
    with ThreadPoolExecutor(3) as ex:
        text = list(ex.map(body, rows))
    d = pd.concat([old, pd.DataFrame([(*r, t) for r, t in zip(rows, text, strict=True)], columns=old.columns)], ignore_index=True).sort_values("때")
    d.to_parquet(f, compression="zstd", compression_level=12, index=False)
    print("연준의 글", len(d), "본문이 있는 것", int((d["글"] != "").sum()), flush=True)


def ecb(begin, out):
    """(때, 종류, 제목, 누가, 길, 글). 시각이 없어 그날 밤 11시(한국)로 둔다. 결정문은 프랑크푸르트 낮 2시 반쯤 나온다."""
    f = Path(out) / "ecb.parquet"
    old = pd.read_parquet(f) if f.exists() else pd.DataFrame(columns=["때", "종류", "제목", "누가", "길", "글"])
    site, rows, kinds = "https://www.ecb.europa.eu", {}, {"is": "기자회견", "mp": "결정 요지", "mg": "회의 기록"}
    named = re.compile(r"/ecb\.(is|mp|mg)(\d{2})(\d{2})(\d{2})[~.]")  # 글의 날짜는 주소에 들어 있다. 목록의 한 날짜 아래에는 앞선 글과 방송도 함께 걸려 있어 목록의 날짜를 쓰면 틀린다
    good = [bool(m) and f"20{m[2]}-{m[3]}-{m[4]}" == t[:10] for m, t in ((named.search(a), b) for a, b in zip(old["길"], old["때"], strict=True))]
    old = old[pd.Series(good, index=old.index, dtype=bool)].drop_duplicates("길")
    for path in ("press_conference/monetary-policy-statement", "accounts"):
        for y in range(pd.Timestamp(begin).year, pd.Timestamp.now().year + 1):
            for link, title in re.findall(r'(?s)<a href="([^"]+\.en\.html)"[^>]*>(.*?)</a>', get(f"{site}/press/{path}/{y}/html/index_include.en.html")):
                m = named.search(link)
                if m and (t := f"20{m[2]}-{m[3]}-{m[4]}") >= begin and link not in set(old["길"]):
                    rows.setdefault(link, (f"{t} 23:00", kinds[m[1]], plain(title), "", link))
    rows = list(rows.values())

    def body(r):
        v = get(site + r[4])
        m = re.search(r"(?s)<main.*?>(.*?)</main>", v)
        return plain(m[1] if m else v)[:30000]
    with ThreadPoolExecutor(2) as ex:
        text = list(ex.map(body, rows))
    d = pd.concat([old, pd.DataFrame([(*r, t) for r, t in zip(rows, text, strict=True)], columns=old.columns)], ignore_index=True).sort_values("때")
    d.to_parquet(f, compression="zstd", compression_level=12, index=False)
    print("유럽중앙은행의 글", len(d), "길이(가운데)", int(d["글"].str.len().median()), flush=True)


def sentences(text):
    """본문을 문장으로 가른다. 제목으로 배운 분류기(flows_read.py)에 넣으려고 너무 짧거나 긴 것은 뺀다."""
    return [v for v in (w.strip(" -○□ㅇ▶◈*") for w in re.split(r"(?<=[.!?])\s+|\s[○□ㅇ▶◈■]\s?", text)) if 15 <= len(v) <= 300]


def lines(folder, out):
    """받은 글을 기사 제목과 같은 꼴(글, 때, 제목, 번, 말투)로 바꿔 달마다 둔다: pr_연월(정부 보도자료), cb_연월(연준과 유럽중앙은행). 제목에 본문의 문장들을 잇고, 어느 글의 문장인지(글)를 남긴다.

    보도자료는 날만 있으므로 그날 밤에 나온 것으로 두어 다음 날부터 쓰이게 한다."""
    out, n = Path(out), 0
    out.mkdir(parents=True, exist_ok=True)
    for name, files in (("pr", sorted(Path(folder).glob("press_*.parquet"))), ("cb", [f for f in (Path(folder) / "fed.parquet", Path(folder) / "ecb.parquet") if f.exists()])):
        if not files:
            continue
        d = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
        if name == "pr":
            d["때"] = d["날"] + " 23:00"
        d["제목"] = [[t, *sentences(x or "")] for t, x in zip(d["제목"], d["글"], strict=True)]
        d = d[["때", "제목"]].rename_axis("글").reset_index().explode("제목").dropna().assign(번=1, 말투=0.)
        for m, g in d.groupby(d["때"].str[:7].str.replace("-", "")):
            g.reset_index(drop=True).to_parquet(out / f"{name}_{m}.parquet", compression="zstd", index=False)
            n += 1
    print("글을 문장으로 가른 달", n, flush=True)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["press", "fed", "ecb", "lines"])
    p.add_argument("--begin", default="2019-10-01")
    p.add_argument("--texts", type=Path, help="lines가 읽을 폴더")
    p.add_argument("--end")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    if a.what == "lines":
        lines(a.texts, a.out)
    elif a.what == "press":
        press(a.begin, a.end or a.begin, a.out)
    else:
        {"fed": fed, "ecb": ecb}[a.what](a.begin, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
