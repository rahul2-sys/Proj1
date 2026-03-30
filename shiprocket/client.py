"""Shiprocket API client with session management, retry, timeouts, and auth refresh."""

import base64
import json
import logging
import time
from datetime import datetime

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


class ShiprocketClient:
    """HTTP client for Shiprocket APIs with retry, timeout, and auth refresh."""

    def __init__(self, config):
        self.config = config
        self.timeout = config.get("request_timeout", 30)
        self.session = self._create_session()
        self._ensure_valid_token()

    def _create_session(self):
        """Create a requests session with retry logic."""
        session = requests.Session()
        retry = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def _get_headers(self):
        """Build request headers with current auth token."""
        headers = dict(self.config["headers"])
        headers["authorization"] = self.config["auth_token"]
        return headers

    def _is_token_expired(self, buffer_seconds=3600):
        """Check if JWT token is expired or near expiry."""
        token = self.config["auth_token"]
        if token.startswith("Bearer "):
            token = token[7:]
        try:
            payload = token.split(".")[1]
            payload += "=" * (4 - len(payload) % 4)
            data = json.loads(base64.b64decode(payload))
            exp = data.get("exp", 0)
            remaining = exp - time.time()
            if remaining <= 0:
                logger.warning("Auth token has EXPIRED")
                return True
            elif remaining < buffer_seconds:
                logger.warning(f"Auth token expires in {int(remaining/60)} minutes")
                return True
            else:
                logger.debug(f"Auth token valid for {int(remaining/3600)} hours")
                return False
        except Exception as e:
            logger.warning(f"Could not decode token expiry: {e}")
            return False

    def _refresh_token(self):
        """Refresh auth token using email/password from config."""
        email = self.config.get("email")
        password = self.config.get("password")
        if not email or not password:
            logger.error("Token expired but no email/password in config for auto-refresh.")
            logger.error("Please update auth_token in config.json manually.")
            return False

        logger.info("Refreshing auth token...")
        url = f"{self.config['api']['base_url']}/v1/auth/login"
        try:
            resp = self.session.post(
                url,
                json={"email": email, "password": password},
                headers={"content-type": "application/json"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            new_token = data.get("token")
            if new_token:
                self.config["auth_token"] = f"Bearer {new_token}"
                logger.info("Auth token refreshed successfully.")
                return True
            else:
                logger.error(f"Login response missing token: {data}")
                return False
        except Exception as e:
            logger.error(f"Token refresh failed: {e}")
            return False

    def _ensure_valid_token(self):
        """Check token validity and refresh if needed."""
        if self._is_token_expired():
            if not self._refresh_token():
                logger.warning("Continuing with potentially expired token.")

    def get(self, url, **kwargs):
        """GET request with timeout and headers."""
        kwargs.setdefault("timeout", self.timeout)
        kwargs.setdefault("headers", self._get_headers())
        resp = self.session.get(url, **kwargs)
        resp.raise_for_status()
        return resp.json()

    def post(self, url, **kwargs):
        """POST request with timeout and headers."""
        kwargs.setdefault("timeout", self.timeout)
        kwargs.setdefault("headers", self._get_headers())
        resp = self.session.post(url, **kwargs)
        resp.raise_for_status()
        return resp.json()

    # --- API Methods ---

    def fetch_pickup_locations(self):
        """Fetch all pickup locations from the account."""
        url = f"{self.config['api']['base_url']}{self.config['api']['pickup_locations']}?is_web=1"
        data = self.get(url)
        locations = data.get("data", {}).get("shipping_address", [])
        logger.info(f"Fetched {len(locations)} pickup locations.")
        return locations

    def create_order(self, payload):
        """Create a test order via the internal API."""
        url = f"{self.config['api']['base_url']}{self.config['api']['create_order']}"
        return self.post(url, json=payload)

    def check_serviceability(self, order_id, pickup_pincode, delivery_pincode, weight, cod=1, verbose=False):
        """Check courier serviceability for an order."""
        params = {
            "blocked": 1,
            "cod": cod,
            "declared_value": 750.00,
            "delivery_postcode": delivery_pincode,
            "is_web": 1,
            "order_id": order_id,
            "pickup_postcode": pickup_pincode,
            "weight": weight,
            "LT": 1,
            "rxp": 1,
        }
        if verbose:
            params["verbose"] = 1

        url = f"{self.config['api']['serviceability_url']}{self.config['api']['serviceability']}"
        return self.get(url, params=params)

    def assign_awb(self, order_id, shipment_id, courier_id, weight=0.64, rate=0):
        """Assign AWB to a shipment for a specific courier."""
        url = f"{self.config['api']['base_url']}{self.config['api']['assign_awb']}"
        payload = {
            "shipment_id": [shipment_id],
            "courier_id": courier_id,
            "base_courier_id": None,
            "selected_courier_type": "SELF",
            "order_id": [order_id],
            "is_insurance_opt": True,
            "length": "10.16",
            "breadth": "15.24",
            "height": "20.32",
            "weight": str(weight),
            "is_web": 1,
            "device_id": self.config["order_defaults"]["device_id"],
            "is_revenue_assured_opt": False,
            "package_count": 1,
            "ignore_min_amount_recharge_shipment": rate,
        }
        return self.post(url, json=payload)

    def cancel_order(self, order_ids):
        """Cancel orders by their IDs."""
        url = f"{self.config['api']['base_url']}/v1/orders/cancel"
        payload = {"ids": order_ids if isinstance(order_ids, list) else [order_ids]}
        try:
            return self.post(url, json=payload)
        except Exception as e:
            logger.warning(f"Failed to cancel orders {order_ids}: {e}")
            return None
