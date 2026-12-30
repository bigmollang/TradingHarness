# Official Stock & Macro API Reference

Summary of official developer documentation for the 8 free, officially documented APIs selected from `주식 정보 API 비교 및 정리.gsheet`.

---

## 1. 금융감독원 Open DART (전자공시시스템)
- **Official Docs:** https://opendart.fss.or.kr/
- **Base URL:** `https://opendart.fss.or.kr/api`
- **Auth:** Query parameter `crtfc_key` (40-char key issued free at Open DART portal)
- **Rate Limit:** 10,000+ requests/day (default free tier)
- **Key Endpoints:**
  - `GET /corpCode.xml` — ZIP containing XML mapping `corp_code` (8 digits) ↔ `stock_code` (6 digits)
  - `GET /list.json` — Disclosure search (`corp_code`, `bgn_de`, `end_de`, `pblntf_ty`, `page_no`, `page_count`)
  - `GET /company.json` — Company overview (`corp_code`)
  - `GET /fnlttSinglAcnt.json` — Single-company key financial accounts (`corp_code`, `bsns_year`, `reprt_code`: `11013`=1Q, `11012`=Half, `11014`=3Q, `11011`=Annual)
- **Status Codes:** `000` Normal, `010` Unregistered key, `011` Suspended key, `012` Blocked IP, `020` Daily limit exceeded

---

## 2. 한국은행 ECOS (경제통계시스템)
- **Official Docs:** https://ecos.bok.or.kr/api/
- **Base URL:** `https://ecos.bok.or.kr/api`
- **Auth:** Path segment `{API_KEY}` (`sample` works out-of-the-box for up to 10 rows per call)
- **Key Endpoints (Path-based REST):**
  - `StatisticTableList/{key}/json/{lang}/{start}/{end}/` — List statistical tables
  - `StatisticItemList/{key}/json/{lang}/{start}/{end}/{stat_code}/` — List item codes
  - `StatisticSearch/{key}/json/{lang}/{start}/{end}/{stat_code}/{cycle}/{start_date}/{end_date}/{item_code}/` — Query time series (`cycle`: `A`, `Q`, `M`, `D`)
- **Status Codes:** `INFO-000` Normal, `INFO-100` Invalid key, `INFO-200` No data

---

## 3. 공공데이터포털 — 금융위원회 주식시세정보 (KRX)
- **Official Docs:** https://www.data.go.kr/ (and https://data.krx.co.kr/)
- **Endpoint:** `https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V3/getStockPriceInfo_V3`
- **Auth:** Query parameter `serviceKey` (Encoding/Decoding key; avoid double-encoding `%` characters)
- **Key Parameters:** `resultType=json`, `basDt` (`YYYYMMDD`), `srtnCd` (6-digit code), `itmsNm` (name), `pageNo`, `numOfRows`
- **Freshness Note:** EOD data only — updated D+1 business day after ~13:00 KST.

---

## 4. 한국투자증권 (KIS Developers)
- **Official Docs:** https://apiportal.koreainvestment.com/ | GitHub: `koreainvestment/open-trading-api`
- **Domains:**
  - Real: `https://openapi.koreainvestment.com:9443`
  - Paper (모의투자): `https://openapivts.koreainvestment.com:29443`
- **Auth:** `POST /oauth2/tokenP` (`grant_type=client_credentials`, `appkey`, `appsecret`) → 24h `access_token` (rate limit: 1 req/min for token issuance; cache it)
- **Key Endpoints:**
  - `GET /uapi/domestic-stock/v1/quotations/inquire-price` (`tr_id: FHKST01010100`, `fid_cond_mrkt_div_code=J`, `fid_input_iscd={code}`)
  - `GET /uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice` (`tr_id: FHKST03010100`)

---

## 5. 키움증권 REST API
- **Official Docs:** https://openapi.kiwoom.com/
- **Domains:**
  - Real: `https://api.kiwoom.com`
  - Mock (모의투자): `https://mockapi.kiwoom.com`
- **Auth:** `POST /oauth2/token` (TR `au10001`, JSON body: `grant_type`, `appkey`, `secretkey`)
- **Rate Limit:** Default 5 req/sec per account/token
- **Key Endpoints:**
  - `POST /api/dostk/stkinfo` with header `api-id: ka10001` (`{"stk_cd": "005930"}`) — Stock basic info
  - `POST /api/dostk/stkinfo` with header `api-id: ka10099` (`{"mrkt_tp": "0"}`) — Market stock list

---

## 6. 토스증권 Open API
- **Official Docs:** https://developers.tossinvest.com/docs (`openapi.json` & `/llms.txt` supported)
- **Base URL:** `https://openapi.tossinvest.com`
- **Auth:** `POST /oauth2/token` (`application/x-www-form-urlencoded`: `grant_type`, `client_id`, `client_secret`)
- **Prerequisites:** Register Allowed IP in Toss WTS to avoid `403 Forbidden`.
- **Key Endpoints:**
  - `GET /api/v1/prices`
  - `GET /api/v1/orderbook`
  - `GET /api/v1/trades`

---

## 7. NH투자증권 (NAMUH PLUG)
- **Official Docs:** https://www.nhplug.com/ | GitHub: `PLUG-OpenAPI/nhplug-sdk`
- **Domains:**
  - Real: `https://api.nhplug.com:8443`
  - Mock: `https://moapi.nhplug.com:8443`
- **Auth:** `POST https://api.nhplug.com:8443/oauth2/token` (always issued from production auth endpoint)
- **Key Endpoints:** `/krstock/quote/v1/...`

---

## 8. KB증권 Open API
- **Official Docs:** https://openapi.kbsec.com/
- **Auth:** `POST {BASE_URL}/oauth2/token`
- **Key Endpoints:**
  - `POST {BASE_URL}/api/v1/ivu10140` (TR `IVU10140` — domestic stock current price)

---

## Excluded Entries from Spreadsheet
- **yfinance:** Unofficial Yahoo Finance scraper; no official developer documentation.
- **FinanceDataReader:** Open-source aggregator library; not an official data provider API.
- **Alpha Vantage / Polygon.io / Twelve Data:** Freemium (paid tiers required for full/real-time usage).
