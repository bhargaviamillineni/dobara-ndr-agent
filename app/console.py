"""API behind the ops console and the customer chat page, plus the TMS poller."""
import datetime as dt, hashlib, os, re, time

from app.tms import TMS, TMSError


def env_tms():
    key = os.environ.get("TMS_API_KEY")
    return TMS(key) if key else None


def tms_for(conv, keys):
    """The key must belong to the same tenant as the conversation, or we could write to the wrong data."""
    for key in (keys.get(conv["id"]), os.environ.get("TMS_API_KEY")):
        if key and hashlib.sha256(key.encode()).hexdigest()[:16] == conv["owner"]:
            return TMS(key)
    raise LookupError("TMS key for this conversation is not available")


def flush_all(agent, keys):
    for conv in agent.store.all():
        if conv.get("outbox"):
            try:
                agent.flush(tms_for(conv, keys), conv["id"])
            except LookupError:
                pass  # no key for that tenant after a restart


def messages(conv):
    return [{"from": m["type"], "text": m["detail"]} for m in conv["timeline"] if m["type"] in ("agent", "customer")]


def metrics(convs):
    contacted = [c for c in convs if any(m["type"] == "agent" for m in c["timeline"])]
    resolved = [c for c in contacted if c["state"] == "done"]
    rescued = [c for c in resolved if c.get("outcome") != "rto"]
    seconds = sorted((dt.datetime.fromisoformat(c["resolved_at"]) - dt.datetime.fromisoformat(c["created_at"])).total_seconds()
                     for c in resolved)
    return {"contacted": len(contacted), "resolved": len(resolved),
            "rescued_pct": round(100 * len(rescued) / len(contacted), 1) if contacted else 0,
            "median_minutes": round(seconds[len(seconds) // 2] / 60, 1) if seconds else None,
            "ai_calls": sum(m["type"] == "ai_used" for c in convs for m in c["timeline"])}


def get(agent, path, is_ops):
    if m := re.fullmatch(r"/api/chat/([0-9a-f]{32})", path):
        conv = agent.store.get(m[1])
        if not conv:
            raise LookupError("unknown conversation")
        return 200, {"messages": messages(conv)}
    if not is_ops:
        return 401, {"error": "password required"}
    if path == "/api/ops/conversations":
        convs = sorted(agent.store.all(), key=lambda c: c["last_at"], reverse=True)
        rows = [{k: c[k] for k in ("id", "awb", "brand", "reason", "lang", "state", "last_at")} for c in convs]
        return 200, {"conversations": rows, "metrics": metrics(convs)}
    if m := re.fullmatch(r"/api/ops/conversations/([0-9a-f]{32})", path):
        conv = agent.store.get(m[1])
        if not conv:
            raise LookupError("unknown conversation")
        return 200, {"state": conv["state"], "awb": conv["awb"], "timeline": conv["timeline"]}
    raise LookupError("not found")


def post(agent, keys, path, body, is_ops):
    text = body.get("text", "")
    if not isinstance(text, str) or len(text) > 1000:
        return 400, {"error": "bad text"}
    if m := re.fullmatch(r"/api/chat/([0-9a-f]{32})", path):
        conv = agent.store.get(m[1])
        if not conv:
            raise LookupError("unknown conversation")
        agent.handle(tms_for(conv, keys), m[1], text)
        return 200, {"ok": True}
    if not is_ops:
        return 401, {"error": "password required"}
    if m := re.fullmatch(r"/api/ops/conversations/([0-9a-f]{32})/takeover", path):
        agent.human(m[1], text)
        return 200, {"ok": True}
    if path == "/api/ops/start":
        tms, awb = env_tms(), str(body.get("awb", ""))
        if not tms or not re.fullmatch(r"[A-Za-z0-9_-]+", awb):
            return 400, {"error": "set TMS_API_KEY and give a valid AWB"}
        conv, _ = agent.start(tms, awb)
        return 200, {"id": conv["id"]}
    raise LookupError("not found")


def poll_once(agent, tms, limit):
    """Start chats for open NDRs, at most `limit` new ones per round."""
    known = {c["awb"] for c in agent.store.all()}
    started = 0
    for page in tms.ndr_pages():
        rows = next((v for v in page.values() if isinstance(v, list)), [])
        for ndr in rows:
            if started >= limit:
                return started
            if ndr["awb"] not in known:
                if tms.shipment(ndr["awb"], live=False).get("next_attempt"):
                    known.add(ndr["awb"])  # already booked, for example before a restart
                    continue
                agent.start(tms, ndr["awb"], ndr)
                started += 1
    return started


def poll(agent):
    limit = int(os.environ.get("POLL_LIMIT", "0"))  # 0 = polling off
    while limit and env_tms():
        try:
            poll_once(agent, env_tms(), limit)
        except (TMSError, LookupError, KeyError) as e:
            print("poll error:", type(e).__name__)
        time.sleep(300)
