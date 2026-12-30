"""활용신청을 받은 포털 자료가 열렸는지, 무엇이 어떤 모양으로 오는지 본다. .github/workflows/portal.yml이 손으로 시켰을 때만 부른다.

    python -m facts.portal                     # KNOWN을 모두 한 번씩
    python -m facts.portal "1360000/…?a=1 …"   # 적은 것만(빈칸이나 줄로 나눔)

인증키(DATA_GO_KR_KEY)는 환경 변수로 받고, 찍는 글에서는 지운다. 받은 자료는 저장하지 않는다. 실행 기록은 누구나 보므로 공개 자료만 부를 것.
"""

import os
import re
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from analyst.sources.base import now_kst, service_key
from part5_money.realty_fetch import http_get, scrub

HOSTS = {"apis": "https://apis.data.go.kr/", "odcloud": "https://api.odcloud.kr/api/", "ekape": "http://data.ekape.or.kr/openapi-data/service/user/grade/"}  # 축산물품질평가원은 자기 서버로 준다


def known(now):
    day = lambda n=0: f"{now - timedelta(days=n):%Y%m%d}"  # noqa: E731
    hour = f"{now - timedelta(hours=now.hour % 3 + 1):%Y%m%d%H}"
    kma = "pageNo=1&numOfRows=5&dataType=JSON"
    return {
        "청약(아파트)": "odcloud:ApplyhomeInfoDetailSvc/v1/getAPTLttotPblancDetail?page=1&perPage=2",
        "청약(주택형)": "odcloud:ApplyhomeInfoDetailSvc/v1/getAPTLttotPblancMdl?page=1&perPage=2",
        "청약(남은 집)": "odcloud:ApplyhomeInfoDetailSvc/v1/getRemndrLttotPblancDetail?page=1&perPage=2",
        "장바구니": "apis:B552845/recent/price?pageNo=1&numOfRows=3&returnType=json",
        "금": "apis:1160100/GetGeneralProductInfoService_V3/getGoldPriceInfo_V3?pageNo=1&numOfRows=4&resultType=json",
        "특보 현황": f"apis:1360000/WthrWrnInfoService/getPwnStatus?{kma}",
        "특보 코드": f"apis:1360000/WthrWrnInfoService/getPwnCd?{kma}&fromTmFc={day(5)}&toTmFc={day()}",
        "태풍 목록": f"apis:1360000/TyphoonInfoService/getTyphoonInfoList?{kma}&fromTmFc={day(3)}&toTmFc={day()}",
        "자외선": f"apis:1360000/LivingWthrIdxServiceV5/getUVIdxV5?{kma}&time={hour}",
        "꽃가루": f"apis:1360000/HealthWthrIdxServiceV3/getPinePollenRiskIdxV3?{kma}&time={day()}06",
        "약국": "apis:B552657/ErmctInsttInfoInqireService/getParmacyFullDown?pageNo=1&numOfRows=2",
        "병의원": "apis:B552657/HsptlAsembySearchService/getHsptlMdcncFullDown?pageNo=1&numOfRows=2",
        "달걀": f"ekape:consumerPriceDaily?standYmd={day(1)}&judgeKind=9903",
        "달빛어린이병원": "apis:B552657/HsptlAsembySearchService/getBabyListInfoInqire?pageNo=1&numOfRows=2",
    }


def split(spec):
    """「apis:경로?변수」를 (주소, 변수)로. 정해 둔 곳 밖으로는 부르지 않는다."""
    m = re.fullmatch(r"(?:(\w+):)?([\w/.-]+)(?:\?(.*))?", spec)
    if not m or (m[1] or "apis") not in HOSTS or ".." in m[2]:
        raise ValueError(f"부를 수 없는 주소: {spec}")
    return HOSTS[m[1] or "apis"] + m[2].lstrip("/"), dict(urllib.parse.parse_qsl(m[3] or "", keep_blank_values=True))


def look(spec, key, get=http_get, most=1500):
    url, params = split(spec)
    try:
        text = get(url, {"serviceKey": key} | params, tries=2)
    except Exception as e:  # noqa: BLE001 — 하나가 막혀도 나머지를 본다
        text = f"{type(e).__name__}: {e}"
    return re.sub(r"\s+", " ", scrub(text, key))[:most]


def main(argv=None):
    key = service_key()
    if key is None:
        print("건너뜀 — 인증키 없음")
        return 0
    said = " ".join(sys.argv[1:] if argv is None else argv).split()
    want = {s: s for s in said} or known(now_kst())
    most = int(os.environ.get("MOST") or 1500)
    with ThreadPoolExecutor(6) as ex:
        for name, text in zip(want, ex.map(lambda s: look(s, key, most=most), want.values())):
            print(f"\n### {name}\n{text}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
