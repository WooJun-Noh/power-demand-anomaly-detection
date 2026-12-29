"""자주 묻는 질문의 답을 수집 실행마다 미리 셈해 둔다. 첫 화면과 질문 화면이 계산 도구를 받지 않고 바로 보여 준다.

    python -m analyst.ask.ready --collected store --out store/ask/ready.json
    python -m analyst.ask.ready --now now      # 「지금」 분야만. 지금 값과 함께 now/ready.json으로 낸다(snapshots.yml)

답은 셈한 날(한국 날짜)에만 쓴다. 「오늘」 「어제」가 든 질문이 많아, 날이 바뀌면 화면이 이 파일을 버리고 직접 셈한다.
"""

import argparse
import json
from pathlib import Path

from ..sources.base import now_kst
from . import data as data_mod, live
from .easy import LIVE_ASKS, finish
from .web import reply

QUESTIONS = {  # 화면이 이 순서로 보여 준다. 첫 화면은 분야마다 앞의 넷만 먼저 보이고 나머지는 「더 보기」를 누르면 나온다. site/answer.js의 ASKS와 같아야 한다
    "전기": ["오늘 전기 얼마나 쓰고 있어?", "내일 전기 얼마나 쓸까?", "내일 도매가격 예측은?", "어제 원자력 비중은?",
           "SMP가 뭐야?", "작년 여름과 겨울 비교", "앞으로 일주일 예측은?", "작년에 전기 제일 많이 쓴 날은?", "해마다 수요가 늘고 있어?",
           "작년과 올해 1월 도매가격 비교", "해마다 도매가격 추이"],
    "지금": LIVE_ASKS,
    "집값": ["인천 집값 요즘 어때?", "인천 집값 앞으로 오를까?", "인천에서 집값이 제일 많이 오른 동은?", "집을 샀으면 전세보다 나았어?", "많이 오른 동 집값이 계속 올라?", "서울 원룸 월세 얼마야?"],
    "동네": ["송도에 사람 얼마나 살아?", "인천에서 카페가 제일 많은 동은?", "젊은 사람이 많고 전세가 3억 아래인 동네는?", "월세 싸고 20대 많은 동네는?", "인구가 줄어든 동네는 집값도 내렸어?", "인구가 가장 많이 늘어난 도시는?", "강남구에 일하는 사람이 몇 명이야?", "부평구랑 연수구 인구 비교", "젊은 사람이 가장 많은 동네는?", "송도는 어떤 동네야?"],
    "생활": ["부평구에서 제일 싼 주유소는?", "오늘 환율 얼마야?", "기름값 지난달보다 내렸어?", "내년에 아기가 더 많이 태어날까?", "인천에 응급실 몇 곳이야?", "아기가 가장 많이 태어나는 곳은?", "출산율이 어떻게 변했어?"],
    "주가": ["코스피 요즘 어때?", "코스닥 요즘 어때?", "코스피 사고팔면 돈 벌 수 있어?", "삼성전자 주가 얼마야?"],
    "날씨": ["내일 비 와?", "내일 추워?", "내일 서울 추워?", "내일 해 몇 시에 떠?", "주말에 비 와?", "어제 날씨 어땠어?", "어제 제일 추운 곳은 어디야?", "추운 날 전기를 더 써?", "작년에 제일 추웠던 날은?", "작년에 제일 더웠던 날은?", "미세먼지가 가장 심한 지역은?"],
}


def reader(files, folder):
    """모자란 파일을 폴더에서 읽어 넣으며 다시 부르는 함수. 폴더에도 없으면 못 받은 것으로 둔다."""
    def take(f):
        while True:
            try:
                return f()
            except live.Missing as need:
                for name in need.args:
                    path = Path(folder) / name
                    files.put(name, path.read_text(encoding="utf-8") if path.exists() else "")
    return take


def build(data, now, folder=None):
    """folder는 data 브랜치를 받아 둔 곳. 기름값 · 환율 · 월세처럼 물을 때 받는 파일(ask/*.json)을 여기서 읽는다."""
    out = {}
    if folder:
        data.live = live.Files()
    take = reader(data.live, folder) if folder else lambda f: f()
    for q in (q for topic, qs in QUESTIONS.items() if topic != "지금" for q in qs):
        try:
            out[q] = take(lambda: reply(q, data, now.date()))  # noqa: B023 — 그 자리에서 부른다
        except Exception as err:  # noqa: BLE001 — 하나가 깨져도 나머지는 낸다. 빠진 질문은 화면이 직접 셈한다
            print(f"::warning::미리 셈하지 못함: {q} ({type(err).__name__}: {err})")
    return {"만든 시각": f"{now:%Y-%m-%d %H:%M}", "날": f"{now:%Y-%m-%d}", "기간": data.coverage_text().split("\n"), "분야": QUESTIONS, "답": out}


def build_now(folder, now):
    """「지금」 질문들의 답과 첫 화면 「지금」 탭의 재료."""
    files, out = live.Files(), {}
    take = reader(files, folder)
    for q in LIVE_ASKS:
        r = finish(take(lambda: live.reply(q, files, now)), q)
        if r["됨"]:
            out[q] = r
    return {"만든 시각": f"{now:%Y-%m-%d %H:%M}", "답": out, "지금": take(lambda: live.board(files, now))}


def main(argv=None):
    p = argparse.ArgumentParser(description="자주 묻는 질문의 답 미리 셈하기")
    p.add_argument("--collected", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--now", type=Path)
    a = p.parse_args(argv)
    if a.now:
        a.out, out = a.now / "ready.json", build_now(a.now, now_kst())
    else:
        out = build(data_mod.load(a.collected), now_kst(), a.collected)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"미리 셈한 답: {len(out['답'])}개, {a.out} ({a.out.stat().st_size / 1024:.0f}KB)")


if __name__ == "__main__":
    main()
