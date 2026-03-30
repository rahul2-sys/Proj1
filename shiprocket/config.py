"""Configuration loading and validation."""

import json
import logging
import sys

logger = logging.getLogger(__name__)

REQUIRED_SCHEMA = {
    "auth_token": str,
    "api": {
        "base_url": str,
        "serviceability_url": str,
        "create_order": str,
        "assign_awb": str,
        "serviceability": str,
        "pickup_locations": str,
    },
    "headers": dict,
    "order_defaults": {
        "channel_id": int,
        "product_id": int,
        "product_name": str,
        "sku": str,
        "selling_price": (int, float),
        "device_id": str,
    },
    "courier_variants": list,
}

REQUIRED_VARIANT_FIELDS = ["courier_id", "name", "min_weight", "pincode"]


def load_config(config_path="config.json"):
    """Load and validate config from JSON file."""
    try:
        with open(config_path) as f:
            config = json.load(f)
    except FileNotFoundError:
        logger.error(f"Config file not found: {config_path}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in config file: {e}")
        sys.exit(1)

    errors = validate_config(config)
    if errors:
        logger.error("Config validation failed:")
        for err in errors:
            logger.error(f"  - {err}")
        sys.exit(1)

    return config


def validate_config(config):
    """Validate config structure and return list of errors."""
    errors = []

    def _check(data, schema, path=""):
        for key, expected in schema.items():
            full_path = f"{path}.{key}" if path else key
            if key not in data:
                errors.append(f"Missing required field: '{full_path}'")
                continue
            if isinstance(expected, dict):
                if not isinstance(data[key], dict):
                    errors.append(f"'{full_path}' must be an object")
                else:
                    _check(data[key], expected, full_path)
            elif isinstance(expected, tuple):
                if not isinstance(data[key], expected):
                    errors.append(f"'{full_path}' must be one of {[t.__name__ for t in expected]}")
            elif expected == list:
                if not isinstance(data[key], list):
                    errors.append(f"'{full_path}' must be a list")
            elif expected == dict:
                if not isinstance(data[key], dict):
                    errors.append(f"'{full_path}' must be an object")
            elif not isinstance(data[key], expected):
                errors.append(f"'{full_path}' must be {expected.__name__}")

    _check(config, REQUIRED_SCHEMA)

    # Validate courier_variants entries
    variants = config.get("courier_variants", [])
    if isinstance(variants, list):
        if len(variants) == 0:
            errors.append("'courier_variants' must have at least one entry")
        for i, v in enumerate(variants):
            for field in REQUIRED_VARIANT_FIELDS:
                if field not in v:
                    errors.append(f"courier_variants[{i}] missing required field: '{field}'")

    return errors
