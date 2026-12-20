# Contributing

Thanks for helping Bangladesh F-commerce sellers file cleaner courier claims.

## Ground rules

- Keep the tool offline and dependency-free unless a dependency is clearly worth it.
- Do not add a hard-coded courier policy database. Claim windows, rates, caps,
  and exclusions change and must remain seller-supplied inputs.
- Use fictional sample data only. Never commit real tracking IDs, phone numbers,
  addresses, invoices, photos, or customer statements.
- Add or update tests for every behavior change.

## Development

```bash
python -m unittest discover -s tests -v
python -m compileall courier_claim_pack tests
python -m courier_claim_pack check examples/claim.json --as-of 2026-12-20
```

Open an issue first for a new issue type or evidence type so the readiness
rules can be discussed before code lands.
