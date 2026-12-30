# SM02 | 정량적 분석 (Quantitative Analysis)

> **요약:** 재무제표, 상대가치/절대가치 밸류에이션, 자본효율성 등 객관적 회계·시장 수치를 기반으로 기업의 기초 체력과 적정 주가 범위를 산출하는 정량 분석 모듈입니다.

## 기관 리서치 기반 5단계 정량 워크플로우
1. **이익의 질 검증 (`S2M01`)**: 순이익(Accruals)과 영업현금흐름(`OCF / 순이익`) 괴리 및 운전자본(`DSO`, `DIO`) 왜곡을 먼저 걸러냅니다. ("Net Income is an opinion, Cash Flow is a fact.")
2. **자본효율성 & 가치창출 판정 (`S2M04`)**: 듀퐁 분석(마진 × 자산회전율 × 레버리지)과 `ROIC - WACC` 스프레드를 통해 초과수익 창출 여부를 판정합니다.
3. **상대가치 밴드 점검 (`S2M02`)**: 업종 특성에 맞는 멀티플(`Forward PER`, `EV/EBITDA`, `PEG`, `PBR-ROE`)로 동종업계 및 과거 밴드 대비 할인·할증 폭을 측정합니다.
4. **절대가치 & 안전마진 산출 (`S2M03`)**: 5~10년 추정 FCF 기반 DCF(CAPM WACC + 잔존가치)와 S-RIM으로 내재가치 및 20~30% 안전마진 확보 여부를 검증합니다.
5. **시나리오 민감도 (Bull / Base / Bear)**: 할인율(WACC ±1.0%p)과 성장률(±3.0%p) 변화에 따른 적정 주가 레인지를 도출합니다.

## 하위 모듈 구성
- [S2M01_Financial_Statements](S2M01_Financial_Statements/S2M01_Financial_Statements.md) — 손익(`S3M01`), 재무상태(`S3M02`), 현금흐름(`S3M03`)
- [S2M02_Relative_Valuation](S2M02_Relative_Valuation/S2M02_Relative_Valuation.md) — 이익 멀티플(`S3M01`), 자산·매출 멀티플(`S3M02`)
- [S2M03_Absolute_Valuation](S2M03_Absolute_Valuation/S2M03_Absolute_Valuation.md) — DCF(`S3M01`), RIM/DDM(`S3M02`)
- [S2M04_Capital_Efficiency](S2M04_Capital_Efficiency/S2M04_Capital_Efficiency.md) — 듀퐁 분석 & ROIC-WACC 스프레드

## M01_Scraper 연동 실행
```powershell
python SM02_Quantitative_Analysis/sm02_quant.py --ticker NASDAQ:NVDA --mode all --growth 18
python SM02_Quantitative_Analysis/sm02_quant.py --ticker KRX:005930 --corp-code 00126380 --year 2025 --mode all
```
