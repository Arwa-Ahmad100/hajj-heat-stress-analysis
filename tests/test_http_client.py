"""Offline tests for src/ingestion/http_client.py (fake session, no network)."""

import json

import pytest
import requests

from src.ingestion.http_client import ApiRequestError, fetch_json


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to use the real network")

    monkeypatch.setattr(requests.Session, "request", refuse)


class FakeResponse:
    def __init__(self, status_code, body, bad_json=False):
        self.status_code = status_code
        self._body = body
        self._bad_json = bad_json
        self.url = "https://example.invalid/api?x=1"
        self.text = json.dumps(body)

    def json(self):
        if self._bad_json:
            raise ValueError("no json")
        return self._body


class FakeSession:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []
        self.closed = False

    def get(self, url, params=None, timeout=None):
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def close(self):
        self.closed = True


def test_success_returns_body_url_and_passes_timeout():
    s = FakeSession([FakeResponse(200, {"ok": 1})])
    result = fetch_json("https://example.invalid/api", {"x": 1}, session=s, timeout=12)
    assert result == {"url": "https://example.invalid/api?x=1", "status_code": 200, "body": {"ok": 1}}
    assert s.calls[0]["timeout"] == 12


def test_400_is_not_retried_and_reason_is_reported():
    s = FakeSession([FakeResponse(400, {"error": True, "reason": "Forecast days is invalid."})])
    with pytest.raises(ApiRequestError, match="HTTP 400: Forecast days is invalid.") as err:
        fetch_json("u", {}, session=s, sleep=lambda _: None)
    assert err.value.status_code == 400
    assert len(s.calls) == 1


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_retryable_status_then_success(status):
    s = FakeSession([FakeResponse(status, {"reason": "busy"}), FakeResponse(200, {"ok": 1})])
    assert fetch_json("u", {}, session=s, sleep=lambda _: None)["body"] == {"ok": 1}
    assert len(s.calls) == 2


def test_retries_are_bounded_with_backoff():
    waits = []
    s = FakeSession([FakeResponse(503, {"reason": "busy"})] * 3)
    with pytest.raises(ApiRequestError, match="failed after 3 attempts; last error: HTTP 503") as err:
        fetch_json("u", {}, session=s, max_attempts=3, backoff_seconds=1.5, sleep=waits.append)
    assert len(s.calls) == 3
    assert waits == [1.5, 3.0]
    assert err.value.status_code == 503


def test_network_error_is_retried():
    s = FakeSession([requests.ConnectionError("down"), FakeResponse(200, {"ok": 1})])
    assert fetch_json("u", {}, session=s, sleep=lambda _: None)["status_code"] == 200


def test_invalid_json_is_an_error():
    s = FakeSession([FakeResponse(200, None, bad_json=True)])
    with pytest.raises(ApiRequestError, match="not valid JSON"):
        fetch_json("u", {}, session=s)


def test_caller_session_is_not_closed():
    s = FakeSession([FakeResponse(200, {})])
    fetch_json("u", {}, session=s)
    assert s.closed is False


def test_own_session_is_closed_even_on_error(monkeypatch):
    created = []

    class Tracking(FakeSession):
        def __init__(self):
            super().__init__([FakeResponse(400, {"reason": "bad"})])
            created.append(self)

    monkeypatch.setattr(requests, "Session", Tracking)
    with pytest.raises(ApiRequestError):
        fetch_json("u", {})
    assert created[0].closed is True


def test_max_attempts_must_be_positive():
    with pytest.raises(ValueError):
        fetch_json("u", {}, session=FakeSession([]), max_attempts=0)
