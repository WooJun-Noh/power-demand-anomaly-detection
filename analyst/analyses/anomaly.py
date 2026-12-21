"""분석기 플러그인 1 — 전력 이상탐지. part3_tool/detect.py의 방법 A를 그대로 쓴다.

「어제」를 판정할 때는 그날까지의 자료만 넘긴다. 매일 아침 실제로 돌릴 때는 미래 자료가 없기 때문이다.
그래서 기준선은 앞 4주의 같은 요일·같은 시각(3주 이상 있어야 함)이 되고,
detect.py를 1년 전체에 한 번 돌린 결과(앞뒤 4주)와는 다를 수 있다. 차이는 check_report.py로 센다.
"""

import sys
from pathlib import Path

import pandas as pd

TOOL = Path(__file__).resolve().parents[2] / "part3_tool"
if str(TOOL) not in sys.path:
    sys.path.insert(0, str(TOOL))

import detect  # noqa: E402
from check_weather import read_asos  # noqa: E402


def load_year_csv(path):
    """한국전력거래소 시간별 전국 전력수요량 CSV(가로형) → 시각별 시리즈."""
    return detect.to_series(detect.read_any(Path(path)))


def load_weather(path):
    """기상청 ASOS 일자료 CSV → 날짜별 전국 평균 일조 · 기온 표."""
    return read_asos(path)[0]


def judge_day(x, day, weather=None, country="KR", scale="global"):
    """day(그날 0~23시)의 시간별 판정 표. x와 weather는 그날까지만 잘라 쓴다. scale은 z의 분모(detect.residual_scale)."""
    day = pd.Timestamp(day).normalize()
    end = day + pd.Timedelta(hours=23)
    d = detect.classify(x[:end], country, scale=scale)
    if weather is not None:
        d = detect.add_weather(d, day=weather[:day])
    d = d.loc[day:end].copy()
    d["이유"] = d["이유"].str.replace("앞뒤 4주", "앞 4주", regex=False)  # 뒤쪽 자료가 아직 없음
    return d


CONFIRM_DAYS = 28  # 앞뒤 4주가 다 찬 날: 기준선이 detect.py 1년 전체 실행과 같은 날들로 만들어짐


def judge_confirmed(x, today, weather=None, country="KR", scale="global"):
    """today까지의 자료로 today-28일을 판정한다(앞뒤 4주 기준선 · 「확정」)."""
    today = pd.Timestamp(today).normalize()
    day = today - pd.Timedelta(days=CONFIRM_DAYS)
    d = detect.classify(x[:today + pd.Timedelta(hours=23)], country, scale=scale)
    if weather is not None:
        d = detect.add_weather(d, day=weather[:today])
    return day, d.loc[day:day + pd.Timedelta(hours=23)]


def segments(d):
    return detect.segments(d)


# ---------- 비교용: z의 분모를 시각마다 따로 낸 판정 ----------
# 기본 판정은 전체 표준편차(global) 그대로다. 시각별(hour)은 LEAD 건물에서 F1이 나았지만(check_scale.py)
# 전국 수요에는 정답이 없어, 보고서 · 대시보드에 나란히만 싣고 「시각별에서만 걸린 시간」을 따로 표시한다
# [우준 결정 2026-12-21]. 몇 달 쌓인 뒤 그 시간들이 의미 있었는지 보고 기본값을 정한다.

def only_hour(base, hour):
    """시각별 방식에서만 「이상」인 시간의 표(hour 쪽 값). base · hour는 같은 시간 범위의 판정 표."""
    h = hour.reindex(base.index)
    mask = (h["분류"] == "이상") & (base["분류"] != "이상")
    return h[mask]


def only_global(base, hour):
    """전체 방식에서만 「이상」인 시간의 표(base 쪽 값)."""
    h = hour.reindex(base.index)
    return base[(base["분류"] == "이상") & (h["분류"] != "이상")]


LIMIT_NOTE = detect.LIMIT_NOTE
