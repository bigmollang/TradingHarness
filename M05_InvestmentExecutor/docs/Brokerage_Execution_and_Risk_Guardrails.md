# 증권사 API 연동, 실거래 실행 및 리스크 가드레일 명세

## 1. M01_Scraper `.env` API 점검 및 보완 내역

`../M01_Scraper/.env` 파일을 점검한 결과:
- **한국투자증권 (KIS Developers Open API)**: `KIS_APP_KEY`, `KIS_APP_SECRET`, `KIS_ID`, `KIS_PW`가 설정되어 있어 실매매 및 모의투자 API 연동이 가능합니다.
- **토스 / NH투자증권**: `TOSS_CLIENT_ID`/`SECRET`, `NHPLUG_APP_KEY`/`SECRET`이 존재하나, 국내·해외 통합 주문 실행 표준은 KIS Open API를 주 브로커(Primary Broker)로 채택합니다.
- **KB증권 / 키움증권**: 키가 비어 있어(`EMPTY`) 보조(Secondary) 브로커로 유지합니다.
- **누락 항목 보완**: KIS 실제 주문 및 계좌 잔고 조회(`TTTC0802U`, `TTTC8434R` 등)에는 계좌번호가 필수이므로 `M01_Scraper/.env` 및 `.env.example`에 다음 변수를 추가했습니다.
  - `KIS_ACCOUNT_NO`: 계좌번호 앞 8자리 (`CANO`)
  - `KIS_ACCOUNT_PRDT_CD`: 계좌상품코드 뒤 2자리 (`ACNT_PRDT_CD`, 기본 `01`)
  - `KIS_PAPER_ACCOUNT_NO`: 모의투자 계좌번호 앞 8자리
  - `KIS_TRADING_MODE`: `paper` (기본값) 또는 `live`

---

## 2. 안전 실행 원칙 (Execution Safety Guardrails)

1. **기본값은 모의/드라이런 (`paper` / `dry-run`)**:
   - 실전 자금이 즉시 집행되는 사고를 방지하기 위해 `--live` 플래그 및 `KIS_TRADING_MODE=live`, 계좌번호 검증이 모두 충족된 경우에만 실주문 API를 호출합니다.
2. **M03 Universal Rules 사전 검증**:
   - 매매 실행 전 `M03_Strategy`의 공통 투자 원칙(단일 종목 비중 상한, 최소 현금 비중, 손절/익절 기준)을 통과해야 주문이 생성됩니다.
3. **일일·월간 리스크 서킷 브레이커**:
   - 전략별 일일 손실 한도 `-3.0%`, 월간 MDD `-8.0%` 도달 시 해당 전략의 신규 매수 주문을 자동 차단합니다.
   - 1회 주문 금액이 전략 할당 자본의 `35%`를 초과할 수 없습니다.
4. **체결 원장 기록 (`state/trade_ledger.json`)**:
   - 모든 주문(체결가, 수량, 수수료, 세금, 전략 ID, 시장 국면)은 원장에 영구 기록되어 월초 수익률 정산의 근거 데이터로 사용됩니다.

---

## 3. KIS REST API 엔드포인트 매핑

| 기능 | 실전 TR_ID | 모의 TR_ID | 엔드포인트 |
| :--- | :--- | :--- | :--- |
| **국내주식 잔고조회** | `TTTC8434R` | `VTTC8434R` | `/uapi/domestic-stock/v1/trading/inquire-balance` |
| **국내주식 현금매수** | `TTTC0802U` | `VTTC0802U` | `/uapi/domestic-stock/v1/trading/order-cash` |
| **국내주식 현금매도** | `TTTC0801U` | `VTTC0801U` | `/uapi/domestic-stock/v1/trading/order-cash` |
| **해외주식 현금매수(미국)** | `TTTT1002U` | `VTTT1002U` | `/uapi/overseas-stock/v1/trading/order` |
| **해외주식 현금매도(미국)** | `TTTT1006U` | `VTTT1006U` | `/uapi/overseas-stock/v1/trading/order` |
| **해외주식 잔고조회** | `TTTS3012R` | `VTTS3012R` | `/uapi/overseas-stock/v1/trading/inquire-balance` |
