#!/usr/bin/env python3
"""SEO regression gate for the published site. Stdlib only; CI runs it.

    python3 tools/seo_check.py            # exit 1 on any error; warnings are printed but do not fail

What gets checked:
- the published set exactly as the Pages workflow stages it (parsed from .github/workflows/pages.yml), and every
  built page must be in that set;
- per page: lang, title (present, unique, length), meta description (present, unique, length), canonical equal
  to the page URL, Open Graph, one h1, no skipped heading levels, image alt text and dimensions, valid JSON-LD;
- every internal link and #fragment resolves (broken-link detection);
- indexing controls: the sitemap lists exactly the indexable pages; noindex pages are absent from it and are not
  blocked by robots.txt (otherwise the noindex would never be seen); robots.txt points at the sitemap;
- nothing internal leaks: internal names, infrastructure hostnames, private or pre-production URLs.

Internal names and technology-stack names are NOT listed in this public repository. They are read from a private pattern file (one regular
expression per line, '#' comments): $SITE_PRIVATE_PATTERNS, else <git common dir>/info/internal-patterns (local
only, never pushed). Without it the generic rules still run and a warning says the private list was not loaded.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://ironhamlet.com"
TITLE_MAX, DESC_MIN, DESC_MAX = 65, 70, 160



def private_pattern_file(root: Path = ROOT):
    env = os.environ.get("SITE_PRIVATE_PATTERNS")
    if env:
        return Path(env)
    try:
        common = subprocess.run(["git", "-C", str(root), "rev-parse", "--git-common-dir"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return (root / common / "info" / "internal-patterns").resolve()


def load_private_leaks(path):
    if path is None or not Path(path).is_file():
        return None
    pats = [ln.strip() for ln in Path(path).read_text(encoding="utf-8").splitlines()]
    out = []
    for p in pats:
        if not p or p.startswith("#"):
            continue
        # "tech:<regex>" = a technology-stack name (kept private too: listing the stack here would publish it)
        out.append((p[5:], "technology stack") if p.startswith("tech:") else (p, "internal name"))
    return out


_loaded = load_private_leaks(private_pattern_file())
PRIVATE_LEAKS = _loaded or []
PRIVATE_LOADED = _loaded is not None

# Generic rules (public): must never appear on the public site (visible text or attributes).
PUBLIC_LEAKS = [
    (r"(?i)amazonaws\.com|cloudfront\.net|\b(?:[a-z0-9-]+\.)*(?:staging|stage|preprod|uat|dev|internal)\."
     r"[a-z0-9-]+\.[a-z]{2,}\b|\bi-[0-9a-f]{8,}\b", "infrastructure identifier"),
]
LOCAL_LEAKS = [(r"\b(127\.0\.0\.1|localhost)\b", "local address")]


def leaks(local: bool = True):
    return PRIVATE_LEAKS + PUBLIC_LEAKS + (LOCAL_LEAKS if local else [])


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lang = None
        self.title = ""
        self.meta = {}
        self.links = {}
        self.headings = []
        self.imgs = []
        self.hrefs = []
        self.ids = set()
        self.jsonld = []
        self._in = None
        self._buf = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title":
            self._in, self._buf = "title", []
        elif tag == "meta":
            key = a.get("name") or a.get("property") or a.get("http-equiv")
            if key:
                self.meta[key.lower()] = a.get("content", "")
        elif tag == "link" and a.get("rel"):
            self.links[a["rel"]] = a.get("href", "")
        elif re.fullmatch(r"h[1-6]", tag):
            self.headings.append(int(tag[1]))
        elif tag == "img":
            self.imgs.append(a)
        elif tag == "a" and "href" in a:
            self.hrefs.append(a["href"])
        elif tag == "script" and a.get("type") == "application/ld+json":
            self._in, self._buf = "ld", []
        elif tag in ("script", "style"):
            self._in = "skip"

    def handle_endtag(self, tag):
        if self._in == "title" and tag == "title":
            self.title = "".join(self._buf).strip()
        elif self._in == "ld" and tag == "script":
            self.jsonld.append("".join(self._buf))
        if tag in ("title", "script", "style"):
            self._in = None

    def handle_data(self, data):
        if self._in in ("title", "ld"):
            self._buf.append(data)
        elif self._in is None:
            self.text.append(data)


def published_set(root: Path = ROOT):
    wf = (root / ".github/workflows/pages.yml").read_text(encoding="utf-8")
    m = re.search(r"cp -r (.+?) _site/", wf)
    if not m:
        raise SystemExit("pages.yml: the 'cp -r ... _site/' line was not found")
    return m.group(1).split()


def url_for(rel: str) -> str:
    if rel == "index.html":
        return f"{SITE}/"
    return f"{SITE}/{rel[:-len('index.html')]}" if rel.endswith("/index.html") else f"{SITE}/{rel}"


def resolve(href: str, root: Path = ROOT):
    """Map an internal href to (file path, fragment) or None when external."""
    if href.startswith(("mailto:", "tel:")) or re.match(r"https?://(?!ironhamlet\.com)", href):
        return None
    href = re.sub(r"^https?://ironhamlet\.com", "", href)
    path, _, frag = href.partition("#")
    path = path.split("?")[0]
    if path == "":
        return "SELF", frag
    if not path.startswith("/"):
        return "RELATIVE", path
    f = root / path.lstrip("/")
    if path.endswith("/"):
        f = f / "index.html"
    return f, frag


def check(root: Path = ROOT):
    errors, warnings = [], []
    pub = published_set(root)
    built_dirs = {p.parent.name for p in root.glob("*/index.html")} | {
        p.parts[len(root.parts)] for p in root.glob("*/*/index.html")}
    ignored = {"src", "tools", "docs", "node_modules", ".github"}
    for d in sorted(built_dirs - ignored - set(pub)):
        errors.append(f"pages.yml does not publish built directory '{d}/'")
    files = []
    for entry in pub:
        p = root / entry
        if p.is_dir():
            files += [q for q in p.rglob("index.html")]
        elif p.suffix == ".html":
            files.append(p)
    pages = {}
    for f in sorted(files):
        pg = Page()
        pg.feed(f.read_text(encoding="utf-8"))
        pages[f] = pg
    titles, descs = {}, {}
    indexable = set()
    for f, pg in pages.items():
        rel = f.relative_to(root).as_posix()
        where = rel
        noindex = "noindex" in pg.meta.get("robots", "")
        if not noindex and rel != "404.html":
            indexable.add(url_for(rel))
        if pg.lang != "en-US":
            errors.append(f"{where}: <html lang> is {pg.lang!r}")
        if not pg.title:
            errors.append(f"{where}: missing <title>")
        elif len(pg.title) > TITLE_MAX:
            warnings.append(f"{where}: title is {len(pg.title)} chars (> {TITLE_MAX}): {pg.title!r}")
        titles.setdefault(pg.title, []).append(where)
        d = pg.meta.get("description", "")
        if not d:
            errors.append(f"{where}: missing meta description")
        elif not noindex and not (DESC_MIN <= len(d) <= DESC_MAX):
            warnings.append(f"{where}: description is {len(d)} chars (want {DESC_MIN}-{DESC_MAX})")
        descs.setdefault(d, []).append(where)
        if rel != "404.html":
            canon = pg.links.get("canonical")
            if canon != url_for(rel):
                errors.append(f"{where}: canonical {canon!r} != {url_for(rel)!r}")
            for k in ("og:title", "og:description", "og:url", "og:image"):
                if not pg.meta.get(k):
                    errors.append(f"{where}: missing {k}")
        h1 = pg.headings.count(1)
        if h1 != 1:
            errors.append(f"{where}: {h1} <h1> elements (want 1)")
        for prev, cur in zip(pg.headings, pg.headings[1:]):
            if cur > prev + 1:
                errors.append(f"{where}: heading level skips h{prev} -> h{cur}")
                break
        for img in pg.imgs:
            if img.get("alt") is None:
                errors.append(f"{where}: <img src={img.get('src')!r}> has no alt attribute")
            elif not img["alt"].strip() and img.get("aria-hidden") != "true":
                warnings.append(f"{where}: empty alt on {img.get('src')!r} (decorative?)")
            if not (img.get("width") and img.get("height")):
                errors.append(f"{where}: <img src={img.get('src')!r}> lacks width/height (layout shift)")
            src = img.get("src", "")
            if src.startswith("/") and not (root / src.lstrip("/")).exists():
                errors.append(f"{where}: image {src} not found")
            if src.startswith("/assets/img/") and re.search(r"(?i)(img|image|screenshot|untitled)[-_]?\d*\.",
                                                            src.rsplit("/", 1)[-1]):
                warnings.append(f"{where}: non-descriptive image filename {src}")
        for raw in pg.jsonld:
            try:
                data = json.loads(raw)
                if data.get("@context") != "https://schema.org":
                    errors.append(f"{where}: JSON-LD without schema.org @context")
            except json.JSONDecodeError as e:
                errors.append(f"{where}: invalid JSON-LD ({e})")
        for href in pg.hrefs:
            r = resolve(href, root)
            if r is None:
                continue
            target, frag = r
            if target == "RELATIVE":
                errors.append(f"{where}: relative link {href!r} (use root-relative /path/)")
                continue
            tf = f if target == "SELF" else target
            if not tf.exists():
                errors.append(f"{where}: broken link {href!r}")
                continue
            if frag and tf.suffix == ".html":
                tp = pages.get(tf)
                if tp is None:
                    tp = Page()
                    tp.feed(tf.read_text(encoding="utf-8"))
                if frag not in tp.ids:
                    errors.append(f"{where}: link {href!r}: no element id={frag!r}")
        blob = " ".join(pg.text) + " " + " ".join(pg.meta.values()) + " " + " ".join(pg.jsonld) + " " + \
            " ".join(a.get("alt", "") + " " + a.get("src", "") for a in pg.imgs) + " " + " ".join(pg.hrefs)
        for pat, label in leaks():
            for mm in re.finditer(pat, blob):
                errors.append(f"{where}: {label} {mm.group(0)!r} must not be published")
    for t, w in titles.items():
        if t and len(w) > 1:
            errors.append(f"duplicate title {t!r}: {', '.join(w)}")
    for d, w in descs.items():
        if d and len(w) > 1:
            errors.append(f"duplicate description: {', '.join(w)}")
    sm = (root / "sitemap.xml").read_text(encoding="utf-8")
    locs = set(re.findall(r"<loc>([^<]+)</loc>", sm))
    for u in sorted(indexable - locs):
        errors.append(f"sitemap.xml: indexable page missing: {u}")
    for u in sorted(locs - indexable):
        errors.append(f"sitemap.xml: lists a non-indexable or unpublished URL: {u}")
    robots = (root / "robots.txt").read_text(encoding="utf-8")
    if f"Sitemap: {SITE}/sitemap.xml" not in robots:
        errors.append("robots.txt: no Sitemap line")
    for dis in re.findall(r"(?im)^Disallow:\s*(\S+)", robots):
        if dis == "/" or any(u.startswith(SITE + dis) for u in indexable):
            errors.append(f"robots.txt: Disallow {dis} blocks published pages (noindex must stay crawlable)")
    errors += repo_hygiene(root)
    if not PRIVATE_LOADED:
        warnings.append("private internal-name patterns not loaded (set SITE_PRIVATE_PATTERNS or create "
                        ".git/info/internal-patterns); generic rules only")
    return errors, warnings, len(pages)


def repo_hygiene(root: Path = ROOT):
    """The site repository is PUBLIC: no tracked file outside tools/ may carry internal names, the technology
    stack or infrastructure identifiers. Internal docs live in the private product repository."""
    try:
        tracked = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True,
                                 check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return []
    out = []
    for rel in tracked:
        if rel.startswith(("tools/", ".github/")) or Path(rel).suffix.lower() not in {".md", ".html", ".txt", ".xml",
                                                                                    ".css", ".js", ".json", ""}:
            continue
        try:
            text = (root / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for pat, label in leaks(local=False):  # local addresses are fine in developer instructions
            m = re.search(pat, text)
            if m:
                out.append(f"public repo file {rel}: {label} {m.group(0)!r}")
    return out


def main():
    errors, warnings, n = check()
    for w in warnings:
        print("warning:", w)
    for e in errors:
        print("ERROR:", e)
    print(f"seo_check: {n} pages, {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
