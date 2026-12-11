"""ExitRay API entrypoint.

Minggu 2: health + light report (pool + security) with graceful degradation.
Minggu 3: deep scan async + SSE, quota, concentration, AMM waterfall, cohort.
Provider failures produce 200 + modules.* = "unknown", never a bare 500.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import uuid
from datetime import UTC, datetime
from enum import Enum
from time import monotonic
from typing import Any

import httpx
from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from exitray import __version__
from exitray.adapters.geckoterminal import GeckoTerminalPoolProvider
from exitray.adapters.goplus import GoPlusSecurityProvider
from exitray.adapters.honeypot import HoneypotSecurityProvider
from exitray.adapters.postgres_store import (
    WATCHLIST_LIMIT,
    PostgresStore,
    StoreUnavailable,
    WatchlistLimitReached,
)
from exitray.adapters.rugcheck import RugCheckSecurityProvider
from exitray.application.deep_scan import DeepScanService, QuotaExceededError
from exitray.application.drift import hash_device_id
from exitray.application.quota import get_quota_counter
from exitray.application.report_cache import TTLCache
from exitray.config import ChainInfo, Settings, load_chains, load_risk_config
from exitray.domain.risk import RiskAssessment, calculate_risk_index
from exitray.domain.validation import (
    MintValidationError,
    is_evm_address,
    validate_evm_address,
    validate_solana_mint,
)
from exitray.ports.deep import (
    ClassifiedHolder,
    ConcentrationMetrics,
    CPMMWaterfall,
    LaunchCohort,
)
from exitray.ports.pool import PoolInfo, PoolProvider
from exitray.ports.security import SecurityInfo, SecurityProvider

logger = logging.getLogger(__name__)

# Startup boundary: a missing required env var or unreadable registry must not
# crash-loop the container (SnapDeploy then reports "unhealthy"). Log one clear
# line, keep /health at 200, and let dependent endpoints degrade (503/unknown).
try:
    settings = Settings.from_env()
except ValueError as exc:
    logger.error("invalid environment (starting degraded): %s", exc)
    settings = Settings(app_env="production", database_url="")

try:
    CHAINS: dict[str, ChainInfo] = load_chains(settings.chains_path)
except Exception as exc:  # noqa: BLE001 - boot degraded, never crash silently
    logger.error("chain registry unavailable (%s); starting with no chains", exc)
    CHAINS = {}

app = FastAPI(title="ExitRay API", version=__version__, redirect_slashes=False)

# Global per-IP token bucket. In-process MVP control: it is bypassed by
# multi-worker deployments, so Redis-backed limiting is still required before
# scaling beyond one instance. EXITRAY_RATE_LIMIT_PER_MIN must be positive
# (0 raises at startup — fail fast, never silently unlimited).
_RATE_LIMIT_PER_MIN = int(os.environ.get("EXITRAY_RATE_LIMIT_PER_MIN", "600"))
try:
    _rate_lock: Any = threading.Lock()
except Exception:  # noqa: BLE001 - Workers isolates are single-threaded; lock may be unavailable.
    class _NoLock:
        def __enter__(self) -> None:
            return None

        def __exit__(self, *args: object) -> None:
            return None

    _rate_lock = _NoLock()
_rate_buckets: dict[str, tuple[float, float]] = {}

if _RATE_LIMIT_PER_MIN <= 0:
    raise ValueError("EXITRAY_RATE_LIMIT_PER_MIN must be positive")


def _rate_limited(key: str) -> bool:
    """Consume one token for key; True when the caller is over the limit."""
    now = monotonic()
    with _rate_lock:
        if len(_rate_buckets) > 10_000:  # crude memory bound
            _rate_buckets.clear()
        tokens, last = _rate_buckets.get(key, (float(_RATE_LIMIT_PER_MIN), now))
        tokens = min(
            float(_RATE_LIMIT_PER_MIN),
            tokens + (now - last) * (_RATE_LIMIT_PER_MIN / 60.0),
        )
        if tokens < 1.0:
            _rate_buckets[key] = (tokens, now)
            return True
        _rate_buckets[key] = (tokens - 1.0, now)
        return False


def _client_key(request: Request) -> str:
    """Rate-limit identity. X-Forwarded-For is trusted ONLY when
    EXITRAY_TRUSTED_PROXY_COUNT > 0 (number of trusted proxies in front);
    the client IP is taken that many hops from the right. Default 0 =
    header ignored (spoof-proof, but NAT-shared). Limitation documented
    in docs/chains.md §6b / ADR-0008: Redis limiter replaces this at scale.
    """
    direct = request.client.host if request.client else "unknown"
    count = settings.trusted_proxy_count
    if count <= 0:
        return direct
    forwarded = request.headers.get("X-Forwarded-For", "")
    parts = [p.strip() for p in forwarded.split(",") if p.strip()]
    if not parts:
        return direct
    idx = max(0, len(parts) - count)
    return parts[idx]


@app.middleware("http")
async def per_ip_rate_limit(request: Request, call_next: Any) -> Any:
    if _rate_limited(_client_key(request)):
        return JSONResponse(
            status_code=429,
            media_type="application/problem+json",
            headers={"Retry-After": "1"},
            content={
                "type": "https://api.exitray.example/problems/rate_limited",
                "title": "Too many requests",
                "status": 429,
                "detail": "Rate limit exceeded. Retry shortly.",
                "code": "RATE_LIMITED",
            },
        )
    return await call_next(request)


@app.middleware("http")
async def security_headers(request: Request, call_next: Any) -> Any:
    # Request ID for log correlation (never echoes secrets; client-supplied
    # value is only reflected when it is a short safe token).
    incoming = request.headers.get("X-Request-Id", "")
    request_id = incoming if incoming and len(incoming) <= 64 and incoming.isprintable() else uuid.uuid4().hex
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers.setdefault("X-Request-Id", request_id)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
    )
    response.headers.setdefault(
        "Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"
    )
    return response


@app.middleware("http")
async def request_logging(request: Request, call_next: Any) -> Any:
    """Log method, path, status, duration_ms, request_id for observability."""
    request_id = getattr(request.state, "request_id", "-")
    start = monotonic()
    try:
        response = await call_next(request)
        duration_ms = int((monotonic() - start) * 1000)
        logger.info(
            "%s %s %d %dms rid=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request_id,
        )
        return response
    except Exception:
        duration_ms = int((monotonic() - start) * 1000)
        logger.exception(
            "%s %s 500 %dms rid=%s",
            request.method,
            request.url.path,
            duration_ms,
            request_id,
        )
        raise


app.add_middleware(
    CORSMiddleware,
    # Restricted by default; production origins come from the environment.
    # CORS_ORIGINS is the current name; EXITRAY_ALLOWED_ORIGINS is the
    # legacy fallback kept for existing deployments.
    allow_origins=[
        origin.strip()
        for origin in os.environ.get(
            "CORS_ORIGINS",
            os.environ.get(
                "EXITRAY_ALLOWED_ORIGINS",
                # Production origin is safe to ship as a default: the API is
                # read-only and never uses credentials/wildcards.
                "http://localhost:3000,http://127.0.0.1:3000,https://exitray.vercel.app",
            ),
        ).split(",")
        if origin.strip()
    ],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-Device-ID", "Idempotency-Key", "Last-Event-ID"],
    # Vercel preview deployments for this project (branch URLs such as
    # exitray-git-main-<team>.vercel.app) are allowed by regex.
    # Override with CORS_ORIGIN_REGEX (empty string disables).
    allow_origin_regex=os.environ.get(
        "CORS_ORIGIN_REGEX",
        r"https://exitray(-[a-z0-9-]+)?-cyberkenzs-projects\.vercel\.app",
    )
    or None,
)

REPORT_CACHE_TTL_S = float(os.environ.get("REPORT_CACHE_TTL_S", "300"))
report_cache = TTLCache(ttl_seconds=float(REPORT_CACHE_TTL_S))
# F-05: negative cache for auto-detect probes (unknown EVM CA), bounded size.
negative_cache = TTLCache(ttl_seconds=300.0, maxsize=1000)

try:
    RISK_CONFIG_VERSION = str(load_risk_config(settings.config_path)["version"])
except Exception:  # noqa: BLE001 - startup fallback: health reports unknown, never crash
    RISK_CONFIG_VERSION = "unknown"

# In-memory scan state (Redis in production)
class ScanStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    TIMEOUT = "timeout"


# Hard ceiling for one deep scan. Every scan ends as completed/failed/timeout
# within this budget; the UI never polls forever.
DEEP_SCAN_TIMEOUT_S = float(os.environ.get("DEEP_SCAN_TIMEOUT_S", "25"))
# Stage A (pool + security, no RPC) per-source budget: first result must
# appear within ~3s even if one HTTP source hangs or rate-limits.
STAGE_A_TIMEOUT_S = float(os.environ.get("STAGE_A_TIMEOUT_S", "3"))
# Dedup window kept for compatibility; dedup itself now applies ONLY to
# queued/running scans — a POST after a terminal scan always starts a new
# scan_id (repeat-CA speed comes from the report cache, not job reuse).
DEEP_SCAN_DEDUP_S = float(os.environ.get("DEEP_SCAN_DEDUP_S", "600"))
# Terminal scans are pruned after this age so in-memory state stays bounded.
SCAN_RETENTION_S = float(os.environ.get("SCAN_RETENTION_S", "3600"))


class ScanState:
    def __init__(self) -> None:
        self._scans: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def create(self, mint: str, device_id: str) -> str:
        scan_id = str(uuid.uuid4())[:8]
        now = datetime.now(UTC).isoformat()
        async with self._lock:
            self._prune_locked()
            self._scans[scan_id] = {
                "scan_id": scan_id,
                "mint": mint,
                "device_id": device_id,
                "status": ScanStatus.PENDING,
                "progress": 0,
                "stage": "initializing",
                "result": None,
                "error": None,
                "error_code": None,
                "sections": {},
                "created_at": now,
                "updated_at": now,
            }
        return scan_id

    def _prune_locked(self) -> None:
        """Drop terminal scans older than SCAN_RETENTION_S (bounded memory)."""
        now = datetime.now(UTC)
        terminal = {
            ScanStatus.COMPLETED,
            ScanStatus.PARTIAL,
            ScanStatus.FAILED,
            ScanStatus.TIMEOUT,
        }
        stale = []
        for sid, scan in self._scans.items():
            if scan["status"] not in terminal:
                continue
            try:
                age = (now - datetime.fromisoformat(scan["updated_at"])).total_seconds()
            except (ValueError, KeyError):
                continue
            if age > SCAN_RETENTION_S:
                stale.append(sid)
        for sid in stale:
            self._scans.pop(sid, None)

    async def update(
        self,
        scan_id: str,
        status: ScanStatus | None = None,
        progress: int | None = None,
        stage: str | None = None,
        result: dict[str, Any] | None = None,
        error: str | None = None,
        error_code: str | None = None,
        sections: dict[str, Any] | None = None,
    ) -> None:
        async with self._lock:
            if scan_id in self._scans:
                if status:
                    self._scans[scan_id]["status"] = status
                if progress is not None:
                    self._scans[scan_id]["progress"] = progress
                if stage:
                    self._scans[scan_id]["stage"] = stage
                if result is not None:
                    self._scans[scan_id]["result"] = result
                if error is not None:
                    self._scans[scan_id]["error"] = error
                if error_code is not None:
                    self._scans[scan_id]["error_code"] = error_code
                if sections is not None:
                    merged = dict(self._scans[scan_id].get("sections") or {})
                    merged.update(sections)
                    self._scans[scan_id]["sections"] = merged
                self._scans[scan_id]["updated_at"] = datetime.now(UTC).isoformat()

    async def get(self, scan_id: str) -> dict[str, Any] | None:
        async with self._lock:
            return self._scans.get(scan_id)

    async def delete(self, scan_id: str) -> None:
        async with self._lock:
            self._scans.pop(scan_id, None)

    async def find_recent(
        self, mint: str, device_id: str, completed_ttl_s: float = 0.0
    ) -> str | None:
        """Return an ACTIVE scan for this device+mint, if any.

        Dedup applies only to queued/running scans (double-click guard).
        A POST after a terminal scan always creates a new scan_id and runs
        a new pipeline; repeat-CA speed comes from the report cache.
        ``completed_ttl_s`` is accepted for backward compatibility and
        intentionally unused.
        """
        async with self._lock:
            for scan in self._scans.values():
                if scan["mint"] != mint or scan["device_id"] != device_id:
                    continue
                if scan["status"] in (ScanStatus.PENDING, ScanStatus.RUNNING):
                    return str(scan["scan_id"])
        return None


scan_state = ScanState()
# Strong references to background scan tasks: asyncio.create_task alone can
# be garbage-collected mid-flight, leaving a scan stuck in "running".
_scan_tasks: dict[str, asyncio.Task[None]] = {}
deep_scan_service = DeepScanService(settings)
quota_counter = get_quota_counter(settings.config_path)


_pool_provider_singleton: GeckoTerminalPoolProvider | None = None
_security_dispatcher_singleton: _SecurityDispatcher | None = None


def get_pool_provider() -> PoolProvider:
    # Singleton: circuit-breaker state must persist across requests (F-05).
    global _pool_provider_singleton
    if _pool_provider_singleton is None:
        networks = {
            key: info.geckoterminal_network
            for key, info in CHAINS.items()
            if info.geckoterminal_network
        }
        _pool_provider_singleton = GeckoTerminalPoolProvider(networks=networks)
    return _pool_provider_singleton


def _merge_evm_security(primary: SecurityInfo, fallback: SecurityInfo) -> SecurityInfo:
    """Fill None fields of primary from fallback (F-07 layered security)."""
    def pick(field: str, primary_val: Any, fallback_val: Any) -> Any:
        return primary_val if primary_val is not None else fallback_val

    merged = SecurityInfo(
        mint_authority_present=pick("mint_authority_present", primary.mint_authority_present, fallback.mint_authority_present),
        freeze_authority_present=pick("freeze_authority_present", primary.freeze_authority_present, fallback.freeze_authority_present),
        lp_status=primary.lp_status if primary.lp_status != "unknown" else fallback.lp_status,
        lp_pct_locked=pick("lp_pct_locked", primary.lp_pct_locked, fallback.lp_pct_locked),
        unlock_at=pick("unlock_at", primary.unlock_at, fallback.unlock_at),
        locker=pick("locker", primary.locker, fallback.locker),
        source="goplus+honeypot.is",
        chain=primary.chain,
        owner_address=pick("owner_address", primary.owner_address, fallback.owner_address),
        owner_renounced=pick("owner_renounced", primary.owner_renounced, fallback.owner_renounced),
        is_proxy=pick("is_proxy", primary.is_proxy, fallback.is_proxy),
        hidden_owner=pick("hidden_owner", primary.hidden_owner, fallback.hidden_owner),
        can_take_back_ownership=pick("can_take_back_ownership", primary.can_take_back_ownership, fallback.can_take_back_ownership),
        owner_change_balance=pick("owner_change_balance", primary.owner_change_balance, fallback.owner_change_balance),
        is_mintable=pick("is_mintable", primary.is_mintable, fallback.is_mintable),
        transfer_pausable=pick("transfer_pausable", primary.transfer_pausable, fallback.transfer_pausable),
        is_blacklisted=pick("is_blacklisted", primary.is_blacklisted, fallback.is_blacklisted),
        is_honeypot=pick("is_honeypot", primary.is_honeypot, fallback.is_honeypot),
        buy_tax=pick("buy_tax", primary.buy_tax, fallback.buy_tax),
        sell_tax=pick("sell_tax", primary.sell_tax, fallback.sell_tax),
        cannot_sell_all=pick("cannot_sell_all", primary.cannot_sell_all, fallback.cannot_sell_all),
        slippage_modifiable=pick("slippage_modifiable", primary.slippage_modifiable, fallback.slippage_modifiable),
    )
    return merged


class _SecurityDispatcher:
    """Route security lookup by chain type: RugCheck (SVM) / GoPlus→Honeypot.is (EVM)."""

    def __init__(self) -> None:
        self._rugcheck = RugCheckSecurityProvider()
        self._goplus = GoPlusSecurityProvider(
            goplus_chains={
                key: info.goplus_chain_id
                for key, info in CHAINS.items()
                if info.goplus_chain_id
            },
            access_token=os.environ.get("GO_PLUS_ACCESS_TOKEN") or None,
        )
        self._honeypot = HoneypotSecurityProvider()

    async def get_security(self, address: str, chain: str = "solana") -> SecurityInfo:
        info = CHAINS.get(chain)
        if info is not None and info.type == "EVM":
            try:
                primary = await self._goplus.get_security(address, chain)
            except httpx.HTTPError:
                return await self._honeypot.get_security(address, chain)
            if primary.is_honeypot is None:
                try:
                    fallback = await self._honeypot.get_security(address, chain)
                except httpx.HTTPError:
                    return primary
                return _merge_evm_security(primary, fallback)
            return primary
        return await self._rugcheck.get_security(address)


def get_security_provider() -> SecurityProvider:
    global _security_dispatcher_singleton
    if _security_dispatcher_singleton is None:
        _security_dispatcher_singleton = _SecurityDispatcher()
    return _security_dispatcher_singleton  # type: ignore[return-value]


def _circuit_states() -> dict[str, str]:
    """Provider circuit states for health (degraded vs alive distinction)."""
    states: dict[str, str] = {}
    if _pool_provider_singleton is not None:
        states["geckoterminal"] = "closed" if _pool_provider_singleton._breaker.allow() else "open"
    if _security_dispatcher_singleton is not None:
        d = _security_dispatcher_singleton
        states["goplus"] = "closed" if d._goplus._breaker.allow() else "open"
        states["honeypot"] = "closed" if d._honeypot._breaker.allow() else "open"
    return states


@app.get("/")
def root_probe() -> dict[str, object]:
    """Platform liveness probe.

    SnapDeploy health-checks `/` by default; without this route the probe
    gets 404 and the ECS task is killed as unhealthy before it can serve.
    Read-only and secret-free.
    """
    return {"service": "exitray-api", "status": "ok", "version": __version__}


@app.get("/health")
@app.get("/healthz")
def health_alias() -> dict[str, object]:
    """Generic prober aliases (SnapDeploy probes /health, /healthz)."""
    return health()


def _git_sha() -> str:
    """Build git SHA injected via GIT_SHA env (Dockerfile ARG); never a secret."""
    return os.environ.get("GIT_SHA", "unknown")


@app.get("/v1/version")
def version() -> dict[str, object]:
    """Release verification: deployed SHA must equal the tested commit."""
    return {
        "version": __version__,
        "git_sha": _git_sha(),
        "risk_config_version": RISK_CONFIG_VERSION,
    }


@app.get("/v1/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "version": __version__,
        "git_sha": _git_sha(),
        "risk_config_version": RISK_CONFIG_VERSION,
        "cache_ttl_s": REPORT_CACHE_TTL_S,
        "chains": [
            key for key, info in CHAINS.items() if info.support.get("pool") == "live"
        ],
        "provider_circuits": _circuit_states(),
        "providers": {
            "helius": "configured" if settings.helius_configured else "missing",
        },
    }


def _problem(status: int, code: str, title: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        media_type="application/problem+json",
        content={
            "type": f"https://api.exitray.example/problems/{code.lower()}",
            "title": title,
            "status": status,
            "detail": detail,
            "code": code,
        },
    )


@app.exception_handler(Exception)
async def _unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Global safety net: never return a bare 500 without CORS headers.

    A 500 that bypasses CORSMiddleware makes the browser report a network
    failure instead of the real error. Always answer with RFC 9457 + CORS so
    the frontend can classify and retry it. Never leak internals.
    """
    request_id = getattr(request.state, "request_id", None)
    origin = request.headers.get("origin", "")
    content: dict[str, object] = {
        "type": "https://api.exitray.example/problems/internal",
        "title": "Internal server error",
        "status": 500,
        "detail": "The server encountered an unexpected error. Try again shortly.",
        "code": "INTERNAL",
    }
    if request_id:
        content["request_id"] = request_id
    return JSONResponse(
        status_code=500,
        media_type="application/problem+json",
        headers={
            "access-control-allow-origin": origin or "*",
            "access-control-allow-headers": "Content-Type, X-Device-ID",
        },
        content=content,
    )


def _pool_payload(pool: PoolInfo | None) -> dict[str, object] | None:
    if pool is None:
        return None
    return {
        "address": pool.address,
        "dex": pool.dex,
        "reserve_usd": str(pool.reserve_usd) if pool.reserve_usd is not None else None,
        "price_usd": str(pool.price_usd) if pool.price_usd is not None else None,
        "created_at": pool.created_at,
        "chain": pool.chain,
    }


def _security_payload(sec: SecurityInfo | None) -> dict[str, object] | None:
    if sec is None:
        return None
    return {
        "mint_authority_present": sec.mint_authority_present,
        "freeze_authority_present": sec.freeze_authority_present,
        "lp_status": sec.lp_status,
        "lp_pct_locked": str(sec.lp_pct_locked) if sec.lp_pct_locked is not None else None,
        "unlock_at": sec.unlock_at,
        "locker": sec.locker,
        "source": sec.source,
        "chain": sec.chain,
        "owner_address": sec.owner_address,
        "owner_renounced": sec.owner_renounced,
        "is_proxy": sec.is_proxy,
        "hidden_owner": sec.hidden_owner,
        "can_take_back_ownership": sec.can_take_back_ownership,
        "owner_change_balance": sec.owner_change_balance,
        "is_mintable": sec.is_mintable,
        "transfer_pausable": sec.transfer_pausable,
        "is_blacklisted": sec.is_blacklisted,
        "is_honeypot": sec.is_honeypot,
        "buy_tax": str(sec.buy_tax) if sec.buy_tax is not None else None,
        "sell_tax": str(sec.sell_tax) if sec.sell_tax is not None else None,
        "cannot_sell_all": sec.cannot_sell_all,
        "slippage_modifiable": sec.slippage_modifiable,
    }


# Auto-detect priority for EVM addresses without ?chain= (owner decision):
# first live EVM chain (registry support.pool == "live") with pools wins.
_AUTO_EVM_PRIORITY = ["base", "bsc", "ethereum", "robinhood", "arc", "hyperevm", "ink", "elysium"]


def _auto_evm_chains() -> list[ChainInfo]:
    return [
        CHAINS[key]
        for key in _AUTO_EVM_PRIORITY
        if key in CHAINS
        and CHAINS[key].type == "EVM"
        and CHAINS[key].support.get("pool") == "live"
        and CHAINS[key].geckoterminal_network
    ]


def _resolve_chain(
    address: str, chain_param: str | None
) -> tuple[ChainInfo, str] | JSONResponse:
    """Resolve (chain, normalized address) or return an RFC9457 error.

    Solana Base58 without `chain` defaults to solana (backward compatible).
    EVM `0x...` without `chain` is auto-detected by the caller (probe pools
    per live EVM chain); explicit `?chain=` always wins when provided.
    """
    raw = address.strip()
    if chain_param is not None:
        chain_param = chain_param.strip().lower() or None
    if is_evm_address(raw):
        if not chain_param:
            return _problem(
                400, "CHAIN_REQUIRED", "Chain required",
                "EVM address requires auto-detect or ?chain=<id>",
            )
        info = CHAINS.get(chain_param)
        if info is None or info.type != "EVM":
            return _problem(
                400, "CHAIN_UNSUPPORTED", "Chain unsupported",
                f"Chain {chain_param!r} is not a supported EVM chain",
            )
        try:
            return info, validate_evm_address(raw)
        except MintValidationError as exc:
            return _problem(400, exc.code, "Invalid EVM address", exc.message)
    # Solana path
    if chain_param and chain_param != "solana":
        info = CHAINS.get(chain_param)
        if info is not None and info.type == "EVM":
            return _problem(
                400, "INVALID_ADDRESS", "Address/chain mismatch",
                "Base58 Solana address cannot be used with an EVM chain",
            )
        return _problem(
            400, "CHAIN_UNSUPPORTED", "Chain unsupported",
            f"Chain {chain_param!r} is not supported",
        )
    solana = CHAINS.get("solana")
    if solana is None:
        return _problem(
            503, "CONFIG_UNAVAILABLE", "Chain registry unavailable",
            "Server configuration is incomplete. Try again shortly.",
        )
    try:
        return solana, validate_solana_mint(raw)
    except MintValidationError as exc:
        return _problem(400, exc.code, "Invalid Solana mint", exc.message)


@app.get("/v1/tokens/{mint}/report", response_model=None)
async def get_report(
    mint: str,
    depth: str = "light",
    chain: str | None = None,
    provider: PoolProvider = Depends(get_pool_provider),  # noqa: B008 (FastAPI DI idiom)
    security_provider: SecurityProvider = Depends(get_security_provider),  # noqa: B008
) -> dict[str, object] | JSONResponse:
    prefetched_pools: list[PoolInfo] | None = None
    if is_evm_address(mint) and not chain:
        # Auto-detect (owner decision): probe live EVM chains for pools.
        try:
            valid_mint = validate_evm_address(mint)
        except MintValidationError as exc:
            return _problem(400, exc.code, "Invalid EVM address", exc.message)
        auto_chains = _auto_evm_chains()
        neg_key = (
            valid_mint.lower(),
            ",".join(c.chain_id_name for c in auto_chains),
        )
        if negative_cache.get(neg_key) is not None:
            supported = ", ".join(c.chain_id_name for c in auto_chains) or "none"
            return _problem(
                404, "CA_NOT_RECOGNIZED", "Address not recognized",
                "Address not recognized or not supported yet.",
            )
        chain_info = None
        probe_failed = False
        for candidate in auto_chains:
            # Cache-first: a fresh cached report for this chain resolves the
            # address without spending provider quota on probing.
            cached = report_cache.get((candidate.chain_id_name, valid_mint, depth))
            if cached is not None:
                payload = dict(cached)
                payload["meta"] = {**cached["meta"], "cache": {"hit": True}}
                return payload
            try:
                pools = await provider.list_pools(valid_mint, candidate.chain_id_name)
            except httpx.HTTPError:
                # Provider error (429/5xx/timeout) is NOT "address unknown".
                probe_failed = True
                continue
            if pools:
                chain_info = candidate
                prefetched_pools = pools
                break
        if chain_info is None:
            supported = ", ".join(c.chain_id_name for c in _auto_evm_chains()) or "none"
            if probe_failed:
                return _problem(
                    503, "PROVIDER_UNAVAILABLE", "Provider unavailable",
                    "Data source unavailable. Try again shortly.",
                )
            negative_cache.set(neg_key, {"not_recognized": True})
            return _problem(
                404, "CA_NOT_RECOGNIZED", "Address not recognized",
                "Address not recognized or not supported yet. "
                f"Supported EVM chains: {supported}.",
            )
    else:
        resolved = _resolve_chain(mint, chain)
        if isinstance(resolved, JSONResponse):
            return resolved
        chain_info, valid_mint = resolved

    cache_key = (chain_info.chain_id_name, valid_mint, depth)
    cached = report_cache.get(cache_key)
    if cached is not None:
        payload = dict(cached)
        payload["meta"] = {**cached["meta"], "cache": {"hit": True}}
        return payload

    async def _fetch_pool() -> tuple[list[PoolInfo], str]:
        try:
            result = await asyncio.wait_for(
                provider.list_pools(valid_mint, chain_info.chain_id_name),
                timeout=STAGE_A_TIMEOUT_S,
            )
            return result, "ok" if result else "unknown"
        except (httpx.HTTPError, TimeoutError):
            return [], "unknown"  # graceful degradation: partial report, not 500

    async def _fetch_security() -> tuple[SecurityInfo | None, str]:
        try:
            result = await asyncio.wait_for(
                security_provider.get_security(valid_mint, chain_info.chain_id_name),
                timeout=STAGE_A_TIMEOUT_S,
            )
            return result, "ok"
        except (httpx.HTTPError, TimeoutError):
            return None, "unknown"  # graceful degradation: partial report, not 500

    # Run both providers concurrently; a failure in one never cancels the other.
    # Auto-detect already fetched pools for the winning chain: reuse them.
    if prefetched_pools is not None:
        pools, pool_status = prefetched_pools, "ok"
        security, security_status = await _fetch_security()
    else:
        (pools, pool_status), (security, security_status) = await asyncio.gather(
            _fetch_pool(),
            _fetch_security(),
        )

    top_pool = pools[0] if pools else None
    report_payload: dict[str, object] = {
        "meta": {
            "mint": valid_mint,
            "generated_at": datetime.now(UTC).isoformat(),
            "depth": depth,
            "chain": chain_info.chain_id_name,
            "chain_type": chain_info.type,
            "cache": {"hit": False},
        },
        "modules": {"pool": pool_status, "security": security_status},
        "token": {"holder_count": None, "holder_count_status": "unknown"},
        "pool": _pool_payload(top_pool),
        "pool_count": len(pools),
        "security": _security_payload(security),
    }

    # Partial risk from light data only: concentration/amm/cohort stay None
    # (rendered UNKNOWN with confidence penalties by the domain engine).
    # Never fabricate a score: on failure the key is omitted and the
    # frontend renders UNKNOWN.
    try:
        risk = calculate_risk_index(
            concentration=None,
            amm=None,
            cohort=None,
            security=security,
            pool=top_pool,
            config_path=settings.config_path,
            chain_type=chain_info.type,
        )
        report_payload["risk"] = _risk_payload(risk)
    except Exception:  # graceful degradation: omit risk, frontend renders UNKNOWN
        logging.getLogger(__name__).debug("light risk calc failed", exc_info=True)

    report_cache.set(cache_key, report_payload)
    return report_payload


def _concentration_payload(c: ConcentrationMetrics) -> dict[str, object]:
    return {
        "top1_pct": str(c.top1_pct) if c.top1_pct is not None else None,
        "top3_pct": str(c.top3_pct) if c.top3_pct is not None else None,
        "top5_pct": str(c.top5_pct) if c.top5_pct is not None else None,
        "top10_pct": str(c.top10_pct) if c.top10_pct is not None else None,
        "top20_pct": str(c.top20_pct) if c.top20_pct is not None else None,
        "ecr5": str(c.ecr5) if c.ecr5 is not None else None,
        "gini_sample": str(c.gini_sample) if c.gini_sample is not None else None,
        "hhi_sample": str(c.hhi_sample) if c.hhi_sample is not None else None,
        "hhi_supply_lb": str(c.hhi_supply_lb) if c.hhi_supply_lb is not None else None,
        "nakamoto": c.nakamoto,
        "non_lp_supply": str(c.non_lp_supply) if c.non_lp_supply is not None else None,
        "sample_size": c.sample_size,
    }


def _cpmm_payload(w: CPMMWaterfall) -> dict[str, object]:
    return {
        "pool_type": w.pool_type,
        "points": [
            {
                "sell_pct": str(p.sell_pct),
                "price_impact_pct": str(p.price_impact_pct),
                "avg_execution_impact_pct": str(p.avg_execution_impact_pct),
                "remaining_quote": str(p.remaining_quote),
                "saturated": p.saturated,
            }
            for p in w.points
        ],
        "top1_impact_pct": str(w.top1_impact_pct) if w.top1_impact_pct is not None else None,
        "top3_impact_pct": str(w.top3_impact_pct) if w.top3_impact_pct is not None else None,
        "top5_impact_pct": str(w.top5_impact_pct) if w.top5_impact_pct is not None else None,
        "top10_impact_pct": str(w.top10_impact_pct) if w.top10_impact_pct is not None else None,
        "saturated": w.saturated,
        "confidence": w.confidence,
        "label": w.label,
    }


def _cohort_payload(c: LaunchCohort) -> dict[str, object]:
    return {
        "cluster_score": str(c.cluster_score) if c.cluster_score is not None else None,
        "cluster_confidence": c.cluster_confidence,
        "wallet_count": c.wallet_count,
        "supply_pct": str(c.supply_pct) if c.supply_pct is not None else None,
        "edges_above_threshold": c.edges_above_threshold,
        "label": c.label,
        "wallets": [
            {
                "address": w.address,
                "funder": w.funder,
                "funded_at": w.funded_at,
                "first_buy_slot": w.first_buy_slot,
                "amount": str(w.amount),
            }
            for w in c.wallets
        ],
    }


def _holder_payload(h: ClassifiedHolder) -> dict[str, object]:
    return {
        "address": h.address,
        "amount": str(h.amount),
        "ui_amount": str(h.ui_amount) if h.ui_amount is not None else None,
        "classification": h.classification,
        "confidence": h.confidence,
        "source": h.source,
    }


def _risk_payload(r: RiskAssessment) -> dict[str, object]:
    return {
        "risk_index": str(r.risk_index) if r.risk_index is not None else None,
        "band": r.band,
        "partial": r.partial,
        "index_min": str(r.index_min) if r.index_min is not None else None,
        "index_max": str(r.index_max) if r.index_max is not None else None,
        "confidence": str(r.confidence),
        "confidence_grade": r.confidence_grade,
        "components": [
            {
                "name": c.name,
                "score": str(c.score) if c.score is not None else None,
                "weight": str(c.weight),
                "weighted_score": str(c.weighted_score) if c.weighted_score is not None else None,
                "reason": c.reason,
            }
            for c in r.components
        ],
        "penalties": [
            {"reason": p.reason, "penalty": str(p.penalty)}
            for p in r.penalties
        ],
    }


@app.post("/v1/scans", response_model=None)
async def start_deep_scan(
    request: Request,
    x_device_id: str = Header(..., alias="X-Device-ID"),
) -> dict[str, object] | JSONResponse:
    """Start async deep scan. Returns scan_id for polling/SSE."""
    try:
        body = await request.json()
        mint = body.get("mint")
        if not mint:
            return _problem(400, "MISSING_MINT", "Missing mint", "Request body must contain 'mint'")
    except (ValueError, AttributeError):
        return _problem(400, "INVALID_JSON", "Invalid JSON", "Request body must be valid JSON")

    # Deep scan is Solana-only in Fase 1 (ADR-0007): EVM deep scan is Fase 2.
    chain_param = body.get("chain") if isinstance(body, dict) else None
    if chain_param and chain_param != "solana":
        return _problem(
            400, "CHAIN_UNSUPPORTED", "Chain unsupported",
            "Deep scan EVM belum didukung (Fase 2); gunakan report light dengan ?chain=",
        )
    if is_evm_address(str(mint)):
        return _problem(
            400, "CHAIN_UNSUPPORTED", "Chain unsupported",
            "Deep scan EVM belum didukung (Fase 2); gunakan report light dengan ?chain=",
        )

    try:
        valid_mint = validate_solana_mint(mint)
    except MintValidationError as exc:
        return _problem(400, exc.code, "Invalid Solana mint", exc.message)

    # Deduplicate only identical ACTIVE submissions (double-click guard).
    existing_id = await scan_state.find_recent(valid_mint, x_device_id)
    if existing_id is not None:
        existing = await scan_state.get(existing_id)
        logger.info("scan dedup hit mint=%s scan_id=%s", valid_mint, existing_id)
        return {
            "scan_id": existing_id,
            "mint": valid_mint,
            "status": existing["status"] if existing else "pending",
            "message": "Existing scan reused (deduplicated).",
        }

    # Check quota before creating scan
    allowed, error = quota_counter.check_quota(x_device_id)
    if not allowed:
        return _problem(429, "QUOTA_EXCEEDED", "Deep scan quota exceeded", error or "Quota exceeded")

    scan_id = await scan_state.create(valid_mint, x_device_id)

    # Start background task and keep a strong reference until it finishes.
    task = asyncio.create_task(_run_deep_scan(scan_id, valid_mint, x_device_id))
    _scan_tasks[scan_id] = task
    task.add_done_callback(lambda _t, sid=scan_id: _scan_tasks.pop(sid, None))

    return {
        "scan_id": scan_id,
        "mint": valid_mint,
        "status": "pending",
        "message": "Deep scan started. Poll GET /v1/scans/{scan_id} or connect to SSE /v1/scans/{scan_id}/stream",
    }


def _timeout_payload(mint: str) -> dict[str, object]:
    """Partial payload for a scan that hit the hard time budget."""
    return {
        "meta": {
            "mint": mint,
            "generated_at": datetime.now(UTC).isoformat(),
            "depth": "deep",
            "partial": True,
        },
        "modules": {
            "pool": "unknown",
            "security": "unknown",
            "holders": "unknown",
            "concentration": "unknown",
            "amm": "unknown",
            "cohort": "unknown",
        },
        "note": "Deep scan timed out; only partial/unknown data is available.",
    }


async def _run_deep_scan(scan_id: str, mint: str, device_id: str) -> None:
    """Hard-bounded wrapper: every scan ends within DEEP_SCAN_TIMEOUT_S.
    try/finally guarantees a terminal status is always written.
    """
    try:
        await asyncio.wait_for(
            _deep_scan_pipeline(scan_id, mint, device_id),
            timeout=DEEP_SCAN_TIMEOUT_S,
        )
    except TimeoutError:
        logger.warning(
            "deep scan timed out scan_id=%s after %.0fs", scan_id, DEEP_SCAN_TIMEOUT_S
        )
        await scan_state.update(
            scan_id,
            status=ScanStatus.TIMEOUT,
            progress=100,
            stage="timeout",
            result=_timeout_payload(mint),
            error=f"Scan timed out after {DEEP_SCAN_TIMEOUT_S:.0f}s; partial data only",
            error_code="TIMEOUT",
        )
    except Exception:
        # _deep_scan_pipeline already handles exceptions and writes terminal status,
        # but this is a safety net for any unexpected escape.
        logger.exception("deep scan wrapper failed scan_id=%s", scan_id)
        await scan_state.update(
            scan_id,
            status=ScanStatus.FAILED,
            progress=100,
            stage="error",
            error="Internal error",
            error_code="INTERNAL",
        )


def _section(status: str, data: Any = None, reason: str | None = None) -> dict[str, Any]:
    return {"status": status, "data": data, "reason": reason}


async def _deep_scan_pipeline(scan_id: str, mint: str, device_id: str) -> None:
    """Background deep scan: Stage A (fast HTTP, parallel) then Stage B (deep).

    Stage A failures degrade to "unknown" sections; Stage B failures degrade
    to PARTIAL with Stage A data preserved. This pipeline never raises and
    always writes a terminal status (done|partial|failed|timeout via the
    _run_deep_scan wrapper).
    """
    from exitray.adapters.geckoterminal import GeckoTerminalPoolProvider
    from exitray.adapters.rugcheck import RugCheckSecurityProvider

    pending = {name: _section("pending") for name in
               ("pool", "security", "holders", "concentration", "amm", "cohort")}
    await scan_state.update(
        scan_id, status=ScanStatus.RUNNING, progress=10,
        stage="fetching_pool_security", sections=pending,
    )

    # --- Stage A: pool + security in parallel, per-source timeout ---------
    async def _stage_a_pool() -> tuple[list[PoolInfo], str]:
        try:
            pools = await asyncio.wait_for(
                GeckoTerminalPoolProvider().list_pools(mint),
                timeout=STAGE_A_TIMEOUT_S,
            )
            return pools, "ok" if pools else "unknown"
        except Exception as exc:  # noqa: BLE001 - degrade, never fail scan
            logger.info("scan step scan_id=%s step=pool status=unavailable err=%s",
                        scan_id, type(exc).__name__)
            return [], "unknown"

    async def _stage_a_security() -> tuple[SecurityInfo | None, str]:
        try:
            sec = await asyncio.wait_for(
                RugCheckSecurityProvider().get_security(mint),
                timeout=STAGE_A_TIMEOUT_S,
            )
            return sec, "ok"
        except Exception as exc:  # noqa: BLE001 - degrade, never fail scan
            logger.info("scan step scan_id=%s step=security status=unavailable err=%s",
                        scan_id, type(exc).__name__)
            return None, "unknown"

    t_a = monotonic()
    (pools_result, pool_status), (security_result, security_status) = await asyncio.gather(
        _stage_a_pool(), _stage_a_security(), return_exceptions=False
    )
    top_pool = pools_result[0] if pools_result else None
    logger.info(
        "scan step scan_id=%s step=stage_a ms=%d pool=%s security=%s",
        scan_id, int((monotonic() - t_a) * 1000), pool_status, security_status,
    )
    sections_a = {
        "pool": _section(
            "ok" if pool_status == "ok" else "unavailable",
            _pool_payload(top_pool),
            None if pool_status == "ok" else "pool data unavailable",
        ),
        "security": _section(
            "ok" if security_status == "ok" else "unavailable",
            _security_payload(security_result),
            None if security_status == "ok" else "security data unavailable",
        ),
    }
    await scan_state.update(
        scan_id, progress=40, stage="deep_scan", sections=sections_a,
    )

    def _stage_a_payload(warning: str, error_code: str) -> dict[str, Any]:
        return {
            "meta": {
                "mint": mint,
                "generated_at": datetime.now(UTC).isoformat(),
                "depth": "deep",
                "partial": True,
            },
            "modules": {
                "pool": pool_status,
                "security": security_status,
                "holders": "unknown",
                "concentration": "unknown",
                "amm": "unknown",
                "cohort": "unknown",
            },
            "pool": _pool_payload(top_pool),
            "security": _security_payload(security_result),
            "warning": warning,
            "error_code": error_code,
        }

    # --- Stage B: deep scan (RPC holders with RugCheck fallback) ----------
    t_b = monotonic()
    try:
        result = await deep_scan_service.run_deep_scan(
            mint, device_id, top_pool, security_result,
        )
    except QuotaExceededError as exc:
        logger.info("scan step scan_id=%s step=deep status=quota_exceeded", scan_id)
        await scan_state.update(
            scan_id, status=ScanStatus.FAILED, progress=100, stage="error",
            result=_stage_a_payload(str(exc), "QUOTA_EXCEEDED"),
            error=str(exc), error_code="QUOTA_EXCEEDED",
            sections={
                "holders": _section("unavailable", None, "quota exceeded"),
                "concentration": _section("unavailable", None, "quota exceeded"),
                "amm": _section("unavailable", None, "quota exceeded"),
                "cohort": _section("unavailable", None, "quota exceeded"),
            },
        )
        return
    except Exception as exc:  # noqa: BLE001 - Stage B must not cancel Stage A
        logger.info(
            "scan step scan_id=%s step=deep status=unavailable ms=%d err=%s",
            scan_id, int((monotonic() - t_b) * 1000), type(exc).__name__,
        )
        await scan_state.update(
            scan_id, status=ScanStatus.PARTIAL, progress=100, stage="partial",
            result=_stage_a_payload(
                "Deep data unavailable; basic data shown.", "UPSTREAM_UNAVAILABLE"
            ),
            error_code="UPSTREAM_UNAVAILABLE",
            sections={
                "holders": _section("unavailable", None, "deep scan unavailable"),
                "concentration": _section("unavailable", None, "deep scan unavailable"),
                "amm": _section("unavailable", None, "deep scan unavailable"),
                "cohort": _section("unavailable", None, "deep scan unavailable"),
            },
        )
        return

    logger.info(
        "scan step scan_id=%s step=deep ms=%d holders=%d partial=%s",
        scan_id, int((monotonic() - t_b) * 1000), len(result.holders), result.partial,
    )
    await scan_state.update(scan_id, progress=90, stage="finalizing")

    try:
        risk = calculate_risk_index(
            concentration=result.concentration,
            amm=result.cpmm_waterfall,
            cohort=result.launch_cohort,
            security=security_result,
            pool=top_pool,
            config_path=settings.config_path,
        )
        risk_payload: dict[str, Any] | None = _risk_payload(risk)
    except Exception:  # omit risk, frontend renders UNKNOWN
        logger.debug("deep risk calc failed scan_id=%s", scan_id, exc_info=True)
        risk_payload = None

    modules = {
        "pool": pool_status,
        "security": security_status,
        "holders": "ok" if result.holders else "unknown",
        "concentration": "ok" if result.holders else "unknown",
        "amm": "ok" if result.cpmm_waterfall.points else "unknown",
        "cohort": "ok" if result.launch_cohort.wallets else "unknown",
    }
    payload: dict[str, Any] = {
        "meta": {
            "mint": result.mint,
            "generated_at": result.generated_at,
            "depth": "deep",
            "partial": result.partial,
        },
        "modules": modules,
        "pool": _pool_payload(top_pool),
        "security": _security_payload(security_result),
        "holders": [_holder_payload(h) for h in result.holders],
        "concentration": _concentration_payload(result.concentration),
        "amm_waterfall": _cpmm_payload(result.cpmm_waterfall),
        "launch_cohort": _cohort_payload(result.launch_cohort),
    }
    if risk_payload is not None:
        payload["risk"] = risk_payload
    if result.warning:
        payload["warning"] = result.warning

    holders_reason = result.warning if not result.holders else None
    sections_b = {
        "holders": _section(
            "ok" if result.holders else "unavailable",
            payload["holders"] if result.holders else None,
            holders_reason,
        ),
        "concentration": _section(
            "ok" if result.holders else "unavailable",
            payload["concentration"] if result.holders else None,
            holders_reason,
        ),
        "amm": _section(
            "ok" if result.cpmm_waterfall.points else "unavailable",
            payload["amm_waterfall"] if result.cpmm_waterfall.points else None,
            None if result.cpmm_waterfall.points else "amm inputs unavailable",
        ),
        "cohort": _section(
            "ok" if result.launch_cohort.wallets else "unavailable",
            payload["launch_cohort"] if result.launch_cohort.wallets else None,
            None if result.launch_cohort.wallets else "cohort unavailable",
        ),
    }

    final_status = ScanStatus.PARTIAL if result.partial else ScanStatus.COMPLETED
    await scan_state.update(
        scan_id,
        status=final_status,
        progress=100,
        stage="completed" if not result.partial else "partial",
        result=payload,
        error_code=result.error_code if result.partial else None,
        sections=sections_b,
    )
    logger.info("scan done scan_id=%s status=%s", scan_id, final_status.value)


@app.get("/v1/scans/{scan_id}", response_model=None)
async def get_scan(scan_id: str) -> dict[str, object] | JSONResponse:
    """Get scan status and result."""
    scan = await scan_state.get(scan_id)
    if not scan:
        return _problem(404, "SCAN_NOT_FOUND", "Scan not found", f"Scan {scan_id} does not exist")

    response: dict[str, object] = {
        "scan_id": scan["scan_id"],
        "mint": scan["mint"],
        "status": scan["status"],
        "progress": scan["progress"],
        "stage": scan["stage"],
        "created_at": scan["created_at"],
        "updated_at": scan.get("updated_at", scan["created_at"]),
        "sections": scan.get("sections") or {},
    }
    if scan["result"]:
        response["result"] = scan["result"]
    if scan["error"]:
        response["error"] = scan["error"]
    if scan.get("error_code"):
        response["error_code"] = scan["error_code"]
    return response


@app.get("/v1/scans/{scan_id}/stream", response_model=None)
async def stream_scan(scan_id: str) -> StreamingResponse | JSONResponse:
    """SSE stream for scan progress."""
    scan = await scan_state.get(scan_id)
    if not scan:
        return _problem(404, "SCAN_NOT_FOUND", "Scan not found", f"Scan {scan_id} does not exist")

    async def event_generator() -> Any:
        last_progress = -1
        while True:
            current = await scan_state.get(scan_id)
            if not current:
                yield "event: error\ndata: {\"error\": \"Scan not found\"}\n\n"
                break

            if current["progress"] != last_progress:
                yield f"event: progress\ndata: {{\"progress\": {current['progress']}, \"stage\": \"{current['stage']}\"}}\n\n"
                last_progress = current["progress"]

            if current["status"] in (ScanStatus.COMPLETED, ScanStatus.PARTIAL, ScanStatus.FAILED, ScanStatus.TIMEOUT):
                if current["status"] == ScanStatus.COMPLETED:
                    yield f"event: complete\ndata: {current['result']}\n\n"
                elif current["status"] == ScanStatus.PARTIAL:
                    yield f"event: partial\ndata: {current['result']}\n\n"
                elif current["status"] == ScanStatus.TIMEOUT:
                    yield f"event: timeout\ndata: {current['result']}\n\n"
                else:
                    yield f"event: error\ndata: {{\"error\": \"{current['error']}\"}}\n\n"
                break

            await asyncio.sleep(0.5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/v1/quota", response_model=None)
async def get_quota(x_device_id: str = Header(..., alias="X-Device-ID")) -> dict[str, object]:
    """Get deep scan quota status for device."""
    return quota_counter.get_status(x_device_id)


# --- Persistence (watchlist + share links) ---

# One store per process; the asyncpg pool connects lazily on first use.
_store: PostgresStore = PostgresStore(settings.database_url)


def _get_store() -> PostgresStore:
    return _store


def _device_hash(x_device_id: str | None) -> str | JSONResponse:
    """Return the device hash, or an RFC 9457 401 when the header is unusable."""
    if x_device_id is None or not x_device_id.strip() or len(x_device_id) > 256:
        return _problem(
            401,
            "DEVICE_REQUIRED",
            "Device identifier required",
            "A valid X-Device-ID header is required",
        )
    return hash_device_id(x_device_id.strip(), settings.device_secret)


def _share_base_url() -> str:
    return os.environ.get("EXITRAY_PUBLIC_WEB_URL", "http://localhost:3000").rstrip("/")


# --- Watchlist endpoints ---

@app.get("/v1/watchlist", response_model=None)
async def get_watchlist(
    x_device_id: str | None = Header(None, alias="X-Device-ID"),
) -> JSONResponse:
    """List the anonymous watchlist for a device (max 3 tokens)."""
    device_hash = _device_hash(x_device_id)
    if isinstance(device_hash, JSONResponse):
        return device_hash

    try:
        items = await _get_store().list_watchlist(device_hash)
    except StoreUnavailable:
        return _problem(
            503,
            "PROVIDER_UNAVAILABLE",
            "Watchlist unavailable",
            "Persistence is temporarily unavailable",
        )

    return JSONResponse(
        content={"items": items, "count": len(items), "limit": WATCHLIST_LIMIT},
        headers={"Cache-Control": "private, no-store"},
    )


@app.post("/v1/watchlist", response_model=None)
async def add_watchlist(
    request: Request,
    x_device_id: str | None = Header(None, alias="X-Device-ID"),
) -> JSONResponse:
    """Add or update one token in the watchlist (max 3 per device)."""
    device_hash = _device_hash(x_device_id)
    if isinstance(device_hash, JSONResponse):
        return device_hash

    try:
        body = await request.json()
    except ValueError:
        return _problem(400, "INVALID_INPUT", "Invalid JSON body", "The request body must be JSON")
    if not isinstance(body, dict):
        return _problem(400, "INVALID_INPUT", "Invalid JSON body", "The request body must be an object")

    mint_raw = body.get("mint")
    mint = mint_raw.strip() if isinstance(mint_raw, str) else ""
    alias_raw = body.get("alias")
    if alias_raw is not None and not isinstance(alias_raw, str):
        return _problem(400, "INVALID_INPUT", "Invalid alias", "alias must be a string")
    alias = (alias_raw or "").strip() or None
    if alias is not None and len(alias) > 60:
        return _problem(400, "INVALID_INPUT", "Alias too long", "alias must be 60 characters or fewer")

    if not mint:
        return _problem(400, "INVALID_INPUT", "Missing mint", "mint is required")
    try:
        validate_solana_mint(mint)
    except MintValidationError as exc:
        return _problem(400, "INVALID_MINT", "Invalid Solana mint", str(exc))

    try:
        created, item = await _get_store().add_watchlist(device_hash, mint, alias)
    except WatchlistLimitReached:
        return _problem(
            409,
            "WATCHLIST_LIMIT_REACHED",
            "Watchlist is full",
            f"The watchlist is limited to {WATCHLIST_LIMIT} tokens per device",
        )
    except StoreUnavailable:
        return _problem(
            503,
            "PROVIDER_UNAVAILABLE",
            "Watchlist unavailable",
            "Persistence is temporarily unavailable",
        )

    return JSONResponse(
        status_code=201 if created else 200,
        content={"item": item, "created": created},
        headers={"Cache-Control": "private, no-store"},
    )


@app.delete("/v1/watchlist/{mint}", response_model=None)
async def remove_watchlist(
    mint: str,
    x_device_id: str | None = Header(None, alias="X-Device-ID"),
) -> JSONResponse | Response:
    """Remove a token from the device's watchlist."""
    device_hash = _device_hash(x_device_id)
    if isinstance(device_hash, JSONResponse):
        return device_hash

    try:
        validate_solana_mint(mint)
    except MintValidationError as exc:
        return _problem(400, "INVALID_MINT", "Invalid Solana mint", str(exc))

    try:
        removed = await _get_store().remove_watchlist(device_hash, mint)
    except StoreUnavailable:
        return _problem(
            503,
            "PROVIDER_UNAVAILABLE",
            "Watchlist unavailable",
            "Persistence is temporarily unavailable",
        )

    if not removed:
        return _problem(
            404,
            "WATCHLIST_NOT_FOUND",
            "Watchlist entry not found",
            "This token is not in the device's watchlist",
        )
    return Response(status_code=204, headers={"Cache-Control": "private, no-store"})


# --- Share link endpoints ---

@app.post("/v1/share", response_model=None)
async def create_share_link(request: Request) -> JSONResponse:
    """Persist the result of a completed scan and return its public link."""
    try:
        body = await request.json()
    except ValueError:
        return _problem(400, "INVALID_INPUT", "Invalid JSON body", "The request body must be JSON")
    if not isinstance(body, dict):
        return _problem(400, "INVALID_INPUT", "Invalid JSON body", "The request body must be an object")

    scan_id_raw = body.get("scan_id")
    scan_id = scan_id_raw.strip() if isinstance(scan_id_raw, str) else ""
    if not scan_id:
        return _problem(400, "INVALID_INPUT", "Missing scan_id", "scan_id is required")

    scan = await scan_state.get(scan_id)
    if not scan:
        return _problem(404, "SCAN_NOT_FOUND", "Scan not found", f"Scan {scan_id} does not exist")
    if scan["status"] != "completed":
        return _problem(
            400,
            "SCAN_NOT_COMPLETED",
            "Scan not completed",
            "Only completed scans can be shared",
        )
    result = scan.get("result")
    if not isinstance(result, dict):
        return _problem(
            409,
            "SHARE_UNAVAILABLE",
            "No result to share",
            "This scan has no stored result",
        )

    try:
        share = await _get_store().create_share_link(scan_id, str(scan["mint"]), result)
    except StoreUnavailable:
        return _problem(
            503,
            "PROVIDER_UNAVAILABLE",
            "Share link unavailable",
            "Persistence is temporarily unavailable",
        )

    return JSONResponse(
        content={
            "scan_id": share["scan_id"],
            "mint": share["mint"],
            "created_at": share["created_at"],
            "expires_at": share["expires_at"],
            "share_url": f"{_share_base_url()}/s/{share['mint']}",
        },
        headers={"Cache-Control": "private, no-store"},
    )


@app.get("/v1/share/{scan_id}", response_model=None)
async def get_shared_scan(scan_id: str) -> JSONResponse:
    """Public read-only share payload, durable across API restarts."""
    if not scan_id or len(scan_id) > 64:
        return _problem(400, "INVALID_INPUT", "Invalid scan_id", "scan_id is invalid")

    try:
        share = await _get_store().get_share_link(scan_id)
    except StoreUnavailable:
        return _problem(
            503,
            "PROVIDER_UNAVAILABLE",
            "Share link unavailable",
            "Persistence is temporarily unavailable",
        )
    if share is None:
        return _problem(
            404,
            "SHARE_NOT_FOUND",
            "Share link not found",
            "This share link does not exist or has expired",
        )

    return JSONResponse(
        content={
            "scan_id": share["scan_id"],
            "mint": share["mint"],
            "result": share["result"],
            "created_at": share["created_at"],
            "expires_at": share["expires_at"],
            "share_url": f"{_share_base_url()}/s/{share['mint']}",
        },
        headers={"Cache-Control": "public, max-age=60"},
    )


@app.get("/v1/share/mint/{mint}", response_model=None)
async def get_shared_scan_by_mint(mint: str) -> JSONResponse:
    """Public read-only share payload by mint address."""
    try:
        valid_mint = validate_solana_mint(mint)
    except MintValidationError as exc:
        return _problem(400, exc.code, "Invalid Solana mint", exc.message)

    try:
        share = await _get_store().get_share_by_mint(valid_mint)
    except StoreUnavailable:
        return _problem(
            503,
            "PROVIDER_UNAVAILABLE",
            "Share link unavailable",
            "Persistence is temporarily unavailable",
        )
    if share is None:
        return _problem(
            404,
            "SHARE_NOT_FOUND",
            "Share link not found",
            "This share link does not exist or has expired",
        )

    return JSONResponse(
        content={
            "scan_id": share["scan_id"],
            "mint": share["mint"],
            "result": share["result"],
            "created_at": share["created_at"],
            "expires_at": share["expires_at"],
            "share_url": f"{_share_base_url()}/s/{share['mint']}",
        },
        headers={"Cache-Control": "public, max-age=60"},
    )
