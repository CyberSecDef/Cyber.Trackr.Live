# Security Policy

Cyber Trackr is a single-maintainer project. It runs the public site at
[cyber.trackr.live](https://cyber.trackr.live) and is also published as an
air-gapped Docker image. Security reports are welcome and will be taken seriously.

## Reporting a vulnerability

**Please do not open a public issue, pull request or discussion for a security problem.**

Report it privately through GitHub:
**[Report a vulnerability](https://github.com/CyberSecDef/Cyber.Trackr.Live/security/advisories/new)**
(Security tab → *Report a vulnerability*).

If you can't use GitHub, use the contact in
[`/.well-known/security.txt`](https://cyber.trackr.live/.well-known/security.txt).

A useful report includes:

- the URL, API endpoint or file involved, and the commit or image tag if you
  tested something other than the live site
- steps to reproduce, or a minimal proof of concept (a request, a crafted
  `.ckl` / `.cklb` / XML file, a script)
- what an attacker gains and what they need to start with
- whether you want to be credited, and under what name

## What to expect

This is a spare-time project, so these are targets, not guarantees:

| Step | Target |
|---|---|
| Acknowledge your report | within 7 days |
| Initial assessment (valid? severity?) | within 14 days |
| Fix for critical / high severity | within 30 days of confirmation |
| Fix for medium / low severity | next regular release |

You'll be kept informed while the report is open. Once a fix is deployed, a
GitHub Security Advisory is published (with a CVE where one is warranted), and
you are credited unless you'd rather not be. Please allow up to **90 days** from
your report before disclosing publicly, or less if a fix ships sooner. If a
vulnerability is being actively exploited, say so and it will be handled first.

## Supported versions

There are no long-lived release branches. Fixes land on `master` and deploy to
the live site.

| Target | Supported |
|---|---|
| cyber.trackr.live (live site) | ✅ |
| `master` branch | ✅ |
| Latest monthly Docker image (`cyber-trackr:<YYYY-MM>`) | ✅ |
| Older Docker images | ❌ (rebuild from `master` with `bin/build-image.sh`) |
| Forks and self-modified deployments | ❌ |

## Scope

**In scope**

- The live site and its JSON API (`/api/...`)
- Browser-side tools that parse untrusted files: the CKL / CKLB viewer, report
  generator, STIG Wizard and RMF plan generator (e.g. XSS, XXE or prototype
  pollution from a crafted checklist or XML file)
- Server-side handling of user input: routing, search, path handling around the
  STIG / SCAP archive (path traversal), generated downloads (DOCX, ZIP, XLSX)
- Security headers and policies the site sets on purpose (CSP, HSTS, framing,
  rate limiting) when they can be bypassed
- The Docker image and its nginx / PHP-FPM configuration
- The repository's GitHub Actions workflows (e.g. untrusted input reaching a
  privileged workflow)

**Out of scope**

- Accuracy of DISA, NIST or CISA content. Report errors in STIG, SCAP, CCI,
  800-53 or KEV data as a regular issue, or to the publishing agency.
- Volumetric denial of service, load testing, or anything that degrades the
  site for other users
- Reports from automated scanners without a demonstrated, exploitable impact
- Missing headers or "best practice" findings with no concrete attack
- Clickjacking on pages with no state-changing actions, self-XSS, logout CSRF
- Vulnerabilities in dependencies that this project doesn't use in an exploitable
  way (please report those upstream; a heads-up is still appreciated)
- Social engineering, physical attacks, and the hosting provider's infrastructure

## Testing guidelines

Good-faith research is welcome. Please:

- test against your own instance (run the Docker image or a local checkout)
  wherever you can, rather than the live site
- keep any testing against cyber.trackr.live low-volume, and stop as soon as you
  have confirmed the issue
- don't access, modify or delete data that isn't yours, and don't try to keep
  access after confirming a vulnerability
- don't run automated scanners at a rate that trips the site's rate limiting

Research done in line with this policy is considered authorized. It won't be
reported to anyone or pursued legally, and if a third party complains about it,
it will be made clear that you acted within this policy.

## Security practices in this repository

- Psalm taint analysis and CodeQL run on every push and pull request to `master`,
  and weekly; findings appear under *Security → Code scanning*.
- Third-party GitHub Actions are pinned to full commit SHAs.
- Only committed code is deployed (`bin/ship.sh` refuses to ship uncommitted
  changes).
- The site serves a Content-Security-Policy, HSTS, `X-Frame-Options: DENY` and an
  RFC 9116 `security.txt`; end-to-end tests check that these hold.
