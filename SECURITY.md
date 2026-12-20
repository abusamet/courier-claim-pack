# Security Policy

Courier Claim Pack runs locally, has no network calls, and needs no API keys.
Evidence files are hashed locally and copied only when `--copy-evidence` is
explicitly used.

## Reporting a vulnerability

Please open a GitHub issue with a minimal fictional reproduction. Do not attach
real claim packs, tracking IDs, invoices, customer data, or evidence files.

## Data safety

- Treat generated claim packs as private business records.
- Review EN/BN drafts before sending; remove personal data the courier does
  not need.
- A SHA-256 manifest proves a file matches the hashed copy. It does not prove
  the underlying claim is valid.
