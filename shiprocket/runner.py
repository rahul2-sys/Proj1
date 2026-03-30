"""Test orchestration — runs the full flow for each courier variant."""

import json
import logging
import uuid
from datetime import datetime

from .client import ShiprocketClient
from .geo import get_city_state

logger = logging.getLogger(__name__)


def find_pickup_location(locations, pincode, preferred_name=None):
    """Find a pickup location matching the given pincode."""
    if preferred_name:
        for loc in locations:
            if (loc.get("pickup_location", "").lower() == preferred_name.lower()
                    and str(loc.get("pin_code", "")) == str(pincode)
                    and loc.get("status") == 1):
                return loc["id"], loc["pickup_location"]

    for loc in locations:
        if str(loc.get("pin_code", "")) == str(pincode) and loc.get("status") == 1:
            return loc["id"], loc["pickup_location"]

    return None, None


def build_order_payload(config, pincode, pickup_location_id, payment_method="COD", is_document=False):
    """Build the order creation payload."""
    defaults = config["order_defaults"]
    city_state = get_city_state(pincode)
    order_id = f"AUTO-TEST-{uuid.uuid4().hex[:12]}"

    return {
        "shipping_phone": "9999999911",
        "shipping_customer_name": "AutoTest",
        "shipping_address": f"Test Address {pincode}",
        "shipping_pincode": str(pincode),
        "shipping_city": city_state["city"],
        "shipping_state": city_state["state"],
        "shipping_country": "India",
        "shipping_is_billing": 1,
        "shipping_address_2": "",
        "customer_gstin": "",
        "shipping_email": "noreply@shiprocket.com",
        "billing_alternate_phone": "",
        "company_name": "",
        "shipping_charges": 0,
        "billing_phone": "9999999911",
        "billing_customer_name": "AutoTest",
        "billing_address": f"Test Address {pincode}",
        "billing_pincode": str(pincode),
        "billing_city": city_state["city"],
        "billing_state": city_state["state"],
        "billing_country": "India",
        "billing_address_2": "",
        "billing_email": "",
        "is_document": 1 if is_document else 0,
        "pickup_location_id": pickup_location_id,
        "giftwrap_charges": 0,
        "transaction_charges": 0,
        "total_discount": 0,
        "weight": 0.5,
        "length": 10,
        "breadth": 11,
        "height": 11,
        "payment_method": payment_method,
        "channel_id": defaults["channel_id"],
        "order_tag": "",
        "reseller_name": "",
        "custom_field": "",
        "comment": "",
        "is_order_revamp": 1,
        "is_web": 1,
        "is_insurance_opt": True,
        "currency": "INR",
        "order_id": order_id,
        "isd_code": "+91",
        "order_items": [{
            "name": defaults["product_name"],
            "selling_price": defaults["selling_price"],
            "units": 1,
            "discount": 0,
            "category_id": "",
            "category_name": "",
            "hsn": "",
            "sku": defaults["sku"],
            "tax": 0,
            "caetgroy_code": "",
            "product_id": defaults["product_id"],
            "product_description": "",
            "optionalValueStatus": f"Fetched from product {defaults['product_name']}",
            "insights": "",
        }],
        "sub_total": defaults["selling_price"],
        "order_date": datetime.now().strftime("%Y-%m-%d"),
        "is_send_notification": True,
        "delivery_challan": "false",
        "billing_last_name": "",
        "landmark": "",
        "latitude": "",
        "longitude": "",
        "shipping_last_name": "",
        "order_type": "",
        "product_category": "",
        "ewaybill_no": "",
        "purpose_of_shipment": "",
        "is_revenue_assured_opt": False,
        "fulfillment_tat": None,
        "appointment_date": None,
        "marketplace_name": "",
        "po_expiry_date": "",
        "po_units": "",
        "target_company_id": "",
    }


def test_courier_variant(client, config, variant, pickup_locations, dry_run=False):
    """Run the full test flow for a single courier variant.

    Returns a result dict with step-by-step details.
    """
    result = {
        "courier_id": variant["courier_id"],
        "courier_name": variant["name"],
        "pincode": variant["pincode"],
        "min_weight": variant["min_weight"],
        "payment_mode": variant.get("payment_mode", "COD"),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "steps": {},
        "overall_status": "PENDING",
    }

    logger.info("=" * 65)
    logger.info(f"TESTING: {variant['name']} (id:{variant['courier_id']})")
    logger.info(f"Pincode: {variant['pincode']} | Weight: {variant['min_weight']} kg | Payment: {variant.get('payment_mode', 'COD')}")
    logger.info("=" * 65)

    # --- STEP 1: Find pickup location ---
    logger.info(f"[Step 1] Finding pickup location for pincode {variant['pincode']}...")
    loc_id, loc_name = find_pickup_location(
        pickup_locations, variant["pincode"], variant.get("pickup_location_name")
    )

    if not loc_id:
        logger.warning(f"  SKIP: No pickup location found for pincode {variant['pincode']}")
        result["steps"]["pickup_location"] = {"status": "SKIP", "reason": "Pincode not found in pickup locations"}
        result["overall_status"] = "SKIPPED"
        return result

    logger.info(f"  Found: {loc_name} (id:{loc_id})")
    result["steps"]["pickup_location"] = {"status": "OK", "id": loc_id, "name": loc_name}

    # --- STEP 2: Create order ---
    logger.info("[Step 2] Creating order...")
    try:
        payload = build_order_payload(config, variant["pincode"], loc_id, variant.get("payment_mode", "COD"), is_document=variant.get("is_document", False))
        payload["weight"] = variant["min_weight"]
        order_resp = client.create_order(payload)
        order_id = order_resp["order_id"]
        shipment_id = order_resp["shipment_id"]
        channel_order_id = order_resp["channel_order_id"]
        logger.info(f"  Order: {order_id} | Shipment: {shipment_id} | Channel: {channel_order_id}")
        result["steps"]["create_order"] = {
            "status": "OK",
            "order_id": order_id,
            "shipment_id": shipment_id,
            "channel_order_id": channel_order_id,
        }
    except Exception as e:
        logger.error(f"  FAIL: {e}")
        result["steps"]["create_order"] = {"status": "FAIL", "error": str(e)}
        result["overall_status"] = "FAILED"
        return result

    # --- STEP 3: Check serviceability ---
    logger.info("[Step 3] Checking serviceability...")
    cod_flag = 1 if variant.get("payment_mode", "COD") == "COD" else 0
    try:
        svc_resp = client.check_serviceability(
            order_id, variant["pincode"], variant["pincode"],
            variant["min_weight"], cod=cod_flag,
        )
        available = svc_resp.get("data", {}).get("available_courier_companies", [])
        blocked = svc_resp.get("data", {}).get("blocked_courier_companies", [])

        target = [c for c in available if c.get("courier_company_id") == variant["courier_id"]]
        target_blocked = [c for c in blocked if c.get("courier_company_id") == variant["courier_id"]]

        if target:
            courier_data = target[0]
            logger.info(f"  AVAILABLE: {courier_data['courier_name']} (rate:₹{courier_data.get('rate')}, EDD:{courier_data.get('estimated_delivery_days')}d)")
            result["steps"]["serviceability"] = {
                "status": "AVAILABLE",
                "rate": courier_data.get("rate"),
                "edd": courier_data.get("estimated_delivery_days"),
                "total_available": len(available),
                "total_blocked": len(blocked),
            }
        elif target_blocked:
            blocked_data = target_blocked[0]
            logger.warning(f"  BLOCKED: {blocked_data.get('courier_name')} - reason: {blocked_data.get('blocked_reason', 'N/A')}")
            result["steps"]["serviceability"] = {
                "status": "BLOCKED",
                "reason": blocked_data.get("blocked_reason", "N/A"),
                "total_available": len(available),
                "total_blocked": len(blocked),
            }
            result["overall_status"] = "FAILED"
            _fetch_verbose(client, result, order_id, variant, cod_flag)
            return result
        else:
            logger.warning("  NOT FOUND in available or blocked couriers!")
            result["steps"]["serviceability"] = {
                "status": "NOT_FOUND",
                "total_available": len(available),
                "total_blocked": len(blocked),
            }
            result["overall_status"] = "FAILED"
            _fetch_verbose(client, result, order_id, variant, cod_flag)
            return result

    except Exception as e:
        logger.error(f"  FAIL: {e}")
        result["steps"]["serviceability"] = {"status": "FAIL", "error": str(e)}
        result["overall_status"] = "FAILED"
        return result

    # --- STEP 4: Assign AWB ---
    if dry_run:
        logger.info("[Step 4] SKIPPED (--dry-run mode)")
        result["steps"]["awb_assign"] = {"status": "SKIPPED", "reason": "dry-run mode"}
        result["overall_status"] = "PASSED (dry-run)"
        return result

    logger.info(f"[Step 4] Assigning AWB for {variant['name']}...")
    try:
        rate = result["steps"]["serviceability"].get("rate", 0)
        awb_resp = client.assign_awb(order_id, shipment_id, variant["courier_id"], weight=0.64, rate=rate)

        awb_status = awb_resp.get("awb_assign_status", 0)
        if awb_status == 1:
            awb_data = awb_resp.get("response", {}).get("data", {})
            awb_code = awb_data.get("awb_code", "N/A")
            logger.info(f"  SUCCESS: AWB {awb_code} assigned!")
            result["steps"]["awb_assign"] = {
                "status": "OK",
                "awb_code": awb_code,
                "courier_name": awb_data.get("courier_name"),
                "freight_charges": awb_data.get("freight_charges"),
                "applied_weight": awb_data.get("applied_weight"),
                "assigned_date": awb_data.get("assigned_date_time", {}).get("date"),
            }
            result["overall_status"] = "PASSED"
        else:
            error_msg = awb_resp.get("response", {}).get("data", "Unknown error")
            logger.error(f"  FAIL: {error_msg}")
            result["steps"]["awb_assign"] = {"status": "FAIL", "error": str(error_msg)}
            result["overall_status"] = "FAILED"
    except Exception as e:
        logger.error(f"  FAIL: {e}")
        result["steps"]["awb_assign"] = {"status": "FAIL", "error": str(e)}
        result["overall_status"] = "FAILED"

    return result


def _extract_brand(courier_name):
    """Extract the carrier brand from a courier variant name."""
    name_lower = courier_name.lower()
    # Multi-word brands first
    for brand in ["Blue Dart", "Shiprocket Bluedart", "Shiprocket Delhivery", "Shiprocket Xpressbees"]:
        if name_lower.startswith(brand.lower()):
            return brand
    # Single-word brands
    for brand in ["Delhivery", "DTDC", "Ekart", "Xpressbees", "Shadowfax", "Amazon", "Ecom"]:
        if name_lower.startswith(brand.lower()):
            return brand
    # Fallback: first word
    return courier_name.split()[0] if courier_name else courier_name


def _fetch_verbose(client, result, order_id, variant, cod_flag):
    """Retry serviceability with verbose=1 to get root cause."""
    logger.info("  Retrying with verbose=1 for root cause...")
    try:
        verbose_resp = client.check_serviceability(
            order_id, variant["pincode"], variant["pincode"],
            variant["min_weight"], cod=cod_flag, verbose=True,
        )
        verbose_data = verbose_resp.get("data", {})
        v_available = verbose_data.get("available_courier_companies", [])
        v_blocked = verbose_data.get("blocked_courier_companies", [])
        vt = [c for c in v_available if c.get("courier_company_id") == variant["courier_id"]]
        vb = [c for c in v_blocked if c.get("courier_company_id") == variant["courier_id"]]

        # Search the FULL response for the courier ID — not just data.*
        # The API returns reasons like {"604": "seller disabled courier"} in various fields
        # at different nesting levels
        courier_id_str = str(variant["courier_id"])
        skip = {"available_courier_companies", "blocked_courier_companies"}
        verbose_reasons = _scan_verbose_for_courier(verbose_resp, courier_id_str, skip)

        # Log response structure for debugging
        resp_keys = list(verbose_resp.keys())
        data_keys = [k for k in verbose_data.keys() if k not in skip]
        logger.debug(f"  Verbose response keys: {resp_keys}")
        logger.debug(f"  Verbose data keys (excl. available/blocked): {data_keys}")

        if vt:
            result["steps"]["serviceability"]["verbose_data"] = vt[0]
            logger.debug(f"  Verbose (available): {json.dumps(vt[0], indent=2)[:500]}")
        elif vb:
            result["steps"]["serviceability"]["verbose_data"] = vb[0]
            reason = vb[0].get("blocked_reason", "N/A")
            logger.warning(f"  Verbose: BLOCKED — {reason}")
        elif verbose_reasons:
            # Found in other verbose fields (e.g. seller disabled, not activated, etc.)
            result["steps"]["serviceability"]["verbose_reasons"] = verbose_reasons
            for field, reason in verbose_reasons.items():
                logger.warning(f"  Verbose [{field}]: courier {courier_id_str} — {reason}")
            # Update the serviceability status with the actual reason
            first_reason = next(iter(verbose_reasons.values()))
            result["steps"]["serviceability"]["reason"] = first_reason
            result["steps"]["serviceability"]["status"] = "BLOCKED"
        else:
            # Target courier absent even in verbose — collect diagnostics
            _collect_not_found_diagnostics(result, variant, v_available, v_blocked)
    except Exception as e:
        logger.warning(f"  Verbose retry failed: {e}")


def _scan_verbose_for_courier(response, courier_id_str, skip_keys=None):
    """Recursively scan the full verbose response for a specific courier ID.

    Searches at all nesting levels:
      - Top-level: response["some_field"]["604"]
      - Under data: response["data"]["some_field"]["604"]
      - Deeper: response["data"]["some_field"]["nested"]["604"]

    Returns a dict of {field_path: reason_string} for any matches found.
    """
    if skip_keys is None:
        skip_keys = set()
    found = {}
    _scan_dict_recursive(response, courier_id_str, skip_keys, found, prefix="")
    return found


def _scan_dict_recursive(obj, courier_id_str, skip_keys, found, prefix, depth=0):
    """Recursively scan a dict for a key matching courier_id_str."""
    if not isinstance(obj, dict) or depth > 4:
        return
    for key, value in obj.items():
        if key in skip_keys:
            continue
        field_path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            # Check if this dict directly contains the courier ID as a key
            if courier_id_str in value:
                entry = value[courier_id_str]
                if isinstance(entry, str):
                    found[field_path] = entry
                elif isinstance(entry, dict):
                    found[field_path] = entry.get("reason", entry.get("blocked_reason", json.dumps(entry)))
                else:
                    found[field_path] = str(entry)
            else:
                # Recurse deeper
                _scan_dict_recursive(value, courier_id_str, skip_keys, found, field_path, depth + 1)
        elif isinstance(value, list):
            # Skip arrays (available/blocked are arrays of courier objects, already handled)
            continue


def _collect_not_found_diagnostics(result, variant, available, blocked):
    """When a courier is completely absent from the API, gather diagnostic info."""
    svc = result["steps"]["serviceability"]
    brand = _extract_brand(variant["name"])

    # Find same-brand couriers in available and blocked lists
    brand_lower = brand.lower()
    similar_available = [
        {"id": c["courier_company_id"], "name": c["courier_name"], "rate": c.get("rate")}
        for c in available
        if brand_lower in c.get("courier_name", "").lower()
    ]
    similar_blocked = [
        {"id": c["courier_company_id"], "name": c["courier_name"], "reason": c.get("blocked_reason", "N/A")}
        for c in blocked
        if brand_lower in c.get("courier_name", "").lower()
    ]

    # Build diagnostic hint
    if similar_available:
        hint = (f"Other {brand} variants are available for this route — "
                f"this specific variant (id:{variant['courier_id']}) may not be activated on your account")
        logger.info(f"  Diagnosis: {hint}")
    elif similar_blocked:
        hint = (f"Other {brand} variants exist but are BLOCKED — "
                f"check blocked reasons for related variants")
        logger.info(f"  Diagnosis: {hint}")
    else:
        hint = (f"No {brand} couriers returned for this route — "
                f"carrier may not service this pincode or is not integrated on this account")
        logger.info(f"  Diagnosis: {hint}")

    svc["diagnostic_hint"] = hint
    svc["brand"] = brand

    if similar_available:
        svc["similar_available"] = similar_available
    if similar_blocked:
        svc["similar_blocked"] = similar_blocked

    # Top 5 cheapest available couriers as alternatives
    rated = sorted(
        [c for c in available if c.get("rate") is not None],
        key=lambda c: c["rate"],
    )
    svc["top_alternatives"] = [
        {"id": c["courier_company_id"], "name": c["courier_name"], "rate": c.get("rate"),
         "edd": c.get("estimated_delivery_days")}
        for c in rated[:5]
    ]


def run_all_tests(config, variants=None, dry_run=False, cleanup=True):
    """Run tests for all (or selected) courier variants.

    Returns (results_list, created_order_ids).
    """
    client = ShiprocketClient(config)

    if variants is None:
        variants = config["courier_variants"]

    logger.info(f"Loaded {len(variants)} courier variant(s) to test.")

    # Fetch pickup locations once
    logger.info("Fetching pickup locations...")
    pickup_locations = client.fetch_pickup_locations()

    results = []
    created_order_ids = []

    for variant in variants:
        result = test_courier_variant(client, config, variant, pickup_locations, dry_run=dry_run)
        results.append(result)

        # Track created orders for cleanup
        order_step = result.get("steps", {}).get("create_order", {})
        if order_step.get("status") == "OK":
            created_order_ids.append(order_step["order_id"])

    # Cleanup test orders
    if cleanup and created_order_ids:
        logger.info(f"\nCleaning up {len(created_order_ids)} test order(s)...")
        resp = client.cancel_order(created_order_ids)
        if resp:
            logger.info("  Cleanup completed.")
        else:
            logger.warning("  Cleanup failed (orders may need manual cancellation).")

    return results, created_order_ids


def check_pincodes(config, variants=None):
    """Check which variant pincodes have verified pickup locations. No tests run."""
    client = ShiprocketClient(config)
    if variants is None:
        variants = config["courier_variants"]

    logger.info("Fetching pickup locations...")
    pickup_locations = client.fetch_pickup_locations()

    ready = []
    missing = []

    # Deduplicate by pincode to avoid repeated checks
    seen_pincodes = {}
    for variant in variants:
        pincode = variant["pincode"]
        loc_id, loc_name = find_pickup_location(
            pickup_locations, pincode, variant.get("pickup_location_name")
        )
        if loc_id:
            ready.append((variant, loc_name, loc_id))
        else:
            missing.append(variant)

    logger.info("")
    logger.info("=" * 65)
    logger.info("  PINCODE VERIFICATION CHECK")
    logger.info("=" * 65)

    if ready:
        logger.info(f"\n  READY ({len(ready)} variants) — verified pickup location exists:")
        for variant, loc_name, loc_id in ready:
            logger.info(f"    [OK] {variant['name']} — pincode {variant['pincode']} → {loc_name} (id:{loc_id})")

    if missing:
        logger.info(f"\n  MISSING ({len(missing)} variants) — need manual verification:")
        for variant in missing:
            logger.info(f"    [!!] {variant['name']} — pincode {variant['pincode']} → No pickup location found")
        logger.info(f"\n  To fix: Add pickup locations at https://app.shiprocket.in/seller/settings/pickup-address")

    if not missing:
        logger.info(f"\n  All {len(ready)} variant pincodes are ready!")

    logger.info("=" * 65)
