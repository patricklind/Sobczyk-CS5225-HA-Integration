"""Constants for the Sobczyk CS5225 integration."""

from typing import Final

DOMAIN: Final = "sobczyk_cs5225"
MANUFACTURER: Final = "Sobczyk"
MODEL: Final = "CS5225"

# The advertised name observed on a physical CS5225. The device advertises no
# service UUIDs, manufacturer data or service data, so the name is the only
# identifier available before a connection is made.
ADVERTISED_NAME: Final = "JOYBIBIQ"

CONF_CONNECTION_TIMEOUT: Final = "connection_timeout"
CONF_STALE_AFTER: Final = "stale_after"
CONF_COOKING_ENABLED: Final = "cooking_enabled"

# One attempt takes up to 20 seconds, plus the wait for the adapter to let go. The
# time must allow a second attempt, because that is what moves on to another adapter.
DEFAULT_CONNECTION_TIMEOUT: Final = 60
MIN_CONNECTION_TIMEOUT: Final = 30
MAX_CONNECTION_TIMEOUT: Final = 120

# A CS5225 reported every 2 seconds in the capture; another JOYBIBIQ device is
# documented as reporting every 20 seconds. This tolerates a few lost reports.
DEFAULT_STALE_AFTER: Final = 90
MIN_STALE_AFTER: Final = 45
MAX_STALE_AFTER: Final = 600

DEFAULT_COOKING_ENABLED: Final = True

# How long the config flow waits for a frame that proves the protocol.
VALIDATION_TIMEOUT: Final = 45
