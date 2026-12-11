#!/usr/bin/env python3
"""E2E scan check against a REAL running backend (no mocks).

For each test CA (3 rounds): measure /report first-result time, POST+poll
complete time, terminal status, polls-after-terminal (must be 0), retry
new scan_id, and repeat-CA cache time. Exits non-zero on any failed
criterion. Backend must already be running at API_BASE.

Usage:
  API_BASE=http://127.0.0.1:8001 python scripts/e2e_scan_check.py

Quota note: deep scans are capped by config/risk.yaml (global 15/day,
per-device 3/hour). This script uses a fresh device per CA, but 3 rounds
x 6 CAs x (initial+retry) deep scans exceed the global cap. Restart the
backend between rounds (in-memory quota resets) or run ROUNDS=1 three
times with a restart in between.
"""
from __future__ import annotations

import os
import sys
import time
import uuid

import httpx

BASE = os.environ.get("API_BASE", "http://127.0.0.1:8001")
CAS = [
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
    "DLHBJHyShe3TZRjWunhjwM8VvhTMgMxe9innEjbzpump",
    "CohRxiAUBWH1cpFzBT8fmj16P5nbcxn6yvqZf2G2pump",
    "38LpejtCWvS7vcVaZThmhewdTSfaxVuJNgDFf75spump",
    "DNVaupRJh93vsfob6QU6T2JLnUKWUUCaZVebY3fmpump",
    "not-a-mint",
]
TERMINAL = {"completed", "partial", "failed", "timeout"}
ROUNDS = int(os.environ.get("ROUNDS", "3"))


def timed(fn):
    t0 = time.monotonic()
    out = fn()
    return out, time.monotonic() - t0


def poll_terminal(c: httpx.Client, sid: str, budget_s: float = 25.0) -> tuple[str | None, dict, float]:
    t_start = time.monotonic()
    status = None
    sections: dict = {}
    while time.monotonic() - t_start < budget_s:
        body = c.get(f"{BASE}/v1/scans/{sid}").json()
        status = body.get("status")
        sections = body.get("sections") or {}
        if status in TERMINAL:
            break
        time.sleep(0.5)
    return status, sections, time.monotonic() - t_start


def check_ca(c: httpx.Client, mint: str) -> list[str]:
    fails: list[str] = []
    device = f"e2e-{uuid.uuid4()}"
    if mint == "not-a-mint":
        r, dt = timed(lambda: c.get(f"{BASE}/v1/tokens/{mint}/report"))
        print(f"{mint[:16]:16} report={r.status_code} {dt:.2f}s (must 400 <1s)")
        if r.status_code != 400 or dt >= 1.0:
            fails.append("not-a-mint not fast-400")
        return fails

    r, first_s = timed(lambda: c.get(f"{BASE}/v1/tokens/{mint}/report"))
    print(f"{mint[:16]:16} report={r.status_code} first={first_s:.2f}s", end="")
    if r.status_code != 200:
        fails.append(f"{mint} report status {r.status_code}")
        print(" FAIL")
        return fails
    if first_s > 3.0:
        fails.append(f"{mint} first result {first_s:.2f}s > 3s")

    # repeat -> cache
    r2, rep_s = timed(lambda: c.get(f"{BASE}/v1/tokens/{mint}/report"))
    hit = (r2.json().get("meta") or {}).get("cache", {}).get("hit")
    print(f" repeat={rep_s:.2f}s cache_hit={hit}", end="")
    if rep_s > 0.5:
        fails.append(f"{mint} repeat {rep_s:.2f}s > 0.5s")

    # deep scan lifecycle
    post = c.post(f"{BASE}/v1/scans", json={"mint": mint},
                  headers={"X-Device-ID": device})
    if post.status_code != 200:
        fails.append(f"{mint} POST /scans {post.status_code} {post.text[:120]}")
        print(" FAIL-POST")
        return fails
    sid = post.json()["scan_id"]
    status, sections, complete_s = poll_terminal(c, sid)
    print(f" deep={status} complete={complete_s:.2f}s sections={sorted(sections)}", end="")
    if status not in TERMINAL:
        fails.append(f"{mint} deep not terminal in 25s (status={status})")
    if complete_s > 15 and status == "completed":
        fails.append(f"{mint} complete {complete_s:.2f}s > 15s")
    if status == "failed":
        fails.append(f"{mint} deep FAILED (must be completed/partial)")
    if status in ("completed", "partial") and not sections:
        fails.append(f"{mint} missing sections")

    # retry after terminal -> NEW scan_id, and poll it to terminal too
    # (no running scan may leak into the next check).
    post2 = c.post(f"{BASE}/v1/scans", json={"mint": mint},
                   headers={"X-Device-ID": device})
    sid2 = post2.json().get("scan_id") if post2.status_code == 200 else None
    print(f" retry_new_id={sid2 != sid}")
    if sid2 == sid or sid2 is None:
        fails.append(f"{mint} retry did not create new scan_id")
    else:
        status2, _, _ = poll_terminal(c, sid2)
        if status2 not in TERMINAL:
            fails.append(f"{mint} retry scan not terminal (status={status2})")
    return fails


def main() -> int:
    fails: list[str] = []
    with httpx.Client(timeout=30) as c:
        h = c.get(f"{BASE}/health")
        print(f"health={h.status_code} base={BASE}")
        if h.status_code != 200:
            print("backend not up")
            return 1
        for round_no in range(ROUNDS):
            print(f"--- round {round_no + 1} ---")
            for mint in CAS:
                fails.extend(check_ca(c, mint))
    print(f"SUMMARY failures={len(fails)}")
    for f in fails:
        print(" FAIL:", f)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
