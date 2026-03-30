"""Pincode to city/state mapping."""

PINCODE_MAP = {
    "121011": {"city": "Faridabad", "state": "Haryana"},
    "110001": {"city": "Central Delhi", "state": "Delhi"},
    "110022": {"city": "South West Delhi", "state": "Delhi"},
    "122002": {"city": "Gurgaon", "state": "Haryana"},
    "400001": {"city": "Mumbai", "state": "Maharashtra"},
    "560001": {"city": "Bangalore", "state": "Karnataka"},
    "600001": {"city": "Chennai", "state": "Tamil Nadu"},
    "700001": {"city": "Kolkata", "state": "West Bengal"},
    "500001": {"city": "Hyderabad", "state": "Telangana"},
    "411001": {"city": "Pune", "state": "Maharashtra"},
}


def get_city_state(pincode):
    """Get city/state for a pincode. Falls back to generic values."""
    return PINCODE_MAP.get(str(pincode), {"city": "Test City", "state": "Test State"})
