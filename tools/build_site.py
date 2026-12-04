#!/usr/bin/env python3
"""Assemble the static site from src/pages/*.html (body fragments) into <dir>/index.html.

    python3 tools/build_site.py          # writes the pages; commit the output (GitHub Pages has no build step)
    python3 tools/build_site.py --check  # exit 1 if any committed page differs from a fresh build

Shared header, footer, metadata and the Content-Security-Policy live here once. GitHub Pages cannot send
response headers, so the CSP and referrer policy are delivered as <meta> elements (frame-ancestors and HSTS
cannot be set this way; see docs/website-v5.md).
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "pages"
KNOWLEDGE = ROOT / "src" / "knowledge"
SITE = "https://ironhamlet.com"
FORM = "https://formspree.io"

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       f"connect-src 'self' {FORM}; form-action 'self' {FORM} mailto:; base-uri 'self'; object-src 'none'; "
       "media-src 'self'; upgrade-insecure-requests")

# (output dir, fragment, nav key, title, description, in sitemap)
PAGES = [
    ("", "home", "home", "Industrial cyber simulation and readiness platform | IronHamlet",
     "IronHamlet is an industrial cyber simulation, experimentation and readiness platform: living simulated plants, "
     "SOC investigation and evidence.", True),
    ("platform", "platform", "platform", "ICS cyber range platform: capabilities | IronHamlet",
     "What the IronHamlet ICS cyber range does today and what is planned: environments, FREESTYLE, WATCHTOWER, "
     "NETMAP, COACH and after-action evidence.", True),
    ("solutions", "solutions", "solutions", "OT cyber readiness solutions by audience | IronHamlet",
     "How industrial organisations, cybersecurity consultancies, research institutions and training providers use "
     "IronHamlet for industrial cyber readiness.", True),
    ("solutions/industrial-organisations", "solutions-industrial", "solutions",
     "OT cyber readiness for industrial operators | IronHamlet",
     "Exercise your SOC, control room and plant management together on a simulated plant that matches your sector, "
     "then review the evidence of every decision.", True),
    ("solutions/cybersecurity-consultancies", "solutions-consultancies", "solutions",
     "OT cyber range for security consultancies | IronHamlet",
     "Deliver industrial incident response exercises, assessments and workshops to your clients on private, isolated "
     "simulated plants with after-action evidence.", True),
    ("solutions/research-institutions", "solutions-research", "solutions",
     "Industrial cyber range for research institutions | IronHamlet",
     "Study industrial attacks, detections and human response on simulated plants where variation is controlled and "
     "every run leaves an auditable record.", True),
    ("solutions/training-providers", "solutions-training", "solutions",
     "OT security training platform for providers | IronHamlet",
     "Run instructor-supervised industrial cybersecurity courses on living simulated plants, with observer seats and "
     "after-action reports for every participant.", True),
    ("partners", "partners", "partners", "Partner with IronHamlet: OT security partners | IronHamlet",
     "Register interest in the IronHamlet partner programme for consultancies, training providers and research "
     "institutions. No partnerships are announced yet.", True),
    ("environments", "environments", "environments", "Simulated industrial facilities for cyber training | IronHamlet",
     "Ten simulated industrial facilities for cybersecurity training, from a refinery crude unit to water treatment, "
     "a substation and a chemical plant.", True),
    ("technology", "technology", "technology", "Cyber-physical simulation for cybersecurity | IronHamlet",
     "Five capabilities behind IronHamlet's cyber-physical simulation for cybersecurity: user emulation, operational "
     "entropy, modular design and auditable causality.", True),
    ("individual", "individual", "individual", "Hands-on OT cybersecurity training online | IronHamlet",
     "Practise detecting and responding to OT attacks on living simulated plants in your browser. Individual access "
     "for one person; pricing on request.", True),
    ("enterprise", "enterprise", "enterprise", "Enterprise OT cyber range licensing | IronHamlet",
     "License the IronHamlet OT cyber range for your security team, training programme or consultancy practice. "
     "A private environment, scoped and quoted individually.", True),
    ("pricing", "pricing", "pricing", "ICS cyber range pricing | IronHamlet",
     "Enterprise and consultancy licensing is quoted individually. Individual access is priced on request. "
     "Purchasing opens with the January 2027 launch.", True),
    ("login", "login", "login", "Customer sign-in | IronHamlet",
     "Sign in to the IronHamlet workspace to run industrial cybersecurity exercises. Access opens with the January "
     "2027 launch.", True),
    ("support", "support", "support", "IronHamlet support: LIFELINE help | IronHamlet",
     "LIFELINE is IronHamlet's support: in-product help that explains the workspace and checks the platform, "
     "backed by a person when you need one.", True),
    ("contact", "contact", "contact", "Request an IronHamlet demo | IronHamlet",
     "Request a demonstration of the IronHamlet OT cyber range, or ask about enterprise and consultancy licensing "
     "or individual access. We reply by email.", True),
    ("privacy", "privacy", "privacy", "Privacy notice | IronHamlet",
     "How the IronHamlet website handles the information you send us: no cookies, no tracking and no third-party "
     "requests beyond the contact form.", True),
    ("terms", "terms", "terms", "Terms of service | IronHamlet",
     "Terms of service for IronHamlet. Terms for individual access will be published here before purchasing opens "
     "in January 2027.", True),
    ("pilot", "pilot", "enterprise", "Demonstrations and pilots | IronHamlet",
     "IronHamlet demonstrations and guided pilots are arranged individually as part of enterprise licensing.", False),
]

NAV = [("platform", "/platform/", "Platform"), ("solutions", "/solutions/", "Solutions"),
       ("environments", "/environments/", "Environments"), ("partners", "/partners/", "Partners"),
       ("knowledge", "/knowledge/", "Resources")]

SOLUTIONS = [("/solutions/industrial-organisations/", "Industrial organisations", "SOC, control room and plant teams"),
             ("/solutions/cybersecurity-consultancies/", "Cybersecurity consultancies", "Client exercises and assessments"),
             ("/solutions/research-institutions/", "Research institutions", "Controlled, auditable experiments"),
             ("/solutions/training-providers/", "Training providers", "Instructor-supervised courses")]

# Conversion paths. All of them lead to the existing contact form with a pre-selected subject; none of them
# purchases, registers or activates anything.
CTA_DEMO = "/contact/?interest=demo#lead-form"
CTA_PILOT = "/contact/?interest=pilot#lead-form"
CTA_PARTNER = "/contact/?interest=partner#lead-form"
CTA_EARLY = "/contact/?interest=early-access#lead-form"

CHEVRON = ('<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M1.5 3.5 5 7l3.5-3.5" fill="none" '
           'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')

MARK = ('<svg viewBox="0 0 64 64" aria-hidden="true"><defs><linearGradient id="ihg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#ffbd4a"/><stop offset="1" stop-color="#ff7a3d"/></linearGradient></defs>'
        '<rect width="64" height="64" rx="14" fill="#151c27"/><path d="M15 15h10v14h14V15h10v34H39V36H25v13H15z" '
        'fill="url(#ihg)"/><path d="M25 29h14v7H25z" fill="#1a1206" opacity=".55"/></svg>')


def head(out, title, desc, indexable=True, extra="", og_type="website"):
    url = f"{SITE}/{out + '/' if out else ''}"
    t, d = html.escape(title), html.escape(desc)
    robots = "" if indexable else '\n  <meta name="robots" content="noindex">'
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="{CSP}">
  <meta name="referrer" content="strict-origin-when-cross-origin">
  <title>{t}</title>
  <meta name="description" content="{d}">{robots}
  <link rel="canonical" href="{url}">
  <meta name="theme-color" content="#07090d">
  <meta property="og:type" content="{og_type}">
  <meta property="og:site_name" content="IronHamlet">
  <meta property="og:title" content="{t}">
  <meta property="og:description" content="{d}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{SITE}/assets/img/og-image.png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="IronHamlet: industrial cybersecurity simulation">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="icon" href="/assets/img/mark.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" href="/assets/img/apple-touch-icon.png">
  <link rel="stylesheet" href="/assets/css/site.css">
  <script src="/assets/js/site.js" defer></script>{extra}
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
"""


def header(active, path=""):
    cur = ' aria-current="page"'
    out = []
    for key, href, label in NAV:
        if key == "solutions":
            here = f"/{path}/" if path else "/"
            subs = "".join(f'<li><a href="{h}"{cur if h == here else ""}>{n}<small>{d}</small></a></li>'
                           for h, n, d in SOLUTIONS)
            group = " current" if key == active else ""
            out.append(f'        <div class="nav-group{group}">\n'
                       f'          <button class="nav-sub-toggle" type="button" aria-expanded="false" '
                       f'aria-controls="nav-solutions">{label} {CHEVRON}</button>\n'
                       f'          <ul id="nav-solutions" class="nav-sub">{subs}'
                       f'<li class="nav-sub-all"><a href="/solutions/"{cur if path == "solutions" else ""}>'
                       f'All solutions</a></li></ul>\n        </div>')
        else:
            out.append(f'        <a href="{href}"{cur if key == active else ""}>{label}</a>')
    links = "\n".join(out)
    signin = ' aria-current="page"' if active == "login" else ""
    return f"""  <header class="site-header">
    <div class="container">
      <a class="brand" href="/" aria-label="IronHamlet home">{MARK}<span class="brand-name">IRONHAMLET</span></a>
      <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="site-nav"><span class="bars" aria-hidden="true"></span>Menu</button>
      <nav id="site-nav" class="nav" aria-label="Primary">
{links}
        <a class="nav-signin" href="/login/"{signin}>Sign in</a>
        <a class="btn btn-primary btn-sm" href="{CTA_DEMO}">Request a demo</a>
      </nav>
    </div>
  </header>
"""


FOOTER = f"""  <footer class="site-footer">
    <div class="container">
      <div class="footer-cta">
        <p><strong>Prepare for the industrial incident you have not had yet.</strong>Request a demonstration, discuss a pilot, or join the early-access list and we will tell you when access opens.</p>
        <div class="cta-row"><a class="btn btn-primary btn-sm" href="{CTA_DEMO}">Request a demo</a><a class="btn btn-ghost btn-sm" href="{CTA_EARLY}">Join the early-access list</a></div>
      </div>
      <div class="footer-grid">
        <div>
          <a class="brand" href="/" aria-label="IronHamlet home">{MARK}<span class="brand-name">IRONHAMLET</span></a>
          <p class="about">Industrial cyber simulation, experimentation and readiness, on fully simulated plants. No real plant is ever connected.</p>
        </div>
        <div>
          <h2>Platform</h2>
          <ul>
            <li><a href="/platform/">Capabilities</a></li>
            <li><a href="/environments/">Environments</a></li>
            <li><a href="/technology/">Technology</a></li>
            <li><a href="/knowledge/">Knowledge centre</a></li>
          </ul>
        </div>
        <div>
          <h2>Solutions</h2>
          <ul>
            <li><a href="/solutions/industrial-organisations/">Industrial organisations</a></li>
            <li><a href="/solutions/cybersecurity-consultancies/">Consultancies</a></li>
            <li><a href="/solutions/research-institutions/">Research institutions</a></li>
            <li><a href="/solutions/training-providers/">Training providers</a></li>
          </ul>
        </div>
        <div>
          <h2>Company</h2>
          <ul>
            <li><a href="/partners/">Partner programme</a></li>
            <li><a href="/enterprise/">Licensing</a></li>
            <li><a href="/individual/">Individual access</a></li>
            <li><a href="/contact/">Contact</a></li>
          </ul>
        </div>
        <div>
          <h2>Support and legal</h2>
          <ul>
            <li><a href="/support/">LIFELINE support</a></li>
            <li><a href="/login/">Sign in</a></li>
            <li><a href="/privacy/">Privacy</a></li>
            <li><a href="/terms/">Terms</a></li>
          </ul>
        </div>
      </div>
      <div class="legal">
        <span>&copy; <span id="year">2026</span> IronHamlet. All facilities, companies and people in IronHamlet exercises are fictional.</span>
        <span>Simulated environments only. Not connected to any real plant.</span>
      </div>
    </div>
  </footer>
</body>
</html>
"""

ORG = {"@type": "Organization", "@id": f"{SITE}/#organization", "name": "IronHamlet", "url": f"{SITE}/",
       "logo": f"{SITE}/assets/img/apple-touch-icon.png",
       "description": "Proprietary industrial cybersecurity simulation platform: living, fully simulated industrial "
                      "facilities for training security, OT engineering and incident response teams."}

# Facts only. No price is published (individual pricing is on request), so no Offer is declared; no ratings or
# reviews exist, so none are declared.
SOFTWARE = {"@type": "SoftwareApplication", "@id": f"{SITE}/#software", "name": "IronHamlet",
            "applicationCategory": "SecurityApplication", "operatingSystem": "Web browser (current desktop browser)",
            "url": f"{SITE}/platform/", "publisher": {"@id": f"{SITE}/#organization"},
            "description": "Industrial cyber simulation, experimentation and readiness platform: complete simulated "
                           "industrial facilities with a running process, simulated personnel and industrial network "
                           "telemetry, for detecting, investigating and recovering from cyber attacks. Licensed to "
                           "organisations.",
            # Implemented capabilities only (see /platform/ for what is planned).
            "featureList": ["Simulated industrial facilities across ten sectors",
                            "Attack scenarios with physical consequences and recovery",
                            "SOC investigation workspace with network detections",
                            "Network topology view", "Unscored on-demand practice sessions",
                            "Team roles: SOC lead, control room, plant management, instructor, observer",
                            "After-action evidence and reports", "Multi-tenant organisations",
                            "Automatic environment teardown"]}

KNOWLEDGE_ORDER = ["industrial-cyber-range-architecture", "cyber-physical-causality", "operational-entropy",
                   "advanced-user-emulation", "ot-incident-response-training",
                   "industrial-cybersecurity-workforce-development", "cyber-range-licensing-for-consultancies"]
KNOWLEDGE_TITLE = "OT cyber range guides: knowledge centre | IronHamlet"
KNOWLEDGE_DESC = ("OT cyber range guides: industrial cyber range architecture, cyber-physical causality, OT incident "
                  "response training and workforce development.")
META_KEYS = {"title", "description", "primary", "secondary", "published", "updated", "read_minutes"}
MONTHS = "January February March April May June July August September October November December".split()

CARD = """          <a class="card article-card reveal" href="/knowledge/{slug}/">
            <h3>{title}</h3>
            <p>{desc}</p>
            <p class="fineprint">{mins} min read</p>
          </a>"""

INDEX = """    <section class="page-hero">
      <div class="container">
        {crumbs}
        <p class="eyebrow">Knowledge centre</p>
        <h1>Industrial cybersecurity, explained.</h1>
        <p class="lead">How industrial cyber ranges work, why cause and effect matter in OT incidents, and how teams build the skills to respond. Written by the team that builds IronHamlet.</p>
      </div>
    </section>

    <section class="tight">
      <div class="container">
        <h2 class="sr-only">Articles</h2>
        <div class="grid g3">
{cards}
        </div>
      </div>
    </section>

    <section class="tight">
      <div class="container">
        <div class="cta-band reveal">
          <div><h2>See it on a running plant.</h2><p>IronHamlet is licensed to industrial organisations, consultancies, research institutions and training providers.</p></div>
          <div class="cta-row"><a class="btn btn-primary" href="/contact/?interest=demo#lead-form">Request a demo <span class="arrow" aria-hidden="true">&rarr;</span></a><a class="btn btn-ghost" href="/solutions/">Solutions</a></div>
        </div>
      </div>
    </section>
"""

ARTICLE = """    <section class="page-hero">
      <div class="container narrow">
        {crumbs}
        <p class="eyebrow">Knowledge centre</p>
        <h1>{title}</h1>
        <p class="lead">{desc}</p>
        <p class="article-meta">{meta}</p>
      </div>
    </section>

    <section class="tight">
      <div class="container narrow">
        <article class="prose">
{body}
        </article>
        <aside class="related" aria-label="Related articles">
          <h2 class="u-fs-15">More from the knowledge centre</h2>
          <ul>{related}</ul>
        </aside>
      </div>
    </section>
"""


def ld(*nodes):
    graph = {"@context": "https://schema.org", "@graph": list(nodes)}
    text = json.dumps(graph, ensure_ascii=False).replace("</", "<\\/")
    return '\n  <script type="application/ld+json">\n  ' + text + "\n  </script>"


def crumbs(items):
    """items: [(name, path)], the first is Home."""
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": f"{SITE}{p}"} for i, (n, p) in enumerate(items)]}


def crumb_nav(items):
    lis = [f'<li><a href="{p}">{html.escape(n)}</a></li>' for n, p in items[:-1]]
    lis.append(f'<li aria-current="page">{html.escape(items[-1][0])}</li>')
    return '<nav class="breadcrumb" aria-label="Breadcrumb"><ol>' + "".join(lis) + "</ol></nav>"


def load_articles():
    arts = {}
    for f in (sorted(KNOWLEDGE.glob("*.html")) if KNOWLEDGE.exists() else []):
        if f.name.startswith("_"):
            continue
        text = f.read_text(encoding="utf-8")
        m = re.match(r"<!--meta\n(.*?)\n-->\n", text, re.S)
        if not m:
            raise SystemExit(f"{f}: missing <!--meta ... --> header")
        meta = {}
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
        unknown = set(meta) - META_KEYS
        missing = {"title", "description", "primary", "published", "read_minutes"} - set(meta)
        if unknown or missing:
            raise SystemExit(f"{f}: meta unknown={sorted(unknown)} missing={sorted(missing)}")
        meta["updated"] = meta.get("updated") or meta["published"]
        body = text[m.end():].strip()
        body = re.sub(r"(<table\b.*?</table>)", r'<div class="table-wrap">\1</div>', body, flags=re.S)
        arts[f.stem] = (meta, body)
    order = [k for k in KNOWLEDGE_ORDER if k in arts] + sorted(k for k in arts if k not in KNOWLEDGE_ORDER)
    return [(k, *arts[k]) for k in order]


def nice_date(iso):
    y, mo, d = iso.split("-")
    return f"{int(d)} {MONTHS[int(mo) - 1]} {y}"


def page(d, title, desc, nav, body, indexed=True, extra="", og_type="website"):
    return head(d, title, desc, indexed, extra, og_type) + header(nav, d) + '  <main id="main">\n' + body.rstrip() + \
        "\n  </main>\n\n" + FOOTER


def build() -> dict[Path, str]:
    out = {}
    sitemap = []
    for d, frag, nav, title, desc, indexed in PAGES:
        body = (SRC / f"{frag}.html").read_text(encoding="utf-8")
        if d.startswith("solutions/"):
            trail = crumbs([("Home", "/"), ("Solutions", "/solutions/"), (title.split(" | ")[0], f"/{d}/")])
        else:
            trail = crumbs([("Home", "/"), (title.split(" | ")[0], f"/{d}/")])
        if frag == "home":
            extra = ld(ORG, {"@type": "WebSite", "@id": f"{SITE}/#website", "url": f"{SITE}/",
                             "name": "IronHamlet", "publisher": {"@id": f"{SITE}/#organization"}}, SOFTWARE)
        elif frag == "pilot":
            extra = '\n  <meta http-equiv="refresh" content="0; url=/enterprise/#pilot">'
        elif frag in ("platform", "pricing"):
            extra = ld(ORG, SOFTWARE, trail)
        elif indexed:
            extra = ld(trail)
        else:
            extra = ""
        out[ROOT / d / "index.html" if d else ROOT / "index.html"] = page(d, title, desc, nav, body, indexed, extra)
        if indexed:
            sitemap.append((f"{SITE}/{d + '/' if d else ''}", None))

    arts = load_articles()
    kc = [("Home", "/"), ("Knowledge centre", "/knowledge/")]
    cards = "\n".join(CARD.format(slug=slug, title=html.escape(m["title"]), desc=html.escape(m["description"]),
                                  mins=int(m["read_minutes"])) for slug, m, _ in arts)
    items = {"@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "url": f"{SITE}/knowledge/{slug}/", "name": m["title"]}
        for i, (slug, m, _) in enumerate(arts)]}
    out[ROOT / "knowledge" / "index.html"] = page(
        "knowledge", KNOWLEDGE_TITLE, KNOWLEDGE_DESC, "knowledge",
        INDEX.format(crumbs=crumb_nav(kc), cards=cards), True, ld(crumbs(kc), items))
    sitemap.append((f"{SITE}/knowledge/", max((m["updated"] for _, m, _ in arts), default=None)))

    for slug, m, body in arts:
        path = f"/knowledge/{slug}/"
        trail = kc + [(m["title"], path)]
        others = [(s2, m2) for s2, m2, _ in arts if s2 != slug][:3]
        related = "".join(f'<li><a href="/knowledge/{s2}/">{html.escape(m2["title"])}</a></li>' for s2, m2 in others)
        meta_line = f'Published <time datetime="{m["published"]}">{nice_date(m["published"])}</time>'
        if m["updated"] != m["published"]:
            meta_line += f' &middot; Updated <time datetime="{m["updated"]}">{nice_date(m["updated"])}</time>'
        meta_line += f' &middot; {int(m["read_minutes"])} min read &middot; IronHamlet'
        img = re.search(r'<img[^>]+src="(/assets/img/[^"]+)"', body)
        art = {"@type": "TechArticle", "headline": m["title"], "description": m["description"],
               "datePublished": m["published"], "dateModified": m["updated"], "inLanguage": "en",
               "mainEntityOfPage": f"{SITE}{path}",
               "author": {"@type": "Organization", "name": "IronHamlet", "url": f"{SITE}/"},
               "publisher": ORG, "image": f"{SITE}{img.group(1) if img else '/assets/img/og-image.png'}",
               "keywords": ", ".join(x.strip() for x in [m["primary"]] + m.get("secondary", "").split(",")
                                     if x.strip())}
        art_body = ARTICLE.format(crumbs=crumb_nav(trail), title=html.escape(m["title"]),
                                  desc=html.escape(m["description"]), meta=meta_line, body=body, related=related)
        out[ROOT / "knowledge" / slug / "index.html"] = page(
            f"knowledge/{slug}", f'{m["title"]} | IronHamlet', m["description"], "knowledge", art_body, True,
            ld(art, crumbs(trail)), "article")
        sitemap.append((f"{SITE}{path}", m["updated"]))

    nf = (SRC / "404.html").read_text(encoding="utf-8")
    out[ROOT / "404.html"] = page("", "Page not found | IronHamlet", "This page does not exist.", "", nf, False)
    urls = [f"  <url><loc>{u}</loc>" + (f"<lastmod>{lm}</lastmod>" if lm else "") + "</url>" for u, lm in sitemap]
    out[ROOT / "sitemap.xml"] = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                                 '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                 + "\n".join(urls) + "\n</urlset>\n")
    # Noindex pages (404, the /pilot/ redirect) stay crawlable so that the noindex is seen.
    out[ROOT / "robots.txt"] = f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n"
    out[ROOT / "llms.txt"] = llms_txt(arts)
    return out


def llms_txt(arts):
    """A plain-text summary for AI discovery systems (llmstxt.org convention). Facts only, from the pages."""
    pages = "\n".join(f"- [{t.split(' | ')[0]}]({SITE}/{d + '/' if d else ''}): {desc}"
                      for d, _f, _n, t, desc, indexed in PAGES if indexed)
    guides = "\n".join(f"- [{m['title']}]({SITE}/knowledge/{slug}/): {m['description']}" for slug, m, _ in arts)
    return f"""# IronHamlet

> IronHamlet is a proprietary industrial cybersecurity simulation platform. It runs complete, fully simulated
> industrial facilities in a desktop browser (a running process, simulated personnel and an industrial network)
> so that teams can detect, investigate and respond to cyber attacks and review every decision afterwards.

Key facts:
- Licensed to organisations: security teams, training providers and consultancies. Enterprise and consultancy
  licences are scoped and quoted individually.
- Individual access: one licensed individual, one exercise at a time; pricing on request.
- Every facility, company and person in an exercise is fictional. No exercise is connected to a real plant.
- Capabilities on the website are marked Implemented, In development or Planned; only Implemented items are released.
- Conversion paths are inquiry-only (demonstration, pilot, partnership, early-access list). No price is published.
- IronHamlet does not award certifications and makes no claim of conformance to any standard.

## Pages

{pages}

## Knowledge centre

{guides}

## Contact

- [Contact, demonstrations, pilots and partnerships]({SITE}/contact/)
"""


def main(argv):
    pages = build()
    if "--check" in argv:
        stale = [p for p, t in pages.items() if not p.exists() or p.read_text(encoding="utf-8") != t]
        for p in stale:
            print(f"stale: {p.relative_to(ROOT)} (run tools/build_site.py)")
        return 1 if stale else 0
    for p, t in pages.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(t, encoding="utf-8")
    print(f"built {len(pages)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
