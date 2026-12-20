<p align="center">
  <img src="assets/banner.svg" alt="Courier Claim Pack" width="100%">
</p>

<h1 align="center">Courier Claim Pack</h1>

<p align="center">
  <strong>Turn a lost or damaged parcel into a file-ready claim pack — evidence, deadline, value, and EN/BN drafts included.</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-d4af37.svg" alt="License: MIT"></a>
  <a href="https://github.com/abusamet/courier-claim-pack/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/abusamet/courier-claim-pack/ci.yml?branch=main&label=CI" alt="CI"></a>
  <img src="https://img.shields.io/badge/Version-0.1.0-0b2447.svg" alt="Version 0.1.0">
  <img src="https://img.shields.io/badge/Python-3.9%2B-3776ab.svg" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/PRs-Welcome-brightgreen.svg" alt="PRs Welcome">
</p>

Courier Claim Pack is an offline Python CLI and library for Bangladesh
F-commerce sellers. It checks whether a courier claim is actually ready to
file, names the missing proof, guards the deadline from **your own merchant
terms**, estimates value exposure without inventing courier policy, and writes
a clean claim pack with English and Bangla message drafts.

<p align="center">
  <img src="assets/preview.svg" alt="Courier Claim Pack report preview" width="86%">
</p>

## Why This Exists

A parcel problem becomes a money problem in three quiet ways:

1. **Evidence is scattered.** The booking receipt is in one panel, tracking in
   another screenshot, damage photos in a customer chat, and the invoice in a
   spreadsheet.
2. **Deadlines are guessed.** Sellers often discover a claim window after it
   has already closed, or rely on a remembered rule that may not match their
   merchant agreement.
3. **Declared value is forgotten.** A product worth BDT 4,800 but declared at
   BDT 4,500 may not recover the full product value, and fragile/liquid
   exclusions can change the outcome.

Generic carrier-claim helpers often focus on policy lookup for large
international carriers. Courier Claim Pack takes the opposite approach for
local sellers: no scraping, no policy database, no submission automation. You
enter the terms from your own agreement; the tool makes the evidence and math
auditable before a human files.

## Key Features

- **Issue-specific evidence rules** for `lost`, `damaged`, `partial_loss`,
  `delivered_not_received`, `return_not_received`, and `delayed` parcels.
- **Readiness score, grade, and status**: `ready`,
  `ready_deadline_unverified`, `needs_evidence`, or `blocked`.
- **Deadline guard** from seller-supplied `claim_window_days`, with
  `open`, `due_soon`, `overdue`, and explicit `unknown` states.
- **Honest value math**: value basis, claimed amount, and estimate from
  seller-supplied compensation rate/cap are reported separately.
- **Declared-value exposure warnings** when declared value is missing or below
  product value.
- **Fragile / liquid / perishable flags** that trigger an exclusions check
  without pretending to know the courier's rule.
- **Batch CSV assessment** with duplicate claim ID and tracking ID detection.
- **SHA-256 evidence manifest** for local files, including duplicate-file and
  missing-file detection. Panel references are recorded as references, not
  falsely verified.
- **Claim-pack generation**: Markdown assessment, JSON assessment, evidence
  manifest, courier messages in English/Bangla, and customer updates in
  English/Bangla.
- **Agent-ready prompts** for claim preparation, review, and daily automation
  with human approval before sending.
- **Zero dependencies, zero network calls, zero API keys.**

## Architecture

<p align="center">
  <img src="assets/architecture.svg" alt="Courier Claim Pack architecture" width="100%">
</p>

```text
Claim JSON / CSV
      │
      ▼
Validation ──► Evidence rules ──► Deadline + duplicate checks
      │                                  │
      └────────► Value basis / estimate ◄┘
                          │
                          ▼
              Readiness report + claim pack
              (Markdown, JSON, EN/BN drafts,
               SHA-256 evidence manifest)
```

## Quick Start

Requires Python 3.9 or newer. No package installation is required to run the
examples from a clone:

```bash
git clone https://github.com/abusamet/courier-claim-pack.git
cd courier-claim-pack

python -m courier_claim_pack check examples/claim.json --as-of 2026-12-20
```

Expected output for the fictional demo claim:

```text
Courier claim readiness: DEMO-001
Courier: Example Courier | Tracking: DEMO-TRACK-001
Issue: Damaged parcel
Status: ready | Grade: A | Score: 100.0/100
Deadline: 2026-12-23 (open, 3 day(s) remaining)
Claimed amount: BDT 2,720
Estimate from your supplied terms: BDT 1,420
```

Assess a batch:

```bash
python -m courier_claim_pack batch examples/claims.csv --as-of 2026-12-20
python -m courier_claim_pack batch examples/claims.csv --as-of 2026-12-20 --format csv
```

Generate a claim pack:

```bash
python -m courier_claim_pack pack examples/claim.json \
  --out /tmp/courier-claim-pack-demo \
  --as-of 2026-12-20
```

Copy local evidence files into the pack only when you explicitly want that:

```bash
python -m courier_claim_pack pack examples/claim.json \
  --out /tmp/courier-claim-pack-demo \
  --as-of 2026-12-20 \
  --copy-evidence \
  --force
```

Create your own template:

```bash
python -m courier_claim_pack template --format json > claim.json
python -m courier_claim_pack template --format csv > claims.csv
```

Use strict mode in scripts or CI-style checks:

```bash
python -m courier_claim_pack batch claims.csv --strict
# exit 0: every claim is ready or ready with deadline unverified
# exit 2: at least one claim is blocked or needs evidence
# exit 1: input could not be read or parsed
```

## Claim Input

Minimal JSON:

```json
{
  "claim_id": "DEMO-001",
  "courier": "Example Courier",
  "tracking_id": "DEMO-TRACK-001",
  "issue_type": "damaged",
  "booked_date": "2026-12-12",
  "incident_date": "2026-12-15",
  "discovered_date": "2026-12-16",
  "claim_window_days": 7,
  "declared_value_bdt": 4500,
  "product_value_bdt": 4800,
  "repair_cost_bdt": 2600,
  "delivery_charge_bdt": 120,
  "compensation_rate_percent": 50,
  "compensation_cap_bdt": 3000,
  "include_delivery_charge": true,
  "fragile": true,
  "evidence": [
    {"type": "booking_receipt", "reference": "evidence/booking-receipt.txt"},
    {"type": "tracking_history", "reference": "evidence/tracking-history.txt"},
    {"type": "invoice", "reference": "evidence/invoice.txt"},
    {"type": "declared_value_proof", "reference": "evidence/declared-value.txt"},
    {"type": "damage_photo", "reference": "evidence/damage-note.txt"},
    {"type": "packaging_photo", "reference": "evidence/packaging-note.txt"}
  ]
}
```

All sample data is fictional. Replace the claim window, rate, and cap with
values from your own merchant agreement or courier panel. If a term is unknown,
leave it empty; the report will say the deadline or estimate is unverified
instead of guessing.

See [docs/claim-fields.md](docs/claim-fields.md) for every field and evidence
type.

## Library Use

```python
from datetime import date

from courier_claim_pack import assess_claim, claim_from_mapping

claim = claim_from_mapping({
    "claim_id": "DEMO-001",
    "courier": "Example Courier",
    "tracking_id": "DEMO-TRACK-001",
    "issue_type": "lost",
    "booked_date": "2026-12-12",
    "discovered_date": "2026-12-16",
    "claim_window_days": 7,
    "declared_value_bdt": 4500,
    "product_value_bdt": 4800,
    "evidence": [
        "booking_receipt",
        "tracking_history",
        "invoice",
        "declared_value_proof",
    ],
})

assessment = assess_claim(claim, as_of=date(2026, 12, 20))
print(assessment.status, assessment.readiness_score)
print(assessment.missing_recommended)
```

## Agentic Prompts & Automation

The `prompts/` directory contains ready-to-use agent instructions:

- [`prompts/system_agent.md`](prompts/system_agent.md) — claim-preparation
  agent rules: supplied facts only, no invented policy, no fabricated evidence.
- [`prompts/claim_review.md`](prompts/claim_review.md) — final human/agent
  review before filing.
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) — daily
  batch guard with routing by status and human approval before sending.

Optional local defaults are documented in [`.env.example`](.env.example). No
API keys are needed.

## Honest Limitations

- This tool does **not** know any courier's current policy. Claim windows,
  rates, caps, and exclusions must come from your own merchant terms.
- A readiness score measures evidence completeness against this project's
  rules. It does not prove courier liability or guarantee compensation.
- A SHA-256 manifest proves a local file matches the hashed copy. It does not
  prove a photo is authentic or that a panel reference exists.
- The tool never logs in to a courier panel, submits a claim, messages a
  customer, or scrapes tracking pages.
- Legal or consumer-rights escalation is outside the scope of this tool.

## Roadmap

- More issue types only where evidence rules are clearly distinct.
- Optional spreadsheet-friendly evidence reference columns.
- Additional Bangla report labels.
- Pack verification command that re-hashes copied evidence against the manifest.

## Contributing

Contributions are welcome. Please use fictional data only, add tests for
behavior changes, and do not add hard-coded courier policy. See
[CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT © 2026 Abu Samet Ibna Haque. See [LICENSE](LICENSE).
