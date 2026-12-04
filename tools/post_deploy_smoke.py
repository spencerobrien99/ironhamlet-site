#!/usr/bin/env python3
"""Read-only post-deploy smoke test for ironhamlet.com (GET requests only; never submits the form).

    python3 tools/post_deploy_smoke.py [--base https://ironhamlet.com] [--compare-commit HEAD]

Checks, on the DEPLOYED pages: every page returns 200; the contact form posts to the expected
Formspree endpoint with required fields, consent and honeypot; no scope overclaim (same rules as
check_site.py); and, with --compare-commit, that each deployed file is byte-identical to that
commit (proves the approved build is what is live). Exit 1 on any failure.
"""
import argparse
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_site as C  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "https://formspree.io/f/mrpqaqvn"
PAGES = {"/": "index.html", "/assets/js/site.js": "assets/js/site.js", "/assets/css/site.css": "assets/css/site.css",
         **{f"/{d}/": f"{d}/index.html" for d in ("platform", "environments", "technology", "individual", "enterprise",
                                                   "pricing", "login", "support", "contact", "privacy", "terms",
                                                   "pilot", "knowledge")},
         **{f"/knowledge/{f.parent.name}/": f"knowledge/{f.parent.name}/index.html"
            for f in sorted((ROOT / "knowledge").glob("*/index.html"))},
         "/robots.txt": "robots.txt", "/sitemap.xml": "sitemap.xml", "/llms.txt": "llms.txt"}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ironhamlet-post-deploy-smoke"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, r.read()


def run(base, compare_commit=None):
    rows = []

    def add(name, ok, detail=""):
        rows.append((name, ok, detail))
    got = {}
    for path, f in PAGES.items():
        try:
            st, body = fetch(base.rstrip("/") + path)
        except Exception as e:
            st, body = 0, b""
            add(f"GET {path}", False, repr(e)); continue
        got[path] = body
        add(f"GET {path}", st == 200, f"HTTP {st}")
    contact = got.get("/contact/", b"").decode("utf-8", "replace")
    m = re.search(r'data-endpoint="([^"]*)"', contact)
    add("contact form posts to the expected Formspree endpoint", bool(m) and m.group(1) == ENDPOINT,
        f"data-endpoint={m.group(1)!r}" if m else "no data-endpoint")
    for pattern, label in C.LEAD_FORM_REQUIRED:
        add(f"lead form: {label}", re.search(pattern, contact) is not None)
    claims = []
    for path in [p for p in PAGES if p.endswith("/")]:
        txt = got.get(path, b"").decode("utf-8", "replace")
        body = C.visible_text(txt) + " " + " ".join(re.findall(r'content="([^"]*)"', txt))
        claims += [f"{path}: {mm.group(0)!r}" for pat, _ in C.OVERCLAIMS for mm in re.finditer(pat, body)]
    add("no scope overclaims on live pages", not claims, claims[:6])
    if compare_commit:
        diff = []
        for path, f in PAGES.items():
            want = subprocess.run(["git", "show", f"{compare_commit}:{f}"], cwd=ROOT, capture_output=True).stdout
            if got.get(path) is not None and got[path] != want:
                diff.append(f)
        add(f"deployed files byte-identical to {compare_commit}", not diff, diff)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="https://ironhamlet.com")
    ap.add_argument("--compare-commit")
    a = ap.parse_args()
    rows = run(a.base, a.compare_commit)
    for name, ok, detail in rows:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  -- {detail}" if detail else ""))
    return 0 if all(ok for _, ok, _ in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
