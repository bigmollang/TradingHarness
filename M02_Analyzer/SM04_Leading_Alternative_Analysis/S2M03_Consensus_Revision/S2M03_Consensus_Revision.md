# S2M03 | 컨센서스 및 이익 추정치 리비전 (Consensus & Revision)

> **요약:** 월가 및 국내 애널리스트의 목표주가, 투자의견 분포, **EPS 추정치 상향/하향 리비전 모멘텀**을 추적해 주가 추세의 핵심 알파 시그널을 포착합니다.

## 기관 알파 시그널 원리
1. **EPS 리비전 모멘텀 (Earnings Revision Momentum)**:
   - 애널리스트들은 정보 변화 시 추정치를 한 번에 수정하지 않고 점진적으로 조정하는 경향(Under-reaction)이 있습니다.
   - 따라서 주가가 아직 크게 오르기 전 **향후 12개월 EPS 추정치가 상향(Upward Revision)되기 시작하는 초입**이 가장 승률이 높은 진입 타점입니다.
2. **어닝 서프라이즈 & PEAD (Post-Earnings Announcement Drift)**:
   - 실적 발표 시 컨센서스를 큰 폭으로 상회(Positive Surprise)한 종목은 발표 직후에도 수주~수개월간 상승 추세가 이어지는 **PEAD 현상**이 나타납니다.
3. **목표주가 괴리율 (`(평균 목표주가 - 현재가) / 현재가`)**:
   - 괴리율 확대가 실적 상향 때문인지(긍정적), 주가 급락 후 목표주가 하향 지연 때문인지(가치 함정) 반드시 구분해야 합니다.

## M01_Scraper 연동 실행
```powershell
python SM04_Leading_Alternative_Analysis/sm04_leading.py --ticker NASDAQ:NVDA --mode consensus
```
