# Shiprocket Courier Variant Testing - Automation Workflow

## Problem Statement

Manual testing of courier variants (e.g., Delhivery MSP Brand, Delhivery Spl RWA) on the Shiprocket seller panel is repetitive and time-consuming. The goal is to automate this mule work using a Claude agent.

**Seller Panel URL:** https://app.shiprocket.in/seller/home

---

## What Are We Testing?

We are verifying whether specific **courier variants** are working correctly. Each courier variant has unique constraints:
- Different **pincode coverage** (pickup & delivery pincodes must match)
- Different **weight requirements** (e.g., some require minimum 0.5 kg)
- Different **serviceability rules**
- Different **payment modes** (COD vs Prepaid)

---

## Confirmed API Endpoints

| API | Method | URL | Purpose |
|-----|--------|-----|---------|
| **Create Order** | POST | `https://apiv2.shiprocket.co/v1/orders/create/adhoc` | Create test order (internal API, same as UI) |
| **Serviceability** | GET | `https://serviceability.shiprocket.in/courier/serviceability` | Check which couriers are available for an order |
| **Assign AWB** | POST | `https://apiv2.shiprocket.co/v1/courier/assign/awb` | Assign AWB to a shipment for a specific courier |
| **Pickup Locations** | GET | `https://apiv2.shiprocket.co/v1/settings/company/pickup` | Fetch all pickup locations on the account |

**Important:** Do NOT use `/v1/external/orders/create/adhoc` — it creates orders with different properties and results in fewer couriers showing in serviceability.

---

## Automated Workflow (4 Steps)

```
┌─────────────────────────────────────────────────────────┐
│  INPUT: Courier variant config from config.json         │
│  - courier_id, name, pincode, min_weight, payment_mode  │
└──────────────────────┬──────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│  STEP 1: FIND PICKUP LOCATION                           │
│  - Fetch all pickup locations via API                   │
│  - Find one matching the variant's pincode              │
│  - If not found → SKIP (no matching pickup location)    │
└──────────────────────┬──────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│  STEP 2: CREATE ORDER                                   │
│  - POST /v1/orders/create/adhoc                         │
│  - Use matching pickup_location_id                      │
│  - Pickup pincode = Delivery pincode (same)             │
│  - Capture: order_id, shipment_id                       │
└──────────────────────┬──────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│  STEP 3: CHECK SERVICEABILITY                           │
│  - GET /courier/serviceability?order_id=...             │
│  - Check if target courier_id is in available list      │
│  ├── AVAILABLE → proceed to AWB                         │
│  ├── BLOCKED → report blocked_reason                    │
│  └── NOT FOUND → retry with verbose=1 for root cause   │
└──────────────────────┬──────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│  STEP 4: ASSIGN AWB                                     │
│  - POST /v1/courier/assign/awb                          │
│  - Assign the target courier to the shipment            │
│  ├── awb_assign_status=1 → PASSED (AWB code returned)   │
│  └── awb_assign_status=0 → FAILED (error message)      │
└──────────────────────┬──────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│  REPORT: Generate JSON + Text report in reports/ folder │
│  - Summary: total/passed/failed/skipped                 │
│  - Per-variant details with all step results            │
└─────────────────────────────────────────────────────────┘
```

---

## How to Run

```bash
# From Proj1 directory
python3 test_courier.py

# Or with custom config
python3 test_courier.py my_config.json
```

---

## How to Add a New Courier Variant

Edit `config.json` and add to the `courier_variants` array:

```json
{
  "courier_id": 643,
  "name": "Delhivery MSP Brand",
  "min_weight": 0.5,
  "pincode": "121011",
  "payment_mode": "COD",
  "pickup_location_name": "work-58"
}
```

Fields:
- `courier_id` — The Shiprocket courier company ID
- `name` — Display name for the report
- `min_weight` — Minimum weight the variant accepts
- `pincode` — Serviceable pincode (used for BOTH pickup & delivery)
- `payment_mode` — "COD" or "Prepaid"
- `pickup_location_name` — (Optional) Preferred pickup location name for that pincode

---

## Key Findings

1. **Internal vs External API:** The UI uses `/v1/orders/create/adhoc` (internal). The external API (`/v1/external/`) creates orders with different properties, resulting in fewer couriers in serviceability.
2. **Pickup & Delivery must match:** For testing, both pickup and delivery pincodes should be the same.
3. **Pickup location matters:** Each pincode needs a corresponding pickup location on the account. If not found, the test is skipped.
4. **verbose=1:** When serviceability doesn't show the courier, adding `verbose=1` param reveals the root cause.
5. **AWB can fail independently:** A courier can be "available" in serviceability but still fail at AWB assignment (e.g., credential/config issues at courier level).

---

## Tested Variants (Verified Working)

| Variant | ID | Pincode | Weight | Payment | Pickup Location | AWB | Status |
|---|---|---|---|---|---|---|---|
| Delhivery MSP Brand | 643 | 121011 | 0.5 kg | COD | work-58 | 35899364924015 | PASSED |
| Delhivery Spl RWA | 607 | 110001 | 0.5 kg | COD | rml | Pending | Serviceability OK |
