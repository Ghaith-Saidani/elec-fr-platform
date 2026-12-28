"""HTTP GET with a timeout and retries on transient errors."""

import logging
import time
from typing import Any

import requests

log = logging.getLogger(__name__)

TIMEOUT = (10, 120)  # seconds to connect, seconds between two received chunks
# Waits between attempts. They add up to over a minute, because Open-Meteo
# counts calls per minute.
WAITS = (2, 5, 15, 30, 60)


class DataError(Exception):
    """The API answered, but the data is empty, partial or malformed."""


def get_json(url: str, params: dict[str, Any]) -> Any:
    """Return the decoded JSON body, retrying on 429, 5xx, network errors and cut-off bodies."""
    for wait in (*WAITS, None):
        try:
            response = requests.get(url, params=params, timeout=TIMEOUT)
            if response.status_code != 429 and response.status_code < 500:
                response.raise_for_status()  # other 4xx: our mistake, a retry cannot help
                return response.json()
            error = f"HTTP {response.status_code}"
        except requests.HTTPError:
            raise
        except requests.RequestException as exc:  # includes invalid JSON
            error = repr(exc)
        if wait is None:
            raise DataError(f"{url} still failing after {len(WAITS) + 1} attempts: {error}")
        log.warning("%s: %s, retrying in %s s", url, error, wait)
        time.sleep(wait)
