import json, os, threading, unittest, urllib.request
from http.server import ThreadingHTTPServer

os.environ["DB_PATH"] = ":memory:"
from app import server


class Server(unittest.TestCase):
    def call(self, path, body):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", json.dumps(body).encode())
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_endpoints_are_off_by_default_and_validate_input(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.port = httpd.server_port
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        os.environ.pop("ENABLE_EVAL", None)
        self.assertEqual(self.call("/api/eval/conversations", {}), 404)
        os.environ["ENABLE_EVAL"] = "1"
        self.assertEqual(self.call("/api/eval/conversations", {"awb": "../x", "tms_api_key": "k"}), 400)
        httpd.shutdown()
        httpd.server_close()
