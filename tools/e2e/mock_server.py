"""Local test server: serves the site and a mock form backend at /mock/submit.

The mock mimics Formspree's JSON responses: 200 {"next": ..., "ok": true} on
accept; {"error": ..., "errors": [{field?, code, message}]} on failure (422
validation, 404 FORM_NOT_FOUND, 429 rate limited). ?mode= forces failures:
  500 -> server error, html -> 200 with a non-JSON body, hang -> no reply for 20 s,
  notfound -> Formspree's FORM_NOT_FOUND 404, fielderr -> 422 TYPE_EMAIL on email, nonext -> 200 {"ok": true} without
  "next" (must NOT be treated as success).
Accepted submissions are appended to submissions.jsonl next to this file.
"""
import json, re, sys, time, threading
from email.parser import BytesParser
from email.policy import default
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from functools import partial

HERE = Path(__file__).parent
SITE = Path(sys.argv[1])
LOG = HERE / "submissions.jsonl"
HITS = {}
LIMIT, WINDOW = 5, 60
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
INTERESTS = {"Pilot", "Three-Day Exercise", "Five-Day Exercise", "Enterprise", "Guided Demonstration", "General Inquiry"}
lock = threading.Lock()


def parse_multipart(headers, body):
    msg = BytesParser(policy=default).parsebytes(
        b"Content-Type: " + headers["Content-Type"].encode() + b"\r\n\r\n" + body)
    return {p.get_param("name", header="content-disposition"): p.get_content().strip()
            for p in msg.iter_parts()}


def validate(f):
    errors = {}
    if len(f.get("name", "")) < 2 or len(f.get("name", "")) > 120:
        errors["name"] = "required"
    if not EMAIL.match(f.get("email", "")) or len(f["email"]) > 160:
        errors["email"] = "invalid"
    if f.get("interest") not in INTERESTS:
        errors["interest"] = "invalid"
    if f.get("consent") != "yes":
        errors["consent"] = "required"
    if len(f.get("message", "")) > 3000:
        errors["message"] = "too long"
    return errors


class H(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, obj, ctype="application/json"):
        body = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/mock/submit":
            return self.reply(404, {"error": "Not found"})
        mode = parse_qs(u.query).get("mode", [""])[0]
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if mode == "hang":
            time.sleep(20)
            return self.reply(200, {"next": "/thanks?language=en", "ok": True})
        if mode == "500":
            return self.reply(500, {"error": "Internal error"})
        if mode == "notfound":
            return self.reply(404, {"error": "Form not found", "errors": [{"code": "FORM_NOT_FOUND", "message": "Form not found"}]})
        if mode == "fielderr":
            return self.reply(422, {"error": "Validation errors", "errors": [{"field": "email", "code": "TYPE_EMAIL", "message": "should be an email"}]})
        if mode == "nonext":
            return self.reply(200, {"ok": True})
        if mode == "html":
            return self.reply(200, b"<html>maintenance</html>", "text/html")
        key = parse_qs(u.query).get("client", [self.client_address[0]])[0]
        with lock:
            now = time.time()
            HITS[key] = [t for t in HITS.get(key, []) if now - t < WINDOW] + [now]
            if len(HITS[key]) > LIMIT:
                return self.reply(429, {"error": "Too many requests", "errors": [{"code": "RATE_LIMITED", "message": "Too many requests"}]})
        f = parse_multipart(self.headers, body)
        if f.get("_gotcha"):
            return self.reply(200, {"next": "/thanks?language=en", "ok": True})  # silently dropped, never logged
        errors = validate(f)
        if errors:
            return self.reply(422, {"error": "Validation errors", "errors": [
                {"field": k, "code": "TYPE_EMAIL" if k == "email" else "REQUIRED_FIELD_EMPTY", "message": v} for k, v in errors.items()]})
        with lock, LOG.open("a") as fh:
            fh.write(json.dumps({"received": time.strftime("%Y-%m-%dT%H:%M:%S"), **f}) + "\n")
        self.reply(200, {"next": "/thanks?language=en", "ok": True})


ThreadingHTTPServer(("127.0.0.1", 8765), partial(H, directory=str(SITE))).serve_forever()
