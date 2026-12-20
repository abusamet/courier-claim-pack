# Examples

All names, tracking IDs, amounts, and evidence files in this folder are fictional.

```bash
python -m courier_claim_pack check examples/claim.json --as-of 2026-12-20
python -m courier_claim_pack batch examples/claims.csv --as-of 2026-12-20
python -m courier_claim_pack pack examples/claim.json --out /tmp/courier-claim-pack-demo --as-of 2026-12-20
```

Replace the claim window, compensation rate, and cap with values from your own
merchant agreement or courier panel. This project does not ship a courier
policy database.
