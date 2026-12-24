import datetime as dt, unittest
from app.tms import TMS, TMSError, RateLimiter
from app.understand import understand, resolve_date, IST


class Core(unittest.TestCase):
    def test_lost_response_retries_with_same_key_and_applies_once(self):
        applied, seen = [], []
        def transport(method, url, headers, data):
            key = headers["Idempotency-Key"]
            seen.append(key)
            if key not in applied:
                applied.append(key)
                raise TimeoutError("response lost after write")
            return 200, {}, "{}"
        TMS("k", transport=transport, limiter=RateLimiter(), sleep=lambda s: None).write("A", "reattempt", {}, "key-1")
        self.assertEqual((applied, seen), (["key-1"], ["key-1", "key-1"]))

    def test_client_error_is_not_retried(self):
        calls = []
        def transport(*a):
            calls.append(1)
            return 422, {}, "bad pincode"
        with self.assertRaises(TMSError):
            TMS("k", transport=transport, limiter=RateLimiter()).pincode("000000")
        self.assertEqual(len(calls), 1)

    def test_background_leaves_room_for_live(self):
        now, slept = [0.0], []
        def sleep(s):
            slept.append(s); now[0] += s
        lim = RateLimiter(limit=3, background_limit=2, clock=lambda: now[0], sleep=sleep)
        lim.acquire(live=False); lim.acquire(live=False); lim.acquire(live=True)
        self.assertEqual(slept, [])
        lim.acquire(live=False)
        self.assertEqual(slept, [60])

    def test_saturday_tomorrow_is_sunday(self):
        saturday = dt.datetime(2026, 12, 26, 12, tzinfo=IST)
        self.assertEqual(resolve_date(1, saturday), (None, "sunday"))
        self.assertEqual(resolve_date(2, saturday), ("2026-12-28", None))

    def test_ist_not_utc(self):
        late_utc = dt.datetime(2026, 12, 24, 20, tzinfo=dt.timezone.utc)  # already the 25th in India
        self.assertEqual(resolve_date(0, late_utc)[0], "2026-12-25")

    def test_stop_is_not_always_opt_out(self):
        self.assertEqual(understand("STOP")["intent"], "opt_out")
        self.assertEqual(understand("You people are useless idiots, stop wasting my time")["intent"], "abuse")
