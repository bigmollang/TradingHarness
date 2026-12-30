# S2M03 | 절대가치 평가 (Absolute Valuation)

> **요약:** 시장의 단기 멀티플 변동과 무관하게 기업이 미래에 창출할 현금흐름(DCF) 또는 초과이익(S-RIM/DDM)을 현재가치로 할인해 고유의 **내재가치(Intrinsic Value)**를 산출합니다.

## 기관 표준 절대가치 원칙
1. **복수 모델 교차 검증**: 현금흐름 변동성이 큰 제조·테크 기업은 **DCF**, 금융·국내 가치주·안정적 자본구조 기업은 **S-RIM**을 병행합니다.
2. **가정 민감도 매트릭스 필수**: 할인율(`WACC` 또는 `Ke`) `±1.0%p`, 영구성장률(`g`) `±0.5%p` 변화 시 내재가치가 20~40% 이상 변동하므로 반드시 **Bull / Base / Bear** 3-시나리오 테이블을 제시합니다.
3. **안전마진 (Margin of Safety)**: 산출된 Base 내재가치 대비 현재 주가가 최소 **20~30% 이상 할인**되어 있을 때 비로소 매력적인 매수 구간으로 판정합니다.

## 하위 모듈 & 실행
- [S3M01_DCF](S3M01_DCF/S3M01_DCF.md) — 현금흐름할인법
- [S3M02_RIM_DDM](S3M02_RIM_DDM/S3M02_RIM_DDM.md) — 초과이익모형(S-RIM) 및 배당할인모형(DDM)

```powershell
python SM02_Quantitative_Analysis/sm02_quant.py --ticker NASDAQ:NVDA --mode dcf --growth 18
```
