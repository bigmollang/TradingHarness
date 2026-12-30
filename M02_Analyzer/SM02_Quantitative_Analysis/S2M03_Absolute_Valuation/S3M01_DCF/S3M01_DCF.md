# S3M01 | 현금흐름할인법 (DCF: Discounted Cash Flow)

> **요약:** 향후 5~10년간의 추정 잉여현금흐름(`FCF`)과 잔존가치(`Terminal Value`)를 가중평균자본비용(`WACC`)으로 할인해 기업가치와 적정 주가를 산출합니다.

## 핵심 공식 & 기관 산출 절차
1. **기업가치 (`EV`)**:
   $$\text{EV} = \sum_{t=1}^{n} \frac{\text{FCF}_t}{(1 + \text{WACC})^t} + \frac{\text{Terminal Value}_n}{(1 + \text{WACC})^n}$$
2. **WACC (가중평균자본비용)**:
   $$\text{WACC} = \frac{E}{E+D} K_e + \frac{D}{E+D} K_d (1 - t)$$
   - 자기자본비용(`Ke`): CAPM 공식 $K_e = R_f + \beta \times \text{ERP}$ (무위험이자율 $R_f$, 시장위험프리미엄 $\text{ERP} \approx 5.0\text{~}6.0\%$).
3. **잔존가치 (`Terminal Value`, 전체 가치의 60~80% 차지)**:
   - **영구성장법(Gordon Growth)**: $\text{TV}_n = \frac{\text{FCF}_n (1 + g)}{\text{WACC} - g}$ (단, $g$는 장기 명목 GDP 성장률 `2.0~3.0%` 이하로 제한).
   - **Exit Multiple법**: $n$년차 추정 EBITDA에 업종 평균 `EV/EBITDA` 멀티플 적용.
4. **자기자본가치 및 적정 주가 (`Equity Value / Shares`)**:
   $$\text{Equity Value} = \text{EV} + \text{현금성자산} - \text{총차입금}$$

## 실전 주의사항
- `TV` 비중이 85%를 초과하면 단기 예측보다 영구성장률 가정에 과도하게 의존하는 모델이므로 `Exit Multiple`과 교차 검증합니다.
- 산출된 내재가치 대비 **안전마진 20~30% 이상** 확보 여부를 최종 확인합니다.
