# Security Policy

## Supported versions

Security fixes target the current public release and the `main` branch.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting for this repository:

https://github.com/isesword/Listract/security/advisories

Do not open a public issue for a vulnerability that could put users at risk. Include:

- affected version and runtime (Python or Go);
- a minimal HTML input or reproduction steps;
- expected and actual behavior;
- any known impact or workaround.

The maintainer will acknowledge the report, investigate, and coordinate disclosure after a fix is available.

## Scope

Listract parses untrusted HTML. The Go and Python runtimes do not fetch URLs themselves; callers should apply their own network policy when supplying HTML. Report parser crashes, excessive CPU or memory use, and unsafe output handling as security issues.
