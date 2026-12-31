"""자주 묻는 질문의 답을 수집 실행마다 미리 셈해 둔다. 첫 화면과 질문 화면이 계산 도구를 받지 않고 바로 보여 준다.

    python -m analyst.ask.ready --collected store --out store/ask/ready.json
    python -m analyst.ask.ready --now now --more more      # 「지금」 분야만. 지금 값과 함께 now/ready.json으로 낸다(snapshots.yml)

답은 셈한 날(한국 날짜)에만 쓴다. 「오늘」 「어제」가 든 질문이 많아, 날이 바뀌면 화면이 이 파일을 버리고 직접 셈한다.
"""

import argparse
import json
import re
from pathlib import Path
from types import SimpleNamespace

from ..sources.base import now_kst
from . import data as data_mod, home, live, warn
from .easy import LIVE_ASKS, finish
from .web import reply

# 큰 갈래 → 작은 갈래 → 질문. 화면이 이 순서로 보여 준다. 첫 화면은 작은 갈래마다 앞의 셋만 먼저 보이고 나머지는 「더 보기」를 누르면 나온다. site/answer.js의 ASKS와 같아야 한다.
# 새 자료를 더하면 맞는 작은 갈래에 넣고, 없을 때만 갈래를 새로 만든다. 갈래마다 index.html의 카드(NOW)와 site/view.js의 그림(MODES)도 있어야 한다(tests/test_ask_page.py · test_stage.py가 확인)
QUESTIONS = {
    "전기": {
        "사용량": ["오늘 전기 얼마나 쓰고 있어?", "내일 전기 얼마나 쓸까?", "앞으로 일주일 예측은?", "지금 전력 예비율 얼마야?", "작년에 전기 제일 많이 쓴 날은?", "해마다 수요가 늘고 있어?", "작년 여름과 겨울 비교", "추운 날 전기를 더 써?", "전기를 어디에 가장 많이 써?"],
        "도매가격": ["내일 도매가격 예측은?", "SMP가 뭐야?", "해마다 도매가격 추이", "작년과 올해 1월 도매가격 비교"],
        "발전원": ["어제 원자력 비중은?", "내일 태양광 많이 나올까?", "태양광 비중이 늘고 있어?", "원자력이랑 석탄 중에 뭐가 더 많아?", "주말에 석탄 발전 덜 해?", "태양광은 몇 시에 제일 많이 나와?"],
        "요금": ["이번 달 전기 300kWh 썼는데 요금 얼마야?", "1500W 히터 하루 5시간 켜면 전기요금 얼마 나와?", "누진세 몇 kWh부터야?", "전기요금 10만 원이면 몇 kWh 쓴 거야?", "전기장판 하루 8시간 켜면 전기요금 얼마 나와?", "전기요금 아끼는 법 알려줘", "공장 전기는 몇 시가 제일 비싸?"],
        "전기차": ["인천에 전기차 몇 대야?", "전기차가 가장 많은 도시는?", "송도에 빈 충전기 있어?"]},
    "집값": {
        "매매": ["인천 집값 요즘 어때?", "서울 34평 아파트 얼마야?", "인천에서 집값이 제일 많이 오른 동은?", "많이 오른 동 집값이 계속 올라?", "땅값 많이 올랐어?", "미분양이 가장 많은 시도는?"],
        "전월세": ["서울 원룸 월세 얼마야?", "인천 전세 얼마야?", "인천에서 전세가율이 높은 구는?", "전세가율이 가장 높은 시도는?", "집을 샀으면 전세보다 나았어?"],
        "대출": ["5억 집 사면 한 달에 얼마 갚아?", "송도 아파트 사면 한 달에 얼마 갚아?", "월 150만 원씩 갚으면 얼마까지 빌려?", "3억 빌리면 30년 동안 한 달에 얼마 갚아?", "금리가 1%p 오르면?", "송도 대신 부평에 살면?", "송도에서 전세 대신 집을 사면?", "3억 빌리면 30년 말고 20년 동안 갚으면?"],
        "청약": ["인천 청약 일정 알려줘", "이번 주 청약 뭐 있어?", "무순위 청약 있어?", "청약 당첨자 발표 언제야?"],
        "앞으로": ["인천 집값 앞으로 오를까?", "서울 집값 앞으로 오를까?", "부평구 집값 앞으로 오를까?"]},
    "경제": {
        "주가지수": ["코스피 요즘 어때?", "코스닥 요즘 어때?", "코스피 사고팔면 돈 벌 수 있어?"],
        "회사 주가": ["삼성전자 주가 얼마야?", "현대차 주가 어때?", "시가총액이 가장 큰 회사는?", "삼성전자 배당 얼마야?", "한국전력 영업이익은?", "영업이익이 가장 많은 회사는?"],
        "환율": ["오늘 환율 얼마야?", "엔화 환율 얼마야?", "환율 작년보다 올랐어?"],
        "금": ["금 한 돈 얼마야?", "금값 작년보다 올랐어?", "금값 5년 전보다 얼마나 올랐어?"],
        "금리": ["대출 금리 요즘 몇 퍼센트야?", "기준금리 얼마야?", "예금 금리 올랐어?", "3억 빌리면 한 달 이자 얼마야?", "고정금리랑 변동금리 뭐가 더 낮아?", "한국이랑 미국 금리 차이는?", "저축은행 예금 금리 얼마야?"],
        "기름값": ["부평구에서 제일 싼 주유소는?", "기름값 지난달보다 내렸어?", "경유 얼마야?"],
        "장바구니": ["달걀 한 판 얼마야?", "장바구니 물가 어때?", "요즘 싼 과일 뭐야?", "한 달 전보다 많이 오른 채소는?", "삼겹살 가격 올랐어?", "배추 얼마야?"],
        "일과 물가": ["요즘 실업률 얼마야?", "물가 작년보다 얼마나 올랐어?", "라면값 많이 올랐나?", "작년보다 전기 요금 오른 거야?", "요즘 제일 많이 오른 먹거리는?", "물가가 가장 많이 오른 지역은?", "내년 최저임금 얼마야?", "월급 평균 얼마야?", "혼자 살면 한 달 생활비 얼마야?", "나라 빚 얼마야?", "실업률이 가장 높은 시도는?"]},
    "날씨": {
        "예보": ["내일 비 와?", "내일 추워?", "내일 서울 추워?", "주말에 비 와?", "내일 바람 세?", "내일 체감온도는?"],
        "지난 날씨": ["어제 날씨 어땠어?", "어제 제일 추운 곳은 어디야?", "작년에 제일 추웠던 날은?", "작년에 제일 더웠던 날은?"],
        "미세먼지": ["지금 미세먼지 어때?", "내일 서울 미세먼지 어때?", "지난 주말 미세먼지 어땠어?", "이번 달 미세먼지 나쁨인 날 며칠이야?", "미세먼지가 가장 심한 지역은?", "부평구 공기 좋아졌어?", "미세먼지 심한 날 전기 더 써?"],
        "해 뜨는 때": ["내일 해 몇 시에 떠?", "오늘 해 몇 시에 져?", "낮이 가장 긴 날은 언제야?"],
        "특보와 자외선": ["지금 기상특보 있어?", "오늘 자외선 지수 어때?", "인천에 내려진 특보 있어?", "태풍 와?", "꽃가루 심해?"]},
    "동네": {
        "인구": ["송도에 사람 얼마나 살아?", "인구가 가장 많이 늘어난 도시는?", "송도는 어떤 동네야?", "인천에서 아이 키우기 좋은 동네는?", "서울에서 혼자 살기 좋은 동네는?", "인천에서 부모님 모시기 좋은 동네는?", "부평이랑 계양 중에 어디가 살기 나아?", "젊은 사람이 많고 전세가 3억 아래인 동네는?", "월세 싸고 20대 많은 동네는?", "부평구랑 연수구 인구 비교", "맞벌이 부부 얼마나 돼?", "인구가 줄어든 동네는 집값도 내렸어?", "젊은 사람이 가장 많은 동네는?", "1인 가구가 가장 많은 시도는?", "외국인이 가장 많은 시도는?", "빈집이 가장 많은 시군구는?", "부평구 어린이집 몇 개야?"],
        "출생": ["아기가 가장 많이 태어나는 곳은?", "요즘 태어난 아기 많은 구는?", "내년에 아기가 더 많이 태어날까?", "출산율이 어떻게 변했어?", "작년에 결혼한 사람 몇 명이야?"],
        "가게와 일자리": ["인천에서 카페가 제일 많은 동은?", "강남구에 일하는 사람이 몇 명이야?", "일자리가 가장 많은 곳은?"],
        "역과 학교": ["인천에서 지하철역 가까운 동네는?", "연수구 초등학교 몇 개야?", "송도에서 가장 가까운 지하철역은?", "서울에서 전세 4억 이하이고 지하철역 가까운 동네는?", "공원이 가장 많은 구는?", "인천에서 소아과 가까운 동네는?"],
        "병원과 안전": ["인천에 응급실 몇 곳이야?", "송도에서 가장 가까운 응급실은?", "교통사고 사망자가 줄었어?", "화재가 가장 많은 시도는?", "의사가 가장 적은 시도는?"],
        "밤과 휴일": ["부평구에 지금 문 연 약국 있어?", "송도에서 일요일에 하는 소아과는?", "인천에 달빛어린이병원 어디 있어?", "부평구에 공휴일에 여는 약국 있어?", "연수구 밤 10시에 여는 약국 있어?"],
        "축제와 장날": ["이번 주말 축제 어디서 해?", "모란시장 장날 언제야?", "산천어축제 언제야?", "부평구에 일요일에 여는 도서관 있어?", "서울에 월요일에 여는 박물관은?", "정선 오일장 언제 서?", "가평에서 가까운 휴양림은?"],
        "예산": ["부평구 예산 얼마야?", "재정자립도가 가장 높은 시는?", "부평구 복지 예산 얼마야?", "인천에서 예산이 가장 많은 구는?", "부평구랑 연수구 예산 비교", "1인당 예산이 가장 많은 군은?"]},
    "지금": {
        "붐비는 곳": ["지금 홍대 붐벼?", "지금 서울에서 제일 붐비는 곳은?", "강남역은 언제 한산해?", "한강공원 중에 한산한 곳은?"],
        "차와 자전거": ["송도에 빈 충전기 있어?", "수원에 빈 주차장 있어?", "여의도에 자전거 남아 있어?"],
        "공항": ["인천공항 출국장 지금 얼마나 기다려?", "인천공항 주차장 자리 있어?"],
        "도서관과 민원실": ["성남 도서관에 자리 있어?"]},
    "예상": {
        "내일과 이번 주": ["내일 전기 얼마나 쓸까?", "내일 도매가격 예측은?", "내일 추워?", "내일 태양광 많이 나올까?", "내일 서울 미세먼지 어때?"],
        "몇 달 뒤": ["인천 집값 앞으로 오를까?", "내년에 아기가 더 많이 태어날까?"],
        "맞힌 기록": ["어제 예측 맞았어?", "전기 예측은 얼마나 맞아?", "도매가격 예측은 얼마나 맞아?"]},
}
HERE = re.compile("홍대|서울|강남|한강|송도|수원|여의도|인천|성남")  # 「지금」의 질문이 말한 곳
ASKED = list(dict.fromkeys(q for subs in QUESTIONS.values() for qs in subs.values() for q in qs if q not in LIVE_ASKS and not re.search("지금 문 연|특보|태풍|꽃가루", q)))  # 여기서 미리 셈할 것. 지금 값의 질문은 build_now가 셈한다


def reader(files, *folders):
    """모자란 파일을 폴더들에서 찾아 읽어 넣으며 다시 부르는 함수. 아무 데도 없으면 못 받은 것으로 둔다."""
    def take(f):
        while True:
            try:
                return f()
            except live.Missing as need:
                for name in need.args:
                    path = next((p for p in (Path(f) / name for f in folders) if p.exists()), None)
                    files.put(name, path.read_text(encoding="utf-8") if path else "")
    return take


def found(folder):
    """「오늘의 발견」에서 이어 물을 질문(dashboard/finds.json). 날마다 달라진다. 파일이 없거나 깨졌으면 없는 것으로 둔다."""
    try:
        d = json.loads((Path(folder) / "dashboard/finds.json").read_text(encoding="utf-8"))
        return [f["물음"] for f in [*d["오늘"], *d.get("소식", []), *d["요즘"], *(f for fs in d["동네"].values() for f in fs)]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def build(data, now, folder=None):
    """folder는 data 브랜치를 받아 둔 곳. 기름값 · 환율 · 월세처럼 물을 때 받는 파일(ask/*.json)을 여기서 읽는다."""
    out = {}
    if folder:
        data.live = live.Files()
    take = reader(data.live, folder) if folder else lambda f: f()
    for q in dict.fromkeys([*ASKED, *(found(folder) if folder else [])]):
        try:
            out[q] = take(lambda: reply(q, data, now.date()))  # noqa: B023 — 그 자리에서 부른다
            if home.mine(q) and not (data.town and data.town.find(q)[0]):
                out[q]["지역마다"] = True  # 설정에서 동네를 고른 사람에게는 화면이 이 답 대신 그 동네의 답을 셈한다(home.py)
        except Exception as err:  # noqa: BLE001 — 하나가 깨져도 나머지는 낸다. 빠진 질문은 화면이 직접 셈한다
            print(f"::warning::미리 셈하지 못함: {q} ({type(err).__name__}: {err})")
    return {"만든 시각": f"{now:%Y-%m-%d %H:%M}", "날": f"{now:%Y-%m-%d}", "기간": data.coverage_text().split("\n"), "분야": QUESTIONS, "답": out}


def build_now(folder, now, *more):
    """「지금」 질문들의 답과 첫 화면 「지금」 탭의 재료. more는 data 브랜치의 파일(ask/dust.json)을 받아 둔 곳."""
    files, out = live.Files(), {}
    take = reader(files, folder, *more)
    for q in [*LIVE_ASKS, "태풍 와?", "꽃가루 심해?"]:
        r = finish(take(lambda: warn.reply(q, SimpleNamespace(town=None, live=files), now) or live.reply(q, files, now)), q)  # noqa: B023 — 그 자리에서 부른다
        if r["됨"]:
            out[q] = r | ({"지역마다": True} if home.mine(q) and not HERE.search(q) else {})
    return {"만든 시각": f"{now:%Y-%m-%d %H:%M}", "답": out, "지금": take(lambda: live.board(files, now))}


def main(argv=None):
    p = argparse.ArgumentParser(description="자주 묻는 질문의 답 미리 셈하기")
    p.add_argument("--collected", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--now", type=Path)
    p.add_argument("--more", type=Path, nargs="*", default=[])
    a = p.parse_args(argv)
    if a.now:
        a.out, out = a.now / "ready.json", build_now(a.now, now_kst(), *a.more)
    else:
        out = build(data_mod.load(a.collected), now_kst(), a.collected)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"미리 셈한 답: {len(out['답'])}개, {a.out} ({a.out.stat().st_size / 1024:.0f}KB)")


if __name__ == "__main__":
    main()
