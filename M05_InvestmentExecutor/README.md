# M05_InvestmentExecutor — 실투자 집행·세후 정산·전략 피드백 모듈

`M03_Strategy`의 전략과 `M04_PaperTrading`의 모의투자 평가 결과를 바탕으로 **필요 투자금 산정 → 사용자 입금 확인 → 시나리오 기반 자본 배분 → 증권사 API 매매 집행 → 월초 세후 수익률 정산 및 승/패 평가 → Executor 발전 및 M03 전략 거버넌스 피드백**을 수행하는 실투자 실행 모듈입니다.

## 핵심 기능

1. **자본 산정 및 입금 확인 (`capital_allocator.py`)**
   - 활성/후보 전략의 최소 운용 단위, 현금 버퍼(15%~45%), 수수료·세금 예비비(2%)를 합산하여 필요 입금액 산정 및 사용자 입금 요청서 생성.
   - 사용자 입금 피드백 확인 후 실제 입금액 기준으로 `M04` 평가결과 × 현재 시장 국면/시나리오 × `M05` 실투자 우선순위를 반영해 전략별 자본 할당.
2. **실투자 API 점검 및 매매 집행 (`brokerage_client.py`)**
   - `../M01_Scraper/.env` 점검 결과 KIS(`한국투자증권`) App Key/Secret이 설정되어 있으며, 실/모의 주문을 위해 누락된 `KIS_ACCOUNT_NO`, `KIS_ACCOUNT_PRDT_CD`, `KIS_PAPER_ACCOUNT_NO`, `KIS_TRADING_MODE`를 추가함.
   - 안전을 위해 기본값은 `dry-run`/`paper`이며, `--submit-api --live` 명시 시에만 실주문 API 호출.
3. **대한민국 세법 기반 월간 수익률 정산 (`tax_and_fee.py`)**
   - **사용자 근로소득 1억 원(100,000,000 KRW)** 기준 2026년 대한민국 세법(증권거래세 0.20%, 해외주식 연 250만 원 공제 후 22%, 배당소득세 15.4% 및 금융소득 2,000만 원 초과 시 종합과세 누진세율 26.4%~38.5%)과 매매 수수료 반영.
4. **월초 승/패 평가, Executor 레슨런 & M03 전담 거버넌스 (`monthly_evaluator.py`)**
   - 전체 포트폴리오 및 개별 전략별 승/패 판정, 승/패 무관 매월 Executor 자체 평가 및 레슨런 축적.
   - **M05 실투자 평가는 M04 모의투자 평가보다 우선**하며, 평가 기반 전략 분류·개선·신규식별·퇴출 지시는 생성하되 **실제 전략 변경 활동은 `M03_Strategy`에서만 수행**합니다.

## 디렉터리 구조

```text
M05_InvestmentExecutor/
├── README.md
├── docs/
│   ├── Capital_Sizing_and_Allocation.md
│   ├── Korean_Tax_and_Fee_Model.md
│   ├── Brokerage_Execution_and_Risk_Guardrails.md
│   └── Monthly_Evaluation_and_M03_Governance.md
├── scripts/
│   ├── run_executor.py
│   └── m05_core/
├── .agents/
│   ├── skills/ (5개 스킬)
│   └── agents/ (2개 전문 에이전트)
└── tests/
    └── test_executor.py
```

## 빠른 시작

```powershell
# 1. M01 .env 증권사 API 준비 상태 점검
python scripts/run_executor.py check-env

# 2. 투자 필요 금액 산정 및 입금 요청서 생성
python scripts/run_executor.py request-deposit

# 3. 사용자 입금 피드백 확인 및 기록
python scripts/run_executor.py confirm-deposit --confirmed --amount 15000000

# 4. M04 평가 + 현재 시장 시나리오 기반 전략별 자본 배분
python scripts/run_executor.py allocate

# 5. 매매 실행 (기본 dry-run)
python scripts/run_executor.py execute

# 6. 월초 세후 수익률 정산, 승/패 평가, 레슨런 및 M03 지시서 생성
python scripts/run_executor.py evaluate-month --month 2026-12

# 7. 단위 및 통합 테스트 실행
python -m unittest discover -s tests -v
```
