# analyst — 종합 데이터 분석 프로그램

궁금한 것을 물으면 미리 연결해 둔 공공데이터에서 필요한 것을 받아 분석하고 보고서를 내는 프로그램입니다. 전력 이상탐지(`part3_tool/detect.py`)가 첫 분석기입니다.

## 단계

| 단계 | 이름 | 완성 기준 |
| --- | --- | --- |
| 1 | 매일 혼자 돈다 | 수요(매시간) · ASOS 시간자료 · 태양광(매일)이 `data` 브랜치에 쌓이고, 7일 연속 사람 손 없이 성공 |
| 2 | 어제 보고서 | 매일 「어제 이상 구간과 일조 · 태양광으로 본 이유」가 자동으로 올라옴 |
| 3 | 대시보드 | GitHub Pages에서 최근 30일 그래프 · 이상 이력 · 보고서 목록 |
| 4 | 질문하면 답한다 | 계획기가 원천 · 기간 · 분석을 고르고, 빠진 날은 그 자리에서 받고, 숫자는 코드가 냄 |
| 5 | 원천 늘리기 | 수집기 플러그인을 더해도 다른 코드는 그대로 |

1~4단계가 돌고 있습니다. 판정은 자료가 쌓이는 2027-01-06 무렵부터 나옵니다.

## 1단계 — 수집

| 원천 | 모듈 | 언제 | 비고 |
| --- | --- | --- | --- |
| 한국전력거래소 현재전력수급현황 | `sources/kpx_now.py` | 매시 7분 | 날짜로 과거를 받는 API가 없어 직접 쌓음 |
| 한국전력거래소 오늘전력수급현황 | `sources/kpx_today.py` | 매시 7분 · 23:57 | 오늘 0시부터의 5분 값. 그날 파일을 덮어씀 |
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
- Variable `KPX_NOW_URL`(선택): 현재전력수급현황 요청 주소가 바뀌었을 때만 넣습니다. 기본값은 `https://apis.data.go.kr/B552115/sukub5mMaxDatetime2/getSukub5mMaxDatetime2`입니다.

키가 없으면 수집을 건너뛰고 성공으로 끝납니다.

## 2단계 — 어제 보고서

```bash
python -m analyst.report --demand 수요.csv --asos ASOS_일자료.csv --date 2025-11-10 --out reports
python -m analyst.check_report 수요.csv     # 어제 판정과 1년 전체 판정을 견줌(약 2분)
```

보고서 한 장에 두 판정을 싣습니다.

- **어제 판정(잠정)**: 매일 아침에는 뒤쪽 자료가 없어 앞 4주 같은 요일·같은 시각으로만 기준선을 만듭니다.
- **4주 전 확정 판정**: 앞뒤 4주가 다 찬 날을 detect.py와 같은 기준선으로 다시 판정합니다.

2025년 전국 수요(1편 데이터)에서 시간 단위로 견준 결과입니다(`check_report.py`, 2026-12-16).

| | 1년 전체 detect.py 「이상」 | 이 판정 「이상」 | 둘 다 |
| --- | --- | --- | --- |
| 어제 판정(잠정), 1/1~12/31 | 75 | 196 | 26 |
| 4주 전 확정 판정, 1/1~12/3 | 71 | 38 | 38 |

- 잠정에서만 난 170시간 중 118시간이 7월(60)과 9월(58)입니다. 더워지고 서늘해지는 때 앞쪽만 보는 기준선이 늦게 따라오기 때문입니다(1편이 `center=True`를 고른 이유와 같음). 그래서 잠정 판정은 확정으로 다시 봅니다.
- 확정 판정은 detect.py가 「이상」이 아니라고 한 시간을 「이상」으로 낸 적이 없고, 「이상」 71시간 중 33시간을 놓쳤습니다. 놓친 것은 주로 1~5월입니다. z의 분모(차이의 표준편차)를 그날까지의 자료로 내는데, 연초에는 겨울 자료만 있어 분모가 큽니다(3월 말 5,937MW · 연말 4,760MW). 자료가 1년 넘게 쌓이면 이 차이는 줄어듭니다.

### 매일 실행

매일 09:40 KST 회차가 어제의 태양광 · ASOS를 받은 뒤 `data` 브랜치 `reports/<어제>.md`를 냅니다. 수요는 `raw/kpx_today`의 5분 값을 시간마다 평균한 것(10개 미만인 시간은 비움)이고, 앞에 2025년 연간 파일(`analyst/history/kpx_2025.csv`)을 이어 z의 분모를 안정시킵니다. 2026-12-16 하루를 2025-12-16과 견주면 시간별 모양과 크기가 거의 같았습니다(정의가 같은지는 2026년 연간 파일로 다시 확인). 같은 요일이 앞으로 3주 쌓이는 2027-01-06 무렵부터 잠정 판정이, 첫날(2026-12-16)의 뒤 4주가 차는 2027-01-13 무렵부터 확정 판정이 나옵니다[추론 — 하루라도 빠지면 늦어짐].

## 3단계 — 대시보드

주소: https://woojun-noh.github.io/power-demand-anomaly-detection/site/dashboard.html

- 수집 실행마다 `python -m analyst.dashboard`가 `data` 브랜치 `dashboard/summary.json`(최근 30일 시간별 수요 · 기준선 · z · 분류, 날마다 요약, 구간, 보고서 목록)을 새로 냅니다.
- `site/dashboard.html`은 그 파일만 raw.githubusercontent.com에서 읽어 그립니다. main에는 자료 커밋이 들어가지 않습니다.
- 마지막 날로부터 28일이 지나지 않은 날은 그날까지의 자료로 본 「잠정」, 지난 날은 앞뒤 4주로 본 「확정」입니다(보고서와 같은 기준).
- `?src=다른.json`을 붙이면 다른 요약 파일로 화면을 시험할 수 있습니다.

ASOS는 2026-12-17 수집분부터 지점마다 시각 · 기온 · 강수 · 풍속 · 습도 · 일조 · 일사 · 적설만 저장합니다(응답 전체는 하루 1.3MB를 넘어 1년이면 0.5GB 가까이 됨). 그 전 파일은 응답 전체 그대로 두고 둘 다 읽습니다.

## 4단계 — 질문하면 답한다

```
질문 ─▶ 계획기 ─▶ 빠진 날 받기 ─▶ 분석(코드) ─▶ 답 쓰기 ─▶ answers/<시각>-<질문>.md
        규칙(본 경로)   ask/fetch.py     요약 · 이상 · 비교 · 날씨관계 · 가격 · 예측   정해진 틀의 문장
        Claude API(선택) SMP · 날씨     analyst/ask/analyses.py              Claude 문장은 숫자 대조
```

- 돌리기: 저장소 Actions › **ask** › Run workflow › 질문 입력. 답은 그 실행의 Summary 화면과 `data` 브랜치 `answers/`, 대시보드 「질문과 답」에 남습니다.
- 명령줄: `python -m analyst.ask "2025년 7월에 평소와 다르게 쓴 시간이 있었어?" [--collected <data 폴더>]`
- 규칙 계획기(`planner.RulePlanner`)가 본 경로입니다. 낱말로 분석을 고르고(예측 · 전망 → 예측, SMP · 가격 · 단가 → 가격, 비교 · 대비 · 차이 → 비교, 기온 · 일조 → 날씨관계, 평소 · 특이 · 달랐 → 이상, 그 밖 → 요약), 날짜 꼴로 기간을 뽑습니다: `YYYY-MM-DD`, `M월 D일(부터 D일)`, `M월 첫째~마지막 주`, `M~N월`, `N분기`, `상반기/하반기`, `봄/여름/가을/겨울`, `지난달/이번 달`, `최근 N일/주/달`, `작년/올해`, `YYYY년`(그해 전체). 기간이 없으면 마지막 4주, 전력·날씨 질문으로 읽히지 않으면 답할 수 없다고 답합니다.
- 알아서 수집(`ask/fetch.py`): 계획한 기간에 저장소에 없는 날을 그 자리에서 받아 `data` 브랜치 `raw/`에 더한 뒤 답합니다. SMP · 하루 전 예측수요는 날짜로 받는 API라 지난 날도 받습니다(한 번에 62일까지, 0건으로 오는 날은 저장하지 않고 다음에 다시 시도). 날씨는 하루에 97번을 불러야 해서 수요가 있는 날 중 빠진 날만 7일까지 받습니다. 시간별 전력수요는 날짜로 받는 API가 없어 받아 올 수 없습니다.
- 가격 · 예측은 한 기간만 봅니다(두 기간 SMP 비교는 아직 없음). 예측은 slfd(육지+제주 예측)를 현재수급 API의 실제 값과 견주므로 정의가 조금 다를 수 있습니다.
- 기간은 분석마다 쓰는 자료가 있는 범위로 코드가 다시 맞춥니다(`planner.check`).
- 자료: 2025년 연간 수요(`analyst/history/kpx_2025.csv`) · 2025년 날씨(`analyst/history/weather_2025.csv`, 1편 ASOS 일자료 97개 지점 평균) + `data` 브랜치에 쌓인 것.
- 완성 기준(설계도): 미리 적은 질문 10개에서 맞는 분석 · 기간을 고른 수. `python -m analyst.ask.check_plans [--holdout]`.

| 질문 묶음 | 규칙을 고치기 전 | 고친 뒤 |
| --- | --- | --- |
| `questions.json` (설계 때 적은 10개) | 7/10 | 10/10 |
| `questions_holdout.json` (규칙을 고치기 전에 새로 적은 10개) | 2/10 | 10/10 |

  둘째 묶음은 규칙을 고치기 전에 적었지만 고칠 때 그 질문들을 보았으므로 완전히 처음 보는 시험은 아닙니다. 실제로 들어오는 질문에서 틀린 것을 모아 다음 묶음으로 씁니다.
- Claude API(선택): Secrets `ANTHROPIC_API_KEY`를 넣으면 계획과 문장을 Claude가 맡고(`ClaudePlanner` · `ClaudeNarrator`), 숫자는 똑같이 코드가 냅니다. 모델은 Variables `ANALYST_MODEL`(기본 `claude-opus-5-5`). 2026-12-16 현재는 키 없이 규칙으로만 씁니다.

## 5단계 — 원천 늘리기

`analyst/collect.py`는 `analyst/sources/` 안에서 `NAME` · `SCHEDULE`(`"hourly"` 또는 `"daily"`) · `collect()`를 가진 모듈을 저절로 찾습니다. 새 원천은 파일 하나(+ 테스트)를 더하면 되고 수집 입구와 워크플로는 고치지 않습니다.

- hourly: `collect(root, key)` — 매시 7분
- daily: `collect(root, key, day)` — 매일 09:40 KST, `day`는 어제
- 공통 도구: `sources/base.py`의 `http_get_json`(재시도) · `fetch_all_pages` · `save_raw`

붙인 원천: `kpx_smp` — KPX 시간별 SMP · 수요예측(15131225, 상세기능 `getSmpWithForecastDemand`). 매일 09:40 회차에서 어제와 오늘 두 날을 받아 `raw/kpx_smp/`에 둡니다. 서비스 이름(`SmpWithForecastDemand`)과 날짜 변수(`date`)는 다른 KPX API 꼴로 정한 것이라[추론], 첫 실행이 실패하면 Variables `SMP_URL` · `SMP_DATE_PARAM`으로 바꿉니다. 응답 칸을 확인한 뒤 「예측 대비 실제」 분석을 붙입니다.
