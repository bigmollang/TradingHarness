# SM03 | 정성적 분석 (Qualitative Analysis)

> **요약:** 재무제표의 숫자가 과거의 결과라면, 정성적 분석은 그 초과수익이 향후 3~10년 뒤에도 유지·확대될 수 있는지를 **산업구조 · 경제적 해자 · 밸류체인 병목 · 거버넌스** 관점에서 검증합니다.

## 기관 정성 분석 마스터 프레임워크
1. **어디서 싸우는가 (`S2M01` 산업구조)**: Porter's 5 Forces + 시장집중도(`CR5`, `HHI`)로 산업 자체의 구조적 수익성을 진단합니다.
2. **어떻게 방어하는가 (`S2M02` 경제적 해자)**: Morningstar 5대 해자 원천과 정량 증거(`GPM 유지력`, `ROIC > WACC`)를 결합해 해자 지속기간(Wide 20년+ vs Narrow 10년+)을 판정합니다.
3. **가치의 어디를 점유했는가 (`S2M03` 밸류체인 & 스마일 커브)**: 글로벌 공급망 내 대체 불가능한 **병목(Bottleneck)** 구간 점유 여부를 확인합니다.
4. **누가 자본을 배분하는가 (`S2M04` 경영진 & 거버넌스)**: 경영진의 5대 자본배분 역량, 희석성 자금조달(`CB/유상증자`) 이력, 총주주수익률(`TSR`) 정렬도를 검증합니다.

## 하위 모듈 & M01_Scraper 연동 실행
- [S2M01_Industry_Structure](S2M01_Industry_Structure/S2M01_Industry_Structure.md)
- [S2M02_Economic_Moat](S2M02_Economic_Moat/S2M02_Economic_Moat.md)
- [S2M03_Value_Chain](S2M03_Value_Chain/S2M03_Value_Chain.md)
- [S2M04_Management_Governance](S2M04_Management_Governance/S2M04_Management_Governance.md)

```powershell
python SM03_Qualitative_Analysis/sm03_qual.py --ticker NASDAQ:NVDA --mode all
python SM03_Qualitative_Analysis/sm03_qual.py --ticker KRX:005930 --corp-code 00126380 --mode all
```
