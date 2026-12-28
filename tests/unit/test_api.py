import pytest
import requests

from elec_fr import api


def response(status, body=b"[1]"):
    result = requests.Response()
    result.status_code = status
    result._content = body
    return result


@pytest.fixture
def replies(monkeypatch):
    """Queue of fake replies; `replies.waits` records the pauses instead of sleeping."""

    class Replies(list):
        waits = []

    queue = Replies()
    queue.waits = []

    def fake_get(url, params, timeout):
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(api.requests, "get", fake_get)
    monkeypatch.setattr(api.time, "sleep", queue.waits.append)
    return queue


@pytest.mark.parametrize(
    "failure",
    [
        response(429),
        response(503),
        requests.ConnectionError("network"),
        requests.Timeout("slow"),
        response(200, b'[{"cut": '),
    ],
)
def test_transient_errors_are_retried(replies, failure):
    replies += [failure, failure, response(200)]
    assert api.get_json("http://x", {}) == [1]
    assert replies.waits == [2, 5]


def test_client_errors_are_not_retried(replies):
    replies.append(response(400))
    with pytest.raises(requests.HTTPError):
        api.get_json("http://x", {})
    assert replies.waits == []


def test_gives_up_after_the_last_wait(replies):
    replies += [response(500)] * 6
    with pytest.raises(api.DataError, match="6 attempts: HTTP 500"):
        api.get_json("http://x", {})
    assert replies == []
