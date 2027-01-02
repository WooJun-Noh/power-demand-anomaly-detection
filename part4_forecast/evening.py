"""내일부터의 지역별 날씨 예상을 자정까지 기다리지 않고 저녁에 낸다.

자정 뒤에 쓰는 네 예보(미국 · 유럽 · 유럽의 AI 모델 · 미국 평균)는 모두 전날 저녁 8시 3분이면 나와 있고, 모델이 배우는 관측도 그사이에 늘지 않는다.
그래서 저녁에 내도 자정 뒤에 낸 것과 같다. 저녁에 「내일 비 와?」를 물으면 이틀 앞이 아니라 하루 앞의 예상으로 답하게 된다.
파일 이름(<만든 날>)은 예상이 시작하는 날이다. 저녁에 낸 것은 내일부터이므로, 읽는 쪽은 join()으로 오늘 치를 앞 파일에서 가져와 잇는다.

    python part4_forecast/evening.py        # 지금 낼 날(YYYY-MM-DD)을 적는다. collect-run.yml이 부른다
"""

import sys
import urllib.request
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
FROM = 20  # 시(KST)
LAST = 186  # 이레 뒤까지 쓰는 마지막 시간. 이것이 올라왔으면 앞의 것도 다 있다


def now():
    return pd.Timestamp.now("Asia/Seoul").tz_localize(None)


def there(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
            return r.status == 200
    except OSError:
        return False


def ready(run):
    """run일에 시작한 네 예보가 끝까지 올라왔는가."""
    import fetch_gfs
    import sky_mix
    return all(there(u) for u in (fetch_gfs.URL.format(d=run, h=LAST) + ".idx", sky_mix.GEFS.format(d=run, h=LAST) + ".idx", sky_mix.EURO.format(d=run, h=LAST) + ".index", sky_mix.SMART.format(d=run, h=LAST) + ".index"))


def target(at, ok=ready):
    """at에 낼 예상의 첫날. 저녁이고 예보가 다 나왔으면 내일, 아니면 오늘."""
    day = at.normalize()
    return day + pd.Timedelta(days=1) if at.hour >= FROM and ok(day) else day


def join(files, read, today=None):
    """가장 새 파일의 표(첫 색인이 날짜). 그것이 내일부터이면 오늘 치를 바로 앞 파일에서 가져와 앞에 잇는다."""
    today, t = today or now().normalize(), read(files[-1])
    if pd.Timestamp(files[-1].stem) <= today or len(files) < 2:
        return t
    old = read(files[-2])
    at = old.index.get_level_values(0)
    return pd.concat([old[(at >= today) & (at < pd.Timestamp(files[-1].stem))], t])


if __name__ == "__main__":
    print(f"{target(now()):%Y-%m-%d}")
