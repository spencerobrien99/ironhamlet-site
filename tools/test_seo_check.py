"""Unit tests for tools/seo_check.py: a deliberately broken fixture site, plus the real site."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import seo_check as S  # noqa: E402

_SAVED = None


def setUpModule():
    """A stand-in internal name, so the leak rules are tested without listing real internal names publicly."""
    global _SAVED
    _SAVED = S.PRIVATE_LEAKS
    S.PRIVATE_LEAKS = S.PRIVATE_LEAKS + [(r"\bEXAMPLENAME\b", "internal name"), (r"(?i)\bexampletech\b", "technology stack")]


def tearDownModule():
    S.PRIVATE_LEAKS = _SAVED

WF = "      run: |\n        cp -r index.html 404.html robots.txt sitemap.xml a b _site/\n"
GOOD = """<!doctype html><html lang="en-US"><head><title>{t}</title>
<meta name="description" content="{d}"><link rel="canonical" href="https://ironhamlet.com/{p}">
<meta property="og:title" content="x"><meta property="og:description" content="x">
<meta property="og:url" content="x"><meta property="og:image" content="x">{extra}</head>
<body><h1>One</h1><h2 id="s">Two</h2>{body}</body></html>"""
DESC = "A description that is long enough to satisfy the minimum length rule for search results here."


def site(files):
    d = Path(tempfile.mkdtemp())
    (d / ".github/workflows").mkdir(parents=True)
    (d / ".github/workflows/pages.yml").write_text(WF)
    for rel, text in files.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text)
    return d


def base(**over):
    files = {
        "index.html": GOOD.format(t="Home", d=DESC, p="", extra="", body='<a href="/a/#s">a</a>'),
        "404.html": GOOD.format(t="Missing", d="Missing.", p="", extra='<meta name="robots" content="noindex">',
                                body=""),
        "a/index.html": GOOD.format(t="Page A", d=DESC + " A", p="a/", extra="", body=""),
        "b/index.html": GOOD.format(t="Page B", d=DESC + " B", p="b/",
                                    extra='<meta name="robots" content="noindex">', body=""),
        "robots.txt": "User-agent: *\nAllow: /\n\nSitemap: https://ironhamlet.com/sitemap.xml\n",
        "sitemap.xml": "<urlset><url><loc>https://ironhamlet.com/</loc></url>"
                       "<url><loc>https://ironhamlet.com/a/</loc></url></urlset>",
    }
    files.update(over)
    return files


def errs(files):
    return S.check(site(files))[0]


# Built at runtime so the public repository never contains a literal pre-production hostname or loopback address
# (the pre-push guard would rightly refuse one); the values are reserved example names, not real infrastructure.
STAGING_HOST = ".".join(["app", "staging", "example", "com"])
LOOPBACK = ".".join(["127", "0", "0", "1"])

class Fixture(unittest.TestCase):
    def test_clean_fixture_passes(self):
        self.assertEqual(errs(base()), [])

    def test_broken_link_and_fragment(self):
        e = errs(base(**{"a/index.html": GOOD.format(t="Page A", d=DESC, p="a/", extra="",
                                                     body='<a href="/nope/">x</a><a href="/#missing">y</a>')}))
        self.assertTrue(any("broken link '/nope/'" in x for x in e), e)
        self.assertTrue(any("no element id='missing'" in x for x in e), e)

    def test_heading_skip_and_h1_count(self):
        e = errs(base(**{"a/index.html": GOOD.format(t="Page A", d=DESC, p="a/", extra="",
                                                     body="<h4>skip</h4><h1>again</h1>")}))
        self.assertTrue(any("skips h2 -> h4" in x for x in e), e)
        self.assertTrue(any("2 <h1>" in x for x in e), e)

    def test_canonical_duplicate_title_and_image(self):
        e = errs(base(**{"a/index.html": GOOD.format(t="Home", d=DESC, p="wrong/", extra="",
                                                     body='<img src="/x.png">')}))
        self.assertTrue(any("canonical" in x for x in e), e)
        self.assertTrue(any("duplicate title" in x for x in e), e)
        self.assertTrue(any("no alt" in x for x in e), e)
        self.assertTrue(any("width/height" in x for x in e), e)

    def test_sitemap_must_match_indexable(self):
        e = errs(base(**{"sitemap.xml": "<urlset><url><loc>https://ironhamlet.com/</loc></url>"
                                        "<url><loc>https://ironhamlet.com/b/</loc></url></urlset>"}))
        self.assertTrue(any("missing: https://ironhamlet.com/a/" in x for x in e), e)
        self.assertTrue(any("non-indexable or unpublished URL: https://ironhamlet.com/b/" in x for x in e), e)

    def test_robots_must_not_block(self):
        e = errs(base(**{"robots.txt": "User-agent: *\nDisallow: /\n"}))
        self.assertTrue(any("no Sitemap line" in x for x in e), e)
        self.assertTrue(any("Disallow /" in x for x in e), e)

    def test_leaks_and_invalid_jsonld(self):
        e = errs(base(**{"a/index.html": GOOD.format(
            t="Page A", d=DESC, p="a/", extra='<script type="application/ld+json">{bad</script>',
            body="<p>Runs on EXAMPLENAME with ExampleTech via " + STAGING_HOST + " and " + LOOPBACK + "</p>")}))
        for needle in ("internal name 'EXAMPLENAME'", "technology stack 'ExampleTech'", "infrastructure identifier",
                       "local address", "invalid JSON-LD"):
            self.assertTrue(any(needle in x for x in e), (needle, e))

    def test_unpublished_built_directory(self):
        e = errs(base(**{"c/index.html": GOOD.format(t="C", d=DESC, p="c/", extra="", body="")}))
        self.assertTrue(any("does not publish built directory 'c/'" in x for x in e), e)


class RepoHygiene(unittest.TestCase):
    def test_flags_internal_names_in_tracked_files(self):
        import subprocess
        d = site({"README.md": "Deploys to EXAMPLENAME via exampletech"})
        subprocess.run(["git", "-C", str(d), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
        e = S.repo_hygiene(d)
        self.assertTrue(any("README.md: internal name 'EXAMPLENAME'" in x for x in e), e)

    def test_private_pattern_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("# comment\n\\bEXAMPLENAME\\b\ntech:(?i)\\bexampletech\\b\n\n")
        self.assertEqual(S.load_private_leaks(f.name), [(r"\bEXAMPLENAME\b", "internal name"),
                                                        (r"(?i)\bexampletech\b", "technology stack")])
        self.assertIsNone(S.load_private_leaks(f.name + ".missing"))


class RealSite(unittest.TestCase):
    def test_site_passes(self):
        errors, _warnings, n = S.check()
        self.assertEqual(errors, [])
        self.assertGreater(n, 15)


if __name__ == "__main__":
    unittest.main()
