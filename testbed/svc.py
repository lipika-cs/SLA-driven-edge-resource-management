"""One microservice of the testbed chain. Each request burns WORK_MS of CPU time in this
thread, then calls the next service (if any) and returns. Stdlib only."""
import os, time, http.client
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
WORK = float(os.environ.get("WORK_MS", "3")) / 1000
NEXT = os.environ.get("NEXT", "")            # e.g. MID -> reads MID_SERVICE_HOST/PORT
HOST = os.environ.get(f"{NEXT}_SERVICE_HOST") if NEXT else None
PORT = int(os.environ.get(f"{NEXT}_SERVICE_PORT", "80")) if NEXT else None

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_GET(self):
        t = time.thread_time() + WORK
        x = 0
        while time.thread_time() < t:
            x += 1
        code = 200
        if HOST:
            try:
                c = http.client.HTTPConnection(HOST, PORT, timeout=10); c.request("GET", "/"); r = c.getresponse(); r.read(); c.close()
                code = r.status
            except Exception:
                code = 502
        body = b"ok"
        self.send_response(code); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

ThreadingHTTPServer.daemon_threads = True
ThreadingHTTPServer(("0.0.0.0", 8080), H).serve_forever()
