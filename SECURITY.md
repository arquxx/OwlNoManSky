# Security Policy

## Reporting a Vulnerability

Please report security issues privately via GitHub Security Advisories on [arquxx/OwlNoManSky](https://github.com/arquxx/OwlNoManSky/security/advisories).

## Security Design

- All archive extraction (`.zip`, `.7z`, `.tar.gz`) validates against path traversal (zip-slip), symlinks, absolute paths, excessive file counts, and decompression bombs.
- Companion tool downloads verify SHA-256 digests when supplied by GitHub Releases or sidecar `SHA256SUMS` files.
- External URL launching only allows `https`, `http`, `steam`, and `goggalaxy` schemes.
- Linux Optimizer never executes `sudo` automatically.
- Crash Guard executes dry-run previews before every mutating action and records rollback metadata.
