"""Brokerage order execution (KIS REST API + safe paper/dry-run ledger)."""

from __future__ import annotations

import hashlib
import json
import logging
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any

from .config import (
    M01_ROOT,
    M03_ROOT,
    STATE_DIR,
    ReconciliationError,
    assert_live_execution_allowed,
    check_brokerage_env,
    ensure_dirs,
    guard_execution_data_origin,
    load_m01_env,
)
from .exit_level_resolver import resolve_dynamic_exit_levels, round_tick
from .tax_and_fee import calculate_trade_cost

logger = logging.getLogger(__name__)
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)

KIS_REAL_URL = "https://openapi.koreainvestment.com:9443"
KIS_VTS_URL = "https://openapivts.koreainvestment.com:29443"


def _fetch_m03_signals() -> dict[str, Any]:
    """Run M03_Strategy unified runner in-process or fallback to default basket."""
    m03_scripts = M03_ROOT / "scripts"
    if m03_scripts.exists() and str(m03_scripts) not in sys.path:
        sys.path.insert(0, str(m03_scripts))
    try:
        from m03_core import build_sm01_input, build_sm02_input, build_sm04_input
        return {
            "SM01": build_sm01_input(),
            "SM02": build_sm02_input(),
            "SM04": build_sm04_input(),
        }
    except Exception:
        return {}


def _is_market_regular_open(is_us: bool, now: datetime | None = None) -> bool:
    """Return True only when the target exchange (US or KRX) is in regular trading hours."""
    m01_scrapers = M01_ROOT / "scrapers"
    if m01_scrapers.exists() and str(m01_scrapers) not in sys.path:
        sys.path.insert(0, str(m01_scrapers))
    try:
        import market_hours  # type: ignore[import-not-found]

        status = market_hours.get_market_status("US" if is_us else "KRX", now=now)
        return bool(status.get("is_regular_open", False))
    except Exception as exc:
        logger.warning("Market-hours check failed (fail-close): %s", exc)
        return False


def _resolve_symbol_from_discovery(
    group: str,
    default_tuple: tuple[str, str, float, str],
    allocated_krw: float,
    fx_rate: float,
    used_symbols: set[str],
) -> tuple[str, str, float, str]:
    """Select an eligible KIS-tradable pick from M02 daily_discovery.json horizons."""
    m02_root = M01_ROOT.parent / "M02_Analyzer"
    if m02_root.exists() and str(m02_root) not in sys.path:
        sys.path.insert(0, str(m02_root))
    try:
        from daily_discovery import load_latest_discovery  # type: ignore[import-not-found]

        disc = load_latest_discovery(max_age_days=1)
        if not disc or str(disc.get("data_origin", "")).upper() not in ("LIVE", "CACHE"):
            return default_tuple
        horizons = disc.get("horizons", {})
        preferred_order = ("long", "medium", "short") if group in ("SM01", "SM02", "SM06") else ("short", "medium", "long")
        candidates: list[dict[str, Any]] = []
        for h_key in preferred_order:
            candidates.extend(horizons.get(h_key, []))

        budget_krw = allocated_krw * 0.35
        for cand in candidates:
            raw_ticker = str(cand.get("ticker", "")).strip()
            if ":" not in raw_ticker:
                continue
            exch_raw, sym = raw_ticker.split(":", 1)
            exch_up = exch_raw.upper()
            if sym in used_symbols:
                continue
            price = float(cand.get("price") or 0.0)
            if price <= 0:
                continue
            if exch_up in ("KRX", "KOSDAQ"):
                if budget_krw >= price:
                    return (sym, "KOSPI" if exch_up == "KRX" else "KOSDAQ", price, "KRX")
            elif exch_up in ("NASDAQ", "NYSE", "AMEX"):
                exch_kis = "NASD" if exch_up == "NASDAQ" else exch_up
                if budget_krw >= price * fx_rate:
                    return (sym, "US_STOCK", price, exch_kis)
    except Exception:
        pass
    return default_tuple


def _default_symbol_for_group(group: str, small_cap: bool = False) -> tuple[str, str, float, str]:
    """Return (symbol, market, reference_price_krw_or_usd, exchange_code) for strategy group.

    Matches M03_Strategy's mixed Domestic (KRX) + Overseas (US) universe.
    When small_cap=True (< 2M KRW per strategy), uses low-unit-price ETFs/stocks so orders fill cleanly.
    """
    if small_cap:
        small_map = {
            "SM01": ("NVDA", "US_STOCK", 135.0, "NASD"),
            "SM02": ("360750", "KR_ETF_OVERSEAS", 19_000.0, "KRX"),  # TIGER 미국S&P500
            "SM03": ("005930", "KOSPI", 65_000.0, "KRX"),
            "SM04": ("133690", "KR_ETF_OVERSEAS", 130_000.0, "KRX"), # TIGER 미국나스닥100
            "SM05": ("441680", "KR_ETF_OVERSEAS", 11_000.0, "KRX"),  # TIGER 미국배당+7%프리미엄
            "SM06": ("005930", "KOSPI", 65_000.0, "KRX"),
        }
        return small_map.get(group, ("360750", "KR_ETF_OVERSEAS", 19_000.0, "KRX"))

    mapping = {
        "SM01": ("NVDA", "US_STOCK", 135.0, "NASD"),
        "SM02": ("SPY", "US_ETF", 590.0, "AMEX"),
        "SM03": ("000660", "KOSPI", 180_000.0, "KRX"),
        "SM04": ("QQQ", "US_ETF", 510.0, "NASD"),
        "SM05": ("069500", "KR_ETF_EQUITY", 35_000.0, "KRX"),
        "SM06": ("NVDA", "US_STOCK", 135.0, "NASD"),
    }
    return mapping.get(group, ("SPY", "US_ETF", 590.0, "AMEX"))


def compute_exit_levels(
    entry_price: float,
    market: str,
    strategy_id: str = "SM01_S2M01_Value_Quality_Long",
    regime: str = "SIDEWAYS",
    use_live_m02: bool = False,
) -> dict[str, Any]:
    """Compute M02+M03+M04 dynamic exit/pyramiding levels (no averaging down)."""
    return resolve_dynamic_exit_levels(
        symbol="",
        entry_price=entry_price,
        market=market,
        strategy_id=strategy_id,
        regime=regime,
        use_live_m02=use_live_m02,
    )


class KISOrderClient:
    """Minimal KIS Open API order client using credentials from M01_Scraper/.env."""

    def __init__(self, paper: bool = True) -> None:
        self.env = load_m01_env()
        self.paper = paper
        self.base_url = KIS_VTS_URL if paper else KIS_REAL_URL
        self.app_key = self.env.get("KIS_APP_KEY", "")
        self.app_secret = self.env.get("KIS_APP_SECRET", "")
        self.cano = self.env.get("KIS_PAPER_ACCOUNT_NO" if paper else "KIS_ACCOUNT_NO", "")
        self.acnt_prdt_cd = self.env.get("KIS_ACCOUNT_PRDT_CD", "01") or "01"

    def is_ready(self) -> bool:
        return bool(self.app_key and self.app_secret and self.cano)

    def _post_json(self, url: str, payload: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
        req_headers = {
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "M05-Investment-Executor/1.0",
        }
        if headers:
            req_headers.update(headers)
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=req_headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            try:
                err_json = json.loads(body)
                msg_cd = err_json.get("msg_cd") or err_json.get("error_code", "")
                msg1 = err_json.get("msg1") or err_json.get("error_description", "")
            except ValueError:
                msg_cd, msg1 = "", body
            logger.error("KIS HTTP %s on %s [msg_cd=%s]: %s", exc.code, url, msg_cd, msg1)
            raise RuntimeError(f"KIS HTTP {exc.code} on {url} [msg_cd={msg_cd}]: {msg1 or body}") from exc

        rt_cd = data.get("rt_cd")
        if rt_cd is not None and str(rt_cd) != "0":
            msg_cd = data.get("msg_cd", "")
            msg1 = data.get("msg1", "")
            logger.error("KIS API error on %s [rt_cd=%s, msg_cd=%s]: %s", url, rt_cd, msg_cd, msg1)
        return data

    def _get_token(self) -> str:
        cache_name = "kis_token_vts.json" if self.paper else "kis_token_real.json"
        cache_path = M01_ROOT / ".cache" / cache_name
        if cache_path.is_file():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if cached.get("access_token") and time.time() + 60 < float(cached.get("expires_at", 0)):
                    return str(cached["access_token"])
            except (ValueError, OSError):
                pass

        data = self._post_json(
            f"{self.base_url}/oauth2/tokenP",
            {
                "grant_type": "client_credentials",
                "appkey": self.app_key,
                "appsecret": self.app_secret,
            },
        )
        token = data.get("access_token")
        if not token:
            raise RuntimeError(f"KIS auth failed: {data}")
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps(
                {
                    "access_token": token,
                    "expires_at": time.time() + max(int(data.get("expires_in", 86400)), 60),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return str(token)

    def place_domestic_cash_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        price: int = 0,
    ) -> dict[str, Any]:
        """Submit domestic cash order (TTTC0802U/0801U or VTTC0802U/0801U)."""
        if not self.is_ready():
            raise RuntimeError("KIS account credentials incomplete in M01_Scraper/.env")
        token = self._get_token()
        is_buy = side.upper() == "BUY"
        tr_id = ("VTTC0802U" if is_buy else "VTTC0801U") if self.paper else ("TTTC0802U" if is_buy else "TTTC0801U")
        ord_dvsn = "01" if price == 0 else "00"  # 01: 시장가, 00: 지정가

        payload = {
            "CANO": self.cano,
            "ACNT_PRDT_CD": self.acnt_prdt_cd,
            "PDNO": symbol,
            "ORD_DVSN": ord_dvsn,
            "ORD_QTY": str(qty),
            "ORD_UNPR": str(price),
        }
        return self._post_json(
            f"{self.base_url}/uapi/domestic-stock/v1/trading/order-cash",
            payload,
            headers={
                "authorization": f"Bearer {token}",
                "appkey": self.app_key,
                "appsecret": self.app_secret,
                "tr_id": tr_id,
            },
        )

    def place_overseas_reserve_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        price_usd: float,
        exchange_code: str = "NASD",
    ) -> dict[str, Any]:
        """Submit US overseas stock/ETF reservation order (TTTT3014U/3016U or VTTT3014U/3016U)."""
        if not self.is_ready():
            raise RuntimeError("KIS account credentials incomplete in M01_Scraper/.env")
        token = self._get_token()
        is_buy = side.upper() == "BUY"
        tr_id = ("VTTT3014U" if is_buy else "VTTT3016U") if self.paper else ("TTTT3014U" if is_buy else "TTTT3016U")

        payload = {
            "CANO": self.cano,
            "ACNT_PRDT_CD": self.acnt_prdt_cd,
            "OVRS_EXCG_CD": exchange_code,
            "PDNO": symbol,
            "FT_ORD_QTY": str(qty),
            "FT_ORD_UNPR3": f"{price_usd:.2f}",
            "ORD_SVR_DVSN_CD": "0",
        }
        return self._post_json(
            f"{self.base_url}/uapi/overseas-stock/v1/trading/order-resv",
            payload,
            headers={
                "authorization": f"Bearer {token}",
                "appkey": self.app_key,
                "appsecret": self.app_secret,
                "tr_id": tr_id,
            },
        )

    def place_overseas_cash_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        price_usd: float,
        exchange_code: str = "NASD",
        fallback_reserve: bool = False,
    ) -> dict[str, Any]:
        """Submit US overseas stock/ETF cash order during regular market hours (no auto-reserve fallback)."""
        if not self.is_ready():
            raise RuntimeError("KIS account credentials incomplete in M01_Scraper/.env")
        token = self._get_token()
        is_buy = side.upper() == "BUY"
        tr_id = ("VTTT1002U" if is_buy else "VTTT1006U") if self.paper else ("TTTT1002U" if is_buy else "TTTT1006U")

        payload = {
            "CANO": self.cano,
            "ACNT_PRDT_CD": self.acnt_prdt_cd,
            "OVRS_EXCG_CD": exchange_code,
            "PDNO": symbol,
            "ORD_QTY": str(qty),
            "OVRS_ORD_UNPR": f"{price_usd:.2f}",
            "ORD_SVR_DVSN_CD": "0",
            "ORD_DVSN": "00",  # 지정가
        }
        res = self._post_json(
            f"{self.base_url}/uapi/overseas-stock/v1/trading/order",
            payload,
            headers={
                "authorization": f"Bearer {token}",
                "appkey": self.app_key,
                "appsecret": self.app_secret,
                "tr_id": tr_id,
            },
        )
        if fallback_reserve and str(res.get("rt_cd")) != "0" and res.get("msg_cd") == "APBK0918":
            logger.info("Outside US market hours (APBK0918); routing %s %s x%d to overseas reservation order.", side, symbol, qty)
            res = self.place_overseas_reserve_order(
                symbol=symbol, side=side, qty=qty, price_usd=price_usd, exchange_code=exchange_code
            )
            res["_routed_via"] = "order-resv"
        return res

    def _get_json(self, path: str, tr_id: str, params: dict[str, Any]) -> dict[str, Any]:
        if not self.is_ready():
            raise RuntimeError("KIS account credentials incomplete in M01_Scraper/.env")
        token = self._get_token()
        qs = urllib.parse.urlencode(params)
        url = f"{self.base_url}{path}?{qs}"
        req = urllib.request.Request(
            url,
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": "M05-Investment-Executor/1.0",
                "authorization": f"Bearer {token}",
                "appkey": self.app_key,
                "appsecret": self.app_secret,
                "tr_id": tr_id,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            logger.error("KIS GET HTTP %s on %s: %s", exc.code, url, body)
            raise RuntimeError(f"KIS GET HTTP {exc.code}: {body}") from exc

    def fetch_domestic_holdings(self) -> list[dict[str, Any]]:
        """Fetch current domestic holdings via TTTC8434R / VTTC8434R."""
        tr_id = "VTTC8434R" if self.paper else "TTTC8434R"
        data = self._get_json(
            "/uapi/domestic-stock/v1/trading/inquire-balance",
            tr_id,
            {
                "CANO": self.cano,
                "ACNT_PRDT_CD": self.acnt_prdt_cd,
                "AFHR_FLPR_YN": "N",
                "OFL_YN": "",
                "INQR_DVSN": "02",
                "UNPR_DVSN": "01",
                "FUND_STTL_ICLD_YN": "N",
                "FNCG_AMT_AUTO_RDPT_YN": "N",
                "PRCS_DVSN": "00",
                "CTX_AREA_FK100": "",
                "CTX_AREA_NK100": "",
            },
        )
        return [x for x in data.get("output1", []) if int(float(x.get("hldg_qty", 0))) > 0]

    def fetch_overseas_holdings(self, exchange_code: str = "NASD") -> list[dict[str, Any]]:
        """Fetch current overseas holdings via TTTS3012R / VTTS3012R."""
        tr_id = "VTTS3012R" if self.paper else "TTTS3012R"
        data = self._get_json(
            "/uapi/overseas-stock/v1/trading/inquire-balance",
            tr_id,
            {
                "CANO": self.cano,
                "ACNT_PRDT_CD": self.acnt_prdt_cd,
                "OVRS_EXCG_CD": exchange_code,
                "TR_CRCY_CD": "USD",
                "CTX_AREA_FK200": "",
                "CTX_AREA_NK200": "",
            },
        )
        return [x for x in data.get("output1", []) if int(float(x.get("ovrs_cblc_qty", 0))) > 0]

    def fetch_overseas_current_price(self, symbol: str, exchange_code: str = "NASD") -> float | None:
        """Fetch latest overseas stock/ETF price via HHDFS00000300."""
        excd_map = {"NASD": "NAS", "NYSE": "NYS", "AMEX": "AMS"}
        excd = excd_map.get(exchange_code.upper(), "NAS")
        try:
            data = self._get_json(
                "/uapi/overseas-price/v1/quotations/price",
                "HHDFS00000300",
                {"AUTH": "", "EXCD": excd, "SYMB": symbol},
            )
            last_px = data.get("output", {}).get("last")
            return float(last_px) if last_px else None
        except Exception:
            return None

    def place_domestic_reserve_sell(
        self,
        symbol: str,
        qty: int,
        price_krw: int,
    ) -> dict[str, Any]:
        """Submit domestic reservation sell order (CTSC0008U, real account 15:40~07:30)."""
        if not self.is_ready():
            raise RuntimeError("KIS account credentials incomplete in M01_Scraper/.env")
        if self.paper:
            return {"rt_cd": "0", "msg_cd": "PAPER_RESV", "msg1": "Paper domestic reserve sell simulated."}
        token = self._get_token()
        payload = {
            "CANO": self.cano,
            "ACNT_PRDT_CD": self.acnt_prdt_cd,
            "PDNO": symbol,
            "ORD_DVSN_CD": "00",  # 지정가
            "ORD_QTY": str(qty),
            "ORD_UNPR": str(int(price_krw)),
            "SLL_BUY_DVSN_CD": "01",  # 01: 매도
            "ORD_OBJT_CBLC_DVSN_CD": "10",  # 10: 현금
        }
        return self._post_json(
            f"{self.base_url}/uapi/domestic-stock/v1/trading/order-resv",
            payload,
            headers={
                "authorization": f"Bearer {token}",
                "appkey": self.app_key,
                "appsecret": self.app_secret,
                "tr_id": "CTSC0008U",
            },
        )


def build_order_idempotency_key(
    strategy_id: str,
    symbol: str,
    side: str,
    qty: int,
    trade_date: str,
    execution_mode: str,
) -> str:
    """Build deterministic idempotency key to prevent duplicate orders."""
    raw = f"{strategy_id}|{symbol}|{side.upper()}|{qty}|{trade_date}|{execution_mode}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def reconcile_exit_state(
    exits_positions: dict[str, Any],
    held_map: dict[str, dict[str, Any]] | None = None,
) -> None:
    """Verify consistency between held quantities, split TP orders, price ordering, and PENDING_ENTRY_FILL states."""
    for sym, pos in exits_positions.items():
        pos_qty = int(pos.get("qty", 0))
        split_orders = pos.get("split_tp_orders", [])
        if split_orders:
            split_sum = sum(int(o.get("qty", 0)) for o in split_orders)
            if split_sum != pos_qty:
                raise ReconciliationError(
                    f"Split TP quantity mismatch for {sym}: sum(split_tp_orders)={split_sum} != qty={pos_qty}"
                )
        sl_px = float(pos.get("stop_loss_price") or 0.0)
        tp_px = float(pos.get("take_profit_price") or 0.0)
        partial = pos.get("partial_exit_plan") or {}
        entry_px = float(pos.get("entry_price") or 0.0)
        high_px = float(partial.get("high_since_entry") or 0.0)
        ratchet_active = bool(partial.get("ratchet_moved")) or (entry_px > 0 and high_px > entry_px * 1.05)
        if sl_px > 0 and tp_px > 0 and not ratchet_active and sl_px >= tp_px:
            raise ReconciliationError(
                f"Exit price inversion for {sym}: stop_loss_price={sl_px} >= take_profit_price={tp_px}"
            )
        tp1_px = float(partial.get("tp1_price") or 0.0)
        final_sl_px = float(partial.get("final_sl_price") or 0.0)
        if tp1_px > 0 and final_sl_px > 0 and not ratchet_active and tp1_px <= final_sl_px:
            raise ReconciliationError(
                f"Partial exit price inversion for {sym}: tp1_price={tp1_px} <= final_sl_price={final_sl_px}"
            )
        if held_map is not None and sym in held_map:
            held_qty = int(held_map[sym].get("qty", 0))
            if pos.get("take_profit_order_status") == "PENDING_ENTRY_FILL" and held_qty > 0 and not held_map[sym].get("pending_entry"):
                raise ReconciliationError(
                    f"Reconciliation mismatch for {sym}: PENDING_ENTRY_FILL conflicts with live held_qty={held_qty}"
                )


def execute_trades(
    *,
    live: bool = False,
    dry_run: bool = True,
    max_strategies: int = 5,
    usd_krw: float = 1400.0,
    strategy_filter: str | None = None,
    skip_filled_today: bool = True,
    data_origin: str = "LIVE",
    enforce_market_hours: bool = True,
    use_discovery: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Execute domestic & overseas trades for allocated strategies, enforcing risk guardrails."""
    normalized_origin = guard_execution_data_origin(data_origin, context="M05.execute_trades")
    assert_live_execution_allowed(live=live, dry_run=dry_run)
    ensure_dirs()
    plan_path = STATE_DIR / "allocation_plan.json"
    if not plan_path.exists():
        raise RuntimeError("Allocation plan not found. Run allocate first.")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan.get("data_origin"):
        guard_execution_data_origin(str(plan["data_origin"]), context="M05.allocation_plan")

    exits_path = STATE_DIR / "exit_orders.json"
    exits_state = json.loads(exits_path.read_text(encoding="utf-8")) if exits_path.exists() else {"positions": {}}
    reconcile_exit_state(exits_state.get("positions", {}))

    # Always consult M02 + M06; during intraday M06 event_surge (CRISIS), pause new BUY entries
    if not dry_run:
        from .capital_allocator import detect_current_regime

        directive = detect_current_regime(now=now)
        if directive.get("priority_authority") == "M06_MONITOR_INTRADAY" and directive.get("regime") == "CRISIS":
            logger.warning("Intraday M06 event_surge (CRISIS) active; pausing new BUY orders, syncing exits only.")
            exit_sync = sync_exit_orders(live=live, dry_run=dry_run, now=now)
            return {
                "executed_count": 0,
                "skipped_idempotent_count": 0,
                "deferred_market_closed_count": 0,
                "deferred_market_closed": [],
                "paused_by_m06_crisis": True,
                "directive": directive,
                "mode": "LIVE" if (live and not dry_run) else ("PAPER" if not dry_run else "DRY_RUN"),
                "orders": [],
                "exit_sync": exit_sync,
            }

    env_status = check_brokerage_env()
    if live and not env_status["brokers"]["KIS"]["ready_for_live"]:
        raise RuntimeError(
            "Live trading requested, but KIS live credentials/account are incomplete in M01_Scraper/.env. "
            f"Missing: {env_status['missing_for_live_kis']}"
        )

    signals = _fetch_m03_signals()
    fx_rate = float(signals.get("SM02", {}).get("usd_krw", usd_krw) or usd_krw)
    ledger_path = STATE_DIR / "trade_ledger.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.exists() else {"trades": []}

    client = KISOrderClient(paper=not live)
    executed_orders: list[dict[str, Any]] = []
    today_str = datetime.now().strftime("%Y-%m-%d")
    month_key = datetime.now().strftime("%Y-%m")
    filled_live_today = {
        t["strategy_id"]
        for t in ledger.get("trades", [])
        if str(t.get("timestamp", "")).startswith(today_str)
        and t.get("execution_mode") == "LIVE"
        and str(t.get("api_status")) == "0"
    }
    existing_idemp_keys = {
        t["idempotency_key"]
        for t in ledger.get("trades", [])
        if t.get("idempotency_key") and str(t.get("api_status")) in ("0", "OK", "DRY_RUN")
    }
    pending_entry_symbols = {
        sym
        for sym, pos in exits_state.get("positions", {}).items()
        if pos.get("take_profit_order_status") == "PENDING_ENTRY_FILL"
    }
    skipped_idempotent: list[str] = []
    deferred_market_closed: list[dict[str, str]] = []
    used_discovery_symbols: set[str] = set()

    for alloc in plan.get("allocations", [])[:max_strategies]:
        if strategy_filter and alloc.get("strategy_id") != strategy_filter:
            continue
        if live and not dry_run and skip_filled_today and alloc.get("strategy_id") in filled_live_today:
            logger.info("Skipping %s: already filled LIVE today.", alloc.get("strategy_id"))
            continue
        allocated_krw = float(alloc.get("allocated_krw", 0))
        if allocated_krw <= 0:
            continue
        group = alloc.get("parent_group", "SM01")
        default_sym = _default_symbol_for_group(group, small_cap=(allocated_krw < 2_000_000))
        if use_discovery:
            symbol, market, ref_price, exch = _resolve_symbol_from_discovery(
                group=group,
                default_tuple=default_sym,
                allocated_krw=allocated_krw,
                fx_rate=fx_rate,
                used_symbols=used_discovery_symbols,
            )
            used_discovery_symbols.add(symbol)
        else:
            symbol, market, ref_price, exch = default_sym
        is_us = market.startswith("US")

        if not dry_run and enforce_market_hours and not _is_market_regular_open(is_us=is_us, now=now):
            logger.info("Market closed for %s (%s); deferring order until regular market hours.", symbol, market)
            deferred_market_closed.append({
                "strategy_id": alloc["strategy_id"],
                "symbol": symbol,
                "market": market,
                "reason": "MARKET_CLOSED_AWAITING_OPEN",
            })
            continue

        if not dry_run and is_us and client.is_ready():
            live_px = client.fetch_overseas_current_price(symbol, exchange_code=exch)
            if live_px and live_px > 0:
                ref_price = live_px

        ref_price_krw = ref_price * fx_rate if is_us else ref_price

        # Guardrail: max 35% of strategy capital in a single initial order
        order_budget_krw = allocated_krw * 0.35
        qty = int(order_budget_krw // ref_price_krw)
        if qty <= 0:
            continue

        notional_krw = round(qty * ref_price_krw, 2)
        costs = calculate_trade_cost("BUY", market, notional_krw)
        exec_mode = "LIVE" if (live and not dry_run) else ("PAPER_API" if not dry_run else "DRY_RUN")
        idemp_key = build_order_idempotency_key(
            strategy_id=alloc["strategy_id"],
            symbol=symbol,
            side="BUY",
            qty=qty,
            trade_date=today_str,
            execution_mode=exec_mode,
        )
        if idemp_key in existing_idemp_keys:
            skipped_idempotent.append(idemp_key)
            continue
        if live and not dry_run and symbol in pending_entry_symbols:
            raise ReconciliationError(
                f"Blocked duplicate live order for {symbol}: PENDING_ENTRY_FILL already open"
            )

        api_response: dict[str, Any] = {"mode": "DRY_RUN"}
        if not dry_run and client.is_ready():
            if is_us:
                api_response = client.place_overseas_cash_order(
                    symbol=symbol, side="BUY", qty=qty, price_usd=ref_price, exchange_code=exch
                )
            else:
                api_response = client.place_domestic_cash_order(symbol=symbol, side="BUY", qty=qty, price=0)
        elif not dry_run:
            api_response = {"mode": "SIMULATED_PAPER_LEDGER", "reason": "KIS_PAPER_ACCOUNT_NO not set"}

        exit_levels = resolve_dynamic_exit_levels(
            symbol=symbol,
            entry_price=ref_price,
            market=market,
            qty=qty,
            strategy_id=alloc["strategy_id"],
            regime=plan.get("current_regime", "SIDEWAYS"),
            use_live_m02=not dry_run,
        )
        record = {
            "trade_id": f"TRD-{datetime.now().strftime('%Y%m%d%H%M%S')}-{len(ledger['trades']) + 1}",
            "idempotency_key": idemp_key,
            "data_origin": normalized_origin,
            "month": month_key,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "strategy_id": alloc["strategy_id"],
            "parent_group": group,
            "regime": plan.get("current_regime", "SIDEWAYS"),
            "symbol": symbol,
            "exchange": exch,
            "market": market,
            "side": "BUY",
            "qty": qty,
            "price_local": ref_price,
            "currency": "USD" if is_us else "KRW",
            "usd_krw": fx_rate if is_us else 1.0,
            "notional_krw": notional_krw,
            "brokerage_fee_krw": costs.brokerage_fee_krw,
            "transaction_tax_krw": costs.transaction_tax_krw,
            "fx_cost_krw": costs.fx_cost_krw,
            "total_cost_krw": costs.total_cost_krw,
            "exit_levels": exit_levels,
            "execution_mode": "LIVE" if (live and not dry_run) else ("PAPER_API" if not dry_run else "DRY_RUN"),
            "api_status": api_response.get("rt_cd", api_response.get("mode", "OK")),
            "api_msg_cd": api_response.get("msg_cd", ""),
            "api_msg1": api_response.get("msg1", ""),
        }
        ledger["trades"].append(record)
        executed_orders.append(record)
        existing_idemp_keys.add(idemp_key)

    ledger["last_updated"] = datetime.now().isoformat(timespec="seconds")
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")

    exit_sync = sync_exit_orders(live=live, dry_run=dry_run, now=now)
    return {
        "executed_count": len(executed_orders),
        "skipped_idempotent_count": len(skipped_idempotent),
        "deferred_market_closed_count": len(deferred_market_closed),
        "deferred_market_closed": deferred_market_closed,
        "mode": "LIVE" if (live and not dry_run) else ("PAPER" if not dry_run else "DRY_RUN"),
        "orders": executed_orders,
        "exit_sync": exit_sync,
    }


def sync_exit_orders(
    *,
    live: bool = False,
    dry_run: bool = True,
    refresh: bool = False,
    latest_prices: dict[str, float] | None = None,
    data_origin: str = "LIVE",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Automatically register M02+M03+M04 exit/stop/pyramiding levels and place sell reservations."""
    guard_execution_data_origin(data_origin, context="M05.sync_exit_orders")
    assert_live_execution_allowed(live=live, dry_run=dry_run)
    ensure_dirs()
    exits_path = STATE_DIR / "exit_orders.json"
    existing = json.loads(exits_path.read_text(encoding="utf-8")) if exits_path.exists() else {"positions": {}}
    positions: dict[str, Any] = existing.get("positions", {})

    client = KISOrderClient(paper=not live)
    plan_path = STATE_DIR / "allocation_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {}
    current_regime = plan.get("current_regime", "SIDEWAYS")
    ledger_path = STATE_DIR / "trade_ledger.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.exists() else {"trades": []}

    sym_to_sid: dict[str, str] = {}
    for t in ledger.get("trades", []):
        if t.get("symbol") and t.get("strategy_id"):
            sym_to_sid[t["symbol"]] = t["strategy_id"]

    # 1. Pull real domestic & overseas holdings when live API is active to get exact fill & close prices
    held_map: dict[str, dict[str, Any]] = {}
    if live and not dry_run and client.is_ready():
        try:
            for h in client.fetch_domestic_holdings():
                pdno = str(h.get("pdno", "")).strip()
                if pdno:
                    held_map[pdno] = {
                        "qty": int(float(h.get("hldg_qty", 0))),
                        "avg_price": float(h.get("pchs_avg_pric", 0)),
                        "latest_close": float(h.get("prpr", 0) or h.get("pchs_avg_pric", 0)),
                        "market": "KR_ETF_OVERSEAS" if pdno in ("360750", "441680", "133690") else "KOSPI",
                        "strategy_id": sym_to_sid.get(pdno, "SM02_S2M01_All_Weather_Allocation"),
                    }
        except Exception as exc:
            raise ReconciliationError(f"Live domestic holdings reconciliation failed: {exc}") from exc
        for exch in ("NASD", "NYSE", "AMEX"):
            try:
                for h in client.fetch_overseas_holdings(exch):
                    sym = str(h.get("ovrs_pdno", "")).strip()
                    if sym and sym not in held_map:
                        avg_px = float(h.get("pchs_avg_pric", 0) or 0)
                        cur_px = float(h.get("now_pric2", 0) or 0) or client.fetch_overseas_current_price(sym, exch) or avg_px
                        held_map[sym] = {
                            "qty": int(float(h.get("ovrs_cblc_qty", 0))),
                            "avg_price": avg_px,
                            "latest_close": cur_px,
                            "market": "US_STOCK",
                            "strategy_id": sym_to_sid.get(sym, "SM01_S2M01_Value_Quality_Long"),
                        }
            except Exception as exc:
                raise ReconciliationError(f"Live overseas holdings reconciliation failed ({exch}): {exc}") from exc

    # 2. Merge with trade_ledger entries:
    #    - In LIVE mode, never merge DRY_RUN / PAPER_API ledger prices (only real LIVE orders).
    #    - In DRY_RUN mode, never overwrite an existing live-rebased position in exit_orders.json.
    for t in ledger.get("trades", []):
        if t.get("side") != "BUY":
            continue
        if live and not dry_run:
            if t.get("execution_mode") != "LIVE" or str(t.get("api_status")) != "0":
                continue
        else:
            if str(t.get("api_status")) not in ("0", "DRY_RUN"):
                continue
        sym = t["symbol"]
        existing_pos = positions.get(sym, {})
        if dry_run and existing_pos.get("take_profit_order_status") in ("0", "AWAITING_MARKET_OPEN", "PENDING_ENTRY_FILL"):
            # Preserve live-synced entry/exit prices against DRY_RUN default-price overwrite
            held_map[sym] = {
                "qty": int(existing_pos.get("qty", t.get("qty", 0))),
                "avg_price": float(existing_pos.get("entry_price", t.get("price_local", 0))),
                "latest_close": float((existing_pos.get("partial_exit_plan") or {}).get("last_close") or existing_pos.get("entry_price", 0)),
                "market": str(existing_pos.get("market", t.get("market", "KOSPI"))),
                "strategy_id": t.get("strategy_id", "SM01_S2M01_Value_Quality_Long"),
                "pending_entry": existing_pos.get("take_profit_order_status") == "PENDING_ENTRY_FILL",
                "preserve_live_status": True,
            }
            continue
        if sym not in held_map:
            held_map[sym] = {
                "qty": int(t.get("qty", 0)),
                "avg_price": float(t.get("price_local", 0)),
                "market": t.get("market", "KOSPI"),
                "strategy_id": t.get("strategy_id", "SM01_S2M01_Value_Quality_Long"),
                "pending_entry": t.get("market", "").startswith("US"),
            }

    reconcile_exit_state(positions, held_map=held_map)

    actions: list[dict[str, Any]] = []
    for sym, info in held_map.items():
        qty = int(info.get("qty", 0))
        avg_price = float(info.get("avg_price", 0))
        market = str(info.get("market", "KOSPI"))
        sid = str(info.get("strategy_id", sym_to_sid.get(sym, "SM01_S2M01_Value_Quality_Long")))
        if qty <= 0 or avg_price <= 0:
            continue

        levels = resolve_dynamic_exit_levels(
            symbol=sym,
            entry_price=avg_price,
            market=market,
            qty=qty,
            strategy_id=sid,
            regime=current_regime,
            use_live_m02=(live and not dry_run),
        )
        prev = positions.get(sym, {})
        prev_partial = prev.get("partial_exit_plan", {})
        # Carry forward existing high_since_entry & stops so ratchet never lowers stops
        merged_partial = dict(levels["partial_exit_plan"])
        if prev_partial:
            merged_partial["high_since_entry"] = max(
                float(prev_partial.get("high_since_entry", avg_price)), avg_price
            )
            merged_partial["partial_sl_price"] = max(
                float(prev_partial.get("partial_sl_price", 0.0)),
                float(merged_partial["partial_sl_price"]),
            )
            merged_partial["final_sl_price"] = max(
                float(prev_partial.get("final_sl_price", 0.0)),
                float(merged_partial["final_sl_price"]),
            )

        close_px = float((latest_prices or {}).get(sym) or info.get("latest_close") or avg_price)
        m03_scripts = M03_ROOT / "scripts"
        if m03_scripts.exists() and str(m03_scripts) not in sys.path:
            sys.path.insert(0, str(m03_scripts))
        from m03_core.universal_rules import update_daily_close_exit_levels

        partial = update_daily_close_exit_levels(
            merged_partial,
            latest_close=close_px,
            stop_loss_pct=abs(float(levels["stop_loss_pct"])),
            tick_round_fn=lambda p: round_tick(p, market),
        )
        levels["partial_exit_plan"] = partial
        levels["stop_loss_price"] = partial["final_sl_price"]
        already_reserved = (
            not refresh
            and prev.get("take_profit_order_status") == "0"
            and prev.get("qty") == qty
            and prev.get("partial_exit_plan", {}).get("tp1_price") == partial["tp1_price"]
            and prev.get("partial_exit_plan", {}).get("tp2_price") == partial["tp2_price"]
        )

        tp_status = prev.get("take_profit_order_status", "PENDING")
        tp_msg_cd = prev.get("take_profit_msg_cd", "")
        tp_msg1 = prev.get("take_profit_msg1", "")
        split_orders: list[dict[str, Any]] = prev.get("split_tp_orders", [])

        if info.get("pending_entry"):
            tp_status = "PENDING_ENTRY_FILL"
            tp_msg1 = "Awaiting entry fill before placing overseas take-profit reservation."
        elif info.get("preserve_live_status"):
            tp_status = prev.get("take_profit_order_status", "AWAITING_MARKET_OPEN")
            tp_msg_cd = prev.get("take_profit_msg_cd", "")
            tp_msg1 = prev.get("take_profit_msg1", "")
            split_orders = prev.get("split_tp_orders", [])
        elif already_reserved:
            tp_status = "0"
        elif dry_run:
            tp_status = "DRY_RUN_RESERVED"
            tp_msg1 = "Dry-run split take-profit reservations (TP1 + TP2) registered."
            split_orders = [
                {"leg": "TP1", "qty": partial["tp1_qty"], "price": partial["tp1_price"], "status": "DRY_RUN"},
                {"leg": "TP2", "qty": partial["tp2_qty"], "price": partial["tp2_price"], "status": "DRY_RUN"},
            ]
        elif live and client.is_ready() and not market.startswith("US"):
            # Domestic KRX: submit split TP1 + TP2 cash sell orders only during regular market hours
            if not _is_market_regular_open(is_us=False, now=now):
                tp_status = "AWAITING_MARKET_OPEN"
                tp_msg1 = "KRX market closed; deferred exit order until regular market hours."
                split_orders = prev.get("split_tp_orders", [])
            else:
                legs = []
                if partial["tp1_qty"] > 0:
                    legs.append(("TP1", partial["tp1_qty"], int(partial["tp1_price"])))
                if partial["tp2_qty"] > 0:
                    legs.append(("TP2", partial["tp2_qty"], int(partial["tp2_price"])))

                split_orders = []
                all_ok = True
                for leg_name, leg_qty, leg_price in legs:
                    res = client.place_domestic_cash_order(
                        symbol=sym, side="SELL", qty=leg_qty, price=leg_price
                    )
                    leg_rt = str(res.get("rt_cd", "ERR"))
                    if leg_rt != "0":
                        all_ok = False
                    split_orders.append(
                        {
                            "leg": leg_name,
                            "qty": leg_qty,
                            "price": leg_price,
                            "status": leg_rt,
                            "msg_cd": str(res.get("msg_cd", "")),
                            "msg1": str(res.get("msg1", "")).strip(),
                        }
                    )
                tp_status = "0" if all_ok else "ERR"
                tp_msg_cd = split_orders[-1]["msg_cd"] if split_orders else ""
                tp_msg1 = f"Split TP ({len(split_orders)} legs): " + ", ".join(
                    f"{o['leg']} {o['qty']}@{o['price']}={o['status']}" for o in split_orders
                )

        pos_record = {
            "symbol": sym,
            "market": market,
            "qty": qty,
            **levels,
            "split_tp_orders": split_orders,
            "take_profit_order_status": tp_status,
            "take_profit_msg_cd": tp_msg_cd,
            "take_profit_msg1": tp_msg1,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
        positions[sym] = pos_record
        actions.append(pos_record)

    out = {"last_synced": datetime.now().isoformat(timespec="seconds"), "positions": positions}
    exits_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"synced_count": len(actions), "positions": actions}
