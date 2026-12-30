# M01_Scraper 데이터 소스 명세서 (Datasource)

`M01_Scraper` 폴더에 정리된 **주식·금융 API**, **경제·무역지표 API**, **뉴스 기사 수집 API**, 그리고 **모의투자 계좌 정보**를 하나로 통합한 문서입니다.

---

## 1. 주식 정보 API (실시간 시세·공시·차트)

### 1.1 국내 증권사 Open API (실시간 시세 & 자동매매)

| API / 서비스명 | 주요 특징 및 강점 | 지원 범위 / 특이사항 | 주요 활용 목적 | 무료/유료 및 호출 제한 | 공식 문서 URL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **한국투자증권 (KIS Developers)** | 표준 REST·WebSocket 기반, 기업 재무·투자의견 데이터 제공, 풍부한 공식 예제와 트레이딩 MCP 안내 | 국내·해외주식(미국·일본·홍콩·중국·베트남), 선물·옵션, 모의투자 지원 | 실시간 시세, 자동매매, 재무·투자의견 조회 | 무료 (계좌 필요, 초당 약 20건 수준 제한) | https://apiportal.koreainvestment.com |
| **키움증권 (REST / OpenAPI+)** | 국내 조건검색식 및 종목 순위 데이터가 강점, 방대한 한국어 자료와 공식 MCP 제공 | 신 REST(크로스플랫폼)와 구 OCX(Windows 32bit) 병행, 모의투자 지원 | 조건검색, 종목 순위, 자동매매 | 무료 (계좌 필요, 초당/분당 호출 제한 적용) | https://openapi.kiwoom.com |
| **토스증권 Open API** | 국내·해외주식을 하나의 API로 통합, 직관적인 표준 REST·WebSocket 설계 | 미국주식 금액 지정 매수, 소수점 매도, 조건 주문(OCO/OTO) 지원 (모의투자 미제공) | 국내·해외 통합 주문 및 시세 조회 | 무료 (계좌 필요) | https://developer.tossinvest.com |
| **NH투자증권 (PLUG)** | 주식 외에도 채권·금 등 다양한 자산군 조회 가능, 맥·리눅스 지원 및 공식 MCP 예제 제공 | 모의투자 지원, AI 연동용 문서 제공 | 멀티자산 조회 및 리밸런싱, 자동매매 | 무료 (계좌 필요) | https://www.nhplug.com |
| **KB증권 Open API** | 국내·해외주식 순위 정보 및 소수점 주문 지원, 샌드박스 환경 제공 | 다국어 공식 예제 제공 | 소수점 주문 및 순위 정보 기반 매매 | 무료 (계좌 필요) | https://openapi.kbsec.com |

### 1.2 공시·재무 및 거시 데이터 API (밸류체인·펀더멘털 분석)

| API / 서비스명 | 주요 특징 및 강점 | 지원 범위 / 특이사항 | 주요 활용 목적 | 무료/유료 및 호출 제한 | 공식 문서 URL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **금융감독원 Open DART** | 국내 상장사의 재무제표, 사업보고서, 주요사항보고서, 지분 공시 등을 무료로 조회 | 전자공시시스템 공식 API | 기업 실적, 지분, 공시 정형 데이터 분석 | 무료 (일 10,000~20,000건 수준) | https://opendart.fss.or.kr |
| **한국거래소(KRX) / 공공데이터포털** | 금융위원회·KRX에서 제공하는 일별 시세, 상장종목 정보, 지수 데이터 제공 | 공공데이터포털 활용신청 필요 | 일별 시세, 지수, 상장종목 마스터 구축 | 무료 (개발계정 일 1,000~10,000건 등) | https://www.data.go.kr |
| **한국은행 ECOS / 관세청 수출입 데이터** | 금리·환율·물가 등 거시지표와 품목별 수출입 단가(ASP)·물량 추적 | HS코드 기반 수출입 데이터 병행 가능 | 거시경제 환경 및 산업 선행지표 추적 | 무료 (인증키 발급 필요) | https://ecos.bok.or.kr |

### 1.3 글로벌 시세·차트 분석용 라이브러리 및 API

| API / 서비스명 | 스크립트 및 상태 | 주요 특징 및 강점 | 지원 범위 / 특이사항 | 무료/유료 및 호출 제한 | 공식 문서 URL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Yahoo Finance / TradingView / Frankfurter / CoinGecko** | ✅ `scrapers/global_market_scraper.py`, `scrapers/tradingview_us_screener.py` (**유효 · 라이브 검증 완료**) | API 키 없이 글로벌 OHLCV, 미국 스크리너, ECB 환율, 가상자산 시세 수집 | Yahoo/TradingView는 비공식 JSON, Frankfurter/CoinGecko는 공식 문서 기반 | 무료 (키 불필요) | https://frankfurter.dev/docs / https://docs.coingecko.com |
| **yfinance (Python)** | ⛔ 미사용 (표준 라이브러리 `global_market_scraper.py`로 대체) | Yahoo Finance 기반, 전 세계 주식·ETF 과거 가격과 기본 재무 정보 무료 수집 | 비공식 라이브러리 (별도 키 불필요) | 무료 (비공식, 과도한 호출 시 차단 주의) | https://github.com/ranaroussi/yfinance |
| **Alpha Vantage / Polygon.io / Twelve Data** | ⛔ 미구현 (부분 유료·엄격한 호출 제한) | 글로벌 주식·ETF·외환·암호화폐 실시간·과거 시세 및 기술적 지표 제공 | REST·WebSocket 지원 | 부분 유료 (무료 티어 호출 제한 엄격) | https://www.alphavantage.co / https://polygon.io / https://twelvedata.com |
| **FinanceDataReader (Python)** | ⛔ 미사용 (외부 패키지 의존) | 국내외 주가(KRX, NASDAQ, NYSE 등), 환율, 지수 데이터를 DataFrame으로 간편 수집 | 오픈소스 Python 라이브러리 | 무료 | https://github.com/FinanceData/FinanceDataReader |

---

## 2. 경제 및 무역지표 API

### 2.1 국내 거시경제·통계 API

| API / 제공 기관 | 스크립트 및 유효성 상태 | 주요 특징 및 강점 | 제공 데이터 / 특이사항 | 무료/유료 및 인증 방식 | 공식 문서 URL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **한국은행 ECOS (경제통계시스템)** | ✅ `scrapers/ecos_scraper.py` (**유효 · 라이브 검증 완료**) | 국내 거시경제 데이터의 표준, 시계열 데이터 조회가 매우 깔끔함 | 기준금리, 환율, CPI/PPI, GDP, M2, 국제수지 등 | 무료 (`ECOS_API_KEY` 또는 `sample`) | https://ecos.bok.or.kr/api |
| **통계청 KOSIS (국가통계포털)** | 🔑 `scrapers/kosis_scraper.py` (**CLI 검증 완료 · 키 필요**) | 국내 모든 정부·지자체 승인 통계를 한곳에서 통합 조회 | 고용·실업률, 인구, 산업활동동향, 소매판매, 건설수주 등 | 무료 (`KOSIS_API_KEY` 발급 필요) | https://kosis.kr/openapi |

### 2.2 무역·수출입 및 공급망 API (품목별 ASP·물량 추적)

| API / 제공 기관 | 스크립트 및 유효성 상태 | 주요 특징 및 강점 | 제공 데이터 / 특이사항 | 무료/유료 및 인증 방식 | 공식 문서 URL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **관세청 수출입무역통계 (공공데이터포털)** | 🔑 `scrapers/customs_trade_scraper.py` (**CLI 검증 완료 · 활용신청 필요**) | HS코드 기반 품목별·국가별 수출입 실적을 월 단위로 정밀 추적 | 수출입 금액·중량(단가 ASP 계산 가능), 무역수지 등 | 무료 (`DATA_GO_KR_SERVICE_KEY` 별도 활용신청 필요, 미신청 시 코드 `30` 오류) | https://www.data.go.kr |
| **한국무역협회 (K-STAT / Open API)** | ⛔ **미구현 (셀프서브 공개 REST API 부재)** | 무역 통계와 함께 주요국 수출입 동향·경쟁력 지표 파악에 유리 | 기업·기관 포털(uTradeHub 등) 신청·승인 필요 (관세청 API로 대체) | 무료/기관 정책 준수 | https://stat.kita.net |
| **UN Comtrade API** | ✅ `scrapers/un_comtrade_scraper.py` (**유효 · 라이브 검증 완료**) | 전 세계 국가 간의 양자 무역 데이터를 통합 조회하는 글로벌 표준 | HS코드별 국가 간 수출입 금액·물량 (Preview 티어 500건/호출) | 무료 (Public v1 Preview 키 불필요) | https://comtradeplus.un.org |

### 2.3 글로벌 거시경제·원자재·금융지표 API

| API / 제공 기관 | 스크립트 및 유효성 상태 | 주요 특징 및 강점 | 제공 데이터 / 특이사항 | 무료/유료 및 인증 방식 | 공식 문서 URL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **FRED API (미국 세인트루이스 연은)** | 🔑 `scrapers/fred_scraper.py` (**CLI 검증 완료 · 키 필요**) | 글로벌 매크로 분석의 필수 API, 80만 개 이상의 방대한 경제 시계열 제공 | 미국 기준금리, 국채 2년/10년물, CPI, PCE, 실업률, VIX 등 | 무료 (`FRED_API_KEY` 발급 필요) | https://fred.stlouisfed.org/docs/api |
| **World Bank / IMF Data API** | ✅ `scrapers/worldbank_oecd_scraper.py` (`worldbank`, **유효 · 라이브 검증 완료**) | 국가별 장기 거시 지표 비교 및 신흥국·선진국 펀더멘털 분석 | 전 세계 GDP 성장률, 인플레이션, 부채비율, 인구구조 등 | 무료 (키 불필요) | https://datahelpdesk.worldbank.org |
| **OECD Data API** | ✅ `scrapers/worldbank_oecd_scraper.py` (`oecd`, **유효 · 라이브 검증 완료**) | 선진국 중심의 표준화된 경기선행지수 및 산업·고용 지표 제공 | OECD 경기선행지수(CLI), 무역·생산성·고용 지표 (SDMX/REST) | 무료 (키 불필요) | https://data.oecd.org/api |
| **Trading Economics API** | ⛔ **미구현 (유료 중심 · 게스트 키 차단)** | 글로벌 경제 캘린더와 컨센서스/실제치 비교에 특화 | 과거 `guest:guest` 테스트 키 공식 차단됨 | 유료 중심 | https://docs.tradingeconomics.com |

---

## 3. 뉴스 기사 수집 API

*(※ 금융·주식 특화 뉴스 API 항목은 제외된 최신 시트 기준 총 7종)*

### 3.1 국내 뉴스 API

| API / 서비스명 | 스크립트 및 유효성 상태 | 주요 특징 및 강점 | 지원 범위 / 특이사항 | 무료/유료 및 호출 제한 | 공식 문서 URL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **네이버 검색 API (뉴스)** | 🔑 `scrapers/naver_news_scraper.py` (**CLI 검증 완료 · 키 필요**) | 국내 뉴스 커버리지가 가장 넓고 구현이 매우 간단함 | 제목·요약·링크·발행일 제공 (**본문 전체 미제공**) | 무료 (일 25,000건, `NAVER_CLIENT_ID`/`SECRET`) | https://developers.naver.com/docs/serviceapi/search/news/news.md |
| **빅카인즈 (BIGKinds Open API)** | ⛔ **미구현 (개인 셀프서브 발급 제한)** | 한국언론진흥재단 제공, 국내 주요 언론사 뉴스와 메타데이터 정형 제공 | 공모전·해커톤·기관 제휴 선정 시에만 API 키 발급 | 제한적 무료/승인제 | https://www.bigkinds.or.kr |
| **구글 뉴스 RSS (Google News RSS)** | ✅ `scrapers/google_news_rss_scraper.py` (**유효 · 라이브 검증 완료**) | 별도 API 키 없이 URL 파라미터만으로 한국어/지역별 뉴스 수집 가능 | 표준 `xml.etree.ElementTree` 파싱 (최대 100건/피드) | 완전 무료 (키 불필요) | https://news.google.com/rss |

### 3.2 글로벌 종합 뉴스 API

| API / 서비스명 | 스크립트 및 유효성 상태 | 주요 특징 및 강점 | 지원 범위 / 특이사항 | 무료/유료 및 호출 제한 | 공식 문서 URL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **NewsAPI.org** | 🔑 `scrapers/global_news_api_scraper.py` (`newsapi`, **CLI 검증 완료 · 키 필요**) | 가장 대중적인 글로벌 뉴스 API, 사용법이 직관적이고 문서가 잘 되어 있음 | 개발자용 무료 티어 (24시간 지연), 상업적 서비스는 유료 | 부분 유료 (`NEWSAPI_KEY`, 무료 일 100건) | https://newsapi.org/docs |
| **GNews** | 🔑 `scrapers/global_news_api_scraper.py` (`gnews`, **CLI 검증 완료 · 키 필요**) | Google News 기반의 깔끔한 JSON 응답, 언어·국가별 필터링 지원 | 상업용·대량 수집은 유료 | 부분 유료 (`GNEWS_API_KEY`, 무료 일 100건) | https://gnews.io/docs |
| **NewsData.io** | 🔑 `scrapers/global_news_api_scraper.py` (`newsdata`, **CLI 검증 완료 · 키 필요**) | 전 세계 200개국 이상·다국어 지원, 뉴스 아카이브 및 감성 분석 기능 제공 | 호출당 반환 기사 수 제한 | 부분 유료 (`NEWSDATA_API_KEY`, 무료 일 200크레딧) | https://newsdata.io/documentation |
| **GDELT Project API** | ✅ `scrapers/gdelt_news_scraper.py` (**유효 · 라이브 검증 완료**) | 전 세계 뉴스를 실시간 모니터링하는 오픈 데이터, 방대한 이벤트·톤 데이터 조회 | DOC 2.0 `artlist`/`timelinevol`/`tonechart` 지원 | 완전 무료 (키 불필요) | https://blog.gdeltproject.org |

---

## 4. 테스트 및 연동용 계좌 정보

### 4.1 NH투자증권 모의투자 계좌 정보

| 번호 | 계좌유형 | 계좌번호 |
| :---: | :--- | :--- |
| 1 | 종합매매 | `500-01-013155` |
| 2 | 선물옵션 | `500-51-013155` |
| 3 | 해외파생일반 | `500-71-013155` |

---

## 5. 헤지펀드 포트폴리오 DB / API (Form 13F · 기관 보유 종목)

### 5.1 자동화·스크래핑 연동용 원본 DB 및 API

| API / 서비스명 | 스크립트 및 상태 | 주요 특징 및 강점 | 지원 범위 / 특이사항 | 무료/유료 및 호출 제한 | 공식 문서 URL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **SEC EDGAR (공식 원본 DB)** | ✅ `scrapers/sec_edgar_13f_scraper.py` / `m01-13f` (**유효 · 라이브 검증 완료**) | 모든 13F, 13D, 13G 공시가 가장 먼저 등록되는 공식 원천 DB (XML 기반) | 펀드별 CIK 고유번호 기반 직접 파싱 가능, 요청 시 `User-Agent` 헤더 필수 | 무료 (키 불필요, 초당 요청 속도 제한 준수) | https://www.sec.gov/edgar |
| **3spread (13F API)** | ⛔ 미구현 (가입 및 별도 API 키 필요 · SEC EDGAR로 대체) | 표준화된 13F 기관 보유 종목 REST API, 펀드·종목별 필터링 및 분기 증감 비교용 JSON 제공 | 자동화 파이프라인 연동에 적합 | 부분 유료 (커뮤니티 티어 일 10,000건·분당 600건 무료) | https://3spread.com |
| **Apify (SEC 13F Actor)** | ⛔ 미구현 (유료 SaaS · SEC EDGAR로 대체) | 펀드명·CIK·CUSIP·분기 조건으로 13F-HR XML 테이블 파싱 및 비중·옵션·의결권 반환 | 별도 XML 파서 구축 없이 즉시 정형 데이터 수집 | 유료 (보유 종목 1,000건당 $0.30~ 수준, 무료 체험 가능) | https://apify.com |

### 5.2 웹 조회용 무료 DB 및 트래커

| 플랫폼명 | 주요 특징 및 강점 | 지원 범위 / 특이사항 | 무료/유료 여부 | 공식 URL |
| :--- | :--- | :--- | :--- | :--- |
| **WhaleWisdom** | 2001년부터 축적된 13F 데이터, `WhaleScore`·`WhaleIndex` 랭킹, 백테스트, 13D/13G(5% 지분) 추적 | 펀드별 성과 비교 및 심층 13F 추세 분석 | 부분 유료 (기본 무료) | https://whalewisdom.com |
| **Dataroma** | 버크셔 해서웨이 등 검증된 슈퍼인베스터 포트폴리오와 최근 매매 내역 요약 | 소수 정예 가치투자자 핵심 보유 종목 파악 | 무료 | https://www.dataroma.com |
| **TIKR** | 10,000개 이상 주요 헤지펀드 보유 종목 조회 및 재무제표·밸류에이션 즉시 연계 | 펀드 매집 종목 펀더멘털 교차 검증 | 부분 유료 | https://www.tikr.com |
| **Holdings Channel / 13F Info** | 13F 제출 내역 분기별 비교 및 특정 종목 보유 기관 목록 빠른 조회 | 가벼운 단건 조회 및 비중 변화 확인 | 무료 | https://www.holdingschannel.com / https://13f.info |
| **Fintel / Insider Monkey** | 기관 소유권 변화와 헤지펀드 관련 뉴스·이슈 통합 제공 | 종목별 기관 수급 및 이슈 모니터링 | 부분 유료 | https://fintel.io / https://www.insidermonkey.com |
| **Unusual Whales** | 13F 포트폴리오 데이터와 옵션 플로우(Options Flow) 통합 대시보드 | 기관 포지셔닝과 옵션 수급 동시 관찰 | 부분 유료 | https://unusualwhales.com |
| **Stocknear** | 최신 분기 13F 공시 기준 순매수 상위 종목 및 주요 헤지펀드 포트폴리오 한국어 UI 제공 | 빠른 최신 분기 요약 확인 | 부분 유료 | https://stocknear.com |

### 5.3 기관급 상용 데이터베이스

| DB명 | 주요 특징 및 강점 | 적합 용도 | 비용 구분 | 공식 URL |
| :--- | :--- | :--- | :--- | :--- |
| **Preqin** | 헤지펀드 투자자, 펀드 성과, 수수료 구조, 포트폴리오 기업, 거래 및 엑시트 이력 포괄 | 기관용 대체투자 리서치 | 유료 (엔터프라이즈) | https://www.preqin.com |
| **Dakota Marketplace** | 13F 보유 종목 데이터를 자산운용사·RIA의 투자 성향, AUM, 담당자 연락처와 연계 | 펀드레이징·영업 특화 API/DB | 유료 (엔터프라이즈) | https://www.dakota.com |

> **13F 데이터 수집·해석 시 유의사항**
> - **시차 존재:** 분기 말 기준 보유 내역을 마감 기한 이후 공시하는 후행 자료이므로 실제 현재 포지션과 차이가 있을 수 있음
> - **부분 포트폴리오:** 미국 상장 롱(매수) 주식·일부 옵션 위주이며 공매도, 현금, 비보고 해외 주식 및 다수 파생상품은 제외됨
> - **주식 수(`shares`) 병행 검증:** 공시 평가액(`reported value`) 증가는 주가 변동 때문일 수 있으므로 반드시 주식 수 증감과 함께 확인 필요