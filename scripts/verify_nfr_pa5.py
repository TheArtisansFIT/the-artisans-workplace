"""
PA5 NFR Verification Script (TC-31, TC-32, TC-33) for SplitNest.

Uses only the Python standard library to verify deployed environments:
  - TC-32 (NFR-04): HTTPS enforcement and TLS reachability on frontend & backend.
  - TC-31 (NFR-01): P95 latency <= 3.0s with 10 concurrent users and 100 expenses.
  - TC-33 (NFR-07): Data persistence verified across 20 fresh HTTP sessions.

Usage:
    python scripts/verify_nfr_pa5.py \
        --backend-url https://<your-render-backend>.onrender.com \
        --frontend-url https://<your-vercel-frontend>.vercel.app
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid


def http_json(
    method: str,
    url: str,
    payload: dict | None = None,
    token: str | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict, float]:
    """Send an HTTP JSON request and return (status_code, body_dict, elapsed_sec)."""
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            elapsed = time.perf_counter() - start
            raw = resp.read().decode("utf-8")
            body = json.loads(raw) if raw else {}
            return resp.status, body, elapsed
    except urllib.error.HTTPError as exc:
        elapsed = time.perf_counter() - start
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            body = {"raw": raw}
        return exc.code, body, elapsed


def verify_tc32_https(frontend_url: str, backend_url: str) -> bool:
    """Verify TC-32 (NFR-04): HTTPS is enforced on frontend and backend."""
    print("\n=== TC-32 (NFR-04): HTTPS Verification ===")
    passed = True
    for label, url in [("Frontend", frontend_url), ("Backend /health", f"{backend_url.rstrip('/')}/health")]:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https":
            print(f"[FAIL] {label} URL does not use HTTPS: {url}")
            passed = False
            continue
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=15.0) as resp:
                final_url = resp.geturl()
                ok = final_url.startswith("https://") and 200 <= resp.status < 400
                status_tag = "PASS" if ok else "FAIL"
                print(f"[{status_tag}] {label}: HTTP {resp.status} -> {final_url}")
                passed = passed and ok
        except urllib.error.URLError as exc:
            print(f"[FAIL] {label}: {exc}")
            passed = False
    return passed


def setup_test_group_with_two_users(backend_url: str) -> tuple[str, str, str, str, str]:
    """Register two fresh users, create a group, and join the second user."""
    base = backend_url.rstrip("/")
    tag = uuid.uuid4().hex[:10]

    # Register organizer
    status1, u1, _ = http_json(
        "POST",
        f"{base}/api/auth/register",
        {
            "displayName": f"NFR Organizer {tag}",
            "email": f"nfr.org.{tag}@example.com",
            "password": "Password123!",
        },
    )
    if status1 not in (200, 201):
        raise RuntimeError(f"Failed to register organizer: {status1} {u1}")
    org_token = u1["token"]
    org_id = u1["user"]["id"]

    # Register member
    status2, u2, _ = http_json(
        "POST",
        f"{base}/api/auth/register",
        {
            "displayName": f"NFR Member {tag}",
            "email": f"nfr.mem.{tag}@example.com",
            "password": "Password123!",
        },
    )
    if status2 not in (200, 201):
        raise RuntimeError(f"Failed to register member: {status2} {u2}")
    mem_token = u2["token"]
    mem_id = u2["user"]["id"]

    # Create group
    status_g, grp, _ = http_json(
        "POST",
        f"{base}/api/groups",
        {"name": f"NFR Benchmark Group {tag}", "description": "PA5 NFR verification"},
        token=org_token,
    )
    if status_g not in (200, 201):
        raise RuntimeError(f"Failed to create group: {status_g} {grp}")
    group_obj = grp.get("group", grp)
    group_id = group_obj["id"]

    # Get invitation token and join as second member
    status_inv, inv, _ = http_json("GET", f"{base}/api/groups/{group_id}/invitation", token=org_token)
    if status_inv != 200:
        raise RuntimeError(f"Failed to get invitation: {status_inv} {inv}")
    inv_obj = inv.get("invitation", inv)
    invite_token = inv_obj.get("joinCode") or inv_obj.get("token")

    status_join, join_res, _ = http_json(
        "POST", f"{base}/api/invitations/{invite_token}/join", {}, token=mem_token
    )
    if status_join not in (200, 201):
        raise RuntimeError(f"Failed to join group: {status_join} {join_res}")

    return org_token, org_id, mem_token, mem_id, group_id


def verify_tc31_latency(
    backend_url: str,
    org_token: str,
    org_id: str,
    mem_id: str,
    group_id: str,
    expense_count: int = 100,
    concurrent_users: int = 10,
) -> bool:
    """Verify TC-31 (NFR-01): P95 latency <= 3.0s with 10 concurrent users & 100 expenses."""
    print(f"\n=== TC-31 (NFR-01): Latency Benchmark ({expense_count} expenses, {concurrent_users} concurrent users) ===")
    base = backend_url.rstrip("/")

    # Seed expenses
    print(f"Seeding {expense_count} expenses...")
    for idx in range(expense_count):
        status, body, _ = http_json(
            "POST",
            f"{base}/api/groups/{group_id}/expenses",
            {
                "description": f"Benchmark Expense #{idx + 1}",
                "amount": 100000,
                "paidBy": org_id,
                "participantIds": [org_id, mem_id],
                "date": "2026-12-17",
            },
            token=org_token,
        )
        if status not in (200, 201):
            print(f"[FAIL] Seeding failed at expense #{idx + 1}: {status} {body}")
            return False

    # Warm-up request
    http_json("GET", f"{base}/api/groups/{group_id}/debts", token=org_token)

    # Run concurrent queries (each virtual user fetches expenses and debt summary)
    endpoints = [
        f"{base}/api/groups/{group_id}/expenses",
        f"{base}/api/groups/{group_id}/debts",
    ]
    latencies: list[float] = []
    failures = 0

    def worker(_: int) -> list[tuple[int, float]]:
        results = []
        for ep in endpoints:
            code, _, elapsed = http_json("GET", ep, token=org_token)
            results.append((code, elapsed))
        return results

    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrent_users) as pool:
        futures = [pool.submit(worker, i) for i in range(concurrent_users)]
        for fut in concurrent.futures.as_completed(futures):
            for code, elapsed in fut.result():
                latencies.append(elapsed)
                if code != 200:
                    failures += 1

    latencies.sort()
    p95_index = max(0, math.ceil(0.95 * len(latencies)) - 1)
    p95 = latencies[p95_index]
    avg = statistics.mean(latencies)
    mx = max(latencies)

    passed = failures == 0 and p95 <= 3.0
    tag = "PASS" if passed else "FAIL"
    print(
        f"[{tag}] Requests: {len(latencies)} | Failures: {failures} | "
        f"Avg: {avg:.3f}s | P95: {p95:.3f}s (limit <= 3.000s) | Max: {mx:.3f}s"
    )
    return passed


def verify_tc33_persistence(backend_url: str, org_token: str, group_id: str, expected_expenses: int, runs: int = 20) -> bool:
    """Verify TC-33 (NFR-07): Persisted group and expenses survive across 20 independent reads."""
    print(f"\n=== TC-33 (NFR-07): Data Persistence Across {runs} Runs ===")
    base = backend_url.rstrip("/")
    passed_runs = 0
    for i in range(1, runs + 1):
        code, body, _ = http_json("GET", f"{base}/api/groups/{group_id}/expenses", token=org_token)
        items = body.get("expenses", []) if isinstance(body, dict) else []
        if code == 200 and len(items) >= expected_expenses:
            passed_runs += 1
        else:
            print(f"[FAIL] Run {i}/{runs}: HTTP {code}, expenses={len(items)}")

    passed = passed_runs == runs
    tag = "PASS" if passed else "FAIL"
    print(f"[{tag}] Persistence verified: {passed_runs}/{runs} runs returned >= {expected_expenses} expenses.")
    return passed


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify SplitNest PA5 NFRs (TC-31, TC-32, TC-33).")
    parser.add_argument("--backend-url", required=True, help="Deployed Render backend URL (https://...)")
    parser.add_argument("--frontend-url", required=True, help="Deployed Vercel frontend URL (https://...)")
    parser.add_argument("--expenses", type=int, default=100, help="Number of expenses to seed for TC-31 (default: 100)")
    parser.add_argument("--users", type=int, default=10, help="Concurrent users for TC-31 (default: 10)")
    parser.add_argument("--runs", type=int, default=20, help="Number of persistence runs for TC-33 (default: 20)")
    args = parser.parse_args()

    tc32_ok = verify_tc32_https(args.frontend_url, args.backend_url)
    try:
        org_token, org_id, _mem_token, mem_id, group_id = setup_test_group_with_two_users(args.backend_url)
        tc31_ok = verify_tc31_latency(
            args.backend_url, org_token, org_id, mem_id, group_id, args.expenses, args.users
        )
        tc33_ok = verify_tc33_persistence(args.backend_url, org_token, group_id, args.expenses, args.runs)
    except RuntimeError as exc:
        print(f"[ERROR] Setup failed: {exc}")
        return 1

    print("\n=== Summary ===")
    print(f"TC-31 (NFR-01 Latency):     {'PASS' if tc31_ok else 'FAIL'}")
    print(f"TC-32 (NFR-04 HTTPS):       {'PASS' if tc32_ok else 'FAIL'}")
    print(f"TC-33 (NFR-07 Persistence): {'PASS' if tc33_ok else 'FAIL'}")
    return 0 if (tc31_ok and tc32_ok and tc33_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
