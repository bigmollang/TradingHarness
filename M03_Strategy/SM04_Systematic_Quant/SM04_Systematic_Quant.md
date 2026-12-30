# SM04 | 시스템 / 팩터 퀀트 (Systematic / Quant — 일·주·월봉)

> **요약:** 초단타가 아닌 일봉·주봉·월봉 단위의 규칙 기반 매매로, Python·API 자동화에 가장 유리한 영역입니다.

## 상세 설명
- 거래비용, 세금, 슬리피지를 반영한 백테스트와 표본 외 검증(Out-of-Sample)이 필수입니다.

## 핵심 지표 / 체크 항목
- `CAGR`
- `MDD`
- `Sharpe Ratio`
- `승률`
- `손익비`

## 하위 전략 구조
- **S2M01** (`S2M01_Trend_Dual_Momentum/`): 시계열 추세 추종 (CTA / Dual Momentum) — 자산 자체의 과거 가격 추세가 일정 기간 이어진다는 성질을 이용합니다.
- **S2M02** (`S2M02_Multi_Factor/`): 횡단면 멀티 팩터 (Cross-Sectional Multi-Factor) — 유니버스 내에서 여러 팩터 점수가 높은 상위 N개 종목을 정기적으로 교체 매매합니다.
- **S2M03** (`S2M03_Mean_Reversion/`): 평균 회귀 (Mean Reversion — 스윙) — 단기 과매도·과매수로 통계적 평균에서 크게 벗어난 자산이 평균으로 돌아오는 성질을 이용합니다.
