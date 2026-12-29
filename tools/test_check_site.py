"""Unit tests for tools/check_site.py rules (offline, no network).

    python3 -m unittest tools/test_check_site.py
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_site as C  # noqa: E402


def hits(text):
    return [label for pat, label in C.OVERCLAIMS if re.search(pat, C.visible_text(text))]


class OverclaimRules(unittest.TestCase):
    def test_flags_known_overclaims(self):
        for bad in ("<td>5 across the week</td>", "<p>and guided recovery</p>",
                    "<li>Progressive operational events</li>", "<p>see a live scenario</p>",
                    "<p>Buy now</p>", "<p>Start your free trial</p>", "<li>Unlimited exercises</li>",
                    "<p>Money-back promise</p>", "<p>AI-powered adversary</p>",
                    "<p>Trusted by utilities</p>", "<p>Certified training</p>",
                    "<p>a loss of communications drill</p>", "<p>We guarantee results</p>",
                    "<li>One-day pilot, $2,500</li>", "<td>$6,995</td>", "<p>from $9,995</p>",
                    "<h3>Instructor-led pilot</h3>"):
            self.assertTrue(hits(bad), bad)

    def test_allows_corrected_copy(self):
        for ok in ("<td>Live scenarios daily</td>", "<p>recovery planning</p>",
                   "<p>a scenario run</p>", "<p>The instructor runs the HMI and shares it</p>",
                   "<td>Multiple, increasing difficulty</td>", "<td>2 live</td>",
                   "<p>Participants sign in from their browser</p>", "<p>Purchasing opens in January 2027</p>",
                   "<p>Pricing on request</p>", "<p>Guided pilots are arranged individually</p>"):
            self.assertFalse(hits(ok), ok)

    def test_blocks_unapproved_individual_price(self):
        for bad in ("<p>$999 for 14 consecutive days</p>", "<p>USD 999</p>"):
            self.assertTrue(hits(bad), bad)
        self.assertFalse(hits('<p class="r999px">On request</p>'))

    def test_comments_and_scripts_ignored(self):
        self.assertFalse(hits("<!-- 5 across the week --><script>'guided recovery'</script>"))


class CspRules(unittest.TestCase):
    def test_built_pages_have_no_inline_styles_or_scripts(self):
        import subprocess
        r = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "check_site.py")],
                           capture_output=True, text=True)
        self.assertNotIn("blocked by the CSP", r.stdout)
        self.assertNotIn("missing Content-Security-Policy", r.stdout)

    def test_csp_rule_patterns(self):
        pat = r'\sstyle="|\son[a-z]+="|<script(?![^>]*\b(src=|type="application/ld\+json"))'
        for bad in ('<p style="x">', '<a onclick="x">', '<script>alert(1)</script>'):
            self.assertTrue(re.search(pat, bad), bad)
        for ok in ('<script src="/a.js" defer></script>', '<script type="application/ld+json">{}</script>'):
            self.assertFalse(re.search(pat, ok), ok)


class PrivateMaterialRules(unittest.TestCase):
    def test_private_names(self):
        for name in ("prospects.csv", "pricebook.json", "MORNING_BRIEF.md", "x.pem", ".env"):
            self.assertTrue(C.PRIVATE_NAME.search(name), name)
        for name in ("index.html", "site.css", "og-image.png"):
            self.assertFalse(C.PRIVATE_NAME.search(name), name)

    def test_private_text(self):
        for txt in ("lead_id,organization,segment", "run ih_sales.py quote", "INTERNAL DRAFT - do not send"):
            self.assertTrue(any(re.search(p, txt) for p, _ in C.PRIVATE_TEXT), txt)


class AmericanEnglishRules(unittest.TestCase):
    def test_flags_text_and_metadata(self):
        text = '<meta content="Programme and defence"><p>Industrial organisations practise.</p>'
        self.assertEqual([m.group(0) for m in C.british_spellings(text)],
                         ["Programme", "defence", "organisations", "practise"])

    def test_allows_american_words_and_legacy_url(self):
        text = '<a href="/solutions/industrial-organisations/">Industrial organizations</a>'
        self.assertFalse(list(C.british_spellings(text + ' practice, program, defense')))


class SiteIsClean(unittest.TestCase):
    def test_whole_site_passes(self):
        self.assertEqual(C.main(), 0)


if __name__ == "__main__":
    unittest.main()
