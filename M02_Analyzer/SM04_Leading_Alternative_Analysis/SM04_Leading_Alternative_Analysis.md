# SM04 | 선행지표 및 대안 데이터 분석 (Leading & Alternative Data)

> **요약:** 분기 실적 발표(후행 지표) 이전에 **관세청 수출입 데이터($P \times Q$)**, **수주잔고·공장 가동률(Backlog & Book-to-Bill)**, **컨센서스 EPS 리비전 모멘텀**을 선제 추적해 어닝 서프라이즈 및 주가 변곡점을 포착합니다.

## 기관 선행지표 연쇄 반응 모델 (The Analytical Chain Reaction)
1. **현장 실물 흐름 추적 (`S2M01` 관세청 수출입)**: HS코드별 월간/잠정 수출금액과 중량을 통해 시장 컨센서스보다 4~8주 앞서 `P(ASP)`와 `Q(물량)`의 변곡점을 포착합니다.
2. **매출 가시성 확인 (`S2M02` 수주잔고 & Book-to-Bill)**: 신규 수주가 매출을 초과(`Book-to-Bill > 1.0`)하고 수주잔고 및 가동률이 상승하는지 점검합니다.
3. **시장 기대치 조정 포착 (`S2M03` 컨센서스 리비전 & PEAD)**: 실물 신호가 애널리스트 **EPS 상향 리비전 모멘텀**으로 전이되는 구간을 선점하고, 실적 발표 후 **PEAD(Post-Earnings Announcement Drift)** 추세를 활용합니다.

## 하위 모듈 & M01_Scraper 연동 실행
- [S2M01_Trade_ASP_Tracking](S2M01_Trade_ASP_Tracking/S2M01_Trade_ASP_Tracking.md)
- [S2M02_Backlog_Utilization](S2M02_Backlog_Utilization/S2M02_Backlog_Utilization.md)
- [S2M03_Consensus_Revision](S2M03_Consensus_Revision/S2M03_Consensus_Revision.md)

```powershell
python SM04_Leading_Alternative_Analysis/sm04_leading.py --ticker KRX:005930 --corp-code 00126380 --hs-code 854232 --country US
python SM04_Leading_Alternative_Analysis/sm04_leading.py --ticker NASDAQ:NVDA --mode consensus
```
