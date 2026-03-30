#!/usr/bin/env python3
"""
Deep-debug script for any courier variant.
Reads variant config from config.json by courier ID.
Runs all 4 steps with full raw API response dumping and verbose serviceability.

Usage:
  python3 debug_courier.py --courier-id 643
  python3 debug_courier.py --courier-id 607 --no-cleanup
  python3 debug_courier.py --list                          # Show all configured variants
"""

import argparse
import json
import sys
from datetime import datetime

sys.path.insert(0, "/home/rahul2/development/Proj1")

from shiprocket.config import load_config
from shiprocket.client import ShiprocketClient
from shiprocket.runner import find_pickup_location, build_order_payload

CONFIG_PATH = "/home/rahul2/development/Proj1/config.json"
DIVIDER = "=" * 70


def pp(label, data):
    print(f"\n--- {label} ---")
    print(json.dumps(data, indent=2, default=str))


def section(title):
    print(f"\n{DIVIDER}")
    print(f"  {title}")
    print(DIVIDER)


def extract_brand(courier_name):
    """Extract the carrier brand (first word) from courier name."""
    return courier_name.split()[0].lower() if courier_name else ""


def _scan_for_courier_id(obj, courier_id_str, skip_keys, found, prefix, depth=0):
    """Recursively scan a dict/response for a key matching courier_id_str."""
    if not isinstance(obj, dict) or depth > 4:
        return
    for key, value in obj.items():
        if key in skip_keys:
            continue
        field_path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            if courier_id_str in value:
                entry = value[courier_id_str]
                if isinstance(entry, str):
                    found[field_path] = entry
                elif isinstance(entry, dict):
                    found[field_path] = entry.get("reason", entry.get("blocked_reason", json.dumps(entry)))
                else:
                    found[field_path] = str(entry)
            else:
                _scan_for_courier_id(value, courier_id_str, skip_keys, found, field_path, depth + 1)


def list_variants(config):
    """Print all configured courier variants."""
    variants = config.get("courier_variants", [])
    print(f"\nConfigured courier variants ({len(variants)}):\n")
    print(f"  {'ID':>6}  {'Name':<40}  {'Pincode':<8}  {'Weight':<7}  {'Payment'}")
    print(f"  {'—'*6}  {'—'*40}  {'—'*8}  {'—'*7}  {'—'*7}")
    for v in variants:
        print(f"  {v['courier_id']:>6}  {v['name']:<40}  {v['pincode']:<8}  {v['min_weight']:<7}  {v['payment_mode']}")
    print()


def find_variant(config, courier_id):
    """Find a variant in config by courier_id."""
    for v in config.get("courier_variants", []):
        if v["courier_id"] == courier_id:
            return v
    return None


def debug_variant(config, variant, cleanup=True):
    client = ShiprocketClient(config)
    v = variant
    cod_flag = 1 if v["payment_mode"] == "COD" else 0
    brand = extract_brand(v["name"])

    print(f"\n{DIVIDER}")
    print(f"  DEBUG RUN: {v['name']} (courier_id:{v['courier_id']})")
    print(f"  Time: {datetime.now()}")
    print(f"  Pincode: {v['pincode']} | Weight: {v['min_weight']} kg | Payment: {v['payment_mode']}")
    print(f"  Brand: {brand}")
    print(DIVIDER)

    # ------------------------------------------------------------------ #
    # STEP 1 — Pickup Location
    # ------------------------------------------------------------------ #
    section("STEP 1: FETCH PICKUP LOCATIONS")

    all_locations = client.fetch_pickup_locations()
    print(f"\nTotal pickup locations on account: {len(all_locations)}")

    print("\nAll pickup locations:")
    for loc in all_locations:
        print(f"  id:{loc['id']:>10}  pin:{loc.get('pin_code','?')}  "
              f"name:{loc.get('pickup_location','?')}  status:{loc.get('status','?')}")

    loc_id, loc_name = find_pickup_location(
        all_locations, v["pincode"], v.get("pickup_location_name")
    )

    if not loc_id:
        print(f"\n[STEP 1 RESULT] FAILED — No pickup location found for pincode {v['pincode']}")
        print("ACTION REQUIRED: Create a pickup location at https://app.shiprocket.in/seller/settings/pickup-address")
        sys.exit(1)

    print(f"\n[STEP 1 RESULT] OK — Resolved to: {loc_name} (id:{loc_id})")

    # ------------------------------------------------------------------ #
    # STEP 2 — Create Order
    # ------------------------------------------------------------------ #
    section("STEP 2: CREATE ORDER")

    payload = build_order_payload(config, v["pincode"], loc_id, v["payment_mode"], is_document=v.get("is_document", False))
    payload["weight"] = v["min_weight"]
    pp("Order creation payload (key fields)", {
        "order_id": payload["order_id"],
        "pickup_location_id": payload["pickup_location_id"],
        "shipping_pincode": payload["shipping_pincode"],
        "billing_pincode": payload["billing_pincode"],
        "weight": payload["weight"],
        "payment_method": payload["payment_method"],
        "channel_id": payload["channel_id"],
    })

    try:
        order_resp = client.create_order(payload)
        pp("Full order creation response", order_resp)
    except Exception as e:
        print(f"\n[STEP 2 RESULT] FAILED — {e}")
        sys.exit(1)

    order_id = order_resp.get("order_id")
    shipment_id = order_resp.get("shipment_id")
    channel_order_id = order_resp.get("channel_order_id")

    if not order_id or not shipment_id:
        print(f"\n[STEP 2 RESULT] FAILED — response missing order_id or shipment_id")
        sys.exit(1)

    print(f"\n[STEP 2 RESULT] OK — order_id:{order_id}  shipment_id:{shipment_id}  channel_order_id:{channel_order_id}")

    # ------------------------------------------------------------------ #
    # STEP 3a — Serviceability (normal)
    # ------------------------------------------------------------------ #
    section("STEP 3a: SERVICEABILITY (normal)")

    svc_params_normal = dict(
        order_id=order_id,
        pickup_pincode=v["pincode"],
        delivery_pincode=v["pincode"],
        weight=v["min_weight"],
        cod=cod_flag,
        verbose=False,
    )
    print(f"\nServiceability params: {svc_params_normal}")

    svc_resp = client.check_serviceability(**svc_params_normal)
    available = svc_resp.get("data", {}).get("available_courier_companies", [])
    blocked = svc_resp.get("data", {}).get("blocked_courier_companies", [])

    print(f"\nTotal available couriers: {len(available)}")
    print(f"Total blocked couriers:   {len(blocked)}")

    target_avail = [c for c in available if c.get("courier_company_id") == v["courier_id"]]
    target_blocked = [c for c in blocked if c.get("courier_company_id") == v["courier_id"]]

    if target_avail:
        pp(f"[FOUND - AVAILABLE] Courier {v['courier_id']} in normal serviceability", target_avail[0])
    elif target_blocked:
        pp(f"[FOUND - BLOCKED] Courier {v['courier_id']} in normal serviceability", target_blocked[0])
    else:
        print(f"\n[COURIER {v['courier_id']} NOT FOUND in normal serviceability response]")

    # Show same-brand couriers
    print(f"\n-- All {brand.title()} couriers in normal serviceability --")
    brand_avail = [c for c in available if brand in c.get("courier_name", "").lower()]
    brand_blocked = [c for c in blocked if brand in c.get("courier_name", "").lower()]

    if brand_avail:
        print(f"Available ({len(brand_avail)}):")
        for c in brand_avail:
            print(f"  id:{c['courier_company_id']}  name:{c['courier_name']}  "
                  f"rate:₹{c.get('rate')}  edd:{c.get('estimated_delivery_days')}d  "
                  f"cod:{c.get('cod')}  min_weight:{c.get('min_weight')}  max_weight:{c.get('max_weight')}")
    else:
        print("  (none)")

    if brand_blocked:
        print(f"Blocked ({len(brand_blocked)}):")
        for c in brand_blocked:
            print(f"  id:{c['courier_company_id']}  name:{c['courier_name']}  reason:{c.get('blocked_reason','N/A')}")
    else:
        print("  Blocked: (none)")

    # Top 5 cheapest
    print("\n-- Top 5 cheapest available couriers (any brand) --")
    rated = sorted([c for c in available if c.get("rate") is not None], key=lambda c: c["rate"])
    for c in rated[:5]:
        print(f"  id:{c['courier_company_id']}  name:{c['courier_name']}  rate:₹{c.get('rate')}  edd:{c.get('estimated_delivery_days')}d")

    # ------------------------------------------------------------------ #
    # STEP 3b — Serviceability verbose=1
    # ------------------------------------------------------------------ #
    section("STEP 3b: SERVICEABILITY (verbose=1)")

    print("Retrying with verbose=1 to get full courier detail including blocked_reason...")
    svc_verbose = client.check_serviceability(
        order_id=order_id,
        pickup_pincode=v["pincode"],
        delivery_pincode=v["pincode"],
        weight=v["min_weight"],
        cod=cod_flag,
        verbose=True,
    )
    verbose_data = svc_verbose.get("data", {})
    v_available = verbose_data.get("available_courier_companies", [])
    v_blocked = verbose_data.get("blocked_courier_companies", [])

    print(f"\nVerbose — Total available: {len(v_available)}  Total blocked: {len(v_blocked)}")

    # Dump full response structure for visibility
    skip_keys = {"available_courier_companies", "blocked_courier_companies"}
    print(f"\nVerbose response top-level keys: {list(svc_verbose.keys())}")
    data_extra = [k for k in verbose_data.keys() if k not in skip_keys]
    if data_extra:
        print(f"Verbose data extra fields: {data_extra}")
    # Show all top-level keys outside "data"
    top_extra = [k for k in svc_verbose.keys() if k != "data"]
    if top_extra:
        for k in top_extra:
            val = svc_verbose[k]
            if isinstance(val, dict):
                print(f"  [{k}]: dict with {len(val)} keys — {list(val.keys())[:10]}")
            elif isinstance(val, list):
                print(f"  [{k}]: list with {len(val)} items")
            else:
                print(f"  [{k}]: {val}")

    vt_avail = [c for c in v_available if c.get("courier_company_id") == v["courier_id"]]
    vt_blocked = [c for c in v_blocked if c.get("courier_company_id") == v["courier_id"]]

    # Recursively scan the FULL response for the courier ID
    courier_id_str = str(v["courier_id"])
    verbose_reasons = {}
    _scan_for_courier_id(svc_verbose, courier_id_str, skip_keys, verbose_reasons, prefix="")

    if vt_avail:
        pp(f"[VERBOSE - FOUND AVAILABLE] Courier {v['courier_id']}", vt_avail[0])
        serviceability_status = "AVAILABLE"
    elif vt_blocked:
        pp(f"[VERBOSE - FOUND BLOCKED] Courier {v['courier_id']}", vt_blocked[0])
        serviceability_status = "BLOCKED"
        print(f"\n[ROOT CAUSE] blocked_reason = {vt_blocked[0].get('blocked_reason', 'N/A')}")
    elif verbose_reasons:
        serviceability_status = "BLOCKED"
        print(f"\n[VERBOSE - FOUND IN EXTRA FIELDS] Courier {v['courier_id']}:")
        for field, reason in verbose_reasons.items():
            print(f"  [{field}] → {reason}")
        first_reason = next(iter(verbose_reasons.values()))
        print(f"\n[ROOT CAUSE] {first_reason}")
    else:
        print(f"\n[VERBOSE] Courier {v['courier_id']} STILL NOT FOUND — completely absent from API")
        serviceability_status = "NOT_FOUND"

        print(f"\n-- All {brand.title()} in verbose response --")
        vb_avail = [c for c in v_available if brand in c.get("courier_name", "").lower()]
        vb_blocked = [c for c in v_blocked if brand in c.get("courier_name", "").lower()]
        if vb_avail:
            print("Available:")
            for c in vb_avail:
                pp(f"  id:{c['courier_company_id']} {c['courier_name']}", {k: c.get(k) for k in [
                    "courier_company_id", "courier_name", "rate", "estimated_delivery_days",
                    "cod", "min_weight", "max_weight", "zone", "blocked_reason"
                ]})
        if vb_blocked:
            print("Blocked:")
            for c in vb_blocked:
                pp(f"  id:{c['courier_company_id']} {c['courier_name']}", {k: c.get(k) for k in [
                    "courier_company_id", "courier_name", "blocked_reason", "cod",
                    "min_weight", "max_weight", "zone"
                ]})
        if not vb_avail and not vb_blocked:
            print(f"  No {brand.title()} couriers at all in verbose response")

    # Dump all verbose reasons found regardless of status (for full visibility)
    if verbose_reasons and serviceability_status != "BLOCKED":
        print(f"\n-- Additional verbose data for courier {v['courier_id']} --")
        for field, reason in verbose_reasons.items():
            print(f"  [{field}] → {reason}")

    # ------------------------------------------------------------------ #
    # STEP 4 — Assign AWB (only if available)
    # ------------------------------------------------------------------ #
    if serviceability_status == "AVAILABLE":
        section("STEP 4: ASSIGN AWB")
        rate = (vt_avail or target_avail)[0].get("rate", 0)
        print(f"Assigning AWB with shipment_id:{shipment_id}, courier_id:{v['courier_id']}, rate:{rate}")
        try:
            awb_resp = client.assign_awb(order_id, shipment_id, v["courier_id"],
                                         weight=v["min_weight"], rate=rate)
            pp("Full AWB assignment response", awb_resp)

            awb_status = awb_resp.get("awb_assign_status", 0)
            if awb_status == 1:
                awb_data = awb_resp.get("response", {}).get("data", {})
                print(f"\n[STEP 4 RESULT] PASSED — AWB: {awb_data.get('awb_code')} | "
                      f"Freight: ₹{awb_data.get('freight_charges')}")
            else:
                error_msg = awb_resp.get("response", {}).get("data", "Unknown error")
                print(f"\n[STEP 4 RESULT] FAILED — {error_msg}")
        except Exception as e:
            print(f"\n[STEP 4 RESULT] EXCEPTION — {e}")
    else:
        section("STEP 4: SKIPPED")
        print(f"Skipped because serviceability status is: {serviceability_status}")

    # ------------------------------------------------------------------ #
    # CLEANUP
    # ------------------------------------------------------------------ #
    if cleanup:
        section("CLEANUP")
        print(f"Cancelling test order {order_id}...")
        resp = client.cancel_order([order_id])
        print(f"Cancel response: {resp}")
    else:
        section("CLEANUP: SKIPPED (--no-cleanup)")
        print(f"Order {order_id} was NOT cancelled.")

    # ------------------------------------------------------------------ #
    # SUMMARY
    # ------------------------------------------------------------------ #
    section("FINAL SUMMARY")
    print(f"  Variant        : {v['name']} (id:{v['courier_id']})")
    print(f"  Pickup location: {loc_name} (id:{loc_id})")
    print(f"  Order created  : order_id={order_id}")
    print(f"  Serviceability : {serviceability_status}")
    if serviceability_status != "AVAILABLE":
        print(f"\n  ROOT CAUSE ANALYSIS:")
        if serviceability_status == "BLOCKED" and verbose_reasons:
            print(f"    Courier found but BLOCKED.")
            for field, reason in verbose_reasons.items():
                print(f"    [{field}]: {reason}")
        elif serviceability_status == "BLOCKED":
            bd = target_blocked[0] if target_blocked else vt_blocked[0] if vt_blocked else {}
            print(f"    Courier found but BLOCKED.")
            print(f"    blocked_reason: {bd.get('blocked_reason', 'N/A')}")
        elif serviceability_status == "NOT_FOUND":
            print(f"    Courier id {v['courier_id']} is completely absent from serviceability API.")
            print(f"    Possible causes:")
            print(f"      1. This courier variant is not activated on this account")
            print(f"      2. The courier_id {v['courier_id']} may not service pincode {v['pincode']}")
            print(f"      3. COD or weight constraints are filtering it out")
            print(f"      4. The courier may not be integrated in the current channel/account tier")

    print(DIVIDER)


def main():
    parser = argparse.ArgumentParser(
        description="Deep-debug any courier variant from config.json"
    )
    parser.add_argument("--courier-id", type=int, help="Courier ID to debug")
    parser.add_argument("--list", action="store_true", help="List all configured variants")
    parser.add_argument("--no-cleanup", action="store_true", help="Keep the test order (don't cancel)")
    parser.add_argument("-c", "--config", default=CONFIG_PATH, help="Path to config.json")
    args = parser.parse_args()

    config = load_config(args.config)

    if args.list:
        list_variants(config)
        return

    if not args.courier_id:
        parser.error("--courier-id is required (or use --list to see available variants)")

    variant = find_variant(config, args.courier_id)
    if not variant:
        print(f"\nError: Courier ID {args.courier_id} not found in config.json")
        print("Available variants:")
        list_variants(config)
        sys.exit(1)

    debug_variant(config, variant, cleanup=not args.no_cleanup)


if __name__ == "__main__":
    main()
