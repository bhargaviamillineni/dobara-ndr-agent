"""Score the rules layer on the pilot pack: python -m tests.eval_samples path/to/sample_conversations.jsonl"""
import collections, json, sys
from app.understand import understand

MAP = {"address": "address_update", "abuse": "close_politely", "asks_promise": "no_promise", "unclear": "redirect"}

ok, total, wrong = collections.Counter(), collections.Counter(), []
for line in open(sys.argv[1], encoding="utf-8"):
    c = json.loads(line)
    gold, turns = c["gold"], c["customer_turns"]
    if not turns:
        continue  # no_reply is timer behaviour, not message understanding
    first = understand(turns[0])
    action = MAP.get(first["intent"], first["intent"])
    good = action == gold["action"]
    if good and action == "reattempt":
        good = (first["day_offset"], first["slot"]) == (gold["day_offset"], gold["slot"])
    if good and action == "address_update":
        pins = [p["pincode"] for p in map(understand, turns) if p.get("pincode")]
        good = bool(pins) and pins[-1] == gold["pincode"]
    total[gold["action"]] += 1
    ok[gold["action"]] += good
    if not good:
        wrong.append((c["conversation_id"], gold["action"], first, turns[0]))
for a in total:
    print(f"{a:16} {ok[a]}/{total[a]}")
print("overall", sum(ok.values()), "/", sum(total.values()))
for w in wrong[:10]:
    print(w)
