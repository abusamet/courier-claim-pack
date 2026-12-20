# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Abu Samet Ibna Haque
"""Offline claim-readiness logic.

The module deliberately contains no courier policy database.  Claim windows,
compensation rates, and caps are inputs supplied by the seller from their own
merchant agreement or panel, so the tool cannot invent an entitlement.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .models import Assessment, Claim, EvidenceItem, Finding

ISSUE_TYPES = (
    "lost",
    "damaged",
    "partial_loss",
    "delivered_not_received",
    "return_not_received",
    "delayed",
)

EVIDENCE_LABELS: Dict[str, str] = {
    "booking_receipt": "Booking receipt / consignment record",
    "tracking_history": "Tracking history screenshot or export",
    "invoice": "Product invoice / purchase proof",
    "declared_value_proof": "Declared-value proof from booking",
    "packing_photo": "Packed parcel photo before dispatch",
    "label_photo": "Parcel label photo",
    "product_photo": "Product photo before dispatch",
    "damage_photo": "Damage photos",
    "packaging_photo": "Outer packaging condition photos",
    "unboxing_video": "Unboxing video",
    "customer_statement": "Customer statement",
    "handover_evidence": "Handover / proof-of-delivery evidence",
    "return_receipt": "Return receipt or return tracking record",
    "repair_estimate": "Repair estimate or repair invoice",
    "weight_record": "Weight record",
    "chat_screenshot": "Customer/courier chat screenshot",
    "claim_form": "Courier claim form",
}

_COMMON_CRITICAL = ["booking_receipt", "tracking_history", "invoice"]

REQUIREMENTS: Dict[str, Dict[str, List[str]]] = {
    "lost": {
        "critical": _COMMON_CRITICAL + ["declared_value_proof"],
        "recommended": ["packing_photo", "label_photo", "weight_record", "chat_screenshot"],
    },
    "damaged": {
        "critical": _COMMON_CRITICAL
        + ["declared_value_proof", "damage_photo", "packaging_photo"],
        "recommended": [
            "unboxing_video",
            "packing_photo",
            "repair_estimate",
            "customer_statement",
        ],
    },
    "partial_loss": {
        "critical": _COMMON_CRITICAL
        + ["declared_value_proof", "product_photo", "weight_record", "unboxing_video"],
        "recommended": ["packing_photo", "label_photo", "customer_statement", "damage_photo"],
    },
    "delivered_not_received": {
        "critical": _COMMON_CRITICAL + ["customer_statement"],
        "recommended": [
            "handover_evidence",
            "chat_screenshot",
            "label_photo",
            "packing_photo",
        ],
    },
    "return_not_received": {
        "critical": _COMMON_CRITICAL + ["return_receipt"],
        "recommended": ["packing_photo", "weight_record", "chat_screenshot", "label_photo"],
    },
    "delayed": {
        "critical": ["booking_receipt", "tracking_history", "customer_statement"],
        "recommended": ["invoice", "chat_screenshot", "label_photo"],
    },
}

_ISSUE_ALIASES = {
    "loss": "lost",
    "missing": "lost",
    "damage": "damaged",
    "broken": "damaged",
    "partial": "partial_loss",
    "shortage": "partial_loss",
    "fake_delivery": "delivered_not_received",
    "delivered_but_not_received": "delivered_not_received",
    "return_missing": "return_not_received",
    "late": "delayed",
    "delay": "delayed",
}

_EVIDENCE_ALIASES = {
    "booking": "booking_receipt",
    "consignment": "booking_receipt",
    "tracking": "tracking_history",
    "tracking_screenshot": "tracking_history",
    "purchase_invoice": "invoice",
    "declared_value": "declared_value_proof",
    "packed_photo": "packing_photo",
    "parcel_photo": "packing_photo",
    "label": "label_photo",
    "damage_photos": "damage_photo",
    "packaging_photos": "packaging_photo",
    "unboxing": "unboxing_video",
    "customer_message": "customer_statement",
    "pod": "handover_evidence",
    "proof_of_delivery": "handover_evidence",
    "return_tracking": "return_receipt",
    "repair_invoice": "repair_estimate",
    "weight": "weight_record",
    "chat": "chat_screenshot",
}

_FIELD_ALIASES = {
    "consignment_id": "tracking_id",
    "tracking": "tracking_id",
    "issue": "issue_type",
    "product": "product_name",
    "declared_value": "declared_value_bdt",
    "product_value": "product_value_bdt",
    "loss_amount": "loss_amount_bdt",
    "repair_cost": "repair_cost_bdt",
    "delivery_charge": "delivery_charge_bdt",
    "cod_amount": "cod_amount_bdt",
    "compensation_rate": "compensation_rate_percent",
    "compensation_cap": "compensation_cap_bdt",
    "claim_window": "claim_window_days",
}


def normalize_issue(value: Any) -> str:
    text = re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().lower()).strip("_")
    return _ISSUE_ALIASES.get(text, text)


def normalize_evidence_type(value: Any) -> str:
    text = re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().lower()).strip("_")
    return _EVIDENCE_ALIASES.get(text, text)


def parse_date(value: Any, field_name: str) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()
    try:
        return date.fromisoformat(text[:10])
    except ValueError as exc:
        raise ValueError(f"{field_name} must be an ISO date (YYYY-MM-DD): {value!r}") from exc


def parse_money(value: Any, field_name: str) -> Optional[float]:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "").replace("৳", "").replace("BDT", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a number: {value!r}") from exc


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def parse_int(value: Any, field_name: str) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).replace(",", "")))
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a whole number: {value!r}") from exc


def _parse_evidence(raw: Any) -> List[EvidenceItem]:
    items: List[EvidenceItem] = []
    if raw is None or raw == "":
        return items
    if isinstance(raw, str):
        parts = [p.strip() for p in re.split(r"[;|]", raw) if p.strip()]
        return [EvidenceItem(normalize_evidence_type(p)) for p in parts]
    if isinstance(raw, Mapping):
        raw = [raw]
    if not isinstance(raw, Sequence):
        raise ValueError("evidence must be a list or a semicolon-separated string")
    for entry in raw:
        if isinstance(entry, str):
            items.append(EvidenceItem(normalize_evidence_type(entry)))
        elif isinstance(entry, Mapping):
            evidence_type = entry.get("type") or entry.get("evidence_type") or ""
            items.append(
                EvidenceItem(
                    evidence_type=normalize_evidence_type(evidence_type),
                    reference=str(entry.get("reference") or entry.get("path") or ""),
                    note=str(entry.get("note") or ""),
                    captured_at=parse_date(entry.get("captured_at"), "evidence.captured_at"),
                )
            )
        else:
            raise ValueError("each evidence entry must be a string or an object")
    return [item for item in items if item.evidence_type]


def claim_from_mapping(raw: Mapping[str, Any]) -> Claim:
    data: Dict[str, Any] = {}
    for key, value in raw.items():
        normalized_key = re.sub(r"[^a-z0-9]+", "_", str(key).strip().lower()).strip("_")
        data[_FIELD_ALIASES.get(normalized_key, normalized_key)] = value

    return Claim(
        claim_id=str(data.get("claim_id") or "").strip(),
        courier=str(data.get("courier") or "").strip(),
        tracking_id=str(data.get("tracking_id") or "").strip(),
        issue_type=normalize_issue(data.get("issue_type")),
        product_name=str(data.get("product_name") or "").strip(),
        booked_date=parse_date(data.get("booked_date"), "booked_date"),
        incident_date=parse_date(data.get("incident_date"), "incident_date"),
        discovered_date=parse_date(data.get("discovered_date"), "discovered_date"),
        claim_window_days=parse_int(data.get("claim_window_days"), "claim_window_days"),
        declared_value_bdt=parse_money(data.get("declared_value_bdt"), "declared_value_bdt"),
        product_value_bdt=parse_money(data.get("product_value_bdt"), "product_value_bdt"),
        loss_amount_bdt=parse_money(data.get("loss_amount_bdt"), "loss_amount_bdt"),
        repair_cost_bdt=parse_money(data.get("repair_cost_bdt"), "repair_cost_bdt"),
        delivery_charge_bdt=parse_money(data.get("delivery_charge_bdt"), "delivery_charge_bdt"),
        cod_amount_bdt=parse_money(data.get("cod_amount_bdt"), "cod_amount_bdt"),
        compensation_rate_percent=parse_money(
            data.get("compensation_rate_percent"), "compensation_rate_percent"
        ),
        compensation_cap_bdt=parse_money(data.get("compensation_cap_bdt"), "compensation_cap_bdt"),
        include_delivery_charge=parse_bool(data.get("include_delivery_charge")),
        fragile=parse_bool(data.get("fragile")),
        liquid=parse_bool(data.get("liquid")),
        perishable=parse_bool(data.get("perishable")),
        evidence=_parse_evidence(data.get("evidence")),
        notes=str(data.get("notes") or "").strip(),
    )


def load_claim_json(path: Path) -> Claim:
    with path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)
    if not isinstance(raw, Mapping):
        raise ValueError("claim JSON must be an object")
    return claim_from_mapping(raw)


def load_claims_csv(path: Path) -> List[Claim]:
    claims: List[Claim] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row")
        for row_number, row in enumerate(reader, start=2):
            if not any(str(v or "").strip() for v in row.values()):
                continue
            try:
                claims.append(claim_from_mapping(row))
            except ValueError as exc:
                raise ValueError(f"CSV row {row_number}: {exc}") from exc
    return claims


def _money_basis(claim: Claim) -> Optional[float]:
    declared = claim.declared_value_bdt
    product = claim.product_value_bdt
    capped_product: Optional[float]
    if declared is not None and product is not None:
        capped_product = min(declared, product)
    else:
        capped_product = declared if declared is not None else product

    if claim.issue_type == "damaged" and claim.repair_cost_bdt is not None:
        return claim.repair_cost_bdt
    if claim.issue_type == "partial_loss" and claim.loss_amount_bdt is not None:
        return claim.loss_amount_bdt
    if claim.issue_type == "delayed":
        return claim.delivery_charge_bdt
    return capped_product


def _value_estimates(claim: Claim) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    basis = _money_basis(claim)
    if basis is None:
        return None, None, None
    delivery = claim.delivery_charge_bdt or 0.0
    claimed = basis
    if claim.include_delivery_charge and claim.issue_type != "delayed":
        claimed += delivery

    estimate: Optional[float] = None
    if claim.compensation_rate_percent is not None or claim.compensation_cap_bdt is not None:
        estimate = basis
        if claim.compensation_rate_percent is not None:
            estimate = basis * claim.compensation_rate_percent / 100.0
        if claim.compensation_cap_bdt is not None:
            estimate = min(estimate, claim.compensation_cap_bdt)
        if claim.include_delivery_charge and claim.issue_type != "delayed":
            estimate += delivery
    return basis, claimed, estimate


def build_evidence_manifest(
    claim: Claim, base_dir: Optional[Path] = None
) -> List[Dict[str, Any]]:
    """Hash local evidence files without copying or uploading them."""

    manifest: List[Dict[str, Any]] = []
    seen_hashes: Dict[str, str] = {}
    for item in claim.evidence:
        entry: Dict[str, Any] = {
            "type": item.evidence_type,
            "reference": item.reference,
            "exists": None,
            "size_bytes": None,
            "sha256": None,
            "duplicate_of": None,
        }
        if item.reference:
            candidate = Path(item.reference).expanduser()
            if not candidate.is_absolute() and base_dir is not None:
                candidate = base_dir / candidate
            if candidate.is_file():
                digest = hashlib.sha256()
                size = 0
                with candidate.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        size += len(chunk)
                        digest.update(chunk)
                sha256 = digest.hexdigest()
                entry.update({"exists": True, "size_bytes": size, "sha256": sha256})
                if sha256 in seen_hashes:
                    entry["duplicate_of"] = seen_hashes[sha256]
                else:
                    seen_hashes[sha256] = item.evidence_type
            elif re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]+:", item.reference):
                # Panel references and URLs are recorded, not treated as local files.
                entry["exists"] = None
            elif "/" in item.reference or "\\" in item.reference or "." in Path(item.reference).name:
                entry["exists"] = False
        manifest.append(entry)
    return manifest


def assess_claim(
    claim: Claim,
    as_of: Optional[date] = None,
    base_dir: Optional[Path] = None,
    hash_evidence: bool = True,
) -> Assessment:
    as_of = as_of or date.today()
    findings: List[Finding] = []

    if not claim.claim_id:
        findings.append(Finding("error", "missing_claim_id", "Claim ID is missing.", "Add your internal claim ID."))
    if not claim.courier:
        findings.append(Finding("error", "missing_courier", "Courier name is missing.", "Add the courier name exactly as shown in your merchant account."))
    if not claim.tracking_id:
        findings.append(Finding("error", "missing_tracking_id", "Tracking / consignment ID is missing.", "Add the tracking or consignment ID before filing."))
    if claim.issue_type not in ISSUE_TYPES:
        findings.append(
            Finding(
                "error",
                "invalid_issue_type",
                f"Unsupported issue_type: {claim.issue_type or '(empty)'}",
                "Use one of: " + ", ".join(ISSUE_TYPES),
            )
        )

    money_fields = {
        "declared_value_bdt": claim.declared_value_bdt,
        "product_value_bdt": claim.product_value_bdt,
        "loss_amount_bdt": claim.loss_amount_bdt,
        "repair_cost_bdt": claim.repair_cost_bdt,
        "delivery_charge_bdt": claim.delivery_charge_bdt,
        "cod_amount_bdt": claim.cod_amount_bdt,
        "compensation_cap_bdt": claim.compensation_cap_bdt,
    }
    for field_name, value in money_fields.items():
        if value is not None and value < 0:
            findings.append(Finding("error", "negative_amount", f"{field_name} cannot be negative.", "Correct the amount."))
    if claim.compensation_rate_percent is not None and not 0 <= claim.compensation_rate_percent <= 100:
        findings.append(Finding("error", "invalid_rate", "compensation_rate_percent must be between 0 and 100.", "Enter the rate from your own merchant terms."))
    if claim.claim_window_days is not None and claim.claim_window_days < 0:
        findings.append(Finding("error", "invalid_claim_window", "claim_window_days cannot be negative.", "Enter the claim window from your own merchant terms."))

    dated = [
        ("booked_date", claim.booked_date),
        ("incident_date", claim.incident_date),
        ("discovered_date", claim.discovered_date),
    ]
    for field_name, value in dated:
        if value is not None and value > as_of:
            findings.append(Finding("warning", "future_date", f"{field_name} is after the assessment date.", "Check the date; future-dated evidence weakens a claim."))
    if claim.booked_date and claim.incident_date and claim.incident_date < claim.booked_date:
        findings.append(Finding("error", "date_order", "incident_date is before booked_date.", "Correct the booking or incident date."))
    if claim.incident_date and claim.discovered_date and claim.discovered_date < claim.incident_date:
        findings.append(Finding("warning", "date_order", "discovered_date is before incident_date.", "Check which date the problem was first known."))
    if not claim.booked_date:
        findings.append(Finding("warning", "missing_booked_date", "Booked date is missing.", "Add the booking date from the consignment record."))
    if not claim.incident_date and not claim.discovered_date:
        findings.append(Finding("warning", "missing_incident_date", "Incident/discovered date is missing.", "Add the date the loss, damage, or non-delivery was known."))

    requirements = REQUIREMENTS.get(claim.issue_type, {"critical": _COMMON_CRITICAL, "recommended": []})
    required = list(dict.fromkeys(requirements["critical"]))
    recommended = [item for item in dict.fromkeys(requirements["recommended"]) if item not in required]
    present = sorted(set(claim.evidence_types()))
    missing_critical = [item for item in required if item not in present]
    missing_recommended = [item for item in recommended if item not in present]
    unknown_evidence = [item for item in present if item not in EVIDENCE_LABELS]
    for item in unknown_evidence:
        findings.append(Finding("warning", "unknown_evidence_type", f"Unknown evidence type: {item}", "Use a documented evidence type so readiness scoring can count it."))

    total_weight = len(required) * 3 + len(recommended)
    earned_weight = (len(required) - len(missing_critical)) * 3 + (
        len(recommended) - len(missing_recommended)
    )
    score = (earned_weight / total_weight * 100.0) if total_weight else 0.0

    basis_date = claim.discovered_date or claim.incident_date or claim.booked_date
    deadline_date: Optional[date] = None
    days_remaining: Optional[int] = None
    if claim.claim_window_days is None:
        deadline_status = "unknown"
        findings.append(
            Finding(
                "warning",
                "deadline_unverified",
                "Claim deadline is unverified because claim_window_days was not supplied.",
                "Check your merchant agreement/panel and enter the claim window; do not rely on a guessed deadline.",
            )
        )
    elif basis_date is None:
        deadline_status = "unknown"
        findings.append(Finding("warning", "deadline_basis_missing", "Claim window is known but no basis date was supplied.", "Add incident_date or discovered_date."))
    else:
        deadline_date = basis_date + timedelta(days=claim.claim_window_days)
        days_remaining = (deadline_date - as_of).days
        if days_remaining < 0:
            deadline_status = "overdue"
            findings.append(Finding("error", "claim_overdue", f"Claim deadline passed on {deadline_date.isoformat()} based on your supplied window.", "File immediately if the courier still accepts it and record the reason for delay."))
        elif days_remaining <= 2:
            deadline_status = "due_soon"
            findings.append(Finding("warning", "claim_due_soon", f"Claim deadline is {deadline_date.isoformat()} ({days_remaining} day(s) remaining).", "File today; do not wait for optional evidence."))
        else:
            deadline_status = "open"

    if claim.declared_value_bdt is None and claim.issue_type != "delayed":
        findings.append(Finding("warning", "declared_value_missing", "Declared value is missing.", "Add the value declared at booking; compensation may be capped by it."))
    if (
        claim.declared_value_bdt is not None
        and claim.product_value_bdt is not None
        and claim.declared_value_bdt < claim.product_value_bdt
    ):
        findings.append(
            Finding(
                "warning",
                "declared_below_product",
                "Declared value is below product value.",
                "Expect the declared value to limit recovery unless your terms say otherwise.",
            )
        )
    for flag, label in ((claim.fragile, "fragile"), (claim.liquid, "liquid"), (claim.perishable, "perishable")):
        if flag:
            findings.append(
                Finding(
                    "warning",
                    f"{label}_exclusion_check",
                    f"Parcel is marked {label}.",
                    "Verify exclusions and packaging requirements in your own merchant terms before filing.",
                )
            )
    if claim.issue_type == "delivered_not_received" and "handover_evidence" not in present:
        findings.append(
            Finding(
                "info",
                "request_pod",
                "No handover/proof-of-delivery evidence is attached.",
                "Ask the courier for delivery time, location, receiver details, and any handover proof available.",
            )
        )

    manifest = build_evidence_manifest(claim, base_dir=base_dir) if hash_evidence else []
    for entry in manifest:
        if entry.get("exists") is False:
            findings.append(Finding("warning", "evidence_file_missing", f"Evidence file not found: {entry['reference']}", "Fix the path or remove the reference before sending the pack."))
        if entry.get("duplicate_of"):
            findings.append(Finding("warning", "duplicate_evidence_file", f"Evidence {entry['type']} has the same SHA-256 as {entry['duplicate_of']}.", "Check that the same file was not attached twice under different labels."))

    basis, claimed, estimate = _value_estimates(claim)
    if basis is None:
        findings.append(Finding("warning", "value_basis_missing", "Claim value basis could not be calculated.", "Add declared/product/repair/loss value as applicable."))
    if estimate is not None and claim.compensation_cap_bdt is not None and basis is not None:
        uncapped = basis
        if claim.compensation_rate_percent is not None:
            uncapped = basis * claim.compensation_rate_percent / 100.0
        if uncapped > claim.compensation_cap_bdt:
            findings.append(Finding("info", "cap_binding", "Your supplied compensation cap limits the estimate.", "The estimate uses your cap; it is not a courier promise."))

    has_error = any(f.severity == "error" for f in findings)
    if has_error or score < 50 or len(missing_critical) >= 2:
        status = "blocked"
    elif missing_critical or score < 85 or deadline_status == "due_soon":
        status = "needs_evidence"
    elif deadline_status == "unknown":
        status = "ready_deadline_unverified"
    else:
        status = "ready"

    if score >= 90 and not missing_critical:
        grade = "A"
    elif score >= 75:
        grade = "B"
    elif score >= 50:
        grade = "C"
    else:
        grade = "D"

    return Assessment(
        claim=claim,
        as_of=as_of,
        status=status,
        grade=grade,
        readiness_score=score,
        required_evidence=required,
        recommended_evidence=recommended,
        present_evidence=present,
        missing_critical=missing_critical,
        missing_recommended=missing_recommended,
        deadline_date=deadline_date,
        deadline_status=deadline_status,
        days_remaining=days_remaining,
        claimed_amount_bdt=claimed,
        policy_estimate_bdt=estimate,
        value_basis_bdt=basis,
        findings=findings,
        evidence_manifest=manifest,
    )


def assess_batch(
    claims: Iterable[Claim], as_of: Optional[date] = None
) -> List[Assessment]:
    claim_list = list(claims)
    assessments = [assess_claim(claim, as_of=as_of, hash_evidence=False) for claim in claim_list]
    claim_counts = Counter(c.claim_id for c in claim_list if c.claim_id)
    tracking_counts = Counter(c.tracking_id for c in claim_list if c.tracking_id)
    for assessment in assessments:
        duplicate = False
        if claim_counts.get(assessment.claim.claim_id, 0) > 1:
            duplicate = True
            assessment.findings.append(Finding("warning", "duplicate_claim_id", "Claim ID appears more than once in this batch.", "Check for a duplicate filing before submitting."))
        if tracking_counts.get(assessment.claim.tracking_id, 0) > 1:
            duplicate = True
            assessment.findings.append(Finding("warning", "duplicate_tracking_id", "Tracking ID appears more than once in this batch.", "Confirm these are separate claim events, not duplicate submissions."))
        if duplicate and assessment.status == "ready":
            assessment.status = "needs_evidence"
    return assessments


def format_bdt(value: Optional[float]) -> str:
    if value is None:
        return "unknown"
    if float(value).is_integer():
        return f"BDT {value:,.0f}"
    return f"BDT {value:,.2f}"
