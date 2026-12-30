# M04_PaperTrading — 모의투자 기반 전략 검증·개선·생애주기 관리 모듈

`M03_Strategy`에서 식별한 투자전략(`SM01`~`SM05` 및 하위 `S2Mxx`)의 유효성을 **실제 시장 데이터(`M01_Scraper`) 기반 모의투자(Paper Trading)**로 검증하고, 시장 국면(Regime)별 유/불리를 평가하며, 전략 개선·신규 전략 식별·무효 전략 퇴출을 수행하는 모듈입니다.

## 핵심 역할

1. **모의투자 환경 구성 (`paper_env.py`)**: Look-ahead bias 차단(t+1 체결), 동적 슬리피지(ADTV 대비 주문 비중), 수수료·세금, 유동성 상한(ADTV 5%), MDD 서킷 브레이커를 반영한 가상 계좌 시뮬레이터.
2. **시나리오 검증 (`scenario_engine.py`)**:
   - **대표적 시나리오 (5종)**: 상승 추세(Bull), 하락 침체(Bear), 스태그플레이션(Stagflation), 횡보 박스권(Sideways), 고변동성 로테이션(High-Vol Rotation).
   - **예외적 시나리오 (4종)**: 플래시 크래시/유동성 경색(Flash Crash), 금리 쇼크(Rate Shock), 환율 위기(FX Crisis), 어닝 갭다운 쇼크(Earnings Gap).
   - **M01 실데이터 연동**: `M01_Scraper`의 글로벌 시세·환율·거시 지표 및 캐시 데이터를 공급받아 시나리오를 구성.
3. **신규 시장 움직임 탐지 및 주기적 트라이얼 (`regime_detector.py`)**:
   - 시장에서 새로운 움직임(변동성 급등, 꼬리 위험 2.5σ+, 낙폭 가속 등)을 포착하면 자동으로 신규 시나리오 피처를 생성·등록.
   - 수학적·통계적 근거로 산출된 주기(**14일 롤링 이상 탐지 트라이얼 / 90일 워크포워드 재보정**) 및 이벤트 트리거(`M03` 전략 변경 또는 시장 이상 발생 시 즉시 실행) 지원.
4. **전략 평가서 작성 및 생애주기 관리 (`lifecycle_manager.py`)**:
   - 전략별 평가서(Markdown/JSON) 자동 생성 (`reports/`).
   - 성과 기준에 따라 `ACTIVE`(유지) / `WATCH`(관찰) / `IMPROVE`(파라미터 개선) / `RETIRE`(퇴출) / `NEW_CANDIDATE`(신규 전략 제안) 판정.

## 디렉터리 구조

```text
M04_PaperTrading/
├── README.md
├── docs/
│   ├── Paper_Trading_Methodology.md      # 모의투자 전문지식 (체결, 비용, 지표, OOS 검증)
│   ├── Scenario_Catalog.md               # 대표/예외 시나리오 명세 및 주기 계산 근거
│   ├── Market_Regime_Detection.md        # 시장 국면 분류 및 신규 시나리오 식별 피처
│   └── Strategy_Lifecycle_Governance.md  # 전략 평가, 개선, 신규 식별, 퇴출 거버넌스
├── scripts/
│   ├── run_paper_trading.py              # 통합 CLI 진입점
│   └── m04_core/                         # 핵심 엔진 패키지
├── .agents/
│   ├── skills/                           # 5개 에이전트 스킬
│   └── agents/                           # 3개 전문 에이전트 정의
├── scenarios/                            # 동적 등록된 신규 시나리오 저장소
├── reports/                              # 생성된 전략 평가서 (MD/JSON)
└── tests/                                # 단위·통합·성능 벤치마크 테스트
```

## 빠른 시작

```powershell
# 1. 전체 트리거 확인 (M03 변경 여부 및 주기적 트라이얼 도래 여부)
python scripts/run_paper_trading.py check-triggers

# 2. 전체 M03 전략 모의투자 검증 및 평가서 생성 (오프라인/캐시 기반 빠른 실행)
python scripts/run_paper_trading.py validate --source auto --save-report

# 3. M01 실데이터 기반 시장 국면 탐지 및 신규 시나리오 식별 트라이얼
python scripts/run_paper_trading.py trial --tickers "NASDAQ:NVDA,KRX:005930,SP:SPX"

# 4. 저성과 전략 파라미터 개선 시뮬레이션
python scripts/run_paper_trading.py improve --strategy S2M03_GARP_Earnings_Momentum

# 5. 테스트 및 벤치마크 실행
python -m unittest discover -s tests -v
```
