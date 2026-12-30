# M03_Strategy — 개인·소액투자자 실행형 투자 전략 & 스킬 엔진

`M03_Strategy`는 **`M01_Scraper`(원천 데이터 수집)** 및 **`M02_Analyzer`(정량·정성·거시·선행·혁신/인과 분석)**와 연동해 6개 대분류 전략(`SM01`~`SM06`)과 공통 리스크 관리 규칙을 실행하는 전략 엔진 및 Antigravity 워크스페이스 스킬 모음입니다.

---

## 1. 전체 아키텍처 (`M01 → M02 → M03`)

```text
../M01_Scraper (시세·재무·공시·거시·관세청·논문/국책과제 수집)
       │
       ▼
../M02_Analyzer (SM02 정량 · SM03 정성 · SM04 선행/이벤트 · SM05 거시 · SM06 R&D/인과)
       │
       ▼
M03_Strategy (scripts/m03_core/m01_m02_provider.py)
  ├─ Universal Investment Rules (리스크·MDD·ATR 사이징·순수익·ADTV 한도)
  └─ SM01 ~ SM06 전략 실행 스크립트 & .agents/skills/
```

- **의존성 자동 동기화 규칙 ([AGENTS.md](AGENTS.md))**: 전략 문서나 지표가 추가·수정되면 `scripts/check_m01_m02_contract.py`로 `M01_Scraper`·`M02_Analyzer` 지원 여부를 먼저 감사하고, 누락된 데이터/분석 모듈을 보완한 뒤 테스트를 통과해야 합니다.

---

## 2. 전략 체계 및 배분 가중치

통합 실행기([scripts/run_strategy.py](scripts/run_strategy.py))는 이벤트 드리븐(`SM03`)과 연구·혁신 알파(`SM06`)에 가장 높은 비중(`합산 50%`)을 부여합니다.

| ID | 전략군 | 기본 비중 | 핵심 하위 전략 (`S2M`) | 문서 / 스킬 |
| :--- | :--- | :---: | :--- | :--- |
| **SM01** | 주식 방향성 (`Directional Equity`) | 15% | 퀄리티/가치(+로드맵 병목), 롱+인버스 헤지, GARP·EPS 모멘텀 | [SM01](SM01_Directional_Equity/SM01_Directional_Equity.md) · [SKILL](.agents/skills/sm01-directional-equity/SKILL.md) |
| **SM02** | 글로벌 매크로 (`Global Macro ETF`) | 10% | 4국면 올웨더·듀레이션, 밸류체인·2·3차 뉴스 인과 사슬, FX 환헤지 | [SM02](SM02_Global_Macro_ETF/SM02_Global_Macro_ETF.md) · [SKILL](.agents/skills/sm02-global-macro-etf/SKILL.md) |
| **SM03** | 이벤트 드리븐 (`Event-Driven`) | **25%** | 스핀오프/분할, 자사주 취득·소각 검증, 선행지표(`HS코드 P×Q`·수주), 지수 편입 수급 | [SM03](SM03_Event_Driven/SM03_Event_Driven.md) · [SKILL](.agents/skills/sm03-event-driven/SKILL.md) |
| **SM04** | 시스템 퀀트 (`Systematic Quant`) | 15% | 추세/듀얼 모멘텀, 횡단면 멀티팩터, 평균 회귀 스윙 | [SM04](SM04_Systematic_Quant/SM04_Systematic_Quant.md) · [SKILL](.agents/skills/sm04-systematic-quant/SKILL.md) |
| **SM05** | 변동성·인컴 (`Volatility & Income`) | 10% | 커버드콜/배당 ETF 총수익 평가, 20일 실현변동성 타겟팅 | [SM05](SM05_Volatility_Income/SM05_Volatility_Income.md) · [SKILL](.agents/skills/sm05-volatility-income/SKILL.md) |
| **SM06** | 연구·논문·혁신 알파 (`Research Alpha`) | **25%** | 국책연구과제·펀딩 점유율(예: NPU), 혁신 논문 수혜주 & 로드맵 미인식 병목 | [SM06](SM06_Research_Innovation_Alpha/SM06_Research_Innovation_Alpha.md) · [SKILL](.agents/skills/sm06-research-innovation-alpha/SKILL.md) |
| **공통** | 공통 투자 규칙 (`Universal Rules`) | 필수 게이트 | 단일 손실 0.5~2%, MDD 서킷 브레이커, ATR 사이징, 순수익, ADTV 5% 한도 | [규칙](Universal_Investment_Rules.md) · [SKILL](.agents/skills/m03-universal-rules/SKILL.md) |

---

## 3. 미들·스몰캡 발굴 및 안정성-수익률 밸런싱

- **동적 미들·스몰캡 발굴 (`--cap-tier mid-small`)**: 대형주 고정 목록 대신 `M01_Scraper/scrapers/mid_small_cap_screener.py`로 한국(`1,000억~3조 원`, 일거래대금 `10억 원+`)·미국(`$100M~$5B`, `$1M+`) 종목을 탐색합니다.
- **트렌드 + SM03/SM06 중심 스코어링 (`M02` `screen_mid_small_cap_candidates`)**:
  - **`SM03` (이벤트/선행지표): 25%**
  - **`SM06` (R&D/논문/로드맵 병목): 25%**
  - **스탯 트렌드(분기 EPS/매출 가속도) + 주가 트렌드(이평 정배열·과열 감점): 30%**
  - **정적 밸류/퀄리티 스탯: 20%**
- **안정성 게이트 (`m03_core/universal_rules.py`)**: 손익비 `>= 1.5`, 왕복 비용(수수료·세금·슬리피지) 차감 후 순수익 `> 0`, ADTV `5%` 상한, MDD `-15%` 도달 시 노출도 `25%` 축소.

---

## 4. 빠른 실행 (CLI)

외부 패키지 없이 Python 표준 라이브러리 + `numpy`로 동작합니다.

```powershell
# 1. 전체 전략 데모 실행
python scripts/run_strategy.py --demo --output table

# 2. M01/M02 실데이터 파이프라인 실행 (미들·스몰캡 발굴 모드)
python .agents/skills/sm01-directional-equity/scripts/run_sm01.py --source m01-m02 --cap-tier mid-small --market korea
python .agents/skills/sm04-systematic-quant/scripts/run_sm04.py --source m01-m02 --cap-tier mid-small --market america

# 3. 개별 전략 실행 예시 (SM02 매크로, SM03 이벤트, SM05 인컴, SM06 연구·혁신)
python .agents/skills/sm02-global-macro-etf/scripts/run_sm02.py --source m01-m02 --fx-days 365
python .agents/skills/sm03-event-driven/scripts/run_sm03.py --source m01-m02 --corp-codes 00126380 --hs-code 854231 --country US
python .agents/skills/sm05-volatility-income/scripts/run_sm05.py --source m01-m02 --income-etfs AMEX:JEPI,NASDAQ:JEPQ --target-symbol SPY
python .agents/skills/sm06-research-innovation-alpha/scripts/run_sm06.py --source m01-m02 --tech-keyword "NPU" --peers "SK하이닉스,삼성전자"

# 4. 공통 투자 규칙 단일 종목 검증
python .agents/skills/m03-universal-rules/scripts/check_trade_rules.py --ticker 005930.KS --entry 70000 --target 82000 --stop 65000 --nav 100000000
```

---

## 5. 디렉터리 구조 및 검증

```text
M03_Strategy/
├── AGENTS.md                        # M01/M02 자동 감사·업데이트 규칙
├── README.md                        # 모듈 가이드
├── Retail_Investment_Strategies.md  # 소액투자자 실행 전략 개요
├── Universal_Investment_Rules.md    # 공통 리스크·자본배분 규칙
├── strategy_methods.json            # SM01~SM06 전략·지표 스펙
├── .agents/skills/                  # 7개 실행 스킬 (SKILL.md + scripts/)
├── reports/                         # 전략 실행 시 자동 생성되는 Markdown 보고서 저장소
├── scripts/
│   ├── check_m01_m02_contract.py    # M01/M02 계약·갭 감사 스크립트
│   ├── run_strategy.py              # 통합 전략 실행 CLI
│   └── m03_core/                    # universal_rules, indicators, io_utils, m01_m02_provider
└── tests/
    └── test_strategies.py           # 단위 테스트
```

### 검증 명령어

```powershell
# M01/M02 계약 정합성 감사 (81개 지표 검증)
python scripts/check_m01_m02_contract.py

# 전체 단위 테스트 실행
python -m unittest discover -s tests -v
```
