"""Report generation — JSON, Text, and HTML formats."""

import json
import logging
import os
from datetime import datetime

logger = logging.getLogger(__name__)


def generate_reports(results, report_dir="reports", formats=None):
    """Generate reports in specified formats. Returns dict of {format: filepath}."""
    if formats is None:
        formats = ["txt"]

    os.makedirs(report_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    paths = {}

    if "json" in formats:
        paths["json"] = _generate_json(results, report_dir, timestamp)
    if "txt" in formats:
        paths["txt"] = _generate_text(results, report_dir, timestamp)

    return paths


def get_summary(results):
    """Compute summary stats from results."""
    total = len(results)
    passed = sum(1 for r in results if r["overall_status"] == "PASSED")
    failed = sum(1 for r in results if r["overall_status"] == "FAILED")
    skipped = sum(1 for r in results if r["overall_status"] == "SKIPPED")
    dry_run = sum(1 for r in results if "dry-run" in r.get("overall_status", ""))
    return {"total": total, "passed": passed, "failed": failed, "skipped": skipped, "dry_run": dry_run}


def print_summary(results):
    """Print summary table to console via logger."""
    s = get_summary(results)
    logger.info("")
    logger.info("=" * 65)
    logger.info("  FINAL SUMMARY")
    logger.info("=" * 65)
    logger.info(f"  Total: {s['total']} | Passed: {s['passed']} | Failed: {s['failed']} | Skipped: {s['skipped']}")
    logger.info("=" * 65)
    logger.info(f"{'Courier Variant':<30} {'ID':<8} {'Pincode':<10} {'Status':<15}")
    logger.info(f"{'-'*30} {'-'*8} {'-'*10} {'-'*15}")
    for r in results:
        logger.info(f"{r['courier_name']:<30} {r['courier_id']:<8} {r['pincode']:<10} {r['overall_status']:<15}")
    logger.info("=" * 65)


def _generate_json(results, report_dir, timestamp):
    path = os.path.join(report_dir, f"report_{timestamp}.json")
    with open(path, "w") as f:
        json.dump(results, f, indent=2, default=str)
    logger.info(f"  JSON report: {path}")
    return path


def _generate_text(results, report_dir, timestamp):
    path = os.path.join(report_dir, f"report_{timestamp}.txt")
    s = get_summary(results)

    with open(path, "w") as f:
        f.write("=" * 70 + "\n")
        f.write("  SHIPROCKET COURIER VARIANT TEST REPORT\n")
        f.write(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 70 + "\n\n")
        f.write(f"  SUMMARY: {s['total']} tested | {s['passed']} PASSED | {s['failed']} FAILED | {s['skipped']} SKIPPED\n")
        f.write("-" * 70 + "\n\n")

        for r in results:
            icon = {"PASSED": "[PASS]", "FAILED": "[FAIL]", "SKIPPED": "[SKIP]"}.get(r["overall_status"], "[????]")
            if "dry-run" in r.get("overall_status", ""):
                icon = "[DRYR]"

            f.write(f"{icon} {r['courier_name']} (id:{r['courier_id']})\n")
            f.write(f"  Pincode: {r['pincode']} | Weight: {r['min_weight']} kg | Payment: {r['payment_mode']}\n")
            f.write(f"  Tested at: {r['timestamp']}\n")

            steps = r.get("steps", {})

            pickup = steps.get("pickup_location", {})
            if pickup.get("status") == "OK":
                f.write(f"  Pickup Location: {pickup.get('name')} (id:{pickup.get('id')})\n")
            elif pickup.get("status") == "SKIP":
                f.write(f"  Pickup Location: SKIPPED - {pickup.get('reason')}\n")

            order = steps.get("create_order", {})
            if order.get("status") == "OK":
                f.write(f"  Order: {order.get('order_id')} | Shipment: {order.get('shipment_id')} | Channel: {order.get('channel_order_id')}\n")
            elif order.get("status") == "FAIL":
                f.write(f"  Order: FAILED - {order.get('error')}\n")

            svc = steps.get("serviceability", {})
            if svc.get("status") == "AVAILABLE":
                f.write(f"  Serviceability: AVAILABLE (rate:₹{svc.get('rate')}, EDD:{svc.get('edd')}d) | {svc.get('total_available')} couriers available\n")
            elif svc.get("status") == "BLOCKED":
                f.write(f"  Serviceability: BLOCKED - {svc.get('reason')}\n")
                if svc.get("verbose_reasons"):
                    for field, reason in svc["verbose_reasons"].items():
                        f.write(f"  Verbose [{field}]: {reason}\n")
            elif svc.get("status") == "NOT_FOUND":
                f.write(f"  Serviceability: NOT FOUND ({svc.get('total_available')} available, {svc.get('total_blocked')} blocked)\n")
                if svc.get("diagnostic_hint"):
                    f.write(f"  Diagnosis: {svc['diagnostic_hint']}\n")
                if svc.get("similar_available"):
                    names = ", ".join(f"{c['name']} (id:{c['id']}, ₹{c['rate']})" for c in svc["similar_available"])
                    f.write(f"  Same-brand available: {names}\n")
                if svc.get("similar_blocked"):
                    names = ", ".join(f"{c['name']} (id:{c['id']}, reason:{c['reason']})" for c in svc["similar_blocked"])
                    f.write(f"  Same-brand blocked: {names}\n")
                if svc.get("top_alternatives") and not svc.get("similar_available"):
                    alts = ", ".join(f"{c['name']} (₹{c['rate']})" for c in svc["top_alternatives"])
                    f.write(f"  Top alternatives: {alts}\n")
            elif svc.get("status") == "FAIL":
                f.write(f"  Serviceability: FAILED - {svc.get('error')}\n")

            awb = steps.get("awb_assign", {})
            if awb.get("status") == "OK":
                f.write(f"  AWB: {awb.get('awb_code')} | Freight: ₹{awb.get('freight_charges')} | Weight: {awb.get('applied_weight')} kg\n")
            elif awb.get("status") == "FAIL":
                f.write(f"  AWB: FAILED - {awb.get('error')}\n")
            elif awb.get("status") == "SKIPPED":
                f.write(f"  AWB: SKIPPED ({awb.get('reason')})\n")

            f.write("\n")

        f.write("=" * 70 + "\n")
        f.write("  END OF REPORT\n")
        f.write("=" * 70 + "\n")

    logger.info(f"  Text report: {path}")
    return path
