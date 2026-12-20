# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Abu Samet Ibna Haque
"""Human-readable reports, message drafts, and claim-pack writing."""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Sequence

from .core import EVIDENCE_LABELS, format_bdt
from .models import Assessment

ISSUE_LABELS = {
    "lost": "Lost parcel",
    "damaged": "Damaged parcel",
    "partial_loss": "Partial loss / shortage",
    "delivered_not_received": "Marked delivered but not received",
    "return_not_received": "Return parcel not received",
    "delayed": "Delayed delivery",
}

ISSUE_LABELS_BN = {
    "lost": "পার্সেল হারিয়ে গেছে",
    "damaged": "পার্সেল ক্ষতিগ্রস্ত হয়েছে",
    "partial_loss": "আংশিক পণ্য কম পাওয়া গেছে",
    "delivered_not_received": "ডেলিভারি দেখানো হলেও পণ্য পাওয়া যায়নি",
    "return_not_received": "রিটার্ন পার্সেল ফেরত পাওয়া যায়নি",
    "delayed": "ডেলিভারি দেরি হয়েছে",
}


def _label(evidence_type: str) -> str:
    return EVIDENCE_LABELS.get(evidence_type, evidence_type.replace("_", " ").title())


def _deadline_text(assessment: Assessment) -> str:
    if assessment.deadline_date is None:
        return "unknown — verify from your merchant terms"
    return (
        f"{assessment.deadline_date.isoformat()} "
        f"({assessment.deadline_status}, {assessment.days_remaining} day(s) remaining)"
    )


def render_text(assessment: Assessment, language: str = "en") -> str:
    claim = assessment.claim
    if language == "bn":
        lines = [
            f"কুরিয়ার ক্লেইম প্রস্তুতি: {claim.claim_id or '(claim id নেই)'}",
            f"কুরিয়ার: {claim.courier or 'অজানা'} | ট্র্যাকিং: {claim.tracking_id or 'অজানা'}",
            f"সমস্যা: {ISSUE_LABELS_BN.get(claim.issue_type, claim.issue_type)}",
            f"অবস্থা: {assessment.status} | গ্রেড: {assessment.grade} | স্কোর: {assessment.readiness_score:.1f}/100",
            f"শেষ তারিখ: {_deadline_text(assessment)}",
            f"দাবির পরিমাণ: {format_bdt(assessment.claimed_amount_bdt)}",
            f"নিজের দেওয়া শর্ত অনুযায়ী সম্ভাব্য হিসাব: {format_bdt(assessment.policy_estimate_bdt)}",
        ]
    else:
        lines = [
            f"Courier claim readiness: {claim.claim_id or '(missing claim id)'}",
            f"Courier: {claim.courier or 'unknown'} | Tracking: {claim.tracking_id or 'unknown'}",
            f"Issue: {ISSUE_LABELS.get(claim.issue_type, claim.issue_type)}",
            f"Status: {assessment.status} | Grade: {assessment.grade} | Score: {assessment.readiness_score:.1f}/100",
            f"Deadline: {_deadline_text(assessment)}",
            f"Claimed amount: {format_bdt(assessment.claimed_amount_bdt)}",
            f"Estimate from your supplied terms: {format_bdt(assessment.policy_estimate_bdt)}",
        ]
    if assessment.missing_critical:
        lines.append("Missing critical evidence:")
        lines.extend(f"  - {_label(item)}" for item in assessment.missing_critical)
    if assessment.missing_recommended:
        lines.append("Missing recommended evidence:")
        lines.extend(f"  - {_label(item)}" for item in assessment.missing_recommended)
    if assessment.findings:
        lines.append("Findings:")
        for finding in assessment.findings:
            lines.append(f"  [{finding.severity.upper()}] {finding.message}")
            if finding.action:
                lines.append(f"      Action: {finding.action}")
    lines.append("Note: estimates use only terms you supplied; they are not a courier promise.")
    return "\n".join(lines) + "\n"


def render_markdown(assessment: Assessment) -> str:
    claim = assessment.claim
    lines = [
        f"# Courier claim pack — {claim.claim_id or 'missing claim id'}",
        "",
        f"- **Courier:** {claim.courier or 'unknown'}",
        f"- **Tracking / consignment ID:** `{claim.tracking_id or 'unknown'}`",
        f"- **Issue:** {ISSUE_LABELS.get(claim.issue_type, claim.issue_type)}",
        f"- **Product:** {claim.product_name or 'not specified'}",
        f"- **Booked:** {claim.booked_date.isoformat() if claim.booked_date else 'unknown'}",
        f"- **Incident date:** {claim.incident_date.isoformat() if claim.incident_date else 'unknown'}",
        f"- **Discovered date:** {claim.discovered_date.isoformat() if claim.discovered_date else 'unknown'}",
        f"- **Readiness:** {assessment.status} (grade {assessment.grade}, {assessment.readiness_score:.1f}/100)",
        f"- **Deadline:** {_deadline_text(assessment)}",
        f"- **Claimed amount:** {format_bdt(assessment.claimed_amount_bdt)}",
        f"- **Estimate from supplied terms:** {format_bdt(assessment.policy_estimate_bdt)}",
        "",
        "## Evidence checklist",
        "",
    ]
    for item in assessment.required_evidence:
        mark = "x" if item in assessment.present_evidence else " "
        lines.append(f"- [{mark}] **Critical:** {_label(item)}")
    for item in assessment.recommended_evidence:
        mark = "x" if item in assessment.present_evidence else " "
        lines.append(f"- [{mark}] Recommended: {_label(item)}")
    lines.extend(["", "## Findings", ""])
    if assessment.findings:
        for finding in assessment.findings:
            lines.append(f"- **{finding.severity.upper()} — {finding.code}:** {finding.message}")
            if finding.action:
                lines.append(f"  - Action: {finding.action}")
    else:
        lines.append("- No findings.")
    if assessment.evidence_manifest:
        lines.extend(["", "## Evidence manifest", ""])
        for entry in assessment.evidence_manifest:
            sha = entry.get("sha256") or "not hashed"
            lines.append(f"- `{entry['type']}` — {entry.get('reference') or 'no reference'} — SHA-256: `{sha}`")
    lines.extend(
        [
            "",
            "> This pack was prepared offline from seller-supplied facts and terms. "
            "It does not prove courier liability and does not replace the courier's own claim process.",
            "",
        ]
    )
    return "\n".join(lines)


def render_batch_text(assessments: Sequence[Assessment]) -> str:
    lines = [f"Courier claims assessed: {len(assessments)}"]
    for assessment in assessments:
        claim = assessment.claim
        lines.append(
            f"- {claim.claim_id or '(missing id)'} | {claim.tracking_id or '(missing tracking)'} | "
            f"{claim.issue_type} | {assessment.status} | grade {assessment.grade} | "
            f"{assessment.readiness_score:.1f}/100 | deadline {assessment.deadline_status} | "
            f"claimed {format_bdt(assessment.claimed_amount_bdt)}"
        )
    return "\n".join(lines) + "\n"


def render_batch_csv(assessments: Sequence[Assessment]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "claim_id",
            "courier",
            "tracking_id",
            "issue_type",
            "status",
            "grade",
            "readiness_score",
            "deadline_date",
            "deadline_status",
            "days_remaining",
            "claimed_amount_bdt",
            "policy_estimate_bdt",
            "missing_critical",
            "finding_codes",
        ]
    )
    for assessment in assessments:
        claim = assessment.claim
        writer.writerow(
            [
                claim.claim_id,
                claim.courier,
                claim.tracking_id,
                claim.issue_type,
                assessment.status,
                assessment.grade,
                f"{assessment.readiness_score:.1f}",
                assessment.deadline_date.isoformat() if assessment.deadline_date else "",
                assessment.deadline_status,
                assessment.days_remaining if assessment.days_remaining is not None else "",
                assessment.claimed_amount_bdt if assessment.claimed_amount_bdt is not None else "",
                assessment.policy_estimate_bdt if assessment.policy_estimate_bdt is not None else "",
                ";".join(assessment.missing_critical),
                ";".join(f.code for f in assessment.findings),
            ]
        )
    return output.getvalue()


def courier_message_en(assessment: Assessment) -> str:
    claim = assessment.claim
    evidence = ", ".join(_label(item) for item in assessment.present_evidence) or "evidence to be attached"
    return (
        f"Hello {claim.courier or 'Courier Team'},\n\n"
        f"I would like to open a claim for tracking/consignment ID {claim.tracking_id or '[tracking ID]'}.\n"
        f"Issue: {ISSUE_LABELS.get(claim.issue_type, claim.issue_type)}.\n"
        f"Product: {claim.product_name or '[product]'}.\n"
        f"Booked date: {claim.booked_date.isoformat() if claim.booked_date else '[booked date]'}.\n"
        f"Incident/discovered date: {(claim.discovered_date or claim.incident_date).isoformat() if (claim.discovered_date or claim.incident_date) else '[date]'}.\n"
        f"Claimed amount: {format_bdt(assessment.claimed_amount_bdt)}.\n"
        f"Attached evidence: {evidence}.\n\n"
        "Please confirm the claim reference number, the documents still required, "
        "and the expected review timeline under my merchant agreement.\n\n"
        "Thank you."
    )


def courier_message_bn(assessment: Assessment) -> str:
    claim = assessment.claim
    evidence = ", ".join(_label(item) for item in assessment.present_evidence) or "প্রমাণ সংযুক্ত করা হবে"
    incident = claim.discovered_date or claim.incident_date
    return (
        f"আসসালামু আলাইকুম {claim.courier or 'কুরিয়ার টিম'},\n\n"
        f"ট্র্যাকিং/কনসাইনমেন্ট আইডি {claim.tracking_id or '[tracking ID]'} এর জন্য আমি একটি ক্লেইম করতে চাই।\n"
        f"সমস্যা: {ISSUE_LABELS_BN.get(claim.issue_type, claim.issue_type)}।\n"
        f"পণ্য: {claim.product_name or '[product]'}।\n"
        f"বুকিং তারিখ: {claim.booked_date.isoformat() if claim.booked_date else '[booked date]'}।\n"
        f"সমস্যা জানার তারিখ: {incident.isoformat() if incident else '[date]'}।\n"
        f"দাবির পরিমাণ: {format_bdt(assessment.claimed_amount_bdt)}।\n"
        f"সংযুক্ত প্রমাণ: {evidence}।\n\n"
        "অনুগ্রহ করে ক্লেইম রেফারেন্স নম্বর, আর কোন কোন ডকুমেন্ট লাগবে এবং আমার মার্চেন্ট চুক্তি অনুযায়ী "
        "রিভিউতে কত সময় লাগতে পারে তা জানাবেন।\n\n"
        "ধন্যবাদ।"
    )


def customer_update_en(assessment: Assessment) -> str:
    claim = assessment.claim
    return (
        "Hello, we are sorry for the trouble with your parcel. "
        f"We have prepared a courier claim for tracking ID {claim.tracking_id or '[tracking ID]'} "
        f"({ISSUE_LABELS.get(claim.issue_type, claim.issue_type).lower()}). "
        "We will update you after the courier confirms the claim reference and next step. "
        "Please keep the packaging and any photos/video until the claim is closed."
    )


def customer_update_bn(assessment: Assessment) -> str:
    claim = assessment.claim
    return (
        "আসসালামু আলাইকুম, পার্সেলটি নিয়ে সমস্যার জন্য আমরা দুঃখিত। "
        f"ট্র্যাকিং আইডি {claim.tracking_id or '[tracking ID]'} এর জন্য আমরা কুরিয়ার ক্লেইম প্রস্তুত করেছি "
        f"({ISSUE_LABELS_BN.get(claim.issue_type, claim.issue_type)})। "
        "কুরিয়ার ক্লেইম রেফারেন্স ও পরবর্তী ধাপ নিশ্চিত করলে আমরা আপনাকে আপডেট জানাব। "
        "ক্লেইম শেষ না হওয়া পর্যন্ত প্যাকেজিং এবং ছবি/ভিডিও থাকলে সেগুলো রেখে দেবেন।"
    )


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-.")
    return cleaned or "evidence-file"


def write_claim_pack(
    assessment: Assessment,
    out_dir: Path,
    base_dir: Path | None = None,
    copy_evidence: bool = False,
    force: bool = False,
) -> Dict[str, Any]:
    """Write a claim pack folder. Evidence is copied only when requested."""

    if out_dir.exists() and any(out_dir.iterdir()) and not force:
        raise ValueError(f"output directory is not empty: {out_dir} (use --force to overwrite pack files)")
    out_dir.mkdir(parents=True, exist_ok=True)

    files: Dict[str, str] = {
        "claim-assessment.md": render_markdown(assessment),
        "courier-message-en.txt": courier_message_en(assessment) + "\n",
        "courier-message-bn.txt": courier_message_bn(assessment) + "\n",
        "customer-update-en.txt": customer_update_en(assessment) + "\n",
        "customer-update-bn.txt": customer_update_bn(assessment) + "\n",
    }
    for filename, content in files.items():
        (out_dir / filename).write_text(content, encoding="utf-8")

    (out_dir / "claim-assessment.json").write_text(
        json.dumps(assessment.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "evidence-manifest.json").write_text(
        json.dumps(assessment.evidence_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    copied: List[str] = []
    if copy_evidence:
        evidence_dir = out_dir / "evidence"
        evidence_dir.mkdir(exist_ok=True)
        used_names: set[str] = set()
        for item in assessment.claim.evidence:
            if not item.reference:
                continue
            source = Path(item.reference).expanduser()
            if not source.is_absolute() and base_dir is not None:
                source = base_dir / source
            if not source.is_file():
                continue
            target_name = _safe_filename(f"{item.evidence_type}-{source.name}")
            stem = Path(target_name).stem
            suffix = Path(target_name).suffix
            counter = 2
            while target_name in used_names:
                target_name = f"{stem}-{counter}{suffix}"
                counter += 1
            used_names.add(target_name)
            shutil.copy2(source, evidence_dir / target_name)
            copied.append(f"evidence/{target_name}")

    written = sorted([*files.keys(), "claim-assessment.json", "evidence-manifest.json", *copied])
    return {"out_dir": str(out_dir), "files": written, "copied_evidence": copied}
