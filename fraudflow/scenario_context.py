"""Validation for synthetic investigation evidence sent through AWS."""
import math


INDICATOR_FIELDS = {
    "history_count",
    "mean_amount",
    "amount_ratio",
    "merchant_history_count",
    "merchant_mean_amount",
    "prior_mean_risk",
    "prior_high_risk_rate_at_0_5",
    "merchant_mean_risk",
    "transactions_last_hour",
    "auth_failures_24h",
    "new_merchant",
    "new_category",
    "unknown_device",
    "unknown_ip",
    "geographic_anomaly",
}
BOOLEAN_INDICATORS = {
    "new_merchant",
    "new_category",
    "unknown_device",
    "unknown_ip",
    "geographic_anomaly",
}
COUNT_INDICATORS = {
    "history_count",
    "merchant_history_count",
    "transactions_last_hour",
    "auth_failures_24h",
}
RATE_INDICATORS = {"prior_mean_risk", "prior_high_risk_rate_at_0_5", "merchant_mean_risk"}


def validate_investigation_indicators(value):
    if not isinstance(value, dict) or set(value) != INDICATOR_FIELDS:
        raise ValueError("synthetic investigation indicators do not match the schema")

    clean = {}
    for field in sorted(INDICATOR_FIELDS):
        item = value[field]
        if field in BOOLEAN_INDICATORS:
            if item is not None and not isinstance(item, bool):
                raise ValueError(f"{field} must be a boolean or null")
            clean[field] = item
            continue
        if item is None:
            clean[field] = None
            continue
        if isinstance(item, bool):
            raise ValueError(f"{field} must be a finite non-negative number or null")
        try:
            number = float(item)
        except (TypeError, ValueError) as error:
            raise ValueError(f"{field} must be a finite non-negative number or null") from error
        if not math.isfinite(number) or number < 0:
            raise ValueError(f"{field} must be a finite non-negative number or null")
        if field in COUNT_INDICATORS and not number.is_integer():
            raise ValueError(f"{field} must be an integer")
        if field in RATE_INDICATORS and number > 1:
            raise ValueError(f"{field} must be between zero and one")
        clean[field] = int(number) if field in COUNT_INDICATORS else number
    return clean
