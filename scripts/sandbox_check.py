"""Run on your own computer: python -m scripts.sandbox_check
Creates a throwaway sandbox tenant, plays one chat end to end and prints what happened. No keys or personal data are printed."""
import json, urllib.request
from app.agent import Agent
from app.store import Store
from app.tms import BASE, TMS
from app.understand import resolve_date


def keys_of(obj):
    if isinstance(obj, dict):
        return {k: keys_of(v) for k, v in obj.items()}
    return [keys_of(obj[0])] if isinstance(obj, list) and obj else type(obj).__name__


req = urllib.request.Request(BASE + "/v1/sandbox/tenants", json.dumps({"name": "dobara-check"}).encode(),
                             {"Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=20) as r:
    tenant = json.load(r)
print("tenant response:", keys_of(tenant))
tms = TMS(tenant.get("api_key") or tenant.get("key") or tenant["apiKey"])
page = next(tms.ndr_pages())
print("ndr list:", keys_of(page))
rows = next(v for v in page.values() if isinstance(v, list))
awb = next(n["awb"] for n in rows if n["reason_code"] == "CUSTOMER_NOT_REACHABLE")
agent = Agent(Store(":memory:"))
conv, _ = agent.start(tms, awb)
# Pick a day that is not Sunday: the TMS does not deliver then.
day = "tomorrow" if resolve_date(1)[0] else "day after tomorrow"
for text in [f"Please deliver {day} evening", "Yes, correct"]:
    print("customer:", text)
    print("agent:", agent.handle(tms, conv["id"], text))
print("shipment:", keys_of(tms.shipment(awb)))
writes = [m for m in agent.store.get(conv["id"])["timeline"] if m["type"].startswith("write_")]
print("result:", writes[-1]["type"] if writes else "no write was attempted: send me the lines above")
if writes and writes[-1]["type"] == "write_failed":
    print("failure:", writes[-1]["detail"])
