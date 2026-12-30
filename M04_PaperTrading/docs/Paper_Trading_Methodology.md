# 모의투자 방법론 (Paper Trading Methodology)

본 문서는 `M04_PaperTrading`에 적용된 기관 수준의 모의투자 및 백테스팅 검증 전문지식을 정리합니다.

## 1. 편향 제거 원칙 (Bias Prevention)

### 1.1 미래 참조 편향 차단 (Look-Ahead Bias Prevention)
- **원칙**: 시점 $t$의 종가 및 지표로 생성된 매매 시그널은 **반드시 $t+1$ 시점(다음 봉의 시가 또는 체결 가능 가격)에 체결**합니다.
- `PaperTradingEnvironment`는 시그널 발생 바(bar)와 체결 바를 엄격히 분리하여, 당일 종가를 보고 당일 종가에 체결하는 비현실적 수익률 과대 계상을 원천 차단합니다.

### 1.2 생존 편향 인지 (Survivorship Bias Awareness)
- 실데이터 검증 시 상장폐지·거래정지 종목이 제외될 수 있으므로, **예외적 시나리오(`EXC_EARNINGS_GAP_SHOCK`, `EXC_FLASH_CRASH_LIQUIDITY`)**를 통해 극단적 손실과 유동성 고갈 상황을 강제로 스트레스 테스트합니다.

## 2. 현실적 체결 및 거래비용 모델 (Execution & Cost Model)

`M03_Strategy`의 `Universal_Investment_Rules.md`와 정합성을 유지하면서 주문 규모에 따른 시장 충격(Market Impact)을 추가 반영합니다.

| 비용 항목 | 기본값 | 설명 |
|---|---|---|
| 위탁 수수료 (`fee_bps`) | 1.5 bps (편도) | 국내/해외 주식 평균 매매 수수료 |
| 거래세 (`tax_bps`) | 18.0 bps (매도 시) | 한국 주식 매도세 기준 (해외/ETF 시 0으로 조정 가능) |
| 기본 슬리피지 (`base_slippage_bps`) | 10.0 bps (편도) | 호가 스프레드 및 기본 체결 오차 |
| 시장 충격 (`impact_bps`) | $50 \times \frac{\text{주문금액}}{\text{ADTV}}$ | 일평균 거래대금(ADTV) 대비 주문 비중이 클수록 비선형적 슬리피지 가중 |
| 유동성 상한 (`max_adtv_pct`) | 5.0% | 단일 주문이 ADTV의 5%를 초과할 경우 초과분 체결 제한(부분 체결) |

## 3. 리스크 및 성과 평가 지표 (Performance & Risk Metrics)

단순 수익률이 아닌 **위험조정수익률(Risk-Adjusted Return)**과 **꼬리 위험(Tail Risk)**을 기준으로 전략을 평가합니다.

- **CAGR (연환산 복리수익률)**: $(V_{\text{end}} / V_{\text{start}})^{252 / N} - 1$
- **연환산 변동성 (Annualized Volatility)**: 일간 수익률 표준편차 $\times \sqrt{252}$
- **Sharpe Ratio**: $\frac{\mu_{\text{excess}}}{\sigma_{\text{daily}}} \times \sqrt{252}$ (무위험수익률 기본 연 3.0% 가정)
- **Sortino Ratio**: 하방 변동성(Downside Deviation, 목표수익률 0% 미만)만 분모로 사용하여 비대칭 손익 평가
- **Calmar Ratio**: $\text{CAGR} / |\text{MDD}|$
- **MDD (최대낙폭) & 회복 기간**: 고점 대비 최대 하락률 및 전고점 회복까지 소요된 최대 거래일 수
- **Profit Factor**: 총 이익 거래 합계 / 총 손실 거래 절대값 합계
- **Expectancy (기대값)**: $(\text{WinRate} \times \text{AvgWin}) - ((1 - \text{WinRate}) \times |\text{AvgLoss}|)$
- **VaR (95%) & CVaR / Expected Shortfall (95%)**: 하위 5% 분위수 손실 및 그 이상의 극단적 꼬리 손실 평균
- **Turnover (회전율)** 및 **Cost Drag**: 총 거래대금 / 평균 NAV, 총 수익 대비 거래비용 잠식률

## 4. 과적합 방지 및 Out-of-Sample (OOS) 검증

- 파라미터 개선(`IMPROVE`) 시 전체 구간을 **In-Sample (70%)**과 **Out-of-Sample (30%)**으로 분할합니다.
- In-Sample에서 최적인 파라미터라도 OOS에서 Sharpe Ratio가 **40% 이상 급락**하거나 OOS Sharpe가 0.3 미만이면 과적합으로 간주하여 채택을 거부합니다.
