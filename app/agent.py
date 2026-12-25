"""The conversation flow: understand -> propose -> customer confirms -> write to TMS."""
import datetime as dt, hashlib, hmac, json, os, re, threading, uuid

from app import llm
from app.address import parse
from app.messages import SLOTS, detect, say
from app.tms import TMSError
from app.understand import IST, resolve_date, understand

FINISHED = ("done", "closed", "opted_out", "human", "retrying")
MAX_ROUNDS = 10
NO = ("no", "nahi", "nahin", "नहीं", "இல்லை", "no that's wrong")


def mask(text):
    return re.sub(r"(?<!\d)\d{10}(?!\d)", "[phone]", text)


def find_ndr(obj, awb):
    """Find the NDR record whatever the API wraps it in."""
    if isinstance(obj, dict) and obj.get("awb") == awb and "reason_code" in obj:
        return obj
    for child in (obj.values() if isinstance(obj, dict) else obj if isinstance(obj, list) else []):
        if found := find_ndr(child, awb):
            return found


class Agent:
    def __init__(self, store, now=lambda: dt.datetime.now(IST)):
        self.store, self.now = store, now
        self.locks, self.guard = {}, threading.Lock()

    def lock(self, key):
        with self.guard:
            return self.locks.setdefault(key, threading.Lock())

    def log(self, conv, kind, detail):
        conv["timeline"].append({"at": self.now().isoformat(), "type": kind, "detail": detail})

    def send(self, conv, key, **values):
        text = say(key, conv["lang"], **values)
        self.log(conv, "agent", text)
        return text

    def opted_out(self, phone_id):
        return any(c.get("phone_id") == phone_id and c["state"] == "opted_out" for c in self.store.all())

    def start(self, tms, awb, ndr=None):
        owner = hashlib.sha256(tms.api_key.encode()).hexdigest()[:16]
        with self.lock((owner, awb)):
            for conv in self.store.all():
                if (conv["owner"], conv["awb"]) == (owner, awb):
                    if conv["state"] in FINISHED:  # never message a finished or opted-out customer again
                        return conv, []
                    return conv, [m["detail"] for m in conv["timeline"] if m["type"] == "agent"]
            ndr = ndr or find_ndr(tms.request("GET", f"/v1/ndr?awb={awb}"), awb)
            if not ndr:
                raise LookupError(f"no NDR for {awb}")
            # Our memory can be lost on restart, the TMS is not. If this call fails, we do not message.
            shipment = tms.shipment(awb)
            preferred = ndr["customer"].get("preferred_language")
            salt = os.environ.get("PHONE_SALT", "dev-salt").encode()
            phone_id = hmac.new(salt, f"{owner}{ndr['customer'].get('phone', awb)}".encode(), "sha256").hexdigest()
            conv = {"id": uuid.uuid4().hex, "owner": owner, "phone_id": phone_id, "created_at": self.now().isoformat(), "awb": awb, "reason": ndr["reason_code"],
                    "brand": ndr["brand"], "city": ndr["address"]["city"], "lang": preferred or "en",
                    "state": "waiting", "pending": None, "draft": {}, "revision": 0, "reminded": False,
                    "last_at": self.now().isoformat(), "timeline": []}
            self.log(conv, "ndr", f"{ndr['reason_code']}: {ndr['courier_remark']}")
            out = []
            if shipment.get("opted_out") or self.opted_out(phone_id):
                conv["state"] = "opted_out"
                self.log(conv, "handoff", "customer opted out earlier: no message sent")
                self.store.save(conv)
                return conv, out
            for lang in ([preferred] if preferred else ["en", "hi"]):
                conv["lang"] = lang
                text = say("hello", lang, name=ndr["customer"]["name"].split()[0], brand=ndr["brand"], awb=awb)
                text += " " + say(ndr["reason_code"], lang)
                self.log(conv, "agent", text)
                out.append(text)
            conv["lang"] = preferred or "en"
            self.store.save(conv)
            return conv, out

    def handle(self, tms, conv_id, text):
        with self.lock(conv_id):
            conv = self.store.get(conv_id)
            if not conv:
                raise LookupError("unknown conversation")
            self.log(conv, "customer", mask(text))
            conv["last_at"] = self.now().isoformat()
            replies = self.reply(tms, conv, text)
            self.store.save(conv)
            return replies

    def reply(self, tms, conv, text):
        intent = understand(text)
        if intent["intent"] == "unclear" and conv["state"] == "waiting":
            guess = llm.classify(text)
            if guess:
                intent = guess
                self.log(conv, "ai_used", guess["intent"])
        kind = intent["intent"]
        self.log(conv, "understood", intent)
        if conv["state"] == "opted_out":
            return []
        conv["lang"] = detect(text, conv["lang"])
        if kind == "opt_out":  # works at any stage, needs no confirmation
            self.write(tms, conv, "opt-out", {})  # stay silent even if this fails; the timeline shows it
            conv["state"] = "opted_out"
            return [self.send(conv, "opted_out")]
        if conv["state"] == "human":
            return []
        if conv["state"] == "retrying":
            return [self.send(conv, "saving")]
        if conv["state"] in ("done", "closed"):
            return [self.send(conv, "handoff")]
        if kind == "confirm" and conv["pending"]:
            action, body = conv["pending"]
            if self.write(tms, conv, action, body):
                conv["state"], conv["pending"] = "done", None
                conv["outcome"], conv["resolved_at"] = action, self.now().isoformat()
                return [self.send(conv, "done")]
            if conv.get("outbox"):  # TMS unreachable: keep trying, do not claim success
                conv["state"], conv["pending"] = "retrying", None
                return [self.send(conv, "saving")]
            conv["state"] = "human"  # TMS refused it: a person has to look
            return [self.send(conv, "handoff")]
        if text.lower().strip(" .!।") in NO:
            conv["pending"], conv["draft"] = None, {}
            return [self.send(conv, "options")]
        if kind == "needs_person":  # outside what the agent may do: a real handoff, not a brush-off
            conv["state"], conv["pending"] = "human", None
            return [self.send(conv, "handoff")]
        if kind in ("who", "why", "greeting"):
            conv["pending"] = None
            if kind == "who":
                return [self.send(conv, "who", brand=conv["brand"], awb=conv["awb"])]
            return [self.send(conv, conv["reason"] if kind == "why" else "options")]
        if kind == "pay_later":
            conv["pending"] = None
            return [self.send(conv, "pay_later")]
        if kind == "abuse":
            conv["state"], conv["pending"] = "closed", None
            return [self.send(conv, "close")]
        if kind == "asks_promise":
            conv["pending"] = None
            return [self.send(conv, "no_promise")]
        if kind == "address" or (conv["draft"].get("line1") and re.fullmatch(r"\D*\d{5,6}\D*", text)):
            return [self.address(tms, conv, text, intent.get("pincode"))]
        if kind == "reattempt":
            return [self.reattempt(conv, intent)]
        if kind in ("prepaid", "rto"):
            body = {"mode": "prepaid"} if kind == "prepaid" else {"reason": "customer confirmed return"}
            proposal = ["payment-mode" if kind == "prepaid" else "rto", body]
            if conv["pending"] == proposal:  # already asked: do not repeat the same question
                return [self.send(conv, "ask_yes_no")]
            conv["pending"] = proposal
            return [self.send(conv, f"confirm_{kind}")]
        return [self.send(conv, "ask_yes_no" if conv["pending"] else "redirect")]

    def reattempt(self, conv, intent):
        conv["pending"] = None
        draft = conv["draft"]
        for field in ("day_offset", "slot"):
            if intent[field] is not None:
                draft[field] = intent[field]
        if intent.get("any_day") and intent["day_offset"] is None:  # propose the next delivery day
            draft["day_offset"] = 1 if resolve_date(1, self.now())[0] else 2
        if "weekday" in intent:
            offset = (intent["weekday"] - self.now().astimezone(IST).weekday()) % 7
            if intent["weekday"] == 6:
                return self.send(conv, "sunday")
            if offset > 3:
                return self.send(conv, "bad_date")
            draft["day_offset"] = offset
        if "day_offset" not in draft and "slot" not in draft:
            return self.send(conv, "ask_slot")
        if "day_offset" not in draft:
            return self.send(conv, "ask_day", slot=SLOTS[conv["lang"]][draft["slot"]])
        if "slot" not in draft:
            return self.send(conv, "ask_time")
        date, problem = resolve_date(draft["day_offset"], self.now())
        if problem:
            del draft["day_offset"]
            return self.send(conv, "sunday" if problem == "sunday" else "bad_date")
        conv["pending"] = ["reattempt", {"date": date, "slot": draft["slot"], "note": "confirmed on chat"}]
        return self.send(conv, "confirm_reattempt", date=date, slot=SLOTS[conv["lang"]][draft["slot"]])

    def address(self, tms, conv, text, pin):
        conv["pending"] = None
        draft = conv["draft"]
        line1, landmark = parse(text)
        if re.search(r"\d", line1) and (landmark or "," in line1):  # a full address, not just a correction
            draft["line1"], draft["landmark"] = line1, landmark or ""
        if not draft.get("line1"):
            return self.send(conv, "ADDRESS_ISSUE")
        if not pin or not self.serviceable(tms, pin):
            return self.send(conv, "bad_pin")
        body = {"line1": draft["line1"], "landmark": draft["landmark"], "city": conv["city"], "pincode": pin}
        conv["pending"] = ["address", body]
        return self.send(conv, "confirm_address", address=", ".join(v for v in body.values() if v))

    def serviceable(self, tms, pin):
        try:
            return tms.pincode(pin).get("serviceable", True) is not False
        except TMSError as e:
            if 400 <= e.status < 500 and e.status != 429:
                return False
            return True  # TMS is down: let the address write be the final check

    def write(self, tms, conv, action, body):
        raw = json.dumps([conv["id"], conv["revision"], action, body], sort_keys=True)
        key = hashlib.sha256(raw.encode()).hexdigest()
        self.log(conv, "write_started", {"action": action, "body": body, "key": key})
        self.store.save(conv)  # saved BEFORE calling, so the same key is reused after a crash
        status = self.attempt(tms, conv, action, body, key)
        if status is not None and (status == 0 or status == 429 or status >= 500):
            # The write may or may not have happened. Sending it again with the same key is safe.
            conv.setdefault("outbox", []).append([action, body, key, 0])
        return status is None

    def attempt(self, tms, conv, action, body, key):
        """Returns None on success, otherwise the HTTP status (0 = no response)."""
        try:
            tms.write(conv["awb"], action, body, key)
        except TMSError as e:
            self.log(conv, "write_failed", {"action": action, "status": e.status})
            return e.status
        conv["revision"] += 1
        self.log(conv, "write_ok", {"action": action})
        return None

    def flush(self, tms, conv_id):
        """Retry the writes that are still waiting for the TMS."""
        with self.lock(conv_id):
            conv = self.store.get(conv_id)
            waiting = []
            for action, body, key, rounds in conv.get("outbox", []):
                status = self.attempt(tms, conv, action, body, key)
                if status is None:
                    if action != "opt-out" and conv["state"] == "retrying":
                        conv["state"], conv["outcome"] = "done", action
                        conv["resolved_at"] = self.now().isoformat()
                        self.send(conv, "done")
                elif (status == 0 or status == 429 or status >= 500) and rounds + 1 < MAX_ROUNDS:
                    waiting.append([action, body, key, rounds + 1])
                else:
                    self.log(conv, "handoff", f"{action} could not be saved: ops must check")
                    if conv["state"] == "retrying":
                        conv["state"] = "human"
            conv["outbox"] = waiting
            self.store.save(conv)

    def human(self, conv_id, text=""):
        """Ops takes over; the agent stays silent from now on."""
        with self.lock(conv_id):
            conv = self.store.get(conv_id)
            if not conv or conv["state"] == "opted_out":
                raise LookupError("cannot message this conversation")
            conv["state"], conv["pending"] = "human", None
            self.log(conv, "handoff", "taken over by ops")
            if text:
                self.log(conv, "agent", text)
            self.store.save(conv)

    def remind(self, wait=dt.timedelta(hours=2)):
        """One reminder, then hand to ops. Returns how many conversations changed."""
        changed = 0
        for old in self.store.all():
            with self.lock(old["id"]):
                conv = self.store.get(old["id"])
                if conv["state"] != "waiting" or self.now() - dt.datetime.fromisoformat(conv["last_at"]) < wait:
                    continue
                if conv["reminded"]:
                    conv["state"] = "human"
                    self.log(conv, "handoff", "no reply")
                else:
                    conv["reminded"] = True
                    self.send(conv, "reminder")
                conv["last_at"] = self.now().isoformat()
                self.store.save(conv)
                changed += 1
        return changed
