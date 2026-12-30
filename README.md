# TradingHarness

`M01_Scraper` ~ `M06_Monitor` 6개 금융상품 분석·전략·모의투자·실거래 집행·모니터링 모듈을 단일 하니스로 통합한 퀀트 트레이딩 파이프라인입니다.  
다중 레슨런(M04 모의투자 재귀 루프 · M05 월별 실투자 피드백 · M06 모니터링 메모리/업그레이드)을 통한 **재귀적 전략 개선**과 **엄격한 실거래 안전 가드(데이터 출처 격리, 멱등키, 잔고 대사, 킬스위치, 파일 락)**를 제공합니다.

---

## 사용자가 해야 할 일 (필수 체크리스트)

1. **환경 변수(`.env`) 설정**
   - `M01_Scraper/.env.example`을 복사해 `M01_Scraper/.env`를 생성하고 본인의 API 키를 입력합니다.
   - 모의투자(`paper`) 기본 모드: `KIS_APP_KEY`, `KIS_APP_SECRET`, `KIS_PAPER_ACCOUNT_NO`, `ECOS_API_KEY` 등.
   - 실거래 전환 시에만 `KIS_TRADING_MODE=live`, `KIS_ACCOUNT_NO`, `KIS_ACCOUNT_PRDT_CD`를 추가 설정합니다. (`.env`는 `.gitignore`에 의해 Git 업로드에서 제외됩니다.)

2. **Python 환경 및 의존성 준비**
   - Python 3.11+ 환경(또는 `M01_Scraper/.venv`)에서 `M01_Scraper/requirements-libs.txt` 등 필요 패키지를 설치합니다.

3. **GitHub 새 저장소 생성 및 업로드**
   ```bash
   cd TradingHarness
   git status                  # .env, .cache/, reports/, state/*.json이 포함되지 않는지 반드시 확인
   git add .
   git commit -m "feat: initialize TradingHarness (M01-M06)"
   git remote add origin https://github.com/<YOUR_USER>/<YOUR_REPO>.git
   git branch -M main
   git push -u origin main
   ```

4. **실거래 전 안전 점검 절차**
   - 통합 상태 및 계약 검증: `python -B scripts/run_harness.py status`
   - 전체 회귀 테스트 통과 확인: `python -B scripts/run_harness.py test-all`
   - 입금 확인(`confirm-deposit`) → 자본 배분(`allocate`) → Dry-Run(`execute`) 결과 검토 후에만 `--live --submit-api`를 수동으로 실행합니다.
   - 비상 정지 시 `M05_InvestmentExecutor/state/kill_switch.json`에 `{"active": true, "reason": "manual"}`을 기록하거나 환경변수 `M05_KILL_SWITCH=1`을 설정하면 모든 실거래 전송이 즉시 차단됩니다.

---

## 아키텍처 (M01 ~ M06)

| 모듈 | 역할 | 핵심 진입점 |
| --- | --- | --- |
| `M01_Scraper` | 국내/해외 시세·거시·공시·뉴스·수급 데이터 수집 | `scrapers/` |
| `M02_Analyzer` | SM01~SM06 정량·정성·선행·거시·혁신 인과 분석 | `SM01_Geographic/` ~ `SM06_Innovation_Causal_Analysis/` |
| `M03_Strategy` | SM01~SM06 전략 룰, 유니버설 리스크 규칙, 전 경계 계약 감사 | `scripts/run_strategy.py`, `scripts/check_m01_m02_contract.py` |
| `M04_PaperTrading` | 시나리오·레짐 기반 모의투자 백테스트 및 재귀 라이프사이클 | `scripts/run_paper_trading.py`, `scripts/m04_core/recursive_loop.py` |
| `M05_InvestmentExecutor` | 자본 배분, 한국 세금/수수료 모델, KIS 주문·청산 예약·월별 평가 | `scripts/run_executor.py` |
| `M06_Monitor` | 동적 스케줄러, 사이클 락/백오프 디스패처, 한은 기준금리 대비 성과평가 | `scripts/monitor_cycle.py`, `scripts/upgrade_manager.py` |

---

## 다중 레슨런 기반 재귀적 개선 루프

TradingHarness는 세 계층의 레슨런을 보존하고 통합 집계합니다.

1. **M04 모의투자 재귀 루프** (`M04_PaperTrading/scripts/m04_core/recursive_loop.py`): 시나리오·레짐별 반복 시뮬레이션 및 `recursive_lessons_learned_*.md` 생성.
2. **M05 월별 실투자 피드백** (`M05_InvestmentExecutor/scripts/m05_core/monthly_evaluator.py`, `state/executor_lessons.json`): 세후 실전 성과를 M04 모의평가보다 우선 반영해 `live_strategy_overrides.json` 및 M03 지침 갱신.
3. **M06 모니터링 메모리 & 업그레이드** (`M06_Monitor/scripts/lessons_memory.py`, `upgrade_manager.py`): 수익/손실 요인 기록 및 OOS+백테스트 검증·장 마감 후 스냅샷 해시 기반 업그레이드/롤백.
4. **루트 통합 집계기**: `python -B scripts/lessons_aggregator.py --json` (또는 `python -B scripts/run_harness.py lessons`)으로 3개 모듈의 레슨런 현황을 한 번에 조회합니다.

---

## 안전 불변조건 (Safety Invariants)

* **데이터 출처 격리 (`data_origin`)**: 모든 바/피처 레코드는 `LIVE | CACHE | SYNTHETIC | FALLBACK` 중 하나를 강제하며, `SYNTHETIC`과 `FALLBACK`은 `M05` 집행 및 `M06` 성과평가·업그레이드 진입 시 `DataOriginGuardError`로 차단됩니다.
* **집행 안전장치 (M05)**: 실거래는 기본 비활성화(`live=False, dry_run=True`)이며, 주문 단위 SHA-256 멱등키로 중복 주문을 방지하고, `kill_switch.json`·`m06_block_signal.json`·잔고/분할익절 대사 불일치(`ReconciliationError`) 시 즉시 차단됩니다.
* **오케스트레이션 안전장치 (M06)**: `CycleFileLock`으로 중복 사이클 기동을 차단하고, 서브프로세스 타임아웃·지수 백오프 재시도 후 실패 시 M05 차단 플래그를 자동 전파합니다. 장중 업그레이드 여부는 Fail-Close로 판단하며 스냅샷 SHA-256 무결성을 검증합니다.

---

## 통합 CLI 및 스킬·에이전트 구조

### 루트 CLI (`scripts/run_harness.py`)
```bash
python -B scripts/run_harness.py status       # 모듈, 킬스위치, M01~M06 계약 상태 점검
python -B scripts/run_harness.py test-all     # 전체 계약 감사 + M03~M06 테스트 일괄 실행
python -B scripts/run_harness.py lessons      # M04/M05/M06 다중 레슨런 통합 집계
python -B scripts/run_harness.py cycle        # M06 모니터링 사이클 (기본 dry-run)
```

### 스킬 & 에이전트 카탈로그
* **루트 통합 오케스트레이션 (`.agents/`)**:
  * 스킬: `trading-harness-ops` (`SKILL.md`)
  * 에이전트: `harness-orchestrator.md`, `recursive-improver.md`
* **모듈별 도메인 스킬/에이전트**: `M01_Scraper/.agents/`(4 스킬), `M02_Analyzer/.agents/`(3 스킬), `M03_Strategy/.agents/`(7 스킬), `M04_PaperTrading/.agents/`(5 스킬, 3 에이전트), `M05_InvestmentExecutor/.agents/`(5 스킬, 2 에이전트), `M06_Monitor/.agents/`(1 스킬) — 각 모듈의 실행 스크립트와 결합된 기존 구조를 유지합니다.
