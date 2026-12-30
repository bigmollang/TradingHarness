# 자본 산정, 입금 확인 및 시나리오 기반 전략 배분 명세

`M05_InvestmentExecutor`는 실제 매매에 앞서 필요한 최소·적정 투자금을 산정하고, 사용자 입금 피드백 및 실제 계좌 입금액을 확인한 뒤, **`M04_PaperTrading`의 전략 평가 결과**와 **현재 시장 국면/시나리오**를 결합하여 전략별 자본을 배분합니다.

---

## 1. 투자 필요 금액 산정 (Capital Sizing)

### 1.1 산정 공식
각 활성/후보 전략 $i \in \{1, \dots, N\}$에 대해 최소 운용 단위(바스켓 1회전 가능 금액)와 M04 신뢰도 가중치를 반영하여 필요 자본을 산출합니다.

$$\text{RequiredCapital} = \left( \sum_{i=1}^{N} \text{BaseUnit}_i \times \text{RegimeWeight}_i \right) \times (1 + \text{CashBufferRatio} + \text{CostReserveRatio})$$

- **기본 전략 운용 단위 (`BaseUnit`)**:
  - `SM01` (개별주 방향성): 최소 분산 3~5종목 매수 기준 `3,000,000 KRW`
  - `SM02` (글로벌 매크로 ETF): 자산배분 ETF 4종 기준 `2,000,000 KRW`
  - `SM03` (이벤트 드리븐): 이벤트 바스켓 기준 `2,000,000 KRW`
  - `SM04` (시스템 퀀트): 팩터/모멘텀 리밸런싱 기준 `2,500,000 KRW`
  - `SM05` (변동성/인컴): 커버드콜·변동성 타게팅 ETF 기준 `2,000,000 KRW`
- **현금 버퍼 (`CashBufferRatio`)**: 기본 **15%** (`M03 Universal_Investment_Rules`의 하락장/마진콜 방어 및 물타기 방지용 예비 현금)
- **수수료·세금 예비비 (`CostReserveRatio`)**: 기본 **2%** (매매 수수료, 증권거래세, 환전 스프레드 충당)

### 1.2 사용자 입금 요청 및 피드백 프로토콜
1. **`request-deposit` 실행**: 산정된 총 필요 금액, 전략별 근거, 입금 대상 계좌(`KIS_ACCOUNT_NO` / 모의투자 계좌)를 JSON 및 마크다운 보고서로 생성하여 사용자에게 안내합니다.
2. **사용자 피드백 대기**: 사용자가 입금 완료 여부 및 실제 이체 금액을 회신합니다.
3. **`confirm-deposit` 실행**:
   - API 연동 모드: KIS 잔고조회(`inquire-balance`)로 실제 예수금(주문가능현금)을 교차 검증합니다.
   - 수동/모의 모드: 사용자 입력 금액을 검증하여 입금 원장(`state/deposit_ledger.json`)에 기록합니다.
   - 실제 입금액이 요청액과 다를 경우(부분 입금 등), 실제 입금액 기준으로 비례 축소(Pro-rata Scaling)하여 배분합니다.

---

## 2. M04 평가 × 현재 시장 시나리오 기반 자본 배분

단순 균등 배분이 아니라, **현재 시장이 어떤 시나리오에 부합하는지**와 **M04의 시나리오별/국면별 성과**를 결합해 배분 비중을 결정합니다.

### 2.1 시장 국면 및 시나리오 매칭
`M04_PaperTrading`의 `regime_detector` 및 `M01_Scraper`의 최근 시장 데이터를 이용해 현재 시장을 아래 6대 국면 중 하나로 분류합니다.
- `BULL` (상승 추세)
- `BEAR` (하락 침체)
- `STAGFLATION` (스태그플레이션)
- `SIDEWAYS` (횡보 박스권)
- `HIGH_VOL` (고변동성 로테이션)
- `CRISIS` (유동성 경색 / 금리·환율 쇼크)

### 2.2 전략별 배분 점수 (Allocation Score)
각 전략 $i$의 배분 점수는 다음 요소로 계산됩니다.

1. **Verdict 게이트**:
   - `RETIRE`: 비중 **0%** (즉시 배제)
   - `ACTIVE`: 기본 승수 `1.00`
   - `WATCH`: 기본 승수 `0.60`
   - `IMPROVE`: 기본 승수 `0.35` (단, 현재 국면이 `favorable_regimes`에 속할 경우에만 소액 파일럿 허용; 전 전략 `IMPROVE` 시 상위 스코어 전략 위주로 제한 배분하고 현금 비중 상향)
2. **시나리오 적합도 (`RegimeMatchScore`)**:
   - 현재 국면이 전략의 `favorable_regimes`에 포함되면 `+0.40`
   - `unfavorable_regimes`에 포함되면 `-0.35` (최소 하한 `0.05`)
3. **리스크 조정 성과 (`Sharpe & MDD Penalty`)**:
   - 해당 시나리오의 Sharpe 비율 및 전체 `exc_worst_mdd_pct` 반영
4. **M05 실투자 우선 보정 (`LivePriorityOverride`)**:
   - 직전 월 M05 실투자 평가가 존재하는 전략은 **M04 모의투자 평가보다 우선**하여 승수 보정 (`WIN` +20%, `LOSS` -30%, `RETIRE` 0%).

### 2.3 M03 Universal Rules 제약 준수
- 단일 전략 최대 비중 상한: **35%** (포트폴리오 집중 리스크 방지)
- 최소 현금 유보율: 평시 **15%**, `BEAR`/`CRISIS` 국면 시 **30~50%**로 자동 상향
- 배분 결과는 `state/allocation_plan.json` 및 `reports/allocation_YYYY-MM-DD.md`에 저장됩니다.
