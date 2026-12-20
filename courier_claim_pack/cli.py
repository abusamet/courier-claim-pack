# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Abu Samet Ibna Haque
"""Command-line interface for courier-claim-pack."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import List, Optional, Sequence

from . import __version__
from .core import assess_batch, assess_claim, load_claim_json, load_claims_csv, parse_bool, parse_date
from .report import render_batch_csv, render_batch_text, render_markdown, render_text, write_claim_pack

JSON_TEMPLATE = {
    "claim_id": "DEMO-001",
    "courier": "Example Courier",
    "tracking_id": "DEMO-TRACK-001",
    "issue_type": "damaged",
    "product_name": "Fictional ceramic mug set",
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
    "include_delivery_charge": True,
    "fragile": True,
    "evidence": [
        {"type": "booking_receipt", "reference": "evidence/booking-receipt.txt"},
        {"type": "tracking_history", "reference": "evidence/tracking-history.txt"},
        {"type": "invoice", "reference": "evidence/invoice.txt"},
        {"type": "declared_value_proof", "reference": "evidence/declared-value.txt"},
        {"type": "damage_photo", "reference": "evidence/damage-note.txt"},
        {"type": "packaging_photo", "reference": "evidence/packaging-note.txt"},
        {"type": "unboxing_video", "reference": "panel:demo-video"},
        {"type": "packing_photo", "reference": "evidence/packing-note.txt"},
        {"type": "repair_estimate", "reference": "evidence/repair-estimate.txt"},
        {"type": "customer_statement", "reference": "evidence/customer-statement.txt"},
    ],
    "notes": "Fictional demo data. Replace every value with your own records and merchant terms.",
}

CSV_TEMPLATE = """claim_id,courier,tracking_id,issue_type,product_name,booked_date,incident_date,discovered_date,claim_window_days,declared_value_bdt,product_value_bdt,loss_amount_bdt,repair_cost_bdt,delivery_charge_bdt,compensation_rate_percent,compensation_cap_bdt,include_delivery_charge,fragile,liquid,perishable,evidence
DEMO-001,Example Courier,DEMO-TRACK-001,damaged,Fictional ceramic mug set,2026-12-12,2026-12-15,2026-12-16,7,4500,4800,,2600,120,50,3000,true,true,false,false,booking_receipt;tracking_history;invoice;declared_value_proof;damage_photo;packaging_photo;unboxing_video;packing_photo;repair_estimate;customer_statement
"""


def _as_of(value: Optional[str]) -> date:
    env_value = os.environ.get("COURIER_CLAIM_PACK_AS_OF")
    parsed = parse_date(value or env_value, "as_of")
    return parsed or date.today()


def _strict(value: bool) -> bool:
    return value or parse_bool(os.environ.get("COURIER_CLAIM_PACK_STRICT"))


def _is_strict_failure(status: str) -> bool:
    return status in {"blocked", "needs_evidence"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="courier-claim-pack",
        description="Offline courier claim readiness checker and evidence-pack builder for Bangladesh F-commerce sellers.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check = subparsers.add_parser("check", help="Assess one claim JSON file")
    check.add_argument("claim_json")
    check.add_argument("--as-of", help="Assessment date, YYYY-MM-DD")
    check.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    check.add_argument("--language", choices=("en", "bn"), default="en")
    check.add_argument("--strict", action="store_true", help="Exit 2 when blocked or evidence is missing")

    batch = subparsers.add_parser("batch", help="Assess a CSV file with one claim per row")
    batch.add_argument("claims_csv")
    batch.add_argument("--as-of", help="Assessment date, YYYY-MM-DD")
    batch.add_argument("--format", choices=("text", "json", "csv"), default="text")
    batch.add_argument("--strict", action="store_true", help="Exit 2 when any claim is blocked or needs evidence")

    pack = subparsers.add_parser("pack", help="Write a claim pack folder from one claim JSON file")
    pack.add_argument("claim_json")
    pack.add_argument("--out", required=True, help="Output directory")
    pack.add_argument("--as-of", help="Assessment date, YYYY-MM-DD")
    pack.add_argument("--copy-evidence", action="store_true", help="Copy local evidence files into the pack")
    pack.add_argument("--force", action="store_true", help="Allow writing into a non-empty output directory")
    pack.add_argument("--strict", action="store_true", help="Exit 2 when blocked or evidence is missing")

    template = subparsers.add_parser("template", help="Print a fictional claim template")
    template.add_argument("--format", choices=("json", "csv"), default="json")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "template":
            if args.format == "csv":
                sys.stdout.write(CSV_TEMPLATE)
            else:
                print(json.dumps(JSON_TEMPLATE, ensure_ascii=False, indent=2))
            return 0

        as_of = _as_of(getattr(args, "as_of", None))
        strict = _strict(getattr(args, "strict", False))

        if args.command == "check":
            claim_path = Path(args.claim_json)
            claim = load_claim_json(claim_path)
            assessment = assess_claim(claim, as_of=as_of, base_dir=claim_path.parent)
            if args.format == "json":
                print(json.dumps(assessment.to_dict(), ensure_ascii=False, indent=2))
            elif args.format == "markdown":
                sys.stdout.write(render_markdown(assessment))
            else:
                sys.stdout.write(render_text(assessment, language=args.language))
            return 2 if strict and _is_strict_failure(assessment.status) else 0

        if args.command == "batch":
            claims = load_claims_csv(Path(args.claims_csv))
            assessments = assess_batch(claims, as_of=as_of)
            if args.format == "json":
                print(json.dumps([a.to_dict() for a in assessments], ensure_ascii=False, indent=2))
            elif args.format == "csv":
                sys.stdout.write(render_batch_csv(assessments))
            else:
                sys.stdout.write(render_batch_text(assessments))
            return 2 if strict and any(_is_strict_failure(a.status) for a in assessments) else 0

        if args.command == "pack":
            claim_path = Path(args.claim_json)
            claim = load_claim_json(claim_path)
            assessment = assess_claim(claim, as_of=as_of, base_dir=claim_path.parent)
            result = write_claim_pack(
                assessment,
                Path(args.out),
                base_dir=claim_path.parent,
                copy_evidence=args.copy_evidence,
                force=args.force,
            )
            print(json.dumps({"status": assessment.status, **result}, ensure_ascii=False, indent=2))
            return 2 if strict and _is_strict_failure(assessment.status) else 0

        parser.error(f"unknown command: {args.command}")
        return 2
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
