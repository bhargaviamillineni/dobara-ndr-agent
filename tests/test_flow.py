import datetime as dt, os, unittest
from app import console, llm
from app.agent import Agent
from app.store import Store
from app.tms import TMSError
from app.understand import IST, understand


class TMS:
    api_key = "k"

    def __init__(self):
        self.writes, self.stopped, self.booked = [], set(), set()

    def ndr(self, awb):
        return {"awb": awb, "reason_code": "CUSTOMER_NOT_REACHABLE", "brand": "B", "courier_remark": "",
                "address": {"city": "Pune"}, "customer": {"name": "A B", "phone": "9000000000", "preferred_language": "en"}}

    def request(self, method, path):
        return {"items": [self.ndr(path.split("=")[1])]}

    def shipment(self, awb, live=True):
        return {"opted_out": awb in self.stopped, "next_attempt": "x" if awb in self.booked else None}

    def ndr_pages(self):
        yield {"items": [self.ndr("P1"), self.ndr("P2"), self.ndr("P3")]}

    def write(self, awb, action, body, key):
        self.writes.append(action)


class Flow(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime(2026, 12, 22, 10, tzinfo=IST)
        self.agent, self.tms = Agent(Store(":memory:"), now=lambda: self.now), TMS()

    def test_nothing_is_written_before_yes(self):
        conv, _ = self.agent.start(self.tms, "A1")
        self.agent.handle(self.tms, conv["id"], "tomorrow evening please")
        self.assertEqual(self.tms.writes, [])
        self.agent.handle(self.tms, conv["id"], "yes")
        self.agent.handle(self.tms, conv["id"], "yes")
        self.assertEqual(self.tms.writes, ["reattempt"])

    def test_one_reminder_then_ops(self):
        conv, _ = self.agent.start(self.tms, "A1")
        for _ in range(3):
            self.now += dt.timedelta(hours=3)
            self.agent.remind()
        saved = self.agent.store.get(conv["id"])
        self.assertEqual(saved["state"], "human")
        self.assertEqual(sum("Reminder" in str(m["detail"]) for m in saved["timeline"]), 1)

    def test_stop_covers_other_shipments_of_the_same_phone(self):
        conv, _ = self.agent.start(self.tms, "A1")
        self.agent.handle(self.tms, conv["id"], "STOP")
        self.assertEqual(self.agent.start(self.tms, "A2")[1], [])

    def test_polling_respects_the_limit_and_skips_known(self):
        self.assertEqual(console.poll_once(self.agent, self.tms, 2), 2)
        self.assertEqual(console.poll_once(self.agent, self.tms, 2), 1)

    def test_unreachable_tms_is_retried_with_the_same_key(self):
        keys, down = [], [True]
        def write(awb, action, body, key):
            keys.append(key)
            if down[0]:
                raise TMSError(0, "no response")
        self.tms.write = write
        for text, final in (("tomorrow evening", "done"), ("STOP", "opted_out")):
            conv, _ = self.agent.start(self.tms, "A" + final)
            keys.clear()
            down[0] = True
            self.agent.handle(self.tms, conv["id"], text)
            if final == "done":
                self.agent.handle(self.tms, conv["id"], "yes")
                self.assertEqual(self.agent.store.get(conv["id"])["state"], "retrying")
            down[0] = False
            self.agent.flush(self.tms, conv["id"])
            saved = self.agent.store.get(conv["id"])
            self.assertEqual((saved["state"], saved["outbox"], len(set(keys))), (final, [], 1))

    def test_yes_variants(self):
        for text in ("ji haan bilkul", "haan ji", "ok"):
            self.assertEqual(understand(text)["intent"], "confirm", text)
        self.assertNotEqual(understand("ok but not tomorrow")["intent"], "confirm")

    def test_after_restart_the_tms_stops_repeat_messages(self):
        self.tms.stopped, self.tms.booked = {"P1"}, {"P2"}
        same = self.tms.ndr
        self.tms.ndr = lambda awb: {**same(awb), "customer": {"name": "A B", "phone": awb, "preferred_language": "en"}}
        self.assertEqual(self.agent.start(self.tms, "P1")[1], [])
        console.poll_once(self.agent, self.tms, 5)
        messaged = {c["awb"] for c in self.agent.store.all() if c["state"] == "waiting"}
        self.assertEqual(messaged, {"P3"})

    def test_does_not_repeat_the_question(self):
        conv, _ = self.agent.start(self.tms, "A1")
        say = lambda text: self.agent.handle(self.tms, conv["id"], text)[0]
        self.assertIn("cannot arrange", say("it was urgent can i pay later"))
        self.assertIn("Reply YES or NO", say("can i pay online"))
        self.assertIn("still need your answer", say("can i pay online"))
        self.assertIn("still need your answer", say("qr works"))
        self.assertIn("nothing has changed", say("no"))
        self.assertEqual(self.tms.writes, [])

    def test_typos_and_partial_answers(self):
        chats = [["any day is fine but contact evening"], ["tomorror evening is ok"], ["evening", "tomorrow"],
                 ["tmrw", "evng"], ["kal", "shaam"]]
        for number, turns in enumerate(chats):
            tms = TMS()
            agent = Agent(Store(":memory:"), now=lambda: self.now)
            conv, _ = agent.start(tms, f"T{number}")
            for text in turns + ["yes"]:
                agent.handle(tms, conv["id"], text)
            self.assertEqual(tms.writes, ["reattempt"], turns)

    def test_free_time_is_not_a_discount_request_and_weekdays(self):
        self.assertNotEqual(understand("i am free after 5")["intent"], "asks_promise")
        self.assertEqual(understand("is delivery free?")["intent"], "asks_promise")
        conv, _ = self.agent.start(self.tms, "A1")
        reply = self.agent.handle(self.tms, conv["id"], "friday morning")[0]  # today in this test is Tuesday 22nd
        self.assertIn("2026-12-25", reply)

    def test_console_needs_password(self):
        self.assertEqual(console.get(self.agent, "/api/ops/conversations", False)[0], 401)

    def test_ai_never_sees_addresses_and_cannot_confirm(self):
        self.assertIsNone(llm.mask("Flat 3, MG Road, 411001"))
        self.assertIsNone(llm.mask("call 98765 43210"))  # long numbers: not sent at all
        self.assertNotIn("987654", llm.mask("call 987 654 3210"))
        self.assertIsNone(llm.validate('{"intent": "confirm"}'))

    def test_dangerous_readings(self):
        self.assertNotEqual(understand("cancel mat karna, kal bhej do")["intent"], "rto")
        self.assertEqual(understand("please stop")["intent"], "opt_out")
