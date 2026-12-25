"""HTTP server: python -m app.server   (set ENABLE_EVAL=1 to turn on the test endpoints)"""
import json, os, re, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.agent import Agent
from app.store import Store
from app.tms import TMS, TMSError

agent = Agent(Store(os.environ.get("DB_PATH", "dobara.db")))
keys = {}  # conversation id -> TMS key, kept in memory only


def route(path, body):
    if os.environ.get("ENABLE_EVAL") != "1":
        return 404, {"error": "not found"}
    if path == "/api/eval/conversations":
        awb, key = body.get("awb"), body.get("tms_api_key")
        if not (isinstance(awb, str) and re.fullmatch(r"[A-Za-z0-9_-]+", awb) and isinstance(key, str) and key):
            return 400, {"error": "awb and tms_api_key are required"}
        conv, out = agent.start(TMS(key), awb)
        keys[conv["id"]] = key
        return 200, {"conversation_id": conv["id"], "messages": [{"text": t} for t in out]}
    if m := re.fullmatch(r"/api/eval/conversations/([0-9a-f]+)/messages", path):
        key = keys.get(m[1]) or os.environ.get("TMS_API_KEY")
        if not key or not isinstance(body.get("text"), str):
            return 400, {"error": "text and a known conversation are required"}
        return 200, {"messages": [{"text": t} for t in agent.handle(TMS(key), m[1], body["text"])]}
    return 404, {"error": "not found"}


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.respond(200, {"ok": True})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= 10_000:
                return self.respond(413, {"error": "too large"})
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
            self.respond(*route(self.path, body))
        except ValueError:
            self.respond(400, {"error": "bad request"})
        except LookupError as e:
            self.respond(404, {"error": str(e)})
        except TMSError as e:
            self.respond(502, {"error": f"TMS error {e.status}"})


def reminders():
    while True:
        time.sleep(60)
        agent.remind()


if __name__ == "__main__":
    threading.Thread(target=reminders, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", 8000))), Handler).serve_forever()
