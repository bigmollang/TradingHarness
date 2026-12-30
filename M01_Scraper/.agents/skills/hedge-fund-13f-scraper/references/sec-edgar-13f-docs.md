# SEC EDGAR Form 13F Official Reference

Official developer rules and endpoints for scraping institutional Form 13F-HR holdings from SEC EDGAR.

---

## 1. SEC EDGAR Fair Access Rules (Mandatory)
- **Official Docs:** https://www.sec.gov/edgar/searchedgar/accessing-edgar-data
- **Authentication:** No API key required.
- **User-Agent Header (REQUIRED):** Every request MUST include a descriptive `User-Agent` in the format `Sample Company Name AdminContact@<domain>.com`. Missing or generic `User-Agent` headers return `HTTP 403 Forbidden`.
  - Can be overridden via `SEC_EDGAR_USER_AGENT` in `.env`.
- **Rate Limit (STRICT):** Maximum **10 requests per second** per IP across all EDGAR endpoints. Always sleep at least `0.15s` between sequential requests.

---

## 2. Endpoints & Data Flow

1. **Search Institutional Filers (`13F-HR`):**
   - `GET https://efts.sec.gov/LATEST/search-index?q={query}&forms=13F-HR`
   - Returns matching `13F-HR` filings with `ciks`, `display_names`, `adsh` (accession number), `file_date`, `period_ending`.
2. **List Company / Fund Submissions:**
   - `GET https://data.sec.gov/submissions/CIK{cik10}.json` *(CIK zero-padded to 10 digits)*
   - Filter `filings.recent.form` for `13F-HR` or `13F-HR/A`.
3. **Locate Information Table XML (`index.json`):**
   - `GET https://www.sec.gov/Archives/edgar/data/{cik_int}/{accession_no_nodashes}/index.json`
   - Inspect `directory.item[]` for `.xml` files containing `<infoTable>` (excluding `primary_doc.xml`).
4. **Parse 13F Information Table XML:**
   - Elements under `<infoTable>`: `nameOfIssuer`, `titleOfClass`, `cusip`, `value` *(note: SEC 13F value is reported in **USD thousands** for filings prior to Jan 2023 and **USD dollars** for filings from Jan 2023 onward — always check `shares` alongside `value`)*, `shrsOrPrnAmt/sshPrnamt`, `shrsOrPrnAmt/sshPrnamtType` (`SH` or `PRN`), `putCall`, `investmentDiscretion`, `votingAuthority/{Sole,Shared,None}`.

---

## 3. Well-Known Fund CIKs (Quick Reference)
- `0001067983`: Berkshire Hathaway Inc (Warren Buffett)
- `0001336528`: Pershing Square Capital Management (Bill Ackman)
- `0001350694`: Bridgewater Associates (Ray Dalio)
- `0001037389`: Renaissance Technologies
- `0001649339`: Scion Asset Management (Michael Burry)
- `0001029160`: Soros Fund Management

---

## 4. Other Section 5.1 Sources
- **3spread (13F API):** Key-authenticated REST API (`https://www.3spread.com/`); requires account registration & API key.
- **Apify (SEC 13F Actor):** Commercial SaaS actor (`https://apify.com/`); requires paid `APIFY_TOKEN`.
