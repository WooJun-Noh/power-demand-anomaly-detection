"""나라의 살림을 보여 주는 공식 통계(실업률, 월급, 물가, 혼자 사는 집, 미분양, 사교육비 …)를 KOSIS 지표에서 받아 작은 표 하나로 낸다. .github/workflows/openapi.yml이 부른다.

    python -m facts.figures --old old_figures.json --out figures.json

지표를 더하려면 WANT에 한 줄, 질문을 알아듣는 말은 analyst/ask/figures.py의 TOPICS에 한 줄을 적는다.
못 받은 지표는 지난번 것을 그대로 둔다. 하루에 한 번만 받는다(지표 102개, 하루 한도 1,000번).
"""

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from analyst.sources.base import now_kst, service_key
from part5_money.realty_fetch import scrub

from .openapi import kosis

# 이름: (단위, 전국 지표 번호, 시도 지표 번호, 곱할 수). 곱할 수는 「천명」을 「명」으로 바꾸는 데 쓴다
WANT = {
    "실업률": ("%", 277, 278, 1), "청년 실업률": ("%", 292, None, 1), "고용률": ("%", 282, 283, 1), "청년 고용률": ("%", 294, None, 1), "노인 고용률": ("%", 284, None, 1),
    "취업자": ("명", 248, 249, 1000), "실업자": ("명", 253, 254, 1000), "자영업자": ("명", 303, None, 1000),
    "월급": ("만원", 309, None, 1), "정규직 월급": ("만원", 310, None, 1), "비정규직 월급": ("만원", 311, None, 1),
    "소비자물가": ("지수", 437, None, 1), "생활물가": ("지수", 462, None, 1),
    "가구 소득": ("만원", 222, None, 1e-4), "가구 소비": ("만원", 2175, None, 1e-4), "가구 자산": ("만원", 233, None, 1), "가구 빚": ("만원", 1308, None, 1),
    "가계대출": ("억원", 674, 675, 10), "1인당 지역내총생산": ("만원", 425, 426, .1), "경제성장률": ("%", 418, None, 1), "소비자심리지수": ("지수", 401, None, 1),
    "수출": ("억달러", 724, None, 1e-5), "수입": ("억달러", 725, None, 1e-5),
    "1인가구 비율": ("%", 202, 203, 1), "1인가구": ("가구", 205, 204, 1),
    "미분양": ("호", 876, 875, 1), "주택보급률": ("%", 871, 872, 1), "1인당 주거면적": ("㎡", 2348, 2310, 1),
    "사교육비": ("만원", 993, None, 1), "초등학생 사교육비": ("만원", 994, None, 1), "중학생 사교육비": ("만원", 995, None, 1), "고등학생 사교육비": ("만원", 996, None, 1), "사교육 참여율": ("%", 997, None, 1),
    "유치원생": ("명", 961, 962, 1), "초등학생": ("명", 967, 968, 1), "중학생": ("명", 973, 974, 1), "고등학생": ("명", 979, 980, 1), "초등학교": ("곳", 965, 966, 1),
    "유치원": ("곳", 959, 960, 1), "중학교": ("곳", 971, 972, 1), "고등학교": ("곳", 977, 978, 1), "초등학교 교사": ("명", 969, 970, 1), "중학교 교사": ("명", 975, 976, 1), "고등학교 교사": ("명", 981, 982, 1),
    "흡연율": ("%", 832, None, 1), "남자 흡연율": ("%", 833, None, 1), "여자 흡연율": ("%", 834, None, 1), "음주율": ("%", 841, None, 1), "비만율": ("%", 751, None, 1), "고혈압": ("%", 754, None, 1), "당뇨병": ("%", 757, None, 1), "암 환자": ("명", 772, None, 1),
    "교통사고 사망자": ("명", 2322, 944, 1), "교통사고": ("건", 2320, 945, 1),
    "외국인": ("명", 2347, 2301, 1), "기초생활수급자": ("명", 853, 854, 1), "자동차": ("대", 2273, None, 1), "쌀 소비량": ("kg", 505, None, 1),
    "1인당 전력소비": ("kWh", 649, None, 1), "전력판매": ("GWh", 650, None, 1), "주택용 전력": ("GWh", 651, None, 1), "산업용 전력": ("GWh", 653, None, 1), "상업용 전력": ("GWh", 656, None, 1),
    "교육용 전력": ("GWh", 652, None, 1), "농사용 전력": ("GWh", 654, None, 1), "가로등 전력": ("GWh", 657, None, 1), "심야 전력": ("GWh", 655, None, 1),
    "전세가율": ("%", 879, 880, 1), "주택 착공": ("호", 2454, 2455, 1), "땅값": ("지수", 1052, None, 1),
    "맞벌이 비율": ("%", 305, 306, 1), "독거노인 비율": ("%", 171, None, 1), "고령인구 비율": ("%", 170, None, 1), "평균 나이": ("세", 106, None, 1), "인구밀도": ("명", 134, 133, 1), "다문화 가구": ("가구", 214, 215, 1),
    "1인가구 소비": ("만원", 2315, None, 1e-4), "4인가구 소비": ("만원", 2402, None, 1e-4), "농가 소득": ("만원", 225, None, .1), "1인당 국민소득": ("만원", 420, None, 1), "온라인쇼핑": ("억원", 1959, None, .01),
    "비정규직 비율": ("%", 296, None, 1), "근로시간": ("시간", 315, None, 1), "실업급여": ("명", 2160, None, 1), "산업재해 사망자": ("명", 957, None, 1),
    "화재": ("건", 946, 947, 1), "화재 사망자": ("명", 948, 949, 1), "지진": ("번", 1083, None, 1), "규모 3 이상 지진": ("번", 1084, None, 1),
    "스트레스": ("%", 766, None, 1), "걷기 실천율": ("%", 847, None, 1), "청소년 흡연율": ("%", 835, None, 1), "의사": ("명", 43, 2386, 1), "간호사": ("명", 802, 2352, 1),
    "독서량": ("권", 1017, None, 1), "스마트폰 과의존": ("%", 1275, None, 1), "청소년 스마트폰 과의존": ("%", 1272, None, 1),
    "특허": ("건", 1014, None, 1), "나라 빚": ("조원", 699, None, 1), "나라 빚 비율": ("%", 700, None, 1), "온실가스": ("백만톤", 91, None, 1),
}
MONTHLY_RATE = ("땅값",)  # 달마다 몇 % 올랐는지만 나오는 것. 이어 곱해 첫 달 앞을 100으로 둔 지수로 바꾼다
QUARTER = ("가구 소득", "가구 소비", "경제성장률", "1인가구 소비", "4인가구 소비")  # 때의 뒤 두 자리가 달이 아니라 분기인 것
KEEP, SIDE_KEEP = 264, 37  # 달마다의 값은 전국 스물두 해, 시도 세 해까지


def chain(s):
    """{때: 그달에 오른 %} → {때: 지수}."""
    out, now = {}, 100.0
    for t in sorted(s):
        now *= 1 + s[t] / 100
        out[t] = round(now, 3)
    return out


def one(key, name, get=None):
    unit, whole, side, times = WANT[name]
    more = {"get": get} if get else {}
    fix = lambda v: round(v * times, 4) if times != 1 else v  # noqa: E731
    drop = lambda s: {t: v for t, v in s.items() if v or name != "주택보급률"}  # 조사하지 않은 해(2005~2009년, 세종은 2014년까지)가 0으로 온다  # noqa: E731
    tidy = lambda s, n: {t: int(x) if (x := fix(v)) == int(x) else x for t, v in sorted(drop(s).items())[-n:]}  # noqa: E731
    got = kosis(key, whole, KEEP, **more)
    whole = got.get("전국") or next(iter(got.values()))
    out = {"단위": unit, "전국": tidy(chain(whole) if name in MONTHLY_RATE else whole, KEEP)}
    if side:
        at = kosis(key, side, SIDE_KEEP, **more)
        last = max(t for s in at.values() for t in s)
        out["시도"] = {k: tidy(s, SIDE_KEEP) for k, s in at.items() if k not in ("전국", "계", "합계", "총계") and last in s}
    out["때"] = "분기" if name in QUARTER else "년" if len(max(out["전국"])) == 4 else "월"
    return out


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    key = service_key()
    if key is None:
        print("건너뜀 — 인증키 없음")
        return 0
    old = json.loads(a.old.read_text(encoding="utf-8")) if a.old and a.old.exists() else {}
    out, bad = dict(old.get("지표", {})), []

    def step(name):
        for again in range(3):  # 이 서버는 가끔 대답 없이 연결을 끊는다
            try:
                return name, one(key, name)
            except Exception as e:  # noqa: BLE001 — 하나가 실패해도 나머지는 낸다
                why = scrub(f"::warning::{name}: {type(e).__name__} {e}"[:300], key)
                time.sleep(3 * again + 2)
        bad.append(name)
        print(why, flush=True)
        return name, None

    with ThreadPoolExecutor(4) as ex:
        out |= {k: v for k, v in ex.map(step, WANT) if v}
    out = {k: out[k] for k in WANT if k in out}
    a.out.write_text(json.dumps({"본 날": now_kst().date().isoformat() if not bad else old.get("본 날", ""), "지표": out}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"지표 {len(out)}개, 못 받은 것 {bad}, {a.out.stat().st_size:,}바이트")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
