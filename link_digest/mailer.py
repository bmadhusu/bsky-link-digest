"""Send the digest by email."""

import smtplib
import ssl
from email.message import EmailMessage

from .render import Digest
from .settings import MailSettings

TIMEOUT_SECONDS = 30


class MailError(Exception):
    """The email could not be sent."""


def send_digest(digest: Digest, mail: MailSettings) -> None:
    try:
        message = EmailMessage()
        message["Subject"] = digest.subject
        message["From"] = mail.user
        message["To"] = mail.to
        message.set_content(digest.text)
        message.add_alternative(digest.html, subtype="html")

        with _connect(mail) as server:
            server.login(mail.user, mail.password)
            server.send_message(message)
    except (smtplib.SMTPException, OSError, ValueError) as error:
        # Only the type of error: its message can contain email addresses.
        # "from None" stops Python showing the original error as well.
        raise MailError(f"Could not send the email ({type(error).__name__})") from None


def _connect(mail: MailSettings) -> smtplib.SMTP:
    context = ssl.create_default_context()
    if mail.port == 465:  # encrypted from the start
        return smtplib.SMTP_SSL(mail.host, mail.port, timeout=TIMEOUT_SECONDS, context=context)
    server = smtplib.SMTP(mail.host, mail.port, timeout=TIMEOUT_SECONDS)
    try:
        server.starttls(context=context)  # switch to encryption before logging in
    except Exception:
        server.close()
        raise
    return server
