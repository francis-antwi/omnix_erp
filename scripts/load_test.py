#!/usr/bin/env python3
"""Simple load test for Omnix.

Each virtual user signs in once, then opens pages in a loop for a fixed time.
The test only reads pages after login. The login POST is the only write.

Uses only the Python standard library, so it needs no extra packages.

Usage:
    .venv/bin/python scripts/load_test.py --users 10 --duration 30
    .venv/bin/python scripts/load_test.py --url https://erp.example.com --users 50 --duration 60

Run it from the same machine as the server for a clean result. If the server
is on another machine or behind a proxy, the network time is part of the
latency numbers you see.
"""

from __future__ import annotations

import argparse
import http.client
import math
import random
import re
import ssl
import sys
import threading
import time
from collections import Counter
from urllib.parse import urlencode, urlsplit

DEFAULT_PATHS = [
    "/dashboard/",
    "/sales/invoices/",
    "/sales/orders/",
    "/inventory/products/",
    "/pos/terminal/",
    "/accounting/reports/trial-balance/",
]

CSRF_RE = re.compile(r'name="csrfmiddlewaretoken"\s+value="([^"]+)"')


class TestError(Exception):
    """Raised when the test cannot continue (for example a failed login)."""


class Client:
    """One virtual user: one keep-alive connection and one cookie store."""

    def __init__(self, base_url: str, host_header: str | None, timeout: float):
        parts = urlsplit(base_url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise TestError(f"Bad --url: {base_url!r}. Use a full URL like http://127.0.0.1:3000")
        self.https = parts.scheme == "https"
        self.host = parts.hostname
        self.port = parts.port or (443 if self.https else 80)
        self.host_header = host_header or parts.netloc
        self.base_path = parts.path.rstrip("/")
        self.timeout = timeout
        self.cookies: dict[str, str] = {}
        self.conn: http.client.HTTPConnection | None = None

    def _connect(self) -> None:
        if self.conn is not None:
            try:
                self.conn.close()
            except OSError:
                pass
        if self.https:
            self.conn = http.client.HTTPSConnection(
                self.host, self.port, timeout=self.timeout, context=ssl.create_default_context()
            )
        else:
            self.conn = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)

    def _save_cookies(self, headers: list[tuple[str, str]]) -> None:
        for name, value in headers:
            if name.lower() != "set-cookie":
                continue
            pair = value.split(";", 1)[0]
            if "=" not in pair:
                continue
            key, val = pair.split("=", 1)
            key, val = key.strip(), val.strip()
            if not val:
                self.cookies.pop(key, None)
            else:
                self.cookies[key] = val

    def request(self, method: str, path: str, body: str | None = None,
                extra: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
        headers = {
            "Host": self.host_header,
            "User-Agent": "omnix-load-test/1.0",
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Encoding": "identity",
            "Connection": "keep-alive",
        }
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if extra:
            headers.update(extra)
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                if self.conn is None:
                    self._connect()
                self.conn.request(method, self.base_path + path, body=body, headers=headers)
                resp = self.conn.getresponse()
                data = resp.read()
                raw_headers = resp.getheaders()
                status = resp.status
                self._save_cookies(raw_headers)
                lowered = {k.lower(): v for k, v in raw_headers}
                return status, lowered, data
            except (http.client.HTTPException, OSError) as exc:
                last_error = exc
                self._connect()
                if self.cookies:
                    headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        raise last_error if last_error else TestError("request failed")

    def close(self) -> None:
        if self.conn is not None:
            try:
                self.conn.close()
            except OSError:
                pass


def login(client: Client, email: str, password: str) -> None:
    """Sign in once. Raise TestError with a clear reason on failure."""
    status, _headers, body = client.request("GET", "/accounts/login/")
    if status != 200:
        raise TestError(f"GET /accounts/login/ returned HTTP {status}")
    match = CSRF_RE.search(body.decode("utf-8", "replace"))
    if not match:
        raise TestError("Could not find the CSRF token on the login page")
    form = urlencode({
        "csrfmiddlewaretoken": match.group(1),
        "email": email,
        "password": password,
        "next": "/dashboard/",
    })
    status, headers, _body = client.request(
        "POST", "/accounts/login/", body=form,
        extra={
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": f"{'https' if client.https else 'http'}://{client.host_header}/accounts/login/",
        },
    )
    location = headers.get("location", "")
    if status in (301, 302, 303):
        if "/accounts/login" in location:
            raise TestError("Login was rejected. Check the email and password.")
        if "/2fa/" in location:
            raise TestError("This user has 2FA enabled. The load test cannot pass 2FA. Use a test user without 2FA.")
        return
    if status == 200:
        raise TestError(
            "Login failed (the page came back with errors). Check the email and password. "
            "Do not retry too often: the app locks the account after repeated failures."
        )
    raise TestError(f"Login returned unexpected HTTP {status}")


def percentile(sorted_values: list[float], fraction: float) -> float:
    if not sorted_values:
        return 0.0
    index = max(0, min(len(sorted_values) - 1, math.ceil(fraction * len(sorted_values)) - 1))
    return sorted_values[index]


def worker(args, paths: list[str], results: list[dict], stop: threading.Event) -> None:
    latencies: list[float] = []
    statuses: Counter[int] = Counter()
    errors: Counter[str] = Counter()
    per_path: dict[str, list[float]] = {p: [] for p in paths}
    per_path_errors: Counter[str] = Counter()
    if args.ramp > 0:
        time.sleep(random.uniform(0, args.ramp))
    client = Client(args.url, args.host_header, args.timeout)
    try:
        login(client, args.email, args.password)
    except TestError as exc:
        results.append({"fatal": str(exc)})
        client.close()
        return
    except Exception as exc:  # noqa: BLE001 - report any connection problem
        results.append({"fatal": f"{type(exc).__name__}: {exc}"})
        client.close()
        return
    deadline = stop.time() if args.duration is None else time.monotonic() + args.duration
    try:
        while not stop.is_set() and time.monotonic() < deadline:
            path = random.choice(paths)
            started = time.perf_counter()
            try:
                status, headers, _body = client.request("GET", path)
                elapsed = (time.perf_counter() - started) * 1000.0
                latencies.append(elapsed)
                per_path[path].append(elapsed)
                statuses[status] += 1
                location = headers.get("location", "")
                if status in (301, 302, 303) and "/accounts/login" in location:
                    errors["session_lost_redirect_to_login"] += 1
                    per_path_errors[path] += 1
                elif status != 200:
                    errors[f"HTTP {status}"] += 1
                    per_path_errors[path] += 1
            except (http.client.HTTPException, OSError) as exc:
                elapsed = (time.perf_counter() - started) * 1000.0
                latencies.append(elapsed)
                per_path[path].append(elapsed)
                errors[f"{type(exc).__name__}: {exc}"] += 1
                per_path_errors[path] += 1
            if args.think > 0:
                time.sleep(random.uniform(0.5, 1.5) * args.think)
    finally:
        client.close()
    results.append({
        "latencies": latencies,
        "statuses": statuses,
        "errors": errors,
        "per_path": per_path,
        "per_path_errors": per_path_errors,
    })


def fmt_ms(value: float) -> str:
    return f"{value:,.0f} ms"


def report(args, results: list[dict], elapsed: float, paths: list[str]) -> int:
    fatal = [r["fatal"] for r in results if "fatal" in r]
    ok_results = [r for r in results if "fatal" not in r]
    latencies = sorted(v for r in ok_results for v in r["latencies"])
    statuses: Counter[int] = Counter()
    errors: Counter[str] = Counter()
    per_path: dict[str, list[float]] = {p: [] for p in paths}
    per_path_errors: Counter[str] = Counter()
    for r in ok_results:
        statuses.update(r["statuses"])
        errors.update(r["errors"])
        per_path_errors.update(r["per_path_errors"])
        for path, values in r["per_path"].items():
            per_path[path].extend(values)

    total = len(latencies)
    failed = sum(errors.values())
    good = total - failed
    print()
    print("=== Omnix load test result ===")
    print(f"Target:           {args.url}  (Host: {args.host_header or urlsplit(args.url).netloc})")
    print(f"Virtual users:    {args.users}   Ramp: {args.ramp:g} s   Duration: {elapsed:.1f} s   Think time: {args.think:g} s")
    if fatal:
        print(f"Logins failed:    {len(fatal)} of {args.users} users could not start")
        for message, count in Counter(fatal).most_common(5):
            print(f"  {count}x {message}")
    print(f"Requests:         {total:,}   Throughput: {total / elapsed:,.1f} requests/second")
    if total == 0:
        print("No requests finished. The server may be down, or every user failed to log in.")
        return 1
    print(f"OK:               {good:,}   Failed: {failed:,} ({failed / total * 100:.2f}%)")
    print("Status codes:     " + ", ".join(f"{code}: {n:,}" for code, n in sorted(statuses.items())))
    if errors:
        print("Failures by type:")
        for message, count in errors.most_common(5):
            print(f"  {count:,}x {message}")
    print()
    print("Latency (ms):     avg {:,}   p50 {:,}   p95 {:,}   p99 {:,}   max {:,}".format(
        round(sum(latencies) / total),
        round(percentile(latencies, 0.50)),
        round(percentile(latencies, 0.95)),
        round(percentile(latencies, 0.99)),
        round(max(latencies)),
    ))
    print()
    print("Per page:")
    for path in paths:
        values = per_path[path]
        if not values:
            continue
        values_sorted = sorted(values)
        print(f"  {path:<40} avg {fmt_ms(sum(values) / len(values)):>9}   p95 {fmt_ms(percentile(values_sorted, 0.95)):>9}   n={len(values):,}   errors={per_path_errors[path]:,}")
    print()
    print("How to read this:")
    login_failures = len(fatal)
    error_rate = (failed + login_failures) / (total + login_failures)
    p95 = percentile(latencies, 0.95)
    if login_failures:
        print(f"  FAIL at {args.users} users. {login_failures} of {args.users} users could not log in, so real users would see an error page.")
        print("  This is often the first thing that breaks. Check the server log (for example 'database is locked' points to SQLite).")
    elif error_rate > 0.01:
        print(f"  FAIL at {args.users} users. More than 1 in 100 requests failed ({error_rate * 100:.1f}%). Users see errors.")
        print("  Look at the failure types above. 'database is locked' points to SQLite.")
    elif p95 > 1000:
        print(f"  TOO SLOW at {args.users} users. 1 in 20 requests waits more than 1 second (p95 {round(p95):,} ms).")
    elif p95 > 500:
        print(f"  BORDERLINE at {args.users} users. 1 in 20 requests waits {round(p95):,} ms. Users feel the delay.")
    else:
        print(f"  OK at {args.users} users. p95 is {round(p95):,} ms and the error rate is {error_rate * 100:.2f}%.")
    print(f"  This run pushed {total / elapsed:,.1f} requests/second with {args.think:g} s between page opens per user.")
    print("  If real users open a page every N seconds, users served ~ requests/second x N. Example: 40 req/s x 5 s = 200 users.")
    print("  Raise --users step by step (10, 25, 50, 100...) until errors or latency jump. The last good count is your limit.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Simple load test for Omnix (login once, then read pages).")
    parser.add_argument("--url", default="http://127.0.0.1:3000", help="Base URL of the app (default: %(default)s)")
    parser.add_argument("--host-header", default=None, help="Host header to send, if the URL host is not in ALLOWED_HOSTS")
    parser.add_argument("--email", default="dana@acme.test", help="Login email (default: %(default)s)")
    parser.add_argument("--password", default="acme-demo-2026", help="Login password (default: the demo password)")
    parser.add_argument("--users", type=int, default=10, help="Number of virtual users (default: %(default)s)")
    parser.add_argument("--ramp", type=float, default=2.0, help="Seconds to spread user start times (default: %(default)s)")
    parser.add_argument("--duration", type=float, default=30.0, help="Seconds each user keeps opening pages (default: %(default)s)")
    parser.add_argument("--think", type=float, default=1.0, help="Pause between page opens per user in seconds (default: %(default)s)")
    parser.add_argument("--timeout", type=float, default=20.0, help="Per-request timeout in seconds (default: %(default)s)")
    parser.add_argument("--paths", default=",".join(DEFAULT_PATHS), help="Comma-separated paths to open at random")
    args = parser.parse_args()
    if args.users < 1:
        parser.error("--users must be at least 1")
    if args.duration < 1:
        parser.error("--duration must be at least 1")
    paths = [p.strip() for p in args.paths.split(",") if p.strip()]
    if not paths or any(not p.startswith("/") for p in paths):
        parser.error("--paths must be a comma-separated list of paths that start with /")

    try:
        Client(args.url, args.host_header, args.timeout)
    except TestError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print(f"Starting: {args.users} virtual users, {args.duration:g} s each, ramping over {args.ramp:g} s, target {args.url}")
    results: list[dict] = []
    threads = []
    # A small thread stack lets one process hold many more virtual users.
    try:
        threading.stack_size(512 * 1024)
    except (ValueError, RuntimeError):
        pass
    started = time.monotonic()
    for _ in range(args.users):
        thread = threading.Thread(target=worker, args=(args, paths, results, threading.Event()), daemon=True)
        try:
            thread.start()
        except RuntimeError as exc:
            print(f"Warning: the test machine could not start more threads at {len(threads)} users: {exc}")
            break
        threads.append(thread)
    if len(threads) < args.users:
        print(f"Warning: running with {len(threads)} users, not {args.users}. "
              "The test machine ran out of memory or threads.")
        args.users = len(threads)
    if not threads:
        print("Error: no virtual users could start.", file=sys.stderr)
        return 2
    # Ramp is inside each worker; wait for all workers to finish.
    for thread in threads:
        thread.join()
    elapsed = max(0.001, time.monotonic() - started)
    return report(args, results, elapsed, paths)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nStopped by user.")
        sys.exit(130)
