"""Root entrypoint shim for platforms that require `main.py`/`app.py`.

The real ASGI app lives in `apps/api/src/exitray/api/main.py`. In the Docker
image the source is copied to `/app/src`, in the repository it stays under
`apps/api/src`; this shim adds whichever exists to `sys.path` and re-exports
`app` so `uvicorn main:app` works in both layouts.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
for _candidate in (_ROOT / "apps" / "api" / "src", _ROOT / "src"):
    if _candidate.is_dir():
        sys.path.insert(0, str(_candidate))

from exitray.api.main import app  # noqa: E402,F401

__all__ = ["app"]
