# ironhamlet.com

Public marketing site for IronHamlet. Plain static HTML/CSS/JS, no build step,
deployed to GitHub Pages by `.github/workflows/pages.yml` on every push to `main`.

- Pages are assembled from `src/pages/*.html` by `tools/build_site.py` (header, footer, metadata, CSP and
  JSON-LD live there); commit the built output. Sections: home, `platform/`, `solutions/` (four audience
  pages), `partners/`, `environments/`, `technology/`, `knowledge/`, `contact/`, legal pages.
- Shared styles: `assets/css/site.css`; shared script: `assets/js/site.js`
- Pre-publish check (runs in CI before deploy): `python3 tools/check_site.py`
  - fails on broken internal links, credentials, private IPs, localhost URLs,
    cyber-range hostnames, placeholder text, or emoji.

## Local preview

    python3 -m http.server 8765

## Pilot / quote request form

`contact/index.html` (`#lead-form`) posts to the URL in the form's `data-endpoint`
attribute (Formspree; the URL is public by design and is not a credential).
Success is shown only when Formspree confirms acceptance (JSON with `next`);
failures show an error with a pre-filled email link. If `data-endpoint` is empty
the form opens a pre-filled email to the address in `data-mailto`.
Spam protection: hidden honeypot field plus a minimum fill time.
Browser tests for the form (mocked backend, never sends a real lead): `tools/e2e/`.

## Isolation

This site is static and has no connection to the IronHamlet exercise environment.
It must never link to range hosts, management endpoints, or tokened URLs;
`tools/check_site.py` enforces this.

## Pre-push guard (recommended, local)

`hygiene/pre-push.sample` blocks pushes whose new commits carry a non-noreply
author/committer e-mail, bytecode/caches/keys, or text matching internal
patterns. Install it once per clone (see the header of the file):

    cp hygiene/pre-push.sample "$(git rev-parse --git-common-dir)/hooks/pre-push"
    chmod +x "$(git rev-parse --git-common-dir)/hooks/pre-push"

Internal names are never listed in this repository: put them, one regular
expression per line, in `.git/info/internal-patterns` (local only). The hook
and `tools/seo_check.py` both read that file.

## Editorial standard

Use American English (en-US) for all customer-facing copy, navigation, accessible labels, and SEO metadata.
Keep the existing `/solutions/industrial-organisations/` URL for compatibility with published links.

## Brand system (v2)

All in `assets/css/site.css`, section 1 (tokens). System font stacks only, no web fonts or CDNs, so the CSP
stays `'self'`.

- Color: graphite surfaces (`--c-bg`, `--c-surface`, `--c-surface-2`), text (`--c-text`, `--c-text-2`,
  `--c-muted`), one amber action color (`--c-accent`, ink `--c-accent-ink`) and one cyan data/link color
  (`--c-signal`). Every text token is at least 5.8:1 against every surface (muted on surface-2 is the lowest);
  amber buttons carry 9.3:1 ink.
- Type: `--fs-xs` to `--fs-display` (modular scale on a 17px base), mono eyebrows.
- Spacing: `--sp-1` (4px) to `--sp-10` (128px); `--section`, `--section-tight`.
- Components: buttons (`btn-primary`, `btn-ghost`, `btn-text`, `btn-sm`), cards, capability rows, status
  tags (`tag-live` = Implemented, `tag-dev` = In development, `tag-plan` = Planned, `tag-illus` = Illustrative),
  audience strip, steps, status list, conversion panel.
- Motion: reveal-on-scroll, a slow hero grid drift and SVG flow lines; all disabled under
  `prefers-reduced-motion`.

## Conversion paths

Every call to action goes to the existing contact form with a pre-selected subject:
`/contact/?interest=demo|pilot|partner|early-access|research|training#lead-form`. `assets/js/site.js` accepts
only those keys. Nothing purchases, registers or activates anything, and no price is published.

## Images

`assets/img/product/` holds cropped product screenshots with no account, tenant or host names.
`assets/img/illustrations/` holds illustrative SVGs, always captioned "Illustrative" on the page.
