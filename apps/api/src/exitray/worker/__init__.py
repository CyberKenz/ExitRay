"""ExitRay workers entrypoint.

Usage:
    python -m exitray.worker scheduler [--once]
    python -m exitray.worker drift [--once] [--interval 1h|6h|24h|all]
"""

from __future__ import annotations

import sys


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    worker = sys.argv[1]
    args = sys.argv[2:]

    if worker == "scheduler":
        from exitray.worker.scheduler import main as scheduler_main
        sys.argv = ["scheduler"] + args
        scheduler_main()
    elif worker == "drift":
        from exitray.worker.drift_scheduler import main as drift_main
        sys.argv = ["drift"] + args
        drift_main()
    else:
        print(f"Unknown worker: {worker}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()