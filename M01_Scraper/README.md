# M01_Scraper — 무료·공식 개발자 문서 기반 주식/거시 데이터 스크래퍼

`주식 정보 API 비교 및 정리.gsheet` 목록 중 **완전 무료**이면서 **공식 개발자 문서가 명확히 제공되는 API**만 선별하여 Python 표준 라이브러리만으로 동작하는 스크래핑 스크립트와 Antigravity 스킬을 구성했습니다.

## 선별 기준 (포함 vs 제외)

### 포함된 공식 무료 API (8종)
1. **금융감독원 Open DART** (`scrapers/opendart_scraper.py`) — 공시 목록, 기업개황, 고유번호, 재무제표 (`https://opendart.fss.or.kr/`)
2. **한국은행 ECOS** (`scrapers/ecos_scraper.py`) — 금리·환율·물가 등 거시경제 통계 (`https://ecos.bok.or.kr/api/`, `sample` 키로 즉시 테스트 가능)
3. **공공데이터포털 / 금융위원회 주식시세정보** (`scrapers/datago_krx_scraper.py`) — KRX 일별 시세 (`https://www.data.go.kr/`)
4. **한국투자증권 KIS Developers** (`scrapers/kis_scraper.py`) — OAuth2 토큰 + 국내주식 현재가/기간별 시세 (`https://apiportal.koreainvestment.com/`)
5. **키움증권 REST API** (`scrapers/kiwoom_scraper.py`) — OAuth2 토큰 + 주식기본정보/종목리스트 (`https://openapi.kiwoom.com/`)
6. **토스증권 Open API** (`scrapers/toss_scraper.py`) — OAuth2 + 시세/호가/체결 (`https://developers.tossinvest.com/docs`)
7. **NH투자증권 PLUG** (`scrapers/nhplug_scraper.py`) — OAuth2 + 멀티에셋 REST 시세 (`https://www.nhplug.com/`)
8. **KB증권 Open API** (`scrapers/kbsec_scraper.py`) — OAuth2 + 국내주식 현재가 (`https://openapi.kbsec.com/`)

### 제외된 항목 (사유)
- **yfinance**: 비공식 스크래핑 기반 라이브러리 (Yahoo Finance 공식 개발자 문서 부재)
- **FinanceDataReader**: 오픈소스 수집 라이브러리 (공식 데이터 제공자 API가 아님)
- **Alpha Vantage / Polygon.io / Twelve Data**: 부분 유료(Freemium) 서비스

## 빠른 시작

외부 패키지 설치 없이 Python 3.9+ 표준 라이브러리만으로 동작합니다.

```powershell
# 1. 환경 변수 설정 (.env.example 참고)
Copy-Item .env.example .env

# 2. 한국은행 ECOS 즉시 테스트 (기본 sample 키 사용)
python scrapers/ecos_scraper.py search --stat-code 721Y001 --cycle M --start-date 202501 --end-date 202512 --out output/ecos_rates.csv

# 3. Open DART 고유번호 조회 (OPENDART_API_KEY 필요)
python scrapers/opendart_scraper.py corp-codes --query 삼성전자 --out output/samsung_corp.json

# 4. 공공데이터포털 KRX 일별 시세 조회 (DATA_GO_KR_SERVICE_KEY 필요)
python scrapers/datago_krx_scraper.py --code 005930 --date 20261218 --out output/samsung_krx.csv
```

## 글로벌 시세 / 차트 DB 스크래퍼 (`scrapers/global_market_scraper.py`)

API 키 없이 Python 표준 라이브러리만으로 글로벌 시세·차트·환율·가상자산 데이터를 수집할 수 있습니다. (Investing.com `403`, Google Finance 봇 검증, Nasdaq 타임아웃, Stooq HTML 챌린지 등 직접 HTML 스크래핑이 차단되는 사이트 대신 공개 JSON 엔드포인트를 활용)

- **Yahoo Finance Chart / Search**: 글로벌 주식·지수·ETF·환율·원자재 OHLCV 차트 및 심볼 검색
- **TradingView Global Scanner**: 다중 시장(`NASDAQ`, `KRX`, `SP`, `FX_IDC`, `BINANCE` 등) 일괄 시세 조회
- **Frankfurter (ECB)**: 유럽중앙은행 기준 공식 일별/기간별 환율
- **CoinGecko Public API**: 가상자산 시세 및 과거 차트

```powershell
# 글로벌 종목 OHLCV 차트 (Yahoo Finance)
python scrapers/global_market_scraper.py chart --symbol AAPL --range 1mo --interval 1d --out output/global_aapl_chart.csv

# 글로벌 티커 검색
python scrapers/global_market_scraper.py search --query Samsung --limit 5 --out output/global_search_samsung.json

# 다중 시장 일괄 현재가/시세 조회 (TradingView Scanner)
python scrapers/global_market_scraper.py quote --tickers "NASDAQ:AAPL,NASDAQ:NVDA,KRX:005930,SP:SPX,FX_IDC:USDKRW" --out output/global_quotes.csv

# 공식 환율 조회 (Frankfurter / ECB)
python scrapers/global_market_scraper.py fx --base USD --symbols KRW,EUR,JPY --start 2026-12-01 --end 2026-12-18 --out output/global_fx.csv

# 가상자산 시세 조회 (CoinGecko)
python scrapers/global_market_scraper.py crypto --ids bitcoin,ethereum --vs usd --out output/global_crypto.csv

# 미국 시장 급등주/스크리너 조회 (TradingView US Screener)
python scrapers/tradingview_us_screener.py --session premarket --limit 5 --out output/us_premarket_top5.csv
python scrapers/tradingview_us_screener.py --session regular --limit 20 --min-market-cap 1000000000 --out output/us_regular_top20.csv
```
