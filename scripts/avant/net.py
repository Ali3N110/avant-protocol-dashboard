"""HTTP and JSON-RPC helpers: timeouts, retries with backoff, one rate limit per endpoint. No third-party packages.

Each chain has several keyless RPC endpoints. A request goes to the endpoint that is free first; an endpoint that asks us to
slow down (HTTP 429) is left alone for as long as it says, and the others carry on.
"""
import json
import os
import random
import threading
import time
import urllib.error
import urllib.request

from . import config as K

UA = "Mozilla/5.0 (compatible; data-pipeline/1.0)"
RETRY_STATUS = {403, 408, 425, 429, 500, 502, 503, 504, 520, 521, 522, 524}
GAP = {"routescan": float(os.environ.get("ROUTESCAN_GAP", "0.45")), "blockscout": 0.4, "api": 0.2}      # seconds between requests, shared by all threads
_lock, _next = threading.Lock(), {}


class FetchError(RuntimeError):
    pass


def _reserve(options):
    """options: [(key, gap)]. Take the first free slot among them, wait for it, and return its key."""
    with _lock:
        now = time.time()
        key, gap = min(options, key=lambda o: max(now, _next.get(o[0], 0.0)))
        t = max(now, _next.get(key, 0.0))
        if t - now > 900:
            raise FetchError(f"every endpoint is rate limited for more than 15 minutes ({key})")
        _next[key] = t + gap
    if t > now:
        time.sleep(t - now)
    return key


def _pause(key, seconds):
    with _lock:
        _next[key] = max(_next.get(key, 0.0), time.time() + seconds)


def _retry_after(e, default):
    v = e.headers.get("Retry-After") if e.headers else None
    return int(v) if v and v.isdigit() else default


def _open(url, data, timeout):
    h = {"User-Agent": UA, "Accept": "application/json"}
    if data is not None:
        h["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout) as r:
        return json.loads(r.read().decode())


def http_json(url, body=None, kind="api", tries=7, timeout=60):
    """GET (or POST when body is given) and parse JSON. Retries network errors and retryable statuses."""
    data = json.dumps(body).encode() if body is not None else None
    last = None
    for attempt in range(tries):
        _reserve([(kind, GAP[kind])])
        try:
            return _open(url, data, timeout)
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code not in RETRY_STATUS or (e.code == 403 and attempt > 1):
                break
            if e.code == 429:
                _pause(kind, min(_retry_after(e, 5 * 2 ** attempt), 300))
                continue
        except Exception as e:  # noqa: BLE001 (network, timeout, bad JSON)
            last = f"{type(e).__name__}: {e}"
        if attempt < tries - 1:
            time.sleep(min(1.5 * 2 ** attempt, 30) + random.random())
    raise FetchError(f"{url.split('?')[0]}: {last}")


def rpc(chain, method, params, tries=12, timeout=30, urls=None):
    urls = urls or K.CHAINS[chain]["rpc"]
    last = None
    for attempt in range(tries):
        url = _reserve(urls)
        try:
            j = _open(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(), timeout)
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code} from {url}"
            _pause(url, _retry_after(e, 20) if e.code == 429 else 30 if e.code in (401, 403) else 5)
            continue
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__} from {url}: {e}"
            _pause(url, 1 if len(urls) == 1 else 4)
            continue
        if j.get("result") is not None:
            return j["result"]
        last = f"{str(j.get('error', 'empty result'))[:160]} from {url}"
        if "revert" in last.lower():
            break
        _pause(url, 2)                                         # node behind the head, pruned state or a plan limit: try another one
    raise FetchError(f"{chain} {method}: {last}")


def gql(url, query, variables=None, tries=5):
    j = http_json(url, {"query": query, "variables": variables or {}}, tries=tries)
    if j.get("errors") or not j.get("data"):
        raise FetchError(f"{url}: {json.dumps(j.get('errors'))[:300]}")
    return j["data"]
