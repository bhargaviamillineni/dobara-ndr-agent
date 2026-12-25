"""HTTP server: python -m app.server   (set ENABLE_EVAL=1 to turn on the test endpoints)"""
import hmac, json, os, re, threading, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app import console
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
        path = self.path.split("?")[0]
        if path in ("/", "/chat"):
            page = (Path(__file__).parent / ("console.html" if path == "/" else "chat.html")).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            return self.wfile.write(page)
        if path == "/health":
            return self.respond(200, {"ok": True})
        try:
            self.respond(*console.get(agent, path, self.allowed()))
        except LookupError as e:
            self.respond(404, {"error": str(e)})

    def allowed(self):
        password = os.environ.get("CONSOLE_PASSWORD", "")
        given = self.headers.get("X-Console-Password", "")
        return bool(password) and hmac.compare_digest(password.encode(), given.encode())

    def log_message(self, *args):
        pass  # request paths contain conversation ids: keep them out of logs

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= 10_000:
                return self.respond(413, {"error": "too large"})
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
            if self.path.startswith("/api/eval/"):
                self.respond(*route(self.path, body))
            else:
                self.respond(*console.post(agent, keys, self.path, body, self.allowed()))
        except ValueError:
            self.respond(400, {"error": "bad request"})
        except LookupError as e:
            self.respond(404, {"error": str(e)})
        except TMSError as e:
            self.respond(502, {"error": f"TMS error {e.status}"})


def reminders():
    while True:
        time.sleep(60)
        try:
            agent.remind()
            console.flush_all(agent, keys)
        except Exception as e:  # one bad record must not stop reminders for everyone
            print("reminder error:", type(e).__name__)


if __name__ == "__main__":
    threading.Thread(target=reminders, daemon=True).start()
    threading.Thread(target=console.poll, args=(agent,), daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", 8000))), Handler).serve_forever()
