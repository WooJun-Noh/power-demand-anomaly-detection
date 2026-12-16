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


def judge_day(x, day, weather=None, country="KR"):
    """day(그날 0~23시)의 시간별 판정 표. x와 weather는 그날까지만 잘라 쓴다."""
    day = pd.Timestamp(day).normalize()
    end = day + pd.Timedelta(hours=23)
    d = detect.classify(x[:end], country)
    if weather is not None:
        d = detect.add_weather(d, day=weather[:day])
    d = d.loc[day:end].copy()
    d["이유"] = d["이유"].str.replace("앞뒤 4주", "앞 4주", regex=False)  # 뒤쪽 자료가 아직 없음
    return d


CONFIRM_DAYS = 28  # 앞뒤 4주가 다 찬 날: 기준선이 detect.py 1년 전체 실행과 같은 날들로 만들어짐


def judge_confirmed(x, today, weather=None, country="KR"):
    """today까지의 자료로 today-28일을 판정한다(앞뒤 4주 기준선 · 「확정」)."""
    today = pd.Timestamp(today).normalize()
    day = today - pd.Timedelta(days=CONFIRM_DAYS)
    d = detect.classify(x[:today + pd.Timedelta(hours=23)], country)
    if weather is not None:
        d = detect.add_weather(d, day=weather[:today])
    return day, d.loc[day:day + pd.Timedelta(hours=23)]


def segments(d):
    return detect.segments(d)


LIMIT_NOTE = detect.LIMIT_NOTE
