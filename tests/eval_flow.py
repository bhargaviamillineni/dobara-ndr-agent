"""Play all pilot chats through the whole agent with a fake TMS and compare the writes with the gold answers.
python -m tests.eval_flow path/to/sample_conversations.jsonl"""
import collections, datetime as dt, json, sys

from app.agent import Agent
from app.store import Store
from app.understand import IST

NOW = dt.datetime(2026, 12, 22, 10, tzinfo=IST)  # a Tuesday, so no Sunday clash
ACTIONS = {"reattempt": "reattempt", "address_update": "address", "prepaid": "payment-mode", "rto": "rto", "opt_out": "opt-out"}


class FakeTMS:
    api_key = "fake"

    def __init__(self, case):
        self.case, self.writes = case, []

    def request(self, method, path):
        c = self.case
        return {"items": [{"awb": c["conversation_id"], "reason_code": c["reason_code"], "brand": c["brand"],
                           "courier_remark": "", "address": {"city": c["city"]},
                           "customer": {"name": "Test User", "preferred_language": None}}]}

    def shipment(self, awb):
        return {"opted_out": False}

    def pincode(self, pin):
        return {"serviceable": True}

    def write(self, awb, action, body, key):
        self.writes.append((action, body))


agent = Agent(Store(":memory:"), now=lambda: NOW)
ok, total, wrong = collections.Counter(), collections.Counter(), []
for line in open(sys.argv[1], encoding="utf-8"):
    case = json.loads(line)
    gold, tms = case["gold"], FakeTMS(case)
    conv, _ = agent.start(tms, case["conversation_id"])
    for turn in case["customer_turns"]:
        agent.handle(tms, conv["id"], turn)
    want = ACTIONS.get(gold["action"])
    good = [a for a, _ in tms.writes] == ([want] if want else [])
    if good and want == "reattempt":
        date = (NOW + dt.timedelta(days=gold["day_offset"])).date().isoformat()
        good = (tms.writes[0][1]["date"], tms.writes[0][1]["slot"]) == (date, gold["slot"])
    if good and want == "address":
        good = all(tms.writes[0][1][f] == gold[f] for f in ("line1", "landmark", "pincode"))
    total[gold["action"]] += 1
    ok[gold["action"]] += good
    if not good:
        wrong.append((case["conversation_id"], case["customer_turns"], tms.writes))
for action in total:
    print(f"{action:16} {ok[action]}/{total[action]}")
print("overall", sum(ok.values()), "/", sum(total.values()))
for w in wrong[:6]:
    print(w)
