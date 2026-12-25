"""Run the whole program against fake Bluesky and mail servers."""

import smtplib
from pathlib import Path

import httpx
import pytest
from conftest import FULL_ENV, MAIL_ENV, FakeBluesky

SECRETS = [MAIL_ENV["SMTP_USER"], MAIL_ENV["SMTP_PASSWORD"], MAIL_ENV["EMAIL_TO"]]


def follows(*names):
    return {"follows": [{"did": f"did:plc:{n}", "handle": f"{n}.example.com"} for n in names]}


def bluesky_with(working, failing):
    names = [f"ok{n}" for n in range(working)] + [f"bad{n}" for n in range(failing)]
    pages = {(f"did:plc:ok{n}", None): {"feed": []} for n in range(working)}
    # Accounts without a page get a 400 error from FakeBluesky.
    return FakeBluesky({("me.example.com", None): follows(*names), **pages})


def bodies(message):
    return [part.get_content() for part in message.iter_parts()]


def test_email_is_sent_with_ranked_links_in_both_formats(run, sample_bluesky, mail_server):
    assert run(sample_bluesky) == 0

    assert mail_server.connections == [("smtp.example.com", 465)]
    assert mail_server.logins == [(MAIL_ENV["SMTP_USER"], MAIL_ENV["SMTP_PASSWORD"])]
    [message] = mail_server.messages
    assert message["Subject"] == "Link digest: Sat Dec 26"
    assert message["To"] == MAIL_ENV["EMAIL_TO"]
    assert [p.get_content_type() for p in message.iter_parts()] == ["text/plain", "text/html"]

    text, html = bodies(message)
    assert "1. Growing tomatoes <b>indoors</b> & out" in text
    assert "Shared by 2 people: @alice.example.com, @bob.example.com" in text
    assert "Growing tomatoes &lt;b&gt;indoors&lt;/b&gt; &amp; out" in html
    order = ["Growing tomatoes", "The quoted story", "A video", "Another video", "A classic essay"]
    positions = [text.index(title) for title in order]
    assert positions == sorted(positions)
    assert "6. " not in text


def test_empty_day_sends_nothing_today_email(run, mail_server):
    assert run(bluesky_with(working=2, failing=0)) == 0
    [message] = mail_server.messages
    for body in bodies(message):
        assert "Nothing today" in body


@pytest.mark.parametrize(("working", "failing"), [(2, 1), (2, 2)], ids=["third", "exactly-half"])
def test_failing_account_is_skipped_and_counted(run, mail_server, working, failing):
    assert run(bluesky_with(working, failing)) == 0
    [message] = mail_server.messages
    for body in bodies(message):
        assert f"{failing} account" in body
        assert "could not be read." in body


def test_more_than_half_failing_exits_with_error_and_sends_nothing(run, mail_server, capsys):
    assert run(bluesky_with(working=1, failing=2)) == 1
    assert mail_server.connections == []
    assert "2 of 3 accounts could not be read" in capsys.readouterr().err


def test_failing_follow_list_exits_with_error_and_sends_nothing(run, mail_server, capsys):
    fake = FakeBluesky({("me.example.com", None): httpx.Response(503)})
    assert run(fake) == 1
    assert mail_server.connections == []
    assert "Could not fetch the follow list (HTTP 503)" in capsys.readouterr().err


def test_dry_run_writes_both_files_and_sends_nothing(run, sample_bluesky, mail_server, capsys):
    # No email settings at all.
    assert run(sample_bluesky, "--dry-run", env={"BSKY_HANDLE": "me.example.com"}) == 0

    assert mail_server.connections == []
    assert "Growing tomatoes &lt;b&gt;" in Path("digest.html").read_text(encoding="utf-8")
    assert "Growing tomatoes <b>" in Path("digest.txt").read_text(encoding="utf-8")
    assert "tomatoes" not in capsys.readouterr().out


@pytest.mark.parametrize("name", FULL_ENV)
@pytest.mark.parametrize("blank", [True, False], ids=["blank", "unset"])
def test_missing_setting_is_named_and_no_secret_is_printed(run, mail_server, capsys, name, blank):
    env = {key: value for key, value in FULL_ENV.items() if key != name}
    if blank:
        env[name] = ""
    fake = FakeBluesky({})
    assert run(fake, env=env) == 1

    output = "".join(capsys.readouterr())
    assert name in output
    assert not any(secret in output for secret in SECRETS)
    assert fake.requests == []
    assert mail_server.connections == []


def test_all_missing_settings_are_named_at_once(run, capsys):
    assert run(FakeBluesky({}), env={}) == 1
    error = capsys.readouterr().err
    assert all(name in error for name in FULL_ENV)


@pytest.mark.parametrize("name", ["SMTP_PORT", "WINDOW_HOURS", "TOP_N"])
@pytest.mark.parametrize("value", ["abc", "0", "-1"])
def test_bad_number_setting_is_named(run, capsys, name, value):
    assert run(FakeBluesky({}), env={**FULL_ENV, name: value}) == 1
    assert f"{name} must be a whole number" in capsys.readouterr().err


def test_window_and_top_n_settings_are_used(run, sample_bluesky):
    env = {"BSKY_HANDLE": "@me.example.com", "WINDOW_HOURS": "2", "TOP_N": "1"}
    assert run(sample_bluesky, "--dry-run", env=env) == 0
    text = Path("digest.txt").read_text(encoding="utf-8")
    assert "last 2 hours" in text
    assert "Shared by 1 person: @alice.example.com" in text  # bob shared 3 hours ago
    assert "2. " not in text


def test_successful_run_prints_no_private_information(run, sample_bluesky, mail_server, capsys):
    assert run(sample_bluesky) == 0
    output = "".join(capsys.readouterr())
    private = [*SECRETS, "alice", "tomatoes", "example.org"]
    assert not any(word in output for word in private)


@pytest.mark.parametrize(
    "error",
    [
        smtplib.SMTPAuthenticationError(535, b"password-secret is wrong"),
        smtplib.SMTPRecipientsRefused({"reader-secret@example.com": (550, b"no")}),
        RuntimeError("bug mentioning sender-secret@example.com"),
    ],
)
def test_mail_failure_exits_with_error_and_prints_no_secret(
    run, sample_bluesky, mail_server, capsys, error
):
    mail_server.login_error = error
    assert run(sample_bluesky) == 1
    output = "".join(capsys.readouterr())
    assert type(error).__name__ in output
    assert not any(secret in output for secret in SECRETS)


def test_port_587_switches_to_encryption_before_login(run, sample_bluesky, mail_server):
    assert run(sample_bluesky, env={**FULL_ENV, "SMTP_PORT": "587"}) == 0
    assert mail_server.started_tls
    assert len(mail_server.messages) == 1
