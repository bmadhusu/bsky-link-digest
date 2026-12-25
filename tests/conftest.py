"""Stand-ins for Bluesky and the mail server, shared by all tests."""

import json
import socket
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from link_digest.bluesky import BlueskyClient
from link_digest.cli import main

SAMPLE_DATA = Path(__file__).parent / "sample_data"
NOW = datetime(2026, 12, 26, 11, 17, tzinfo=UTC)
CUTOFF = datetime(2026, 12, 25, 11, 17, tzinfo=UTC)

MAIL_ENV = {
    "SMTP_HOST": "smtp.example.com",
    "SMTP_PORT": "465",
    "SMTP_USER": "sender-secret@example.com",
    "SMTP_PASSWORD": "password-secret",
    "EMAIL_TO": "reader-secret@example.com",
}
FULL_ENV = {"BSKY_HANDLE": "me.example.com", **MAIL_ENV}


@pytest.fixture(autouse=True)
def no_real_network(monkeypatch):
    """Make any attempt to reach a real server fail the test."""

    def refuse(*args, **kwargs):
        pytest.fail("A test tried to use the real network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def sample(name):
    return json.loads((SAMPLE_DATA / f"{name}.json").read_text(encoding="utf-8"))


class FakeBluesky:
    """Answers requests from `pages`: {(actor, cursor): page}.

    A page is a dict (sent as JSON), or a list of httpx.Response objects and
    dicts, used one per request, to act out a server that fails and recovers.
    """

    def __init__(self, pages):
        self.pages = pages
        self.requests = []
        self.sleeps = []
        self.transport = httpx.MockTransport(self._answer)

    def _answer(self, request):
        assert request.method == "GET"
        assert request.url.host == "public.api.bsky.app"
        params = request.url.params
        assert params["limit"] == "100"
        key = (params["actor"], params.get("cursor"))
        self.requests.append(key)
        page = self.pages.get(key, httpx.Response(400, json={"error": "NotFound"}))
        if isinstance(page, list):
            page = page.pop(0)
        return page if isinstance(page, httpx.Response) else httpx.Response(200, json=page)

    def client(self):
        return BlueskyClient(self.transport, self.sleeps.append)


@pytest.fixture
def sample_bluesky():
    """Three follows (alice, bob, carol) with realistic saved responses."""
    return FakeBluesky(
        {
            ("me.example.com", None): sample("follows_page_1"),
            ("me.example.com", "follows-2"): sample("follows_page_2"),
            ("did:plc:alice", None): sample("feed_alice_page_1"),
            ("did:plc:alice", "alice-2"): sample("feed_alice_page_2"),
            ("did:plc:bob", None): sample("feed_bob"),
            ("did:plc:carol", None): sample("feed_carol"),
        }
    )


class FakeMailServer:
    def __init__(self):
        self.connections = []
        self.logins = []
        self.messages = []
        self.started_tls = False
        self.login_error = None

    def connect(self, host, port, **kwargs):
        self.connections.append((host, port))
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def starttls(self, **kwargs):
        self.started_tls = True

    def login(self, user, password):
        if self.login_error:
            raise self.login_error
        self.logins.append((user, password))

    def send_message(self, message):
        message.as_bytes()  # the real one does this, and it fails on bad text
        self.messages.append(message)


@pytest.fixture
def mail_server(monkeypatch):
    server = FakeMailServer()
    monkeypatch.setattr("smtplib.SMTP_SSL", server.connect)
    monkeypatch.setattr("smtplib.SMTP", server.connect)
    return server


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Run the whole program in an empty folder, with fakes."""
    monkeypatch.chdir(tmp_path)

    def run_program(bluesky, *argv, env=FULL_ENV):
        return main(
            argv, env=env, now=NOW, transport=bluesky.transport, sleep=bluesky.sleeps.append
        )

    return run_program
