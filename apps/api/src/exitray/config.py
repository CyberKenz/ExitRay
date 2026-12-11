"""Settings + risk config loader.

Secrets come from environment only. Never log values of secret fields.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Settings:
    app_env: str = "dev"
    database_url: str = "postgresql+asyncpg://exitray:exitray@localhost:5432/exitray"
    config_path: str = "config/risk.yaml"
    chains_path: str = "config/chains.yaml"
    # Number of trusted reverse proxies whose X-Forwarded-For we believe
    # (0 = ignore the header entirely; direct client IP is used).
    trusted_proxy_count: int = 0
    # repr=False: secret must never appear in logs/reprs.
    helius_api_key: str = field(default="", repr=False)
    alchemy_api_key: str = field(default="", repr=False)
    device_secret: str = field(default="", repr=False)

    @classmethod
    def from_env(cls) -> Settings:
        app_env = os.environ.get("APP_ENV", "dev")
        database_url = os.environ.get("DATABASE_URL", "")
        if app_env == "production" and not database_url:
            # Never fall back to the dev default (with dev password) in prod.
            raise ValueError("DATABASE_URL is required when APP_ENV=production")
        return cls(
            app_env=app_env,
            database_url=database_url
            or "postgresql+asyncpg://exitray:exitray@localhost:5432/exitray",
            config_path=os.environ.get("CONFIG_PATH", "config/risk.yaml"),
            chains_path=os.environ.get("CHAINS_PATH", "config/chains.yaml"),
            trusted_proxy_count=int(os.environ.get("EXITRAY_TRUSTED_PROXY_COUNT", "0")),
            helius_api_key=os.environ.get("HELIUS_API_KEY", ""),
            alchemy_api_key=os.environ.get("ALCHEMY_API_KEY", ""),
            device_secret=os.environ.get("DEVICE_SECRET", ""),
        )

    @property
    def helius_configured(self) -> bool:
        return bool(self.helius_api_key)


def _resolve_project_path(path: str | Path) -> Path:
    """Resolve a relative config path without depending on the process cwd.

    Candidates are walked from the module location upwards. A directory is
    treated as the project root when it carries a known marker (AGENTS.md in
    the repo, config/ in the Docker image) AND the requested file exists
    there. Falls back to the raw relative path (clear FileNotFoundError).
    """
    p = Path(path)
    if p.is_absolute():
        return p
    current = Path(__file__).resolve()
    for parent in current.parents:
        if not ((parent / "AGENTS.md").exists() or (parent / "config").is_dir()):
            continue
        candidate = parent / p
        if candidate.exists():
            return candidate
    return p


@dataclass(frozen=True)
class ChainInfo:
    """One chain registry entry (config/chains.yaml)."""

    chain_id_name: str  # registry key, e.g. "base"
    name: str
    type: str  # "SVM" | "EVM"
    chain_id: int | None  # EIP-155 id; None for SVM
    geckoterminal_network: str | None
    goplus_chain_id: str | None
    explorer: str | None
    support: dict[str, str]  # pool/security/holders/status


def load_chains(path: str | Path = "config/chains.yaml") -> dict[str, ChainInfo]:
    """Load the chain registry. Fail fast on malformed entries."""
    p = _resolve_project_path(path)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "chains" not in data:
        raise ValueError(f"Invalid chain registry at {p}: missing 'chains'")
    chains: dict[str, ChainInfo] = {}
    for key, raw in data["chains"].items():
        if not isinstance(raw, dict) or "type" not in raw:
            raise ValueError(f"Invalid chain entry {key!r} in {p}: missing 'type'")
        chains[str(key)] = ChainInfo(
            chain_id_name=str(key),
            name=str(raw.get("name", key)),
            type=str(raw["type"]),
            chain_id=raw.get("chain_id"),
            geckoterminal_network=raw.get("geckoterminal_network"),
            goplus_chain_id=raw.get("goplus_chain_id"),
            explorer=raw.get("explorer"),
            support={str(k): str(v) for k, v in (raw.get("support") or {}).items()},
        )
    # Fail-fast uniqueness for EVM chain IDs (ambiguous routing otherwise).
    seen: dict[int, str] = {}
    for key, info in chains.items():
        if info.type == "EVM" and info.chain_id is not None:
            if info.chain_id in seen:
                raise ValueError(
                    f"Duplicate EVM chain_id {info.chain_id} in {p}: {seen[info.chain_id]!r} and {key!r}"
                )
            seen[info.chain_id] = key
    return chains


def load_risk_config(path: str | Path) -> dict[str, Any]:
    """Load and minimally validate config/risk.yaml. Fail fast on invalid config."""
    p = _resolve_project_path(path)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "version" not in data or "weights" not in data:
        raise ValueError(f"Invalid risk config at {p}: missing version/weights")
    # Fail-fast sanity (Fase 2 hardening): weights must sum to ~1.0 and
    # band thresholds must be present and ordered.
    weights = data["weights"]
    if not isinstance(weights, dict) or not weights:
        raise ValueError(f"Invalid risk config at {p}: weights must be a non-empty mapping")
    total = sum(float(v) for v in weights.values())
    if not (0.99 <= total <= 1.01):
        raise ValueError(f"Invalid risk config at {p}: weights sum to {total}, expected ~1.0")
    bands = data.get("bands") or {}
    if not all(k in bands for k in ("low_max", "moderate_max", "elevated_max")):
        raise ValueError(f"Invalid risk config at {p}: missing band thresholds")
    if not (bands["low_max"] < bands["moderate_max"] < bands["elevated_max"]):
        raise ValueError(f"Invalid risk config at {p}: band thresholds must increase")
    return data
