"""Deep scan provider port (holders, classification, concentration, AMM)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class HolderInfo:
    """Single holder account info from getTokenLargestAccounts."""
    address: str
    amount: Decimal  # raw token amount (not UI)
    decimals: int
    ui_amount: Decimal | None = None  # amount / 10^decimals


@dataclass(frozen=True)
class AccountInfo:
    """Account info from getMultipleAccounts."""
    address: str
    owner: str  # program ID that owns this account
    lamports: int
    data: bytes | None = None
    executable: bool = False
    rent_epoch: int | None = None


@dataclass(frozen=True)
class ClassifiedHolder:
    """Holder with classification and metadata."""
    address: str
    amount: Decimal
    ui_amount: Decimal | None
    classification: str  # "cex" | "lp_vault" | "burn" | "creator" | "deployer" | "unknown"
    confidence: float  # 0.0 - 1.0
    source: str  # "helius" | "heuristic" | "registry"


@dataclass(frozen=True)
class ConcentrationMetrics:
    """Concentration metrics for non-LP holders (Top-20)."""
    top1_pct: Decimal | None
    top3_pct: Decimal | None
    top5_pct: Decimal | None
    top10_pct: Decimal | None
    top20_pct: Decimal | None
    ecr5: Decimal | None
    gini_sample: Decimal | None
    hhi_sample: Decimal | None
    hhi_supply_lb: Decimal | None
    nakamoto: int | None
    non_lp_supply: Decimal | None
    sample_size: int


@dataclass(frozen=True)
class CPMMPoint:
    """Single point on the CPMM waterfall curve."""
    sell_pct: Decimal  # 0-100
    price_impact_pct: Decimal
    avg_execution_impact_pct: Decimal
    remaining_quote: Decimal
    saturated: bool


@dataclass(frozen=True)
class CPMMWaterfall:
    """CPMM waterfall simulation result."""
    pool_type: str  # "cpmm" | "clmm" | "dlmm" | "bonding_curve" | "unknown"
    points: list[CPMMPoint]
    top1_impact_pct: Decimal | None
    top3_impact_pct: Decimal | None
    top5_impact_pct: Decimal | None
    top10_impact_pct: Decimal | None
    saturated: bool
    confidence: float
    label: str | None = None  # e.g., "lower-bound (CLMM)"


@dataclass(frozen=True)
class CohortWallet:
    """Single wallet in launch cohort analysis."""
    address: str
    funder: str | None
    funded_at: str | None  # ISO timestamp
    first_buy_slot: int | None
    amount: Decimal


@dataclass(frozen=True)
class LaunchCohort:
    """Launch cohort fingerprint result."""
    cluster_score: Decimal | None
    cluster_confidence: float
    wallet_count: int
    supply_pct: Decimal | None
    edges_above_threshold: int
    label: str  # "indikasi klaster peluncuran" | "cex-funded cluster" | "insufficient data"
    wallets: list[CohortWallet]


@dataclass(frozen=True)
class DeepScanResult:
    """Complete deep scan result."""
    mint: str
    holders: list[ClassifiedHolder]
    concentration: ConcentrationMetrics
    cpmm_waterfall: CPMMWaterfall
    launch_cohort: LaunchCohort
    generated_at: str
    depth: str = "deep"
    partial: bool = False
    warning: str | None = None
    error_code: str | None = None


class DeepScanProvider(Protocol):
    """Provider for deep scan data (holders, accounts)."""

    async def get_largest_accounts(self, mint: str) -> list[HolderInfo]:
        """Return top token accounts by balance (raw amounts)."""
        ...

    async def get_multiple_accounts(self, addresses: list[str]) -> list[AccountInfo]:
        """Return account info for classification."""
        ...


class ClassificationProvider(Protocol):
    """Provider for address classification."""

    async def classify_addresses(self, accounts: list[AccountInfo]) -> list[ClassifiedHolder]:
        """Classify addresses using registry + heuristics."""
        ...


class ConcentrationCalculator(Protocol):
    """Calculate concentration metrics from classified holders."""

    def calculate(
        self,
        holders: list[ClassifiedHolder],
        pool_reserve_base: Decimal | None,
        pool_price_usd: Decimal | None,
    ) -> ConcentrationMetrics:
        ...


class CPMMSimulator(Protocol):
    """Simulate CPMM waterfall dump impact."""

    def simulate(
        self,
        holders: list[ClassifiedHolder],
        reserve_base: Decimal,
        reserve_quote: Decimal,
        fee_bps: int,
        price_usd: Decimal | None,
    ) -> CPMMWaterfall:
        ...


class CohortAnalyzer(Protocol):
    """Analyze launch cohort fingerprint."""

    async def analyze(
        self,
        holders: list[ClassifiedHolder],
        mint: str,
    ) -> LaunchCohort:
        ...