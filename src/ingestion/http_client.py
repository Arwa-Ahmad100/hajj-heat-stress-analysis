"""Small HTTP helper shared by new collectors.

Status: TESTED (tests/test_http_client.py, offline, fake session).

Behaviour:
    - timeout on every request;
    - bounded retries with linear backoff, only for network errors, HTTP 429, and HTTP 5xx;
    - no retry for other 4xx errors (the request itself is wrong), with the API's reason in the error;
    - a session created here is always closed; a session passed in is left open for the caller.

The historical collector (open_meteo_historical.py) keeps its own equivalent fetch() so
that Task 1.1-1.3 code is not changed; it can move to this helper later.
"""

import json
import logging
import time
from typing import Any, Callable, Dict, Optional

import requests

RETRYABLE_STATUS = {429, 500, 502, 503, 504}

log = logging.getLogger(__name__)


class ApiRequestError(Exception):
    """The API call failed, or the response was not JSON."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


def fetch_json(
    url: str,
    params: Dict[str, Any],
    session: Optional[requests.Session] = None,
    timeout: float = 30.0,
    max_attempts: int = 3,
    backoff_seconds: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
    object_pairs_hook: Optional[Callable[[Any], Any]] = None,
) -> Dict[str, Any]:
    """GET url with params. Returns {"url": final_url, "status_code": 200, "body": decoded JSON}.

    object_pairs_hook (optional) is passed to json.loads, for example to detect duplicate keys
    that a normal dict would silently merge.
    """
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")
    own_session = session is None
    http = session or requests.Session()
    last_error: Optional[str] = None
    last_status: Optional[int] = None
    try:
        for attempt in range(1, max_attempts + 1):
            try:
                response = http.get(url, params=params, timeout=timeout)
            except requests.RequestException as exc:
                last_error, last_status = f"network error: {exc}", None
                log.warning("attempt %d/%d: %s", attempt, max_attempts, last_error)
            else:
                if response.status_code == 200:
                    try:
                        if object_pairs_hook is None:
                            body = response.json()
                        else:
                            body = json.loads(response.text, object_pairs_hook=object_pairs_hook)
                    except ValueError as exc:
                        raise ApiRequestError(f"response is not valid JSON: {exc}", 200) from exc
                    return {"url": response.url, "status_code": 200, "body": body}
                reason = _error_reason(response)
                if response.status_code not in RETRYABLE_STATUS:
                    raise ApiRequestError(f"HTTP {response.status_code}: {reason}", response.status_code)
                last_error, last_status = f"HTTP {response.status_code}: {reason}", response.status_code
                log.warning("attempt %d/%d: %s", attempt, max_attempts, last_error)
            if attempt < max_attempts:
                sleep(backoff_seconds * attempt)
    finally:
        if own_session:
            http.close()
    raise ApiRequestError(f"failed after {max_attempts} attempts; last error: {last_error}", last_status)


def _error_reason(response: requests.Response) -> str:
    try:
        return str(response.json().get("reason", response.text[:200]))
    except (ValueError, AttributeError):
        return str(getattr(response, "text", ""))[:200]
