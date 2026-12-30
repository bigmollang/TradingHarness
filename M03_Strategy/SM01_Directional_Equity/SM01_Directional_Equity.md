# SM01 | 주식 방향성 전략 (Directional Equity)

> **요약:** 가장 접근성이 높은 전략으로, 공매도 대신 인버스 ETF나 현금 비중 조절을 활용해 헤지펀드의 롱숏 구조를 축소 모방합니다.

## 상세 설명
- 개별 기업 분석(M02_Analyzer) 결과를 직접 매매 아이디어로 연결하는 핵심 영역입니다.
- 시장 하락 위험(Beta)을 제어하기 위해 현금 비중 또는 지수/섹터 인버스 ETF를 병행할 수 있습니다.

## 핵심 지표 / 체크 항목
- `내재가치 괴리율`
- `ROE/ROIC`
- `PEG`
- `EPS 리비전`
- `베타(Beta)`

## 하위 전략 구조
- **S2M01** (`S2M01_Value_Quality_Long/`): 퀄리티/가치 매수 (Long-Only Value / Quality) — 내재가치 대비 저평가되거나 높은 자본효율성(ROE/ROIC)과 경제적 해자를 갖춘 기업에 집중 투자합니다.
- **S2M02** (`S2M02_Long_Inverse_Hedge/`): 롱숏 대체 전략 (Long + Inverse Hedge) — 강세 예상 개별주·섹터를 매수(Long)하고 시장 지수 또는 약세 섹터 인버스 ETF로 하락 위험을 일부 상쇄합니다.
- **S2M03** (`S2M03_GARP_Earnings_Momentum/`): 성장주 / 실적 모멘텀 (GARP & Earnings Momentum) — 적정 가격의 성장주(GARP)와 이익 추정치(EPS)가 상향 조정되는 기업에 편승합니다.
