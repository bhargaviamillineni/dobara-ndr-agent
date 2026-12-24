"""TMS client: per-key rate limit, retries with backoff, pagination, idempotent writes. Stdlib only."""
import json, random, threading, time, urllib.error, urllib.request
from collections import deque

BASE = "https://d2fx6o52qv8n2b.cloudfront.net"


class RateLimiter:
    """Sliding 60 s window. Background polling may not use the slots kept for live chats."""

    def __init__(self, limit=28, background_limit=18, clock=time.monotonic, sleep=time.sleep):
        self.limit, self.background_limit = limit, background_limit
        self.clock, self.sleep = clock, sleep
        self.sent = deque()
        self.lock = threading.Lock()

    def acquire(self, live=True):
        cap = self.limit if live else self.background_limit
        while True:
            with self.lock:
                now = self.clock()
                while self.sent and now - self.sent[0] >= 60:
                    self.sent.popleft()
                if len(self.sent) < cap:
                    self.sent.append(now)
                    return
                wait = 60 - (now - self.sent[len(self.sent) - cap])
            self.sleep(wait)


class TMSError(Exception):
    def __init__(self, status, body):
        super().__init__(f"TMS {status}: {body}")
        self.status, self.body = status, body


def http_transport(method, url, headers, data):
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, dict(r.headers), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


_limiters, _limiters_lock = {}, threading.Lock()


def limiter_for(api_key):
    """One limiter per TMS key, shared by every client using that key in this process."""
    with _limiters_lock:
        return _limiters.setdefault(api_key, RateLimiter())


class TMS:
    def __init__(self, api_key, base=BASE, transport=http_transport, limiter=None,
                 sleep=time.sleep, max_tries=6):
        self.api_key, self.base, self.transport = api_key, base, transport
        self.limiter = limiter or limiter_for(api_key)
        self.sleep, self.max_tries = sleep, max_tries

    def request(self, method, path, body=None, idempotency_key=None, live=True):
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        data = json.dumps(body).encode() if body is not None else None
        last = (0, "no response")
        for attempt in range(self.max_tries):
            self.limiter.acquire(live)
            wait = min(8, 0.5 * 2 ** attempt) + random.random() * 0.3
            try:
                status, resp_headers, text = self.transport(method, self.base + path, headers, data)
            except OSError as e:  # timeout or dropped connection: the write may have succeeded
                last = (0, str(e))
            else:
                if status < 300:
                    return json.loads(text) if text else {}
                last = (status, text)
                if status == 429:
                    wait = float(resp_headers.get("Retry-After", wait))
                elif status < 500:
                    raise TMSError(status, text)  # our mistake: retrying will not help
            if attempt < self.max_tries - 1:
                self.sleep(wait)
        raise TMSError(*last)

    def write(self, awb, action, body, idempotency_key, live=True):
        """action: reattempt | address | payment-mode | rto | opt-out.
        The caller saves the key BEFORE calling and reuses it on every retry, even after a restart."""
        if not idempotency_key:
            raise ValueError("every write needs an idempotency key")
        return self.request("POST", f"/v1/shipments/{awb}/{action}", body, idempotency_key, live)

    def shipment(self, awb, live=True):
        return self.request("GET", f"/v1/shipments/{awb}", live=live)

    def pincode(self, pin):
        return self.request("GET", f"/v1/pincodes/{pin}")

    def ndr_pages(self, status="open"):
        page = 1
        while page:
            res = self.request("GET", f"/v1/ndr?status={status}&page={page}&per_page=50", live=False)
            yield res
            page = res.get("next_page")
