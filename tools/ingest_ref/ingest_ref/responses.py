"""Response bodies of schema/v1/response.schema.json and their HTTP codes. A response is
{"http": code, "body": {...}}. Bodies never hold a payload value or the ride ID."""

HTTP = {"stored": 200, "duplicate": 200, "accepted": 200, "quarantined": 200, "deleted": 200,
        "wrong_secret": 403, "unknown_ride": 404, "conflict": 409, "gone": 410,
        "too_large": 413, "invalid": 422, "upgrade_required": 426, "rate_limited": 429,
        "unavailable": 503}


def resp(status, **extra):
    body = {"status": status}
    body.update({k: v for k, v in extra.items() if v is not None})
    return {"http": HTTP[status], "body": body}


def invalid(check):
    return resp("invalid", check=check)


def conflict(reason):
    return resp("conflict", conflict=reason)


def limited(status, retry_after_s):
    return resp(status, retry_after_s=max(1, min(604800, int(retry_after_s))))
