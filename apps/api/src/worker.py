"""Cloudflare Workers entrypoint for the ExitRay FastAPI app.

Runs the existing ASGI app through the workers.asgi connector.
Bindings (vars, secrets, Hyperdrive) are injected into os.environ
before the app module is imported, because Settings is built at
import time in exitray.api.main.
"""

import os
from typing import Any

from workers import WorkerEntrypoint

_app: Any = None

_ENV_KEYS = (
    "APP_ENV",
    "DATABASE_URL",
    "HELIUS_API_KEY",
    "DEVICE_SECRET",
    "CORS_ORIGINS",
    "EXITRAY_ALLOWED_ORIGINS",
    "EXITRAY_PUBLIC_WEB_URL",
    "CONFIG_PATH",
    "CHAINS_PATH",
    "EXITRAY_RATE_LIMIT_PER_MIN",
    "EXITRAY_TRUSTED_PROXY_COUNT",
)


def _load_app(env: Any) -> Any:
    global _app
    if _app is not None:
        return _app
    for key in _ENV_KEYS:
        try:
            value = getattr(env, key)
        except Exception:  # noqa: BLE001 - binding attribute may be absent
            value = None
        if value:
            os.environ[key] = str(value)
    hyperdrive = getattr(env, "HYPERDRIVE", None)
    if hyperdrive is not None:
        os.environ["DATABASE_URL"] = (
            f"postgresql://{hyperdrive.user}:{hyperdrive.password}"
            f"@{hyperdrive.host}:{hyperdrive.port}/{hyperdrive.database}"
        )
    os.environ.setdefault("APP_ENV", "production")
    from exitray.api.main import app

    _app = app
    return _app


class Default(WorkerEntrypoint):
    async def fetch(self, request: Any) -> Any:
        import asgi

        app = _load_app(self.env)
        return await asgi.fetch(app, request.js_object, self.env)
