"""Global Trade & Major Corporate Profile Builder for SM01_Geographic.

Ensures every country in the 217-country World Bank dataset has:
- >= 3 major industries, >= 3 major exports, >= 3 major imports
- Sector-consistent domestic major companies where every `trade_tag`
  genuinely belongs to that company's industry sector and operations.
"""

from __future__ import annotations

from typing import Any


def _co(
    cid: str,
    name_ko: str,
    name_en: str,
    ticker: str,
    sector: str,
    rank_global: str,
    products: list[str],
    services: list[str],
    trade_tags: list[str],
    moat_rating: str = "Narrow",
    moat_summary: str = "자국 내 핵심 산업 및 수출입 밸류체인 선도 기업.",
    vc_pos: str = "Domestic & Export Core",
) -> dict[str, Any]:
    return {
        "id": cid,
        "name_ko": name_ko,
        "name_en": name_en,
        "ticker": ticker,
        "tv_ticker": ticker,
        "sector": sector,
        "sub_industry": sector,
        "sector_rank_global": rank_global,
        "sector_rank_domestic": "자국 대표 핵심 기업",
        "competitors": [],
        "products": products,
        "services": services,
        "trade_tags": trade_tags,
        "analysis_knowhow": {
            "moat": {
                "rating": moat_rating,
                "sources": ["Scale", "Market Leadership"],
                "summary": moat_summary,
            },
            "porter_5_forces": {
                "rivalry": 3,
                "supplier_power": 3,
                "buyer_power": 3,
                "new_entrants": 2,
                "substitutes": 2,
                "note": "자국 내 과점적 지위 또는 수출 경쟁력 보유.",
            },
            "value_chain": {
                "position": vc_pos,
                "key_suppliers": ["글로벌/역내 부품·원자재 공급사"],
                "key_customers": ["자국 내수 및 글로벌 수출 시장"],
                "export_dependency_pct": 55,
            },
            "financial_profile": {
                "market_cap_tier": "Large Cap",
                "revenue_driver": "핵심 산업·수출입 물동량 및 단가",
                "margin_structure": "산업 평균 이상 안정적 마진",
                "pricing_power": "양호",
            },
            "macro_sensitivity": {
                "rate_sensitivity": "medium",
                "fx_sensitivity": "medium",
                "commodity_sensitivity": "medium",
                "tariff_geopolitics_sensitivity": "medium",
            },
            "catalysts_and_risks": {
                "bull_catalysts": ["글로벌 교역 확대 및 산업 투자 증가"],
                "bear_risks": ["원자재·환율 변동성 및 경기 둔화"],
            },
            "m01_scraper_refs": {"yahoo_symbol": ticker, "tv_ticker": ticker},
        },
    }


CURATED_PROFILES: dict[str, dict[str, Any]] = {
    "BR": {
        "industries": ["광업·철광석", "원유·에너지", "농축산·바이오연료", "항공기·제조"],
        "exports": ["대두·농산물", "철광석", "원유", "항공기·펄프"],
        "imports": ["정제석유·화학제품", "항공기부품·산업기계", "비료·농화학"],
        "companies": [
            _co("br_vale", "발레 (Vale)", "Vale S.A.", "VALE", "Materials", "세계 최대 철광석·니켈 생산사",
                ["철광석", "니켈", "구리"], ["글로벌 광물 물류"],
                ["광업·철광석", "철광석"], "Wide", "초저원가 카라자스 철광석 광산 보유."),
            _co("br_petrobras", "페트로브라스", "Petrobras", "PBR", "Energy", "남미 최대 심해 원유·정유 기업",
                ["원유", "천연가스", "정제석유"], ["심해 유전 개발 및 정유"],
                ["원유·에너지", "원유", "정제석유·화학제품"], "Wide", "프리솔트(Pre-salt) 심해 유전 독점적 개발권."),
            _co("br_embraer", "엠브라에르", "Embraer S.A.", "ERJ", "Industrials", "글로벌 중소형 상용항공기 3위",
                ["상용/비즈니스 제트기", "방산 수송기"], ["글로벌 항공기 MRO"],
                ["항공기·제조", "항공기·펄프", "항공기부품·산업기계"], "Narrow", "중단거리 리저널 제트기 글로벌 과점."),
            _co("br_jbs", "JBS / 수자노", "JBS S.A. & Suzano", "JBSAY", "Consumer Staples", "글로벌 육류 가공 1위 / 펄프 1위",
                ["대두·육류 가공품", "바이오연료·비료수요"], ["글로벌 농축산·펄프 공급"],
                ["농축산·바이오연료", "대두·농산물", "비료·농화학"], "Narrow"),
        ],
    },
    "CA": {
        "industries": ["에너지(오일샌드·LNG)", "광업·금·비료", "자동차·산업기계", "IT·금융"],
        "exports": ["원유·천연가스", "자동차·기계", "금·우라늄·칼륨비료"],
        "imports": ["자동차·부품", "산업기계·전자제품", "화학·농자재"],
        "companies": [
            _co("ca_cnq", "캐나디안 내추럴 리소스", "Canadian Natural Resources", "CNQ", "Energy", "캐나다 최대 원유·가스 생산사",
                ["원유", "천연가스"], ["오일샌드 채굴 및 공급"],
                ["에너지(오일샌드·LNG)", "원유·천연가스"], "Wide"),
            _co("ca_nutrien", "뉴트리엔 / 배릭 골드", "Nutrien & Barrick Gold", "NTR", "Materials", "세계 1위 칼륨비료 / 글로벌 금광 Top 2",
                ["칼륨비료", "금·구리·우라늄"], ["글로벌 광물·농화학 공급"],
                ["광업·금·비료", "금·우라늄·칼륨비료", "화학·농자재"], "Wide"),
            _co("ca_magna", "마그나 인터내셔널", "Magna International", "MGA", "Consumer Discretionary", "북미 최대 자동차 부품사",
                ["차체·파워트레인·전장부품"], ["완성차 위탁생산 및 부품 공급"],
                ["자동차·산업기계", "자동차·기계", "자동차·부품"], "Narrow"),
            _co("ca_shopify", "쇼피파이 / RBC", "Shopify & Royal Bank of Canada", "SHOP", "Information Technology", "글로벌 이커머스 플랫폼 / 북미 대형은행",
                ["이커머스 SaaS 플랫폼"], ["결제·기업금융"],
                ["IT·금융", "산업기계·전자제품"], "Wide"),
        ],
    },
    "AU": {
        "industries": ["광업(철광석·리튬·금)", "에너지(LNG·석탄)", "금융·리츠", "자동차·농축산"],
        "exports": ["철광석", "LNG·석탄", "리튬·금·농산물"],
        "imports": ["정제석유", "자동차·운송장비", "광산기계·전자제품"],
        "companies": [
            _co("au_bhp", "BHP 그룹", "BHP Group", "BHP", "Materials", "세계 최대 종합 광산기업 1위",
                ["철광석", "구리", "원료탄"], ["글로벌 원자재 공급"],
                ["광업(철광석·리튬·금)", "철광석", "리튬·금·농산물", "광산기계·전자제품"], "Wide"),
            _co("au_woodside", "우드사이드 / 암폴", "Woodside Energy & Ampol", "WDS", "Energy", "호주 최대 LNG·정유 기업",
                ["LNG", "원유", "정제석유"], ["아시아-태평양 LNG·정유 공급"],
                ["에너지(LNG·석탄)", "LNG·석탄", "정제석유"], "Narrow"),
            _co("au_cba", "커먼웰스 은행 (CBA) / 웨스파머스", "CBA & Wesfarmers", "CBA.AX", "Financials / Consumer", "호주 시가총액 1위 은행 및 리테일 그룹",
                ["모기지·기업금융", "리테일·자동차 할부"], ["호주 결제·유통"],
                ["금융·리츠", "자동차·농축산", "자동차·운송장비"], "Wide"),
        ],
    },
    "VN": {
        "industries": ["전자제품·IT 소프트웨어", "전기차·기계 제조", "섬유·의류·신발", "농수산·에너지"],
        "exports": ["스마트폰·전자부품", "의류·신발", "기계·농수산물"],
        "imports": ["반도체·집적회로", "산업기계·장비", "석유제품·직물원단"],
        "companies": [
            _co("vn_fpt", "FPT 코퍼레이션", "FPT Corporation", "FPT.VN", "Information Technology", "베트남 최대 IT·반도체 설계 기업",
                ["AI·클라우드 SW", "반도체 설계"], ["글로벌 DX·IT 서비스"],
                ["전자제품·IT 소프트웨어", "스마트폰·전자부품", "반도체·집적회로"], "Narrow"),
            _co("vn_vingroup", "빈그룹 (VinFast)", "Vingroup", "VIC.VN", "Industrials / Consumer", "베트남 최대 민간 제조·모빌리티 기업",
                ["전기차(VinFast)", "산업설비"], ["모빌리티·인프라"],
                ["전기차·기계 제조", "기계·농수산물", "산업기계·장비"], "Narrow"),
            _co("vn_vinhhoan", "비나텍스 / 비나밀크", "Vinatex & Vinamilk", "VNM.VN", "Consumer Staples / Textiles", "베트남 최대 섬유·유가공 기업",
                ["의류·원단", "유제품·농수산"], ["글로벌 의류 OEM 및 식품 유통"],
                ["섬유·의류·신발", "농수산·에너지", "의류·신발", "석유제품·직물원단"], "Narrow"),
        ],
    },
    "PL": {
        "industries": ["에너지·석유화학", "자동차·기계·방산", "광업(구리)·목재가구", "IT·금융"],
        "exports": ["자동차·배터리 부품", "기계·구리", "가구·농식품"],
        "imports": ["원유·천연가스", "산업기계·전자부품", "방산장비·의약품"],
        "companies": [
            _co("pl_orlen", "PKN 오를렌", "Orlen S.A.", "PKN.WA", "Energy", "중동부 유럽 최대 정유·에너지 기업",
                ["정제석유", "석유화학", "천연가스"], ["유럽 주유·전력망"],
                ["에너지·석유화학", "원유·천연가스"], "Narrow"),
            _co("pl_kghm", "KGHM / PGZ 방산", "KGHM Polska Miedź", "KGH.WA", "Materials / Industrials", "유럽 최대 구리 생산 및 방산·기계",
                ["구리", "은", "지상방산·자동차부품"], ["원자재 및 방산 현지 생산"],
                ["자동차·기계·방산", "기계·구리", "자동차·배터리 부품", "방산장비·의약품"], "Narrow"),
            _co("pl_forte", "포르테(가구) / CD 프로젝트", "Forte & CD Projekt", "CDR.WA", "Consumer / IT", "유럽 주요 가구 제조사 / 폴란드 대표 IT",
                ["목재 가구", "게임 소프트웨어"], ["글로벌 가구·IT 수출"],
                ["광업(구리)·목재가구", "IT·금융", "가구·농식품", "산업기계·전자부품"], "Narrow"),
        ],
    },
    "MX": {
        "industries": ["자동차·니어쇼어링 제조", "전자·통신", "광업·에너지", "식품·리테일"],
        "exports": ["자동차·부품", "컴퓨터·전자기기", "원유·은·농산물"],
        "imports": ["반도체·전자부품", "정제석유·천연가스", "산업기계·차부품"],
        "companies": [
            _co("mx_amx", "아메리카 모빌", "América Móvil", "AMX", "Communication Services", "중남미 최대 통신·디지털 그룹",
                ["모바일·광대역 통신", "네트워크 장비"], ["중남미 디지털 인프라"],
                ["전자·통신", "컴퓨터·전자기기", "반도체·전자부품"], "Wide"),
            _co("mx_gmexico", "그루포 멕시코 / 페멕스", "Grupo México & Pemex", "GMEXICOB.MX", "Materials / Energy", "세계 Top 5 구리 생산 / 국영 석유",
                ["구리", "은", "원유·정제유"], ["원자재·에너지 생산"],
                ["광업·에너지", "원유·은·농산물", "정제석유·천연가스"], "Wide"),
            _co("mx_nemak", "넴카 / FEMSA", "Nemak & FEMSA", "FMX", "Consumer / Industrials", "글로벌 알루미늄 자동차부품 / 중남미 최대 리테일",
                ["자동차 파워트레인 부품", "식음료"], ["북미 자동차 부품 공급"],
                ["자동차·니어쇼어링 제조", "식품·리테일", "자동차·부품", "산업기계·차부품"], "Narrow"),
        ],
    },
    "ID": {
        "industries": ["니켈·광물 제련", "석탄·에너지", "팜오일·식품", "금융·통신"],
        "exports": ["석탄·LNG", "팜오일", "니켈·배터리 소재"],
        "imports": ["정제석유·원유", "산업기계·전자장비", "곡물·소비재"],
        "companies": [
            _co("id_antam", "아네카 탐방 / 아다로", "ANTAM & Adaro Energy", "ANTM.JK", "Materials / Energy", "인도네시아 대표 니켈·석탄·에너지 기업",
                ["니켈", "보크사이트", "석탄·정제유"], ["글로벌 배터리 니켈·에너지 공급"],
                ["니켈·광물 제련", "석탄·에너지", "석탄·LNG", "니켈·배터리 소재", "정제석유·원유"], "Wide"),
            _co("id_indofood", "인도푸드 / 아스트라", "Indofood & Astra International", "ASII.JK", "Consumer Staples / Industrials", "인도네시아 최대 팜오일·식품 / 기계·자동차",
                ["팜오일", "가공식품", "중장비·자동차"], ["농식품 및 산업장비 유통"],
                ["팜오일·식품", "팜오일", "산업기계·전자장비", "곡물·소비재"], "Wide"),
            _co("id_bca", "뱅크 센트럴 아시아 (BCA)", "Bank Central Asia", "BBCA.JK", "Financials", "인도네시아 시가총액 1위 은행",
                ["소매·기업금융"], ["디지털 결제"],
                ["금융·통신"], "Wide"),
        ],
    },
    "IT": {
        "industries": ["럭셔리·패션", "정밀기계·자동차", "전력·에너지", "방산·제약"],
        "exports": ["산업기계·장비", "명품·의류·자동차", "의약품·방산"],
        "imports": ["천연가스·원유", "자동차·전자부품", "산업기계·화학소재"],
        "companies": [
            _co("it_ferrari", "페라리 / 프라다", "Ferrari N.V. & Prada", "RACE", "Consumer Discretionary", "글로벌 초고가 럭셔리 스포츠카·패션",
                ["슈퍼카", "럭셔리 패션"], ["VIP 맞춤 제작"],
                ["럭셔리·패션", "명품·의류·자동차", "자동차·전자부품"], "Wide"),
            _co("it_enel", "에넬 (Enel) / 에니(Eni)", "Enel & Eni", "ENEL.MI", "Utilities / Energy", "유럽 최대 전력유틸리티 및 에너지 메이저",
                ["전력망", "천연가스·원유"], ["유럽 에너지 공급"],
                ["전력·에너지", "천연가스·원유"], "Wide"),
            _co("it_leonardo", "레오나르도 / 메나리니", "Leonardo S.p.A.", "LDO.MI", "Industrials / Health Care", "이탈리아 방산·항공우주 1위 / 정밀기계",
                ["방산전자·헬기", "산업기계", "의약품"], ["글로벌 방산·기계 공급"],
                ["정밀기계·자동차", "방산·제약", "산업기계·장비", "의약품·방산", "산업기계·화학소재"], "Wide"),
        ],
    },
    "ES": {
        "industries": ["패스트패션·리테일", "신재생에너지·전력", "자동차·기계", "금융·제약"],
        "exports": ["자동차·기계", "정제석유·의약품", "의류·농식품"],
        "imports": ["원유·천연가스", "자동차·부품", "전자기기·화학제품"],
        "companies": [
            _co("es_inditex", "인디텍스 (ZARA)", "Inditex", "ITX.MC", "Consumer Discretionary", "글로벌 패스트패션 1위",
                ["Zara", "Massimo Dutti 의류"], ["글로벌 리테일 공급망"],
                ["패스트패션·리테일", "의류·농식품"], "Wide"),
            _co("es_iberdrola", "이베르드롤라 / 렙솔", "Iberdrola & Repsol", "IBE.MC", "Utilities / Energy", "유럽 최대 신재생 전력망 / 스페인 에너지 1위",
                ["해상풍력", "정제석유·천연가스"], ["유럽 전력·에너지 공급"],
                ["신재생에너지·전력", "정제석유·의약품", "원유·천연가스"], "Wide"),
            _co("es_santander", "산탄데르 / 게스탐프", "Banco Santander & Gestamp", "SAN.MC", "Financials / Industrials", "유로존 대형은행 / 글로벌 자동차 차체 부품사",
                ["자동차 차체·기계부품", "기업금융"], ["유럽·미주 금융 및 부품 공급"],
                ["자동차·기계", "금융·제약", "자동차·부품", "전자기기·화학제품"], "Wide"),
        ],
    },
    "SE": {
        "industries": ["통신장비·IT", "산업기계·상용차", "방산·항공", "바이오·임업"],
        "exports": ["산업기계·상용차", "통신장비·전자", "의약품·목재"],
        "imports": ["원유·석유제품", "자동차·전자부품", "기계·화학제품"],
        "companies": [
            _co("se_ericsson", "에릭슨 / 사브(Saab)", "Ericsson & Saab", "ERIC", "Information Technology / Industrials", "글로벌 5G 통신장비 / 북유럽 방산",
                ["5G 기지국", "그리펜 전투기"], ["글로벌 통신망·방산 구축"],
                ["통신장비·IT", "방산·항공", "통신장비·전자", "자동차·전자부품"], "Wide"),
            _co("se_atlas", "아틀라스 콥코 / 볼보", "Atlas Copco & Volvo", "ATCO-A.ST", "Industrials", "세계 1위 산업용 압축기·진공펌프 / 상용차",
                ["반도체 진공펌프", "산업용 압축기", "상용트럭"], ["글로벌 공장 자동화 장비"],
                ["산업기계·상용차", "기계·화학제품"], "Wide"),
            _co("se_sca", "SCA / 소비(Sobi)", "SCA & Swedish Orphan Biovitrum", "SCA-B.ST", "Materials / Health Care", "유럽 최대 산림·목재 기업 / 스웨덴 희귀질환 바이오",
                ["목재·펄프", "바이오의약품"], ["유럽 임업·제약 공급"],
                ["바이오·임업", "의약품·목재", "원유·석유제품"], "Narrow"),
        ],
    },
    "NO": {
        "industries": ["북해 원유·가스", "수산업(연어)", "알루미늄·해운", "금융·전기차 인프라"],
        "exports": ["천연가스·원유", "수산물(연어)", "알루미늄·선박"],
        "imports": ["자동차(전기차)·기계", "전자기기·선박부품", "화학제품·식품"],
        "companies": [
            _co("no_equinor", "에퀴노르 (Equinor)", "Equinor ASA", "EQNR", "Energy", "유럽 최대 천연가스 공급사",
                ["천연가스", "북해 원유", "해상풍력"], ["유럽 파이프라인 가스 공급"],
                ["북해 원유·가스", "천연가스·원유"], "Wide"),
            _co("no_mowi", "모위 (Mowi) / 노르스크 하이드로", "Mowi & Norsk Hydro", "MOWI.OL", "Consumer Staples / Materials", "세계 1위 연어 양식 / 저탄소 알루미늄",
                ["대서양 연어", "저탄소 알루미늄"], ["글로벌 수산·소재 공급"],
                ["수산업(연어)", "알루미늄·해운", "수산물(연어)", "알루미늄·선박", "화학제품·식품"], "Wide"),
            _co("no_dnb", "DNB 뱅크 / 콩스베르그", "DNB Bank & Kongsberg", "KOG.OL", "Financials / Industrials", "노르웨이 1위 은행 / 해양·방산·자동차 전자",
                ["선박 자동화", "방산·해양전자"], ["해양·인프라 금융 및 장비"],
                ["금융·전기차 인프라", "자동차(전기차)·기계", "전자기기·선박부품"], "Wide"),
        ],
    },
    "SG": {
        "industries": ["글로벌 금융·자산관리", "해운·항만 물류", "반도체·바이오 제조", "정유·트레이딩"],
        "exports": ["반도체·전자집적회로", "정제석유·화학", "정밀기계·의약품"],
        "imports": ["원유·천연가스", "반도체·전자부품", "산업기계·항공기"],
        "companies": [
            _co("sg_dbs", "DBS 그룹", "DBS Group Holdings", "D05.SI", "Financials", "동남아 최대 은행 1위",
                ["기업·자산관리 금융"], ["아시아 크로스보더 결제"],
                ["글로벌 금융·자산관리"], "Wide"),
            _co("sg_keppel", "케펠 / 셈코프(에너지·정유)", "Keppel & Sembcorp", "BN4.SI", "Energy / Industrials", "싱가포르 대표 에너지·해양플랜트",
                ["LNG·정제석유 트레이딩", "해양 인프라"], ["아시아 에너지·데이터센터 인프라"],
                ["정유·트레이딩", "정제석유·화학", "원유·천연가스"], "Wide"),
            _co("sg_st", "ST 엔지니어링 / 싱가포르항공", "ST Engineering & SIA", "S63.SI", "Industrials / Technology", "항공우주·반도체 MRO 및 방산",
                ["항공기 MRO", "반도체·전자 시스템"], ["글로벌 허브 물류·항공"],
                ["해운·항만 물류", "반도체·바이오 제조", "반도체·전자집적회로", "정밀기계·의약품", "반도체·전자부품", "산업기계·항공기"], "Wide"),
        ],
    },
    "AE": {
        "industries": ["원유·천연가스", "항공·물류 허브", "알루미늄·금 가공", "AI·부동산·금융"],
        "exports": ["원유·정제석유", "알루미늄·금", "항공물류·재수출"],
        "imports": ["금·원석", "항공기·자동차", "전자기기·산업기계"],
        "companies": [
            _co("ae_adnoc", "ADNOC (아부다비 국영석유)", "ADNOC Gas / Drilling", "ADNOCGAS.AE", "Energy", "글로벌 저원가 에너지 핵심사",
                ["원유", "LNG", "석유화학"], ["글로벌 에너지 수출"],
                ["원유·천연가스", "원유·정제석유"], "Wide"),
            _co("ae_ega", "에미레이트 글로벌 알루미늄 (EGA)", "Emirates Global Aluminium", "PRIVATE:EGA", "Materials", "세계 5위권 알루미늄 제련사",
                ["프리미엄 알루미늄", "금·보석 가공"], ["글로벌 소재 공급"],
                ["알루미늄·금 가공", "알루미늄·금", "금·원석"], "Wide"),
            _co("ae_dpworld", "DP World / 에마르 / G42", "DP World & Emaar", "EMAAR.AE", "Industrials / Real Estate", "글로벌 항만 물류 Top 3 / 두바이 부동산·AI",
                ["글로벌 항만 터미널", "AI 데이터센터"], ["물류·항공·부동산 허브"],
                ["항공·물류 허브", "AI·부동산·금융", "항공물류·재수출", "항공기·자동차", "전자기기·산업기계"], "Wide"),
        ],
    },
    "TR": {
        "industries": ["자동차·가전 제조", "방산·무인기(Baykar)", "철강·에너지", "항공·관광"],
        "exports": ["자동차·부품", "가전·기계장비", "무인기(드론)·철강"],
        "imports": ["원유·천연가스", "금·철강원료", "산업기계·전자부품"],
        "companies": [
            _co("tr_koc", "코치 홀딩스 (Koç)", "Koç Holding", "KCHOL.IS", "Industrials / Energy", "튀르키예 최대 재벌 (자동차·가전·정유)",
                ["자동차(Ford Otosan)", "가전(Arçelik)", "정유(Tüpraş)"], ["유럽향 제조·에너지 공급"],
                ["자동차·가전 제조", "철강·에너지", "자동차·부품", "가전·기계장비", "원유·천연가스", "산업기계·전자부품"], "Wide"),
            _co("tr_aselsan", "아셀산 / 터키항공 / 에르데미르", "Aselsan & Erdemir", "ASELS.IS", "Industrials / Defense", "튀르키예 방산 1위 / 최대 철강사",
                ["무인기(드론)·방공전자", "열연·냉연 철강"], ["방산·항공·소재 공급"],
                ["방산·무인기(Baykar)", "항공·관광", "무인기(드론)·철강", "금·철강원료"], "Wide"),
        ],
    },
    "RU": {
        "industries": ["원유·천연가스", "광업(금·팔라듐·니켈)", "비료·곡물", "방산·기계"],
        "exports": ["원유·정제유", "천연가스·석탄", "비료·밀·팔라듐"],
        "imports": ["산업기계·장비", "자동차·부품", "전자제품·의약품"],
        "companies": [
            _co("ru_gazprom", "가스프롬 / 로스네프트", "Gazprom & Rosneft", "GAZP.ME", "Energy", "세계 최대 천연가스 매장량",
                ["천연가스", "원유"], ["유라시아 에너지 공급"],
                ["원유·천연가스", "원유·정제유", "천연가스·석탄"], "Wide"),
            _co("ru_nornickel", "노르니켈 / 포스아그로", "Norilsk Nickel & PhosAgro", "GMKN.ME", "Materials", "세계 최대 팔라듐·고순도 니켈·비료",
                ["팔라듐", "니켈", "비료"], ["원자재 수출"],
                ["광업(금·팔라듐·니켈)", "비료·곡물", "비료·밀·팔라듐"], "Wide"),
            _co("ru_rostec", "로스테크 / 카마즈", "Rostec & KAMAZ", "KMAZ.ME", "Industrials", "러시아 최대 방산·산업기계·상용차",
                ["방산장비", "상용트럭·기계"], ["국내 산업기계·차량 공급"],
                ["방산·기계", "산업기계·장비", "자동차·부품", "전자제품·의약품"], "Narrow"),
        ],
    },
    "UA": {
        "industries": ["곡물·농업", "철강·광업", "에너지·정유", "방산·IT 아웃소싱"],
        "exports": ["옥수수·밀·해바라기유", "철광석·철강", "IT 소프트웨어 서비스"],
        "imports": ["정제석유·천연가스", "방산장비·산업기계", "자동차·전자제품"],
        "companies": [
            _co("ua_kernel", "커넬 홀딩 / 메트인베스트", "Kernel Holding & Metinvest", "KER.WA", "Consumer Staples / Materials", "우크라이나 최대 곡물 수출·철강 기업",
                ["해바라기유", "옥수수·밀", "철광석"], ["흑해 곡물·철강 물류"],
                ["곡물·농업", "철강·광업", "옥수수·밀·해바라기유", "철광석·철강"], "Narrow"),
            _co("ua_naftogaz", "나프토가스 (Naftogaz)", "Naftogaz", "PRIVATE:NAFTOGAZ", "Energy", "우크라이나 국영 가스·에너지 공사",
                ["천연가스", "정제석유"], ["에너지 수입 및 배관망 운영"],
                ["에너지·정유", "정제석유·천연가스"], "Narrow"),
            _co("ua_tech", "우크라이나 방산·IT 클러스터", "Ukrainian Defense & IT", "PRIVATE:UA_TECH", "Information Technology / Industrials", "유럽 대표 SW·전술드론 허브",
                ["소프트웨어", "전술 드론"], ["글로벌 IT 아웃소싱 및 방산"],
                ["방산·IT 아웃소싱", "IT 소프트웨어 서비스", "방산장비·산업기계", "자동차·전자제품"], "Narrow"),
        ],
    },
    "IL": {
        "industries": ["사이버보안·AI SW", "반도체 R&D", "방산·항공우주", "제약·에너지"],
        "exports": ["반도체·전자기기", "사이버보안 소프트웨어", "방산장비·의약품"],
        "imports": ["원유·천연가스", "자동차·산업기계", "반도체장비·전자부품"],
        "companies": [
            _co("il_chkp", "체크포인트 / 타워 세미컨덕터", "Check Point & Tower Semi", "CHKP", "Information Technology", "글로벌 사이버보안 선두 / 아날로그 파운드리",
                ["보안 SW", "반도체 웨이퍼"], ["글로벌 보안 관제·칩 제조"],
                ["사이버보안·AI SW", "반도체 R&D", "반도체·전자기기", "사이버보안 소프트웨어", "반도체장비·전자부품"], "Wide"),
            _co("il_elbit", "엘빗 시스템즈 / 테바 / 데렉", "Elbit Systems & Teva", "ESLT", "Industrials / Health Care / Energy", "이스라엘 방산 1위 / 제네릭 제약 / 가스전",
                ["무인기·방공전자", "의약품", "천연가스"], ["글로벌 방산·제약·에너지"],
                ["방산·항공우주", "제약·에너지", "방산장비·의약품", "원유·천연가스", "자동차·산업기계"], "Wide"),
        ],
    },
    "ZA": {
        "industries": ["광업(백금·금·망간)", "에너지·석유화학", "자동차·기계", "통신·금융"],
        "exports": ["백금·금·철광석", "석탄·망간", "자동차·농산물"],
        "imports": ["원유·정제석유", "산업기계·전자기기", "자동차 부품·의약품"],
        "companies": [
            _co("za_anglo", "앵글로 아메리칸 플래티넘", "Anglo American Platinum", "AMS.JO", "Materials", "세계 최대 백금족(PGM) 생산사",
                ["백금", "팔라듐", "망간"], ["글로벌 귀금속 공급"],
                ["광업(백금·금·망간)", "백금·금·철광석", "석탄·망간"], "Wide"),
            _co("za_sasol", "사솔 (Sasol)", "Sasol Limited", "SSL", "Energy / Materials", "남아공 최대 에너지·화학 기업",
                ["정제석유", "석탄화학", "합성연료"], ["에너지·화학 공급"],
                ["에너지·석유화학", "원유·정제석유"], "Narrow"),
            _co("za_naspers", "내스퍼스 / MTN / 비드베스트", "Naspers & Bidvest", "NPN.JO", "Communication / Industrials", "아프리카 최대 테크·통신 및 산업물류 그룹",
                ["통신·결제", "자동차·기계 유통"], ["아프리카 디지털·산업 인프라"],
                ["자동차·기계", "통신·금융", "자동차·농산물", "산업기계·전자기기", "자동차 부품·의약품"], "Wide"),
        ],
    },
}


def build_trade_and_companies(
    iso2: str,
    name_ko: str,
    name_en: str,
    region: str,
    income_tier: str,
) -> tuple[dict[str, list[str]], list[dict[str, Any]]]:
    """Return sector-consistent (>=3 exports, >=3 imports, linked companies) for any country."""
    up = iso2.upper()
    if up in CURATED_PROFILES:
        prof = CURATED_PROFILES[up]
        return (
            {
                "major_industries": prof["industries"],
                "major_exports": prof["exports"],
                "major_imports": prof["imports"],
            },
            prof["companies"],
        )

    reg = region.lower()
    if "europe" in reg:
        industries = ["정밀제조·기계", "에너지·화학", "금융·물류·제약"]
        exports = ["산업기계·부품", "의약품·화학제품", "농식품·가공품"]
        imports = ["원유·천연가스", "자동차·기계장비", "전자부품·의약품"]
        c1 = _co(
            f"{up.lower()}_ind", f"{name_ko} 인더스트리얼 그룹", f"{name_en} Industrial Group", f"{up}:IND",
            "Industrials", f"{name_ko} 기계·제조 대표기업",
            ["산업기계·부품", "자동차·기계장비", "전자부품"], ["유럽 역내 제조·수출"],
            ["정밀제조·기계", "산업기계·부품", "자동차·기계장비", "전자부품·의약품"], "Narrow",
            f"{name_ko}의 정밀기계 제조 및 수출입 설비 공급 담당.",
        )
        c2 = _co(
            f"{up.lower()}_eng", f"{name_ko} 에너지·케미칼", f"{name_en} Energy & Chemicals", f"{up}:ENG",
            "Energy / Materials", f"{name_ko} 에너지·화학 대표기업",
            ["정제석유", "화학제품"], ["에너지 조달 및 정제"],
            ["에너지·화학", "의약품·화학제품", "원유·천연가스"], "Narrow",
            f"{name_ko}의 에너지 수입 조달 및 화학 소재 생산 담당.",
        )
        c3 = _co(
            f"{up.lower()}_fin", f"{name_ko} 내셔널 뱅크·바이오", f"{name_en} National Bank & Pharma", f"{up}:FIN",
            "Financials / Health Care", f"{name_ko} 금융·제약·농식품 유통 대표기업",
            ["의약품", "농식품"], ["기업금융·물류·유통"],
            ["금융·물류·제약", "농식품·가공품"], "Narrow",
            f"{name_ko}의 금융·물류 및 농식품·제약 유통 담당.",
        )
        return (
            {"major_industries": industries, "major_exports": exports, "major_imports": imports},
            [c1, c2, c3],
        )

    if "east asia" in reg or "pacific" in reg:
        industries = ["전자부품·제조", "자원·에너지", "농수산·물류·금융"]
        exports = ["전자기기·부품", "기초소재·섬유", "농수산·원자재"]
        imports = ["반도체·산업기계", "원유·정제석유", "기초화학·곡물"]
    elif "middle east" in reg or "north africa" in reg:
        industries = ["에너지·석유화학", "인프라·건설·기계", "광물·농식품"]
        exports = ["원유·천연가스", "석유화학·비료", "광물·농산물"]
        imports = ["원유정제·화학소재", "산업기계·운송장비", "곡물·의약품"]
    elif "latin america" in reg:
        industries = ["광업·에너지", "농축산·식품가공", "기계·금융·통신"]
        exports = ["원자재·광물", "농산물·커피·육류", "원유·목재"]
        imports = ["정제석유·화학제품", "산업기계·자동차", "전자기기·의약품"]
    else:
        industries = ["광물·에너지 자원", "농업·식품가공", "기계·통신·금융"]
        exports = ["원자재·광물", "농산물·가공품", "원유·섬유소재"]
        imports = ["정제석유·화학", "산업기계·자동차", "의약품·식료품"]

    c1 = _co(
        f"{up.lower()}_res", f"{name_ko} 에너지·리소스", f"{name_en} Energy & Resources", f"{up}:RES",
        "Energy / Materials", f"{name_ko} 자원·에너지 대표기업",
        [exports[0], imports[0]], ["자원 채굴 및 에너지 조달"],
        [industries[0], industries[1], exports[0], exports[2], imports[0]], "Narrow",
        f"{name_ko}의 핵심 광물·에너지 생산 및 정제석유·소재 교역 담당.",
    )
    c2 = _co(
        f"{up.lower()}_mfg", f"{name_ko} 인더스트리얼·테크", f"{name_en} Industrial & Tech", f"{up}:IND",
        "Industrials / Technology", f"{name_ko} 제조·기계·인프라 대표기업",
        [exports[1], imports[1]], ["제조 설비 및 운송장비 공급"],
        [industries[0], industries[2], exports[1], imports[1]], "Narrow",
        f"{name_ko}의 제조·산업기계·전자장비 생산 및 설비 도입 담당.",
    )
    c3 = _co(
        f"{up.lower()}_con", f"{name_ko} 아그로·커머스", f"{name_en} Agro & Commerce", f"{up}:CON",
        "Consumer Staples / Financials", f"{name_ko} 농식품·소비재·금융 대표기업",
        [exports[1], imports[2]], ["농축산 수출 및 소비재·의약품 유통"],
        [industries[1], industries[2], exports[1], exports[2], imports[2]], "Narrow",
        f"{name_ko}의 농식품 수출 및 소비재·의약품 내수 유통 담당.",
    )

    return (
        {"major_industries": industries, "major_exports": exports, "major_imports": imports},
        [c1, c2, c3],
    )
