#!/usr/bin/env python3
"""Pre-publish checks for the IronHamlet marketing site.

Fails (exit 1) if any published file:
  - links to an internal page or asset that does not exist,
  - contains credential-like strings, private IP addresses, localhost URLs,
    or hostnames of the operational cyber range,
  - contains unassembled template markers or placeholder text,
  - contains emoji,
  - reintroduces known British English spellings in public page copy or metadata,
  - makes a scope claim beyond validated capability (OVERCLAIMS),
  - publishes internal commercial material (CRM files, sales tooling, drafts),
  - breaks the lead form's required fields, consent, honeypot or endpoint.

    python3 tools/check_site.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ["index.html", "404.html", "robots.txt", "sitemap.xml", "llms.txt", "CNAME", "assets",
             "platform", "environments", "technology", "individual", "enterprise", "pricing", "login",
             "support", "contact", "privacy", "terms", "pilot", "knowledge", "solutions", "partners"]
TEXT_SUFFIXES = {".html", ".css", ".js", ".txt", ".xml", ".svg", ""}

FORBIDDEN = [
    (r"AKIA[0-9A-Z]{16}", "AWS access key id"),
    (r"(?i)aws_secret_access_key|aws_session_token", "AWS secret reference"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key"),
    (r"gh[pousr]_[A-Za-z0-9]{30,}", "GitHub token"),
    (r"(?i)(api[_-]?key|secret|password)\s*[:=]\s*['\"][^'\"]{6,}", "credential assignment"),
    (r"(?i)[?&]token=", "token in URL"),
    (r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", "private IPv4 (10/8)"),
    (r"\b172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}\b", "private IPv4 (172.16/12)"),
    (r"\b192\.168\.\d{1,3}\.\d{1,3}\b", "private IPv4 (192.168/16)"),
    (r"(?i)\b(localhost|127\.0\.0\.1)\b", "localhost reference"),
    (r"(?i)\b(range|dcv)\.ironhamlet\.com\b", "operational range hostname"),
    (r"(?i)\.amazonaws\.com\b|\bec2-\d", "AWS endpoint"),
    (r"@@[A-Z_]+", "unassembled template marker"),
    (r"(?i)\b(lorem ipsum|todo|tbd|fixme|placeholder text)\b", "placeholder text"),
    (r"[\U0001F300-\U0001FAFF☀-➿]", "emoji"),
]


# Scope claims that exceed validated capability (see the IronHamlet pilot-readiness review).
# Copy must not reintroduce them without new evidence.
OVERCLAIMS = [
    (r"(?i)\b5 (live )?(scenarios )?across the week\b", "five distinct live scenarios are not validated"),
    (r"(?i)\bguided recovery\b", "participant-guided recovery exercise is not documented"),
    (r"(?i)\bprogressive operational events\b", "operational events beyond the attacks are not production"),
    (r"(?i)\ba live scenario\b", "live demonstration not verified; say 'a scenario run'"),
    (r"(?i)\b(our|existing) customers\b|\btrusted by\b|\btestimonial", "no customers or testimonials exist"),
    (r"(?i)\bcertified\b|\baccredited\b", "no certifications exist"),
    (r"(?i)\bpartnered with\b|\bour partners\b", "no partnerships exist"),
    (r"(?i)\bguarantee", "no guarantees in marketing copy"),
    (r"(?i)\bloss of comm", "loss-of-communications is not validated on the plant"),
    # V5 launch rules: purchasing is not open, and unapproved commercial terms must not be published.
    (r"(?i)\bbuy now\b|\bavailable now on aws marketplace\b", "purchasing is not open before launch"),
    (r"(?i)\bfree trial (is |are )?(available|included)|\bstart (your|a) free trial", "no free trial is approved"),
    (r"(?i)\bunlimited (exercises|hours|access)\b|\bas many exercises as\b", "allowances are not approved"),
    (r"(?i)\bmoney[- ]back\b|\bfull refund\b", "refund policy is not approved"),
    (r"(?i)\bAI[- ]powered\b|\bpowered by AI\b", "AI features are not released"),
    # Withdrawn offers (2026-11-27): the V4 packages and the fixed-price pilot.
    (r"\$\s?(2,?500|6,?995|9,?995)\b", "withdrawn package price; pilots are arranged individually"),
    (r"(?i)\binstructor[- ]led pilot\b", "the instructor-led pilot offer is withdrawn"),
    # Individual access has no approved public price: pricing is on request until one is approved.
    (r"(?i)\$\s?999\b|\bUSD\s?999\b", "unapproved individual-access price; pricing is on request"),
]

# Internal commercial material must never be published with the site.
PRIVATE_NAME = re.compile(r"(?i)(prospects|activities|deals|pricebook|outbox|crm|handoff|hand-off|brief)"
                          r"|\.(csv|jsonl|env|pem|key)$")
PRIVATE_TEXT = [
    (r"lead_id,organization", "CRM export"),
    (r"ih_sales\.py", "internal sales tooling reference"),
    (r"(?i)INTERNAL DRAFT", "internal draft marker"),
]

LEAD_FORM_REQUIRED = [
    (r'<form id="lead-form"', "lead form present"),
    (r'data-endpoint="https://formspree\.io/f/[A-Za-z0-9]+"', "Formspree endpoint set"),
    (r'name="name"[^>]*required', "name field required"),
    (r'name="email"[^>]*type="email"[^>]*required|type="email"[^>]*required', "email field required"),
    (r'name="interest"[^>]*required', "interest field required"),
    (r'name="consent"[^>]*required', "consent checkbox required"),
    (r'name="_gotcha"', "honeypot field"),
]


# Keep customer-facing text and metadata in American English. Do not rename
# the existing industrial-organisations URL because external links depend on it.
BRITISH_SPELLINGS = re.compile(
    r"\b(?:behaviours?|catalogues?|centres?|colours?|defence|familiarisation|judgement|"
    r"labelled|labelling|licences?|organisations?|pasteurisation|practis(?:e|es|ed|ing)|"
    r"pressurised|prioritis(?:e|es|ed|ing|ation)|programmes?|randomisation|"
    r"recognis(?:e|es|ed|ing)|synchronis(?:e|es|ed|ing|ation)|virtualis(?:e|es|ed|ing|ation))\b",
    re.IGNORECASE,
)


def british_spellings(text):
    # Mask only the established route, keeping offsets for useful line numbers.
    url = "/solutions/industrial-organisations/"
    return BRITISH_SPELLINGS.finditer(text.replace(url, " " * len(url)))


def visible_text(html_text):
    t = re.sub(r"(?s)<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", html_text)
    return re.sub(r"<[^>]+>", " ", t)


def published_files():
    for name in PUBLISHED:
        p = ROOT / name
        if p.is_file():
            yield p
        elif p.is_dir():
            yield from (f for f in p.rglob("*") if f.is_file())


def resolve(page, link):
    path = link.split("#")[0].split("?")[0]
    if not path:
        return True
    base = ROOT if path.startswith("/") else page.parent
    target = (base / path.lstrip("/")).resolve()
    if path.endswith("/") or target.is_dir():
        target = target / "index.html"
    return target.exists()


def main():
    errors = []
    for f in published_files():
        if f.suffix.lower() not in TEXT_SUFFIXES:
            continue
        text = f.read_text(encoding="utf-8")
        rel = f.relative_to(ROOT)
        for pattern, label in FORBIDDEN:
            for m in re.finditer(pattern, text):
                line = text.count("\n", 0, m.start()) + 1
                errors.append(f"{rel}:{line}: {label}: {m.group(0)[:40]!r}")
        if f.suffix == ".html" or f.name == "llms.txt":
            for m in british_spellings(text):
                line = text.count("\n", 0, m.start()) + 1
                errors.append(f"{rel}:{line}: use American English: {m.group(0)!r}")
        if PRIVATE_NAME.search(f.name):
            errors.append(f"{rel}: internal/private file must not be published")
        for pattern, label in PRIVATE_TEXT:
            if re.search(pattern, text):
                errors.append(f"{rel}: {label} must not be published")
        if f.suffix == ".html":
            body = visible_text(text)
            meta = " ".join(re.findall(r'content="([^"]*)"', text))
            for pattern, label in OVERCLAIMS:
                for m in re.finditer(pattern, body + " " + meta):
                    errors.append(f"{rel}: overclaim {m.group(0)!r}: {label}")
        if f.suffix == ".html":
            # Content-Security-Policy compliance: no inline styles, handlers or executable inline scripts.
            for m in re.finditer(r'\sstyle="|\son[a-z]+="|<script(?![^>]*\b(src=|type="application/ld\+json"))', text):
                line = text.count("\n", 0, m.start()) + 1
                errors.append(f"{rel}:{line}: inline style/script blocked by the CSP: {m.group(0).strip()[:30]!r}")
            if "Content-Security-Policy" not in text:
                errors.append(f"{rel}: missing Content-Security-Policy meta")
        if f.suffix == ".html":
            for link in re.findall(r'(?:href|src)="(?!https?:|mailto:|#)([^"]+)"', text):
                if not resolve(f, link):
                    errors.append(f"{rel}: broken internal link {link}")
    form = (ROOT / "contact" / "index.html").read_text(encoding="utf-8")
    for pattern, label in LEAD_FORM_REQUIRED:
        if not re.search(pattern, form):
            errors.append(f"contact/index.html: lead form check failed: {label}")
    for e in errors:
        print(e)
    print(f"check_site: {len(errors)} problem(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
