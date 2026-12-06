"""HTTP constants."""

REQUEST_ID_HEADER = "x-request-id"
MAX_REQUEST_ID_LENGTH = 128
REQUEST_ID_PATTERN = r"^[A-Za-z0-9._-]+$"
MS_PER_SECOND = 1000
DURATION_DECIMALS = 1


class Routes:
    HEALTH = "/health"
