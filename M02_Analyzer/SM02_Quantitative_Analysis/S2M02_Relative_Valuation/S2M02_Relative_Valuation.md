# S2M02 | 상대가치 평가 (Relative Valuation / Multiples)

> **요약:** 동종 업계 피어(Peer) 그룹 및 자사 과거 5~10년 역사적 멀티플 밴드와 비교해 현재 주가의 상대적 고평가·저평가 및 리레이팅(Re-rating) 여력을 판단합니다.

## 업종별 최적 멀티플 선택 기준
| 업종 특성 | 주력 멀티플 | 보조 멀티플 | 선정 이유 |
| :--- | :--- | :--- | :--- |
| **일반 제조 · IT · 소비재** | `Forward PER`, `EV/EBITDA` | `PEG` | 이익 창출력 및 자본구조 차이 보정 |
| **장치산업 · 통신 · 유틸리티** | `EV/EBITDA` | `P/FCF` | 막대한 감가상각비(D&A) 및 부채 왜곡 제거 |
| **금융(은행·보험) · 지주사** | `PBR` + `ROE` | `배당수익률` | 장부가치 기반 자본규제 및 자본효율성 중시 |
| **고성장 초기 · 적자 테크** | `PSR`, `EV/Sales` | `Rule of 40` | 흑자 전환 전 시장 점유율 확장 가치 평가 |

## 핵심 원칙
1. **Trailing(과거) < Forward(선행 12개월)**: 주가는 미래 이익을 선반영하므로 컨센서스 기반 `Forward` 멀티플을 우선합니다.
2. **가치 함정(Value Trap) 경계**: 단순히 PER·PBR이 낮다고 저평가가 아닙니다. 이익 역성장이나 `ROE < Ke` 상태의 저PBR은 구조적 저평가가 정당화된 경우입니다.

## 하위 모듈 & 실행
- [S3M01_Earnings_Multiples](S3M01_Earnings_Multiples/S3M01_Earnings_Multiples.md)
- [S3M02_Asset_Sales_Multiples](S3M02_Asset_Sales_Multiples/S3M02_Asset_Sales_Multiples.md)

```powershell
python SM02_Quantitative_Analysis/sm02_quant.py --ticker NASDAQ:NVDA --mode multiples --growth 18
```
