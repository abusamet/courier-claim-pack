# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Abu Samet Ibna Haque
"""Typed data models for courier claim assessment."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class EvidenceItem:
    """One piece of claim evidence.

    ``reference`` may be a local file path, a merchant-panel reference, or a
    short note such as ``merchant-panel/attachment-12``.  The tool never
    uploads it anywhere.
    """

    evidence_type: str
    reference: str = ""
    note: str = ""
    captured_at: Optional[date] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.evidence_type,
            "reference": self.reference,
            "note": self.note,
            "captured_at": self.captured_at.isoformat() if self.captured_at else None,
        }


@dataclass
class Claim:
    """A seller's courier claim, using only seller-supplied facts and terms."""

    claim_id: str
    courier: str
    tracking_id: str
    issue_type: str
    product_name: str = ""
    booked_date: Optional[date] = None
    incident_date: Optional[date] = None
    discovered_date: Optional[date] = None
    claim_window_days: Optional[int] = None
    declared_value_bdt: Optional[float] = None
    product_value_bdt: Optional[float] = None
    loss_amount_bdt: Optional[float] = None
    repair_cost_bdt: Optional[float] = None
    delivery_charge_bdt: Optional[float] = None
    cod_amount_bdt: Optional[float] = None
    compensation_rate_percent: Optional[float] = None
    compensation_cap_bdt: Optional[float] = None
    include_delivery_charge: bool = False
    fragile: bool = False
    liquid: bool = False
    perishable: bool = False
    evidence: List[EvidenceItem] = field(default_factory=list)
    notes: str = ""

    def evidence_types(self) -> List[str]:
        return [item.evidence_type for item in self.evidence]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "courier": self.courier,
            "tracking_id": self.tracking_id,
            "issue_type": self.issue_type,
            "product_name": self.product_name,
            "booked_date": self.booked_date.isoformat() if self.booked_date else None,
            "incident_date": self.incident_date.isoformat() if self.incident_date else None,
            "discovered_date": self.discovered_date.isoformat() if self.discovered_date else None,
            "claim_window_days": self.claim_window_days,
            "declared_value_bdt": self.declared_value_bdt,
            "product_value_bdt": self.product_value_bdt,
            "loss_amount_bdt": self.loss_amount_bdt,
            "repair_cost_bdt": self.repair_cost_bdt,
            "delivery_charge_bdt": self.delivery_charge_bdt,
            "cod_amount_bdt": self.cod_amount_bdt,
            "compensation_rate_percent": self.compensation_rate_percent,
            "compensation_cap_bdt": self.compensation_cap_bdt,
            "include_delivery_charge": self.include_delivery_charge,
            "fragile": self.fragile,
            "liquid": self.liquid,
            "perishable": self.perishable,
            "evidence": [item.to_dict() for item in self.evidence],
            "notes": self.notes,
        }


@dataclass(frozen=True)
class Finding:
    severity: str  # error | warning | info
    code: str
    message: str
    action: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "action": self.action,
        }


@dataclass
class Assessment:
    claim: Claim
    as_of: date
    status: str
    grade: str
    readiness_score: float
    required_evidence: List[str]
    recommended_evidence: List[str]
    present_evidence: List[str]
    missing_critical: List[str]
    missing_recommended: List[str]
    deadline_date: Optional[date]
    deadline_status: str
    days_remaining: Optional[int]
    claimed_amount_bdt: Optional[float]
    policy_estimate_bdt: Optional[float]
    value_basis_bdt: Optional[float]
    findings: List[Finding] = field(default_factory=list)
    evidence_manifest: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(f.severity == "error" for f in self.findings)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "claim": self.claim.to_dict(),
            "as_of": self.as_of.isoformat(),
            "status": self.status,
            "grade": self.grade,
            "readiness_score": round(self.readiness_score, 1),
            "required_evidence": self.required_evidence,
            "recommended_evidence": self.recommended_evidence,
            "present_evidence": self.present_evidence,
            "missing_critical": self.missing_critical,
            "missing_recommended": self.missing_recommended,
            "deadline_date": self.deadline_date.isoformat() if self.deadline_date else None,
            "deadline_status": self.deadline_status,
            "days_remaining": self.days_remaining,
            "claimed_amount_bdt": self.claimed_amount_bdt,
            "policy_estimate_bdt": self.policy_estimate_bdt,
            "value_basis_bdt": self.value_basis_bdt,
            "findings": [f.to_dict() for f in self.findings],
            "evidence_manifest": self.evidence_manifest,
        }
