# 전략 생애주기 거버넌스 (Strategy Lifecycle Governance)

## 1. 전략 상태 머신 (Lifecycle State Machine)

`M03_Strategy`의 각 전략(`S2Mxx`)은 모의투자 검증 결과에 따라 다음 상태 중 하나로 분류됩니다.

```text
[INCUBATING / NEW_CANDIDATE] ──(검증 통과)──▶ [ACTIVE]
                                                │   ▲
                       (일부 국면 저조 / 경고)  ▼   │ (모니터링 회복)
                                              [WATCH]
                                                │
                       (대표 국면 Sharpe < 0.3) ▼
                                             [IMPROVE] ──(OOS 개선 성공)──▶ [ACTIVE]
                                                │
                       (개선 실패 / 예외국면 파산) ▼
                                              [RETIRE] (퇴출)
```

## 2. 판정 기준 (Quantitative Decision Rules)

모든 전략은 **대표 시나리오(5종) + 예외 시나리오(4종) + 발견 시나리오** 전체에 대해 평가됩니다.

| 판정 상태 | 정량 기준 | 후속 조치 |
|---|---|---|
| **`ACTIVE` (유지)** | 대표 시나리오 평균 Net Sharpe $\ge 0.50$, 대표 승률 $\ge 45\%$, 예외 시나리오 최악 MDD $> -25\%$ | 현행 파라미터 유지 및 실전 후보군 편입 |
| **`WATCH` (관찰)** | 대표 평균 Sharpe $0.20 \sim 0.50$ 또는 특정 국면에서 뚜렷한 약점 노출 | 불리한 국면에서 노출 축소 권고, 차기 트라이얼 집중 관찰 |
| **`IMPROVE` (개선 대상)** | 대표 평균 Sharpe $< 0.20$ 이거나 Profit Factor $< 1.05$ | **자동 파라미터 최적화(Walk-Forward IS/OOS 70:30)** 수행 후 개선안 제시 |
| **`RETIRE` (퇴출)** | (a) 개선 후에도 대표 평균 Sharpe $< 0.0$ 및 Profit Factor $< 0.90$, 또는 (b) 예외 시나리오에서 계좌 파산급 손실(MDD $\le -35\%$) 발생 | 전략 무효화(`RETIRE`) 권고 및 `M03_Strategy` 비활성화 대상 보고 |

## 3. 신규 투자전략 식별 (`NEW_CANDIDATE`)

특정 시장 국면 또는 새로 발견된 시나리오(`DISC_*`)에서 **기존 M03 전략 전부가 유효한 성과(Sharpe $\ge 0.4$)를 내지 못하는 공백(Coverage Gap)**이 탐지되면, 해당 국면의 특성(예: 고변동 평균회귀, 급락 후 변동성 돌파 등)에 맞는 **신규 전략 후보(`NEW_CANDIDATE`)**를 자동으로 식별·제안합니다.

## 4. 전략 평가서 (Strategy Evaluation Report)

평가서는 전략별로 다음 항목을 포함하여 Markdown 및 JSON으로 생성됩니다.
- 전략 ID, 소속 대분류(`SM01`~`SM05`), 데이터 출처, 검증 일시
- 종합 판정(`ACTIVE` / `WATCH` / `IMPROVE` / `RETIRE`) 및 핵심 사유
- 시나리오별 성과 매트릭스 (Net Return, Sharpe, Sortino, MDD, Win Rate, Profit Factor, Turnover)
- 유리한 시장 상황(Favorable Regimes) vs 불리한 시장 상황(Unfavorable Regimes)
- 개선 권고사항 또는 신규 파라미터 제안 (IS vs OOS 검증 결과 포함)

## 5. 재귀적 생애주기 루프 및 레슨런 (Recursive Loop & Lessons Learned)

`recursive_loop.py`는 단일 평가에서 끝나지 않고, 매 이터레이션마다 **새로운 데이터 윈도우**로 재검증을 수행하며 평가 기준 자체를 진화시킵니다.

1. **이터레이션별 데이터 변형**: 시나리오 유형(Bull, Bear, Stagflation, Sideways, High-Vol, Tail-Risk)은 동일하게 유지하되, 매 이터레이션마다 `M01` 이동 윈도우(`shift`) 및 시드·충격 시점을 변경하여 과적합을 방지합니다.
2. **이전 평가 정당성 감사 (Audit & Lessons Learned)**: 이터레이션 $k$에서는 직전 이터레이션 $k-1$의 `ACTIVE` / `IMPROVE` / `WATCH` 판정이 신선한 데이터에서도 정당했는지 검증하고, 과도하게 엄격하거나 느슨한 임계치(`EvaluationCriteria`)를 안전 범위 내에서 자동 보정합니다.
3. **무한루프 방지 브레이크포인트 (`LoopBreakpoints`)**:
   - `MAX_ITERATIONS_REACHED`: 최대 이터레이션 횟수(기본 5회) 도달 시 종료
   - `CONVERGENCE_REACHED`: 연속 2회(`patience=2`) 판정 및 평가 기준 변화가 없을 때 조기 수렴 종료
   - `NO_ACTIVE_STRATEGIES_LEFT`: 활성 전략 풀이 최소치(1개) 미만일 때 종료
   - `TIME_BUDGET_EXCEEDED`: 최대 실행 시간(기본 30초) 초과 시 종료
