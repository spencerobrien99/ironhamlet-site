"""post_deploy_smoke against local servers: the candidate build passes; the current production
build (origin/main) fails on the known gaps. Loopback only; no network."""
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import post_deploy_smoke as S  # noqa: E402


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve_commit(commit):
    d = Path(tempfile.mkdtemp())
    data = subprocess.run(["git", "archive", commit], cwd=S.ROOT, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(d)], input=data, check=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(d)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, d


class PostDeploySmoke(unittest.TestCase):
    def run_for(self, commit):
        httpd, d = serve_commit(commit)
        try:
            return {n: ok for n, ok, _ in S.run(f"http://127.0.0.1:{httpd.server_address[1]}", commit)}
        finally:
            httpd.shutdown(); shutil.rmtree(d, ignore_errors=True)

    def test_candidate_passes(self):
        rows = self.run_for("HEAD")
        self.assertTrue(all(rows.values()), [k for k, v in rows.items() if not v])

    def test_current_production_build_fails_known_gaps(self):
        if subprocess.run(["git", "rev-parse", "--verify", "-q", "origin/main"], cwd=S.ROOT).returncode:
            self.skipTest("origin/main not available")
        rows = self.run_for("origin/main")
        self.assertFalse(rows["contact form posts to the expected Formspree endpoint"])
        self.assertFalse(rows["no scope overclaims on live pages"])
        self.assertTrue(rows[f"deployed files byte-identical to origin/main"])


if __name__ == "__main__":
    unittest.main()
