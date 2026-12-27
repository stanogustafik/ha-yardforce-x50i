"""Constants of the Yard Force X50i integration."""

from datetime import timedelta

DOMAIN = "yardforce_x50i"
UPDATE_INTERVAL = timedelta(seconds=30)
CLOUD_UPDATE_INTERVAL = timedelta(minutes=1)

CONF_ALIAS = "alias"
CONF_MAC = "mac"
CONF_PASSWORD_HASH = "password_hash"
