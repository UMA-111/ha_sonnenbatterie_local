"""Konstanten für Sonnenbatterie Lokal."""

DOMAIN = "sonnenbatterie_local"

STATUS_PATH = "/api/v1/status"

DEFAULT_SCAN_INTERVAL = 30  # Sekunden
MIN_SCAN_INTERVAL = 5
MAX_SCAN_INTERVAL = 3600

# Die Batterie antwortet zeitweise recht langsam.
REQUEST_TIMEOUT = 20  # Sekunden
