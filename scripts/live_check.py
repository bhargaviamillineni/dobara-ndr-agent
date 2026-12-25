"""Tests the five actions on the live app through its test endpoints. python live_check.py"""
import datetime as dt, json, time, urllib.error, urllib.request, uuid

APP = "https://dobara-ndr-agent.onrender.com"
TMS = "https://d2fx6o52qv8n2b.cloudfront.net"
PINS = {"Mumbai": "400021", "Pune": "411021", "Delhi": "110016", "Lucknow": "226010", "Bengaluru": "560038",
        "Chennai": "600020", "Hyderabad": "500032", "Coimbatore": "641012", "Patna": "800012"}


def call(url, body=None, key=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=150) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if (e.code != 429 and e.code < 500) or attempt == 5:
                raise
            time.sleep(int(e.headers.get("Retry-After") or 3))
        except OSError:
            if attempt == 5 or (url.startswith(APP) and body is not None):
                raise
            time.sleep(3)


def main():
    t = call(TMS + "/v1/sandbox/tenants", {"name": "live-check-" + uuid.uuid4().hex[:6]})
    key = t.get("api_key") or t.get("key") or t.get("apiKey")
    rows = call(TMS + "/v1/ndr?status=open&page=1&per_page=50", key=key)["data"]
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).date()
    day = "tomorrow" if (today + dt.timedelta(days=1)).weekday() != 6 else "day after tomorrow"
    used, results = set(), []
    cases = [("reattempt", "CUSTOMER_NOT_REACHABLE"), ("address", "ADDRESS_ISSUE"), ("prepaid", "COD_NOT_READY"),
             ("return", "CUSTOMER_REFUSED"), ("stop", "CUSTOMER_NOT_REACHABLE")]
    for name, reason in cases:
        try:
            ndr = next(n for n in rows if n["reason_code"] == reason and n["awb"] not in used)
            used.add(ndr["awb"])
            pin = PINS.get(ndr["address"]["city"], "400021")
            turns = {"reattempt": [f"Please deliver {day} evening", "Yes, correct"],
                     "address": [f"The address is wrong. It is Flat 302, Shanti Apartments, Sector 21, near SBI ATM, pincode {pin}", "Yes, correct"],
                     "prepaid": ["I did not have cash. Can I pay online instead?", "Yes, correct"],
                     "return": ["I don't want it anymore, return it", "Yes, correct"],
                     "stop": ["STOP"]}[name]
            shipment = f"{TMS}/v1/shipments/{ndr['awb']}"
            before = len(call(shipment, key=key)["timeline"])
            conv = call(APP + "/api/eval/conversations", {"awb": ndr["awb"], "tms_api_key": key})
            replies = []
            for text in turns:
                out = call(f"{APP}/api/eval/conversations/{conv['conversation_id']}/messages", {"text": text})
                replies += [m["text"] for m in out["messages"]]
            after = call(shipment, key=key)
            new = [e["event"] for e in after["timeline"][before:]]
            results.append((name, "PASS" if new else "FAIL", new, replies[-1:] if not new else ""))
        except Exception as e:
            detail = e.read().decode()[:200] if isinstance(e, urllib.error.HTTPError) else str(e)[:200]
            results.append((name, "ERROR", type(e).__name__, detail))
        print(*results[-1])
    print(sum(r[1] == "PASS" for r in results), "of", len(results), "passed")


if __name__ == "__main__":
    main()
