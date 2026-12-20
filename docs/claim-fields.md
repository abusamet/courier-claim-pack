# Claim Fields

| Field | Meaning |
| --- | --- |
| `claim_id` | Seller's internal claim ID. |
| `courier` | Courier name as shown in the merchant account. |
| `tracking_id` | Tracking or consignment ID. |
| `issue_type` | `lost`, `damaged`, `partial_loss`, `delivered_not_received`, `return_not_received`, or `delayed`. |
| `booked_date`, `incident_date`, `discovered_date` | ISO dates (`YYYY-MM-DD`). |
| `claim_window_days` | Claim window from the seller's own merchant terms. Leave empty if unverified. |
| `declared_value_bdt` | Value declared at booking. |
| `product_value_bdt` | Product value supported by invoice. |
| `loss_amount_bdt` | Missing-item value for partial loss. |
| `repair_cost_bdt` | Repair estimate/invoice for damage. |
| `delivery_charge_bdt` | Delivery charge paid or charged. |
| `compensation_rate_percent` | Rate from seller-supplied terms, if known. |
| `compensation_cap_bdt` | Cap from seller-supplied terms, if known. |
| `include_delivery_charge` | Whether the claim asks for delivery charge in addition to goods value. |
| `fragile`, `liquid`, `perishable` | Packaging/exclusion review flags. |
| `evidence` | Evidence types, or objects with `type`, `reference`, `note`, and `captured_at`. |

Evidence references may be local file paths or panel references such as
`panel:attachment-12`. Local files are hashed with SHA-256; panel references
are recorded without pretending they were verified.
