# S2M01 | 재무제표 분석 (Financial Statement Analysis)

> **요약:** 손익계산서, 재무상태표, 현금흐름표를 입체적으로 교차 검증해 기업의 수익성·재무안정성·이익의 질(Earnings Quality)을 진단합니다.

## 핵심 분석 원칙
- **다기간 추세 분석**: 단일 분기 수치가 아닌 최소 **3~5개년(또는 8~12분기)** 추세와 `YoY / QoQ` 변화율을 함께 추적합니다.
- **발생주의 왜곡(Accrual Anomaly) 탐지**: 회계상 순이익이 급증하는데 영업활동현금흐름(`OCF`)이 정체하거나 음수라면 매출채권 과다 계상·재고 누적·분식 리스크를 우선 의심합니다.
- **운전자본 회전율 교차 검증**: 매출 성장률보다 `매출채권(DSO)`이나 `재고자산(DIO)` 증가율이 가파르면 '밀어내기 매출' 또는 수요 둔화 신호입니다.

## 주요 판단 기준 (Benchmarks)
| 지표 | 계산식 | 건전 / 우량 기준 | 경고 신호 (Red Flag) |
| :--- | :--- | :--- | :--- |
| **현금전환율** | `OCF / 순이익` (또는 `OCF / 영업이익`) | `≥ 1.0` | 지속적으로 `< 0.8` |
| **영업이익률(OPM)** | `영업이익 / 매출액` | 업종 평균 상회 & 우상향 | 매출 증가에도 OPM 하락 |
| **유동비율** | `유동자산 / 유동부채` | `≥ 150%` (최소 100%+) | `< 100%` (단기 유동성 경색) |
| **이자보상배율** | `영업이익 / 이자비용` | `≥ 5.0x` | `< 1.5x` (한계기업 위험) |

## 하위 모듈 & 실행
- [S3M01_Income_Statement](S3M01_Income_Statement/S3M01_Income_Statement.md)
- [S3M02_Balance_Sheet](S3M02_Balance_Sheet/S3M02_Balance_Sheet.md)
- [S3M03_Cash_Flow](S3M03_Cash_Flow/S3M03_Cash_Flow.md)

```powershell
python SM02_Quantitative_Analysis/sm02_quant.py --ticker KRX:005930 --corp-code 00126380 --mode statements
```
