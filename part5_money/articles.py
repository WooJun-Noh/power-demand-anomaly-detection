"""회사마다의 최근 기사(제목과 주소)와 공시를 모아 ask/firm_news.json에 낸다. .github/workflows/firm-news.yml이 부른다.

    python -m part5_money.articles --stocks stocks.json --dart dart.json --old old.json --out firm_news.json

자료: GDELT Project(https://www.gdeltproject.org)의 GKG 2.0 번역판. 15분마다 파일 하나가 나온다. 출처를 밝히면 쓰임에 제한 없이 다시 배포할 수 있다.
본문과 사진은 받지 않는다. 제목, 언론사, 날짜와 원문 주소만 남긴다. GDELT가 훑는 언론사만 있어 모든 기사가 있는 것은 아니다.
공시: 금융감독원 OPEN DART의 공시 목록. 정기보고서, 주요사항, 거래소 공시만 남기고 임원과 주요 주주의 지분 신고는 뺀다.
"""

import argparse
import html
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from analyst.sources.base import now_kst
from facts.dart import rows

DAYS = 30  # 이만큼만 남긴다
KEEP = 8  # 회사마다 남길 기사와 공시의 수
SOURCE = "GDELT Project(gdeltproject.org)가 모은 국내 언론사 기사 제목, 금융감독원 전자공시시스템(DART)"
URL = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/{:%Y%m%d%H%M%S}.translation.gkg.csv.zip"
TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>")
WHEN = re.compile(r"<PAGE_PRECISEPUBTIMESTAMP>(\d{12})")


def one(t, tries=3):
    """그 15분에 잡힌 한국어 기사 [잡힌 때(UTC), 언론사 주소, 제목, 기사 주소, 언론사가 밝힌 때(UTC)]. 파일이 없으면 빈 목록."""
    for n in range(tries):
        try:
            with urllib.request.urlopen(URL.format(t), timeout=60) as r:
                z = zipfile.ZipFile(io.BytesIO(r.read()))
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return []
        except (OSError, zipfile.BadZipFile):
            pass
    else:
        print("못 받음", t, flush=True)
        return []
    out = []
    for line in z.open(z.namelist()[0]):
        if b"srclc:kor" not in line:
            continue
        s = line.decode("utf-8", "replace")
        p = s.split("\t")
        if m := TITLE.search(s):
            w = WHEN.search(s)
            out.append([f"{t:%Y%m%d%H%M}", p[3], html.unescape(m[1]).replace("\xa0", " ").strip(), p[4], w[1] if w else None])
    return out


def many(begin, end, workers=8):
    with ThreadPoolExecutor(workers) as ex:
        return [x for part in ex.map(one, pd.date_range(begin, end, freq="15min")) for x in part]


# 회사 이름과 잇기 ─ 제목에 이름이 낱말로 들어 있을 때만 잇는다. 흔한 말이거나 다른 뜻이 더 많은 이름은 제목이 그 이름으로 시작하고 바로 쉼표가 올 때만 잇는다(「대상, 신제품…」).
CLEAR = set("기아 두산 한화 효성 휴젤 농심 안랩 심텍 파두 씨젠 루닛 대웅 한샘 금양 E1 노타 한컴 쏘카 웹젠 한섬 쿠콘 툴젠 하림 뷰노 엔켐 제논 엠로 바텍 영풍 풍산 고영 천보 원텍 미코 다날 넵튠 샘표 SK LG LS GS CJ KT DL LF 삼립 경방 넥센".split())
PLAIN = set("미래산업 모나리자 오로라 캐리 상보 디바이스 코리아나 인터엠 이닉스 아스트 유니온 프리티 트리니티항공 케이프 인산가 덱스터 엑스플러스 태양금속 비상교육 메디아나 오리콤 제이스 하이록 컬러레이 코스모스 파라다이스 "
            "스페코 시노펙스 아시아 신세계 한국경제 동아 대성 사람인 드림 유니버스 네오 플레이 마니커 신라 남성 사조 사이언스 미래 하이브 오르비 카스 나무 파인 갤럭시 이노 모비스 제이 알파 유니크 삼천리 자연과환경 "
            "한국항공우주 이건 대유 오픈 노을 자이글 미투 메카 국보 태양 진양 서울 부산 제주 인천 대구 광주 대전 경남 전북 강원 아하 SBS YTN 매일 디와이 링크 바른손 버킷 스타 신일 유진 우리 티움 수성 화성".split())
END = r"(?=$|[^가-힣A-Za-z0-9證]|(?:은|는|이|가|을|를|의|에|와|과|도|서|로|으로|만|측|에서|에게|까지|보다|부터|이다|그룹|주가)(?=$|[^가-힣A-Za-z0-9]))"
SPORTS = re.compile(r"야구|KBO|배구|농구|축구|골프|탁구|\bFA\b|[가-힣]*감독|선수|투수|타자|포수|내야수|외야수|구단|스포츠|V리그|V-리그|KOVO|KBL|K리그|우승|연승|연패|득점|스토브리그|전지훈련|마무리캠프|[0-9]-[0-9]|세트|홈런")
TEAM = set("한국전력 대한항공 삼성화재 한화 한화생명 기아 두산 LG KT SK NC 농심 키움증권 기업은행 흥국생명 현대모비스 한국가스공사 KCC DB 롯데 삼성 삼성생명 신한지주 우리금융지주 KB금융 하나금융지주 포스코퓨처엠 카카오 넥슨 DRX SSG 신세계 현대건설 GS HDC".split())  # 이름이 같은 운동 팀이 있는 회사
GAME = re.compile(r"\d경기|시즌|한 팀|마운드|세이브|불펜|타선|타율|안방|재계약|쿼터|올스타|3점슛|슛|히터|세터|리베로|활약|꺾고|꺾은|격돌|완파|맞대결|\d점[ '\"’”]|FA|부활|(?<!수)주전|팬들|신인|에이스 투|커리어|LCK|롤드컵|e스포츠|보낸다|얻은|입는다|수비상|연봉|아내|딸|(?:핌|현장) 포커스|현장 인터뷰|순위표|코트|플레이오프|봄배구")
NOTICE = re.compile(r"\[?\(?(?:인사|부고|포토|게시판|동정|인사·부고|알림)\)?\]?[\s:]|^\[(?:인사|부고|포토|동정)|별세|부친상|모친상|빙부상|빙모상|장인상")
TAIL = re.compile(r"\s*(?:[｜|ㅣ]|\s-\s|\s-\s?ZDNet).{0,16}$|\s*-\s?(?:이투데이|파이낸셜뉴스|아이뉴스24|경제ㅣ한국일보)$")
SAID = re.compile(r"證|증권\s?[\"“'‘]|목표가|목표주가|투자의견|[\"“].*[\"”]$")
PRESS = {"newspim.com": "뉴스핌", "heraldcorp.com": "헤럴드경제", "fnnews.com": "파이낸셜뉴스", "segye.com": "세계일보", "etoday.co.kr": "이투데이", "donga.com": "동아일보", "hani.co.kr": "한겨레", "kmib.co.kr": "국민일보", "chosun.com": "조선일보",
         "ohmynews.com": "오마이뉴스", "zdnet.co.kr": "지디넷코리아", "inews24.com": "아이뉴스24", "insight.co.kr": "인사이트", "ddaily.co.kr": "디지털데일리", "munhwa.com": "문화일보", "hankookilbo.com": "한국일보", "newsway.co.kr": "뉴스웨이", "newstomato.com": "뉴스토마토"}

CALLED = {"LG CNS": "LG씨엔에스", "LG U+": "LG유플러스", "LGU+": "LG유플러스", "SKT": "SK텔레콤", "SKIET": "SK아이이테크놀로지"}  # 기사가 부르는 이름 → 상장된 이름


def finder(names, called=None):
    """이름들 → 제목 하나에서 회사 이름을 찾는 함수. 긴 이름부터 찾고, 찾은 자리는 지운다(「삼성전자우」 안의 「삼성」을 또 찾지 않게)."""
    names = sorted((n for n in names if len(n) > 1), key=lambda n: -len(n))
    pat = {n: re.compile(r"(?<![가-힣A-Za-z0-9])" + re.escape(n) + END) for n in names}
    head = {n: re.compile(r"^(?:[\[<(][^\]>)]*[\]>)]\s*)?" + re.escape(n) + r"(?=,)") for n in names if n in PLAIN or (len(n) == 2 and n not in CLEAR)}

    def find(title):
        for a, b in (called or {}).items():
            title = re.sub(r"(?<![A-Za-z가-힣])" + re.escape(a) + r"(?![A-Za-z])", b, title)
        if SPORTS.search(title) or NOTICE.search(title):
            return []
        out, left = [], title
        for n in names:
            if n not in left:
                continue
            if m := (head.get(n) or pat[n]).search(left if n not in head else title):
                if n.endswith("증권") and SAID.search(title) or n in TEAM and GAME.search(title):  # 증권사가 다른 회사를 평한 기사, 운동 팀의 기사
                    continue
                if re.search(r"['‘]$", left[:m.start()]) and re.match(r"['’]", left[m.start() + len(n):]):  # 「컴투스 '제우스'」처럼 따옴표로 묶은 것은 물건의 이름이다
                    continue
                out.append((m.start(), n))
                left = left.replace(n, " " * len(n))
        found = [n for _, n in sorted(out)]
        return [n for n in found if not any(m != n and m.startswith(n) for m in found)]  # 「LG전자, 'LG 온스파이어' 공개」는 LG전자의 기사다
    return find


def when(a):
    """기사가 나온 날(KST). 언론사가 밝힌 때가 없으면 잡힌 때로 본다. 주소에 적힌 날보다 사흘 넘게 늦게 잡힌 옛 기사는 None."""
    t = pd.Timestamp(a[4] or a[0]) + pd.Timedelta(hours=9)
    caught = pd.Timestamp(a[0]) + pd.Timedelta(hours=9)
    m = re.search(r"(20\d\d)[/-]?([01]\d)[/-]?([0-3]\d)", a[3])
    if m:
        try:
            if abs((caught.normalize() - pd.Timestamp("-".join(m.groups()))).days) > 3:
                return None
        except ValueError:
            pass
    return None if abs((caught - t).days) > 3 else str(t.date())


def alike(a, b):
    """두 제목이 같은 일을 다루는가. 두 글자씩 끊은 조각이 얼마나 겹치는지로 본다."""
    cut = lambda t: {t[i:i + 2] for i in range(len(t) - 1)}  # noqa: E731
    a, b = (cut(re.sub(r"[^가-힣A-Za-z0-9]", "", x)) for x in (a, b))
    return len(a & b) / max(1, min(len(a), len(b))) > .5


def add(have, got, find, since):
    """회사마다의 기사 [날, 언론사, 제목, 주소]에 새 기사를 더한다. 새 것부터 KEEP개. 같은 날이면 그 회사 이름으로 시작하는 제목을 앞에 둔다. 같은 일을 다룬 기사는 먼저 나온 하나만 둔다."""
    for a in got:
        press, title = PRESS.get(a[1]), TAIL.sub("", a[2]).strip()
        day = when(a)
        if not press or not day or day < since or len(title) < 8 or not a[3].startswith("http"):
            continue
        for n in find(title)[:3]:  # 넷 이상을 늘어놓은 제목은 앞의 셋만
            v = have.setdefault(n, [])
            if not any(x[3] == a[3] or alike(x[2], title) for x in v):
                v.append([day, press, title, a[3].replace(":443", "").replace("http://", "https://")])
    out = {n: sorted((x for x in v if x[0] >= since), key=lambda x: (x[0], re.sub(r"^\[[^\]]*\]\s*", "", x[2]).startswith(n)), reverse=True)[:KEEP] for n, v in have.items()}
    return {n: v for n, v in out.items() if v}


def every(got, find, since):
    """새로 받은 회사 기사 [회사, 날, 언론사, 제목, 주소] 모두. 무슨 일인지 나눌 때(happened.py) 쓴다. 겹친 것은 거기서 묶는다."""
    out = {}
    for a in got:
        press, title, day = PRESS.get(a[1]), TAIL.sub("", a[2]).strip(), when(a)
        if press and day and day >= since and len(title) >= 8 and a[3].startswith("http"):
            for n in find(title)[:3]:
                out.setdefault((n, title), [n, day, press, title, a[3].replace(":443", "").replace("http://", "https://")])
    return list(out.values())


def notices(key, begin, end, firms, get=None):
    """회사 → 공시 [날, 이름, 접수번호]. firms는 {DART 회사 번호: 이름}."""
    more = {"get": get} if get else {}
    got = {}
    for kind in "ABI":
        page = 1
        while True:
            r = rows("list.json", key, bgn_de=f"{begin:%Y%m%d}", end_de=f"{end:%Y%m%d}", pblntf_ty=kind, page_no=page, page_count=100, **more)
            for x in r:
                if n := firms.get(x["corp_code"]):
                    got.setdefault(n, []).append([f"{x['rcept_dt'][:4]}-{x['rcept_dt'][4:6]}-{x['rcept_dt'][6:]}", re.sub(r"\s+", " ", x["report_nm"]).strip(), x["rcept_no"]])
            if len(r) < 100:
                break
            page += 1
    return {n: sorted(v, key=lambda x: x[2], reverse=True)[:5] for n, v in got.items()}


def main(argv=None):
    p = argparse.ArgumentParser()
    for k in ("stocks", "dart", "old", "out"):
        p.add_argument(f"--{k}", type=Path, required=k in ("stocks", "out"))
    p.add_argument("--days", type=float, help="기사를 이만큼 앞부터 새로 훑는다. 안 적으면 지난번에 이어서")
    p.add_argument("--fresh", type=Path, help="이번에 새로 받은 회사 기사를 모두 적을 파일")
    a = p.parse_args(argv)
    read = lambda f: json.loads(f.read_text(encoding="utf-8")) if f and f.exists() else {}  # noqa: E731
    names, dart, old, now = read(a.stocks)["종목"], read(a.dart).get("회사", {}), read(a.old), pd.Timestamp.now(tz="UTC").tz_localize(None).floor("15min")
    since = str((now + pd.Timedelta(hours=9) - pd.Timedelta(days=DAYS)).date())
    begin = now - pd.Timedelta(days=a.days or DAYS) if a.days or "훑은 때" not in old else max(pd.Timestamp(old["훑은 때"]) - pd.Timedelta(hours=1), now - pd.Timedelta(days=DAYS))
    find, t = finder([n for n in names if not re.search(r"\d?우[A-C]?$|스팩", n)], CALLED), begin
    have = {n: [x for x in v if n in find(x[2])] for n, v in old.get("기사", {}).items()}  # 잇는 규칙을 고치면 쌓아 둔 것에도 들어맞게
    fresh = []
    while t <= now:  # 하루씩 받아 잇는다
        to = min(t + pd.Timedelta(hours=23, minutes=45), now)
        got = many(t, to)
        have = add(have, got, find, since)
        fresh += every(got, find, since)
        print(f"{t} ~ {to}: 한국어 기사 {len(got):,}개, 기사가 있는 회사 {len(have)}곳", flush=True)
        t = to + pd.Timedelta(minutes=15)
    out = {"만든 때": now_kst().isoformat(timespec="minutes"), "훑은 때": str(now), "출처": SOURCE, "기사": have, "공시": old.get("공시", {}), "일": old.get("일", {})}
    if a.fresh:
        a.fresh.write_text(json.dumps(fresh, ensure_ascii=False), encoding="utf-8")
    if key := os.environ.get("DART_KEY", "").strip():
        today = now_kst()
        out["공시"] = notices(key, today - pd.Timedelta(days=DAYS), today, {v[0]: n for n, v in dart.items()})
        print("공시가 있는 회사", len(out["공시"]))
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(a.out.stat().st_size, "바이트")
    return 0


if __name__ == "__main__":
    sys.exit(main())
