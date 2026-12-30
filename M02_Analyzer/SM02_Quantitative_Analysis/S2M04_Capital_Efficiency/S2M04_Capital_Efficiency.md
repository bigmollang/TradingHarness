# S2M04 | 자본효율성 분석 (Capital Efficiency / DuPont & ROIC)

> **요약:** ROE를 수익성·활동성·레버리지로 분해(DuPont)하고, **투하자본수익률(`ROIC`)과 자본비용(`WACC`)의 스프레드**를 측정해 기업이 진정한 경제적 가치를 창출하는지 판정합니다.

## 핵심 공식 & 가치창출 판별식
1. **듀퐁 3단계 분해 (DuPont Analysis)**:
   $$\text{ROE} = \underbrace{\left(\frac{\text{순이익}}{\text{매출액}}\right)}_{\text{순이익률 (마진)}} \times \underbrace{\left(\frac{\text{매출액}}{\text{평균총자산}}\right)}_{\text{총자산회전율 (효율)}} \times \underbrace{\left(\frac{\text{평균총자산}}{\text{평균자기자본}}\right)}_{\text{재무레버리지 (부채)}}$$
   - **핵심 진단**: `ROE` 상승이 **순이익률(본업 경쟁력)** 또는 **자산회전율** 개선 때문이라면 주가 리레이팅 요인이나, 단순 **부채(레버리지)** 확대 때문이라면 금리 상승기 리스크 증가 신호입니다.
2. **ROIC vs WACC 스프레드 (`Economic Value Added`)**:
   $$\text{ROIC} = \frac{\text{NOPAT (세후영업이익)}}{\text{투하자본 (Invested Capital)}}$$
   - **`ROIC > WACC` (양의 스프레드)**: 성장할수록 기업가치가 복리로 증가하는 **가치 창출(Value Creator)** 기업 → 고멀티플 정당화.
   - **`ROIC < WACC` (음의 스프레드)**: 외형 성장이 오히려 자본을 파괴하는 **가치 훼손(Value Destroyer)** 기업 → 저PBR 함정 주의.

## M01_Scraper 연동 실행
```powershell
python SM02_Quantitative_Analysis/sm02_quant.py --ticker NASDAQ:NVDA --mode dupont
```
