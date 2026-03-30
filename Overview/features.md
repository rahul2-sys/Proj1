# Shiprocket Courier Variant Tester - Features

## CLI Commands

```bash
python3 test_courier.py                              # Test all variants
python3 test_courier.py -v "Delhivery MSP Brand"     # Test by name
python3 test_courier.py --courier-id 643 607          # Test by courier IDs
python3 test_courier.py --dry-run                     # Skip AWB assignment
python3 test_courier.py --check-pincodes              # Check pincode verification status
python3 test_courier.py --verbose                     # Debug-level output
python3 test_courier.py --quiet                       # Warnings + summary only
python3 test_courier.py --no-cleanup                  # Keep test orders
python3 test_courier.py --no-report                   # Skip report files
python3 test_courier.py --report-dir custom_reports   # Custom report directory
python3 test_courier.py -c my_config.json             # Custom config file
```

### Debug CLI Commands

```bash
python3 debug_courier.py --list                        # List all configured variants
python3 debug_courier.py --courier-id 643              # Debug a specific variant
python3 debug_courier.py --courier-id 607 --no-cleanup # Debug without cancelling test order
python3 debug_courier.py --courier-id 678 -c other.json # Debug with custom config
```

Deep-debug runs all 4 steps with **full raw API response dumps**, verbose serviceability, same-brand comparison, and root cause analysis.

---

## Core Features

### 1. Automated 4-Step Test Flow
For each courier variant, the tool runs:
- **Step 1: Find Pickup Location** — Matches variant pincode to an account pickup location
- **Step 2: Create Order** — Creates a test order via Shiprocket internal API (`/v1/orders/create/adhoc`)
- **Step 3: Check Serviceability** — Verifies target courier is available for the order
- **Step 4: Assign AWB** — Assigns an Air Waybill to confirm courier is fully functional

### 2. Variant Filtering
- Filter by **name**: `-v "Delhivery MSP Brand"` (case-insensitive)
- Filter by **courier ID**: `--courier-id 643 607`
- Run **all** variants if no filter specified

### 3. Dry-Run Mode (`--dry-run`)
- Runs Steps 1-3 (order creation + serviceability check)
- Skips Step 4 (AWB assignment) — safe for production environments
- Reports status as `PASSED (dry-run)` on success

### 4. Pincode Verification Check (`--check-pincodes`)
- Pre-checks which variant pincodes have verified pickup locations
- No tests run, no orders created — read-only check
- Shows **READY** pincodes (verified pickup location exists) and **MISSING** pincodes (need manual OTP verification)
- Provides link to Shiprocket pickup address settings for missing pincodes
- Can be combined with `-v` or `--courier-id` to check specific variants

### 5. Test Order Cleanup
- Automatically cancels all test orders created during the run
- Disable with `--no-cleanup` flag
- Orders are prefixed with `AUTO-TEST-` for easy identification
- Cleanup failures are logged but don't affect test results

### 6. Report Generation
- **Text report** — Human-readable with summary + per-variant details
- Reports saved to `reports/` directory (configurable via `--report-dir`)
- File naming: `report_YYYYMMDD_HHMMSS.txt`
- Skip with `--no-report` flag

---

## Reliability Features

### 7. Request Timeouts
- All API calls have a configurable timeout (default: 30 seconds)
- Prevents the script from hanging on unresponsive APIs
- Configurable via `request_timeout` in config.json

### 8. Automatic Retry Logic
- Retries failed requests up to 3 times with exponential backoff (1s, 2s, 4s)
- Retries on: `429` (rate limit), `500`, `502`, `503`, `504` errors
- Uses persistent HTTP session for connection reuse

### 9. Auth Token Management
- Checks JWT token expiry at startup (1-hour buffer)
- Auto-refreshes token using email/password if configured
- Warns and continues if token is expired but no credentials provided
- No manual token copy-paste needed when credentials are set

### 10. Config Schema Validation
- Validates all required fields at startup before any API calls
- Checks types: strings, integers, floats, objects, arrays
- Reports ALL validation errors at once (not fail-fast)
- Clear error messages with field paths (e.g., `api.base_url`)

### 11. UUID-Based Order IDs
- Order IDs use `AUTO-TEST-{12-char UUID}` format
- Eliminates collision risk from timestamp-based IDs

---

## Debugging Features

### 12. Verbose Serviceability Retry
- When a courier is **BLOCKED** or **NOT FOUND** in serviceability
- Automatically retries with `verbose=1` parameter to get root cause
- Verbose data stored in report for debugging

### 13. Not-Found Diagnostics
- When a courier variant is completely absent from the serviceability response
- Extracts carrier brand (e.g., "Delhivery") and searches for same-brand variants
- Reports diagnostic hint explaining likely cause
- Shows same-brand couriers that ARE available or blocked for comparison
- Lists top 5 cheapest alternative couriers for the route

### 14. Colored Console Output
- **Red** for errors and failures
- **Yellow** for warnings
- **Dim** for debug messages
- **Bold** for headers
- Three verbosity levels: `--verbose` (DEBUG), default (INFO), `--quiet` (WARNING)

### 15. Logging Framework
- Python `logging` module with structured output
- Console handler with ANSI colors
- Replaces raw `print()` statements for proper log level control

---

## Configuration

### 16. Configurable via `config.json`
All settings in one file:
- **Auth**: JWT token, email/password for auto-refresh
- **API endpoints**: Base URL, serviceability URL, all endpoint paths
- **HTTP headers**: Accept, content-type, origin, user-agent
- **Order defaults**: Channel ID, product details, SKU, selling price, device ID
- **Courier variants**: Array of variants with courier_id, name, pincode, min_weight, payment_mode
- **Request timeout**: Configurable timeout in seconds

### 17. Pickup Location Matching
- Preferred location by name (via `pickup_location_name` field — optional)
- Fallback to any active location with matching pincode
- Skips variant if no matching location found (status: SKIPPED)

### 18. Pincode-to-City Mapping
- 10 major Indian cities pre-mapped
- Falls back to "Test City" / "Test State" for unmapped pincodes

---

## Architecture

```
Proj1/
  test_courier.py              # CLI entry point (argparse)
  debug_courier.py             # Deep-debug any variant by courier ID
  config.json                  # All configuration
  shiprocket/
    __init__.py
    client.py                  # API client (session, retry, timeouts, auth)
    config.py                  # Config loading + schema validation
    geo.py                     # Pincode-to-city mapping
    runner.py                  # 4-step test orchestration + pincode check
    reporter.py                # Text report generation
  reports/                     # Auto-generated reports
  Overview/
    workflow.md                # Workflow documentation
    features.md                # This file
```

---

## Error Handling Summary

| Scenario | Behavior |
|----------|----------|
| Config file missing | Log error, exit |
| Invalid JSON in config | Log error, exit |
| Config fields missing | Log all errors, exit |
| Variant name/ID not found | Show available options, exit |
| Token expired, no credentials | Warn, continue with expired token |
| Token refresh fails | Warn, continue |
| Pickup location not found | Skip variant (SKIPPED) |
| Order creation fails | Mark FAILED, skip remaining steps |
| Courier blocked in serviceability | Mark FAILED, retry verbose for root cause |
| Courier not found in serviceability | Mark FAILED, show diagnostics + same-brand variants |
| AWB assignment fails | Mark FAILED, log error |
| HTTP 429/5xx errors | Auto-retry 3x with backoff |
| Order cleanup fails | Log warning, don't affect test results |

---

## Test Result Statuses

| Status | Meaning |
|--------|---------|
| `PASSED` | All 4 steps succeeded (AWB assigned) |
| `PASSED (dry-run)` | Steps 1-3 passed, AWB skipped |
| `FAILED` | Any step failed |
| `SKIPPED` | No pickup location found for pincode |
