# Macro, Trade & News API Reference

Official developer documentation summary for the macro/trade indicator APIs and news collection APIs listed in `Datasource.md`.

---

## 1. 경제 및 무역지표 API

### 1.1 한국은행 ECOS (기존 구현)
- **Script:** `scrapers/ecos_scraper.py`
- **Official Docs:** https://ecos.bok.or.kr/api/
- **Auth:** `ECOS_API_KEY` (or `sample` for up to 10 rows)

### 1.2 통계청 KOSIS (국가통계포털)
- **Script:** `scrapers/kosis_scraper.py`
- **Official Docs:** https://kosis.kr/openapi
- **Endpoint:** `GET https://kosis.kr/openapi/Param/statisticsParameterData.do`
- **Auth:** Query parameter `apiKey` (`KOSIS_API_KEY`)
- **Required Parameters:** `method=getList`, `apiKey`, `orgId`, `tblId`, `objL1` (e.g. `ALL` or code), `itmId` (e.g. `ALL` or code), `prdSe` (`Y`, `Q`, `M`, `D`), `format=json`
- **Period Parameters (choose one):** `startPrdDe` + `endPrdDe` OR `newEstPrdCnt` (latest N periods)

### 1.3 관세청 품목별 수출입실적 (공공데이터포털)
- **Script:** `scrapers/customs_trade_scraper.py`
- **Official Docs:** https://www.data.go.kr/ (관세청_품목별 수출입실적)
- **Endpoint:** `GET https://apis.data.go.kr/1220000/nitemtrade/getNitemtradeList`
- **Format:** XML (`resultCode == "00"` indicates success; parse `body/items/item`)
- **Auth:** Query parameter `serviceKey` (`DATA_GO_KR_SERVICE_KEY`; avoid double-encoding `%` characters)
- **Key Parameters:** `strtYymm` (`YYYYMM`, required), `endYymm` (`YYYYMM`, required; max 1 year recommended), `cntyCd` (2-letter country code e.g. `US`, `CN`, `JP`, required), `hsSgn` (optional HS 2–10 digit code)

### 1.4 UN Comtrade API v1
- **Script:** `scrapers/un_comtrade_scraper.py`
- **Official Docs:** https://comtradeplus.un.org / https://comtradeapi.un.org/
- **Endpoint (Public Preview, Keyless):** `GET https://comtradeapi.un.org/public/v1/preview/{type}/{freq}/{cl}`
  - `{type}`: `C` (Commodities) or `S` (Services)
  - `{freq}`: `A` (Annual) or `M` (Monthly)
  - `{cl}`: `HS`, `SITC`, `BEC`
- **Key Parameters:** `reporterCode` (numeric UN M49 code, e.g. `410` Korea, `842` USA), `period` (`YYYY` or `YYYYMM`), `partnerCode` (`0` = World), `flowCode` (`M` = Import, `X` = Export), `cmdCode` (`TOTAL` or HS code)
- **Rate Limit:** Public preview returns up to 500 records per request without a subscription key.

### 1.5 FRED API (St. Louis Fed)
- **Script:** `scrapers/fred_scraper.py`
- **Official Docs:** https://fred.stlouisfed.org/docs/api/fred/
- **Endpoints:**
  - `GET https://api.stlouisfed.org/fred/series/observations` — `series_id`, `api_key` (`FRED_API_KEY`), `file_type=json`, `observation_start`, `observation_end`, `units` (`lin`, `chg`, `pch`, `log`), `frequency` (`d`, `w`, `m`, `q`, `a`), `sort_order` (`asc`, `desc`), `limit`
  - `GET https://api.stlouisfed.org/fred/series/search` — `search_text`, `api_key`, `file_type=json`, `limit`

### 1.6 World Bank v2 API
- **Script:** `scrapers/worldbank_oecd_scraper.py` (`worldbank` subcommand)
- **Official Docs:** https://datahelpdesk.worldbank.org/knowledgebase/topics/125589
- **Endpoint:** `GET https://api.worldbank.org/v2/country/{country}/indicator/{indicator}`
- **Auth:** None required.
- **Key Parameters:** `format=json`, `date` (`2020` or `2015:2025`), `per_page`, `page`
- **Country Codes:** ISO2/ISO3 (`KOR`, `USA`, `CHN`, semicolon-separated `kor;usa`, or `all`)

### 1.7 OECD SDMX REST API
- **Script:** `scrapers/worldbank_oecd_scraper.py` (`oecd` subcommand)
- **Official Docs:** https://data.oecd.org/api/sdmx-json-documentation/
- **Endpoint:** `GET https://sdmx.oecd.org/public/rest/data/{dataflow}/{key}`
- **Auth:** None required (traffic rate-limited).
- **Key Parameters:** `format=jsondata` (or `csvfilewithlabels`), `startPeriod`, `endPeriod`

### 1.8 제외된 경제·무역 API (스크립트 미구현 사유)
- **한국무역협회 K-STAT / Open API:** 일반 개발자용 셀프서브 공개 REST API 문서 미제공 (기업·기관 포털 신청형; 공공데이터포털 관세청 API로 대체).
- **Trading Economics API:** 과거 `guest:guest` 테스트 자격이 공식 차단되었으며 유료 구독 중심 API.

---

## 2. 뉴스 기사 수집 API

### 2.1 네이버 검색 API (뉴스)
- **Script:** `scrapers/naver_news_scraper.py`
- **Official Docs:** https://developers.naver.com/docs/serviceapi/search/news/news.md
- **Endpoint:** `GET https://openapi.naver.com/v1/search/news.json`
- **Auth Headers:** `X-Naver-Client-Id` (`NAVER_CLIENT_ID`), `X-Naver-Client-Secret` (`NAVER_CLIENT_SECRET`)
- **Parameters:** `query` (UTF-8, required), `display` (`1`–`100`, default `10`), `start` (`1`–`1000`, default `1`), `sort` (`sim` or `date`)
- **Rate Limit:** 25,000 calls/day (free). Note: returns title, description snippet, and link (not full article body).

### 2.2 구글 뉴스 RSS (Google News RSS)
- **Script:** `scrapers/google_news_rss_scraper.py`
- **Official Docs / Endpoint:** `https://news.google.com/rss` (Top headlines) & `https://news.google.com/rss/search`
- **Auth:** None required (completely free).
- **Parameters:** `q` (search query), `hl` (`ko`, `en-US`), `gl` (`KR`, `US`), `ceid` (`KR:ko`, `US:en`)
- **Limitations:** Max 100 items per feed; no pagination offset; XML RSS 2.0 format.

### 2.3 GDELT Project DOC 2.0 API
- **Script:** `scrapers/gdelt_news_scraper.py`
- **Official Docs:** https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
- **Endpoint:** `GET https://api.gdeltproject.org/api/v2/doc/doc`
- **Auth:** None required (completely free).
- **Rate Limit:** Maximum **1 request per 5 seconds** (`HTTP 429` if exceeded). Queries containing `OR` must be enclosed in parentheses `(A OR B)`.
- **Key Parameters:** `query` (URL-encoded keywords/operators), `mode` (`artlist`, `timelinevol`, `tonechart`), `format` (`json`, `csv`), `timespan` (`15min`, `2h`, `7d`, `3m`), `maxrecords` (default `75`, max `250`), `sort` (`HybridRel`, `date`, `tone`)

### 2.4 NewsAPI.org / GNews / NewsData.io
- **Script:** `scrapers/global_news_api_scraper.py` (`newsapi`, `gnews`, `newsdata` subcommands)
- **NewsAPI.org (`NEWSAPI_KEY`):**
  - Docs: https://newsapi.org/docs/endpoints/everything
  - Endpoint: `GET https://newsapi.org/v2/everything` (`X-Api-Key` header; `q`, `language`, `from`, `to`, `sortBy`, `pageSize` max `100`, `page`; free tier: 100 req/day, 24h delay).
- **GNews (`GNEWS_API_KEY`):**
  - Docs: https://gnews.io/docs/v4
  - Endpoint: `GET https://gnews.io/api/v4/search` (`apikey`, `q`, `lang`, `country`, `max`, `from`, `to`, `sortby`; free tier: 100 req/day).
- **NewsData.io (`NEWSDATA_API_KEY`):**
  - Docs: https://newsdata.io/documentation
  - Endpoint: `GET https://newsdata.io/api/1/latest` or `https://newsdata.io/api/2/news` (`apikey` or `X-ACCESS-KEY` header; `q`, `country`, `language`, `category`, `page`; free tier: 200 credits/day).

### 2.5 제외된 뉴스 API (스크립트 미구현 사유)
- **빅카인즈 (BIGKinds Open API):** 개인 셀프서브 키 발급이 제한되어 있으며 공모전·해커톤·기관 제휴 승인을 통해서만 API 키 발급 가능.
