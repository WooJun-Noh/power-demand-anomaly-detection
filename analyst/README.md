# analyst — 종합 데이터 분석 프로그램

궁금한 것을 물으면 미리 연결해 둔 공공데이터에서 필요한 것을 받아 분석하고 보고서를 내는 프로그램입니다. 전력 이상탐지(`part3_tool/detect.py`)가 첫 분석기입니다.

## 단계

| 단계 | 이름 | 완성 기준 |
| --- | --- | --- |
| 1 | 매일 혼자 돈다 | 수요(매시간) · ASOS 시간자료 · 태양광(매일)이 `data` 브랜치에 쌓이고, 7일 연속 사람 손 없이 성공 |
| 2 | 어제 보고서 | 매일 「어제 이상 구간과 일조 · 태양광으로 본 이유」가 자동으로 올라옴 |
| 3 | 대시보드 | GitHub Pages에서 최근 30일 그래프 · 이상 이력 · 보고서 목록 |
| 4 | 질문하면 답한다 | Claude API가 원천 · 기간 · 분석을 고르고, 숫자는 코드가 냄 |
| 5 | 원천 늘리기 | 수집기 플러그인을 더해도 다른 코드는 그대로 |

지금은 1단계입니다.

## 1단계 — 수집

| 원천 | 모듈 | 언제 | 비고 |
| --- | --- | --- | --- |
| 한국전력거래소 현재전력수급현황 | `sources/kpx_now.py` | 매시 7분 | 날짜로 과거를 받는 API가 없어 직접 쌓음 |
| 한국전력거래소 지역별 시간별 태양광 발전량 | `sources/kpx_solar.py` | 매일 09:40 KST, 어제 | |
| 기상청 ASOS 시간자료 | `sources/kma_asos.py` | 매일 09:40 KST, 어제 | 1편과 같은 97개 지점(`sources/asos_stations.csv`) |

응답은 해석하지 않고 원본 그대로 `data` 브랜치의 `raw/<원천>/<날짜>.jsonl`에 쌓습니다. 실제 응답 모양을 본 뒤 해석 코드를 붙입니다. 코드는 `main`, 자료는 `data` 브랜치에 두어 `main` 이력이 자료 커밋으로 채워지지 않게 했습니다.

```bash
python -m analyst.collect hourly --out data
python -m analyst.collect daily  --out data --date 2026-12-15
python -m unittest discover -s tests      # 가짜 응답으로 시험
```

### 설정 (저장소 Settings › Secrets and variables › Actions)

- Secret `DATA_GO_KR_KEY`: 공공데이터포털 일반 인증키(Decoding)
- Variable `KPX_NOW_URL`(선택): 현재전력수급현황 요청 주소가 바뀌었을 때만 넣습니다. 기본값은 `https://apis.data.go.kr/B552115/sukub5mMaxDatetime2`입니다.

키가 없으면 수집을 건너뛰고 성공으로 끝납니다.
