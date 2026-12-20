# Automation Workflow — Daily Claim Guard

Use this workflow with a scheduler, spreadsheet export, or agent runner. It is
designed for human approval before anything is sent to a courier or customer.

## Inputs

- A CSV export with one row per claim. Start from:

```bash
python -m courier_claim_pack template --format csv > claims.csv
```

- Seller-supplied merchant terms for each courier: claim window, compensation
  rate, cap, and exclusions. Store them in the CSV columns; do not hard-code a
  guessed policy into prompts or scripts.

## Daily run

```bash
python -m courier_claim_pack batch claims.csv --format csv > claim-report.csv
python -m courier_claim_pack batch claims.csv --strict
```

Route the report like this:

| Status | Human action |
| --- | --- |
| `ready` | Review and file in the courier panel/email today. Record the claim reference. |
| `ready_deadline_unverified` | Verify the claim window from merchant terms, then file. |
| `needs_evidence` | Collect the named critical evidence; if due soon, file first and supplement if allowed. |
| `blocked` | Fix errors, duplicate IDs, overdue handling, or missing critical proof before filing. |

## Pack generation

For one claim JSON file:

```bash
python -m courier_claim_pack pack claim.json --out claim-pack --copy-evidence
```

Send only the files the courier requests. Keep the full pack, SHA-256 manifest,
and customer statement in the seller's own records.

## Agent guardrails

- The agent may prepare, summarize, and draft.
- The agent must not log in to a courier panel, submit a claim, message a
  customer, or promise compensation without explicit human approval.
- If a deadline is unknown, say so. Never convert an unknown deadline into a
  reassuring date.
- If evidence is missing, name it exactly. Never generate substitute evidence.
