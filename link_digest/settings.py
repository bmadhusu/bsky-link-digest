"""Read settings from environment variables.

Error messages name the setting but never repeat its value, because these
messages end up in GitHub Actions logs.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field


class SettingsError(Exception):
    """A setting is missing or not usable."""


@dataclass(frozen=True)
class MailSettings:
    host: str
    port: int
    # repr=False keeps these out of any accidental print() of the object.
    user: str = field(repr=False)
    password: str = field(repr=False)
    to: str = field(repr=False)


@dataclass(frozen=True)
class Settings:
    handle: str
    window_hours: int
    top_n: int
    mail: MailSettings | None  # None for a dry run, which sends nothing


MAIL_NAMES = ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO"]


def load_settings(env: Mapping[str, str], *, dry_run: bool) -> Settings:
    def get(name: str) -> str:
        # GitHub Actions passes an unset secret as "", so blank means missing.
        return env.get(name, "").strip()

    required = ["BSKY_HANDLE"] if dry_run else ["BSKY_HANDLE", *MAIL_NAMES]
    missing = [name for name in required if not get(name)]
    if missing:
        raise SettingsError(f"Missing setting(s): {', '.join(missing)}")

    def positive_int(name: str, default: str = "") -> int:
        try:
            number = int(get(name) or default)
        except ValueError:
            number = 0
        if number < 1:
            raise SettingsError(f"{name} must be a whole number, 1 or more")
        return number

    mail = None
    if not dry_run:
        mail = MailSettings(
            host=get("SMTP_HOST"),
            port=positive_int("SMTP_PORT"),
            user=get("SMTP_USER"),
            password=get("SMTP_PASSWORD"),
            to=get("EMAIL_TO"),
        )
    return Settings(
        handle=get("BSKY_HANDLE").removeprefix("@"),
        window_hours=positive_int("WINDOW_HOURS", "24"),
        top_n=positive_int("TOP_N", "10"),
        mail=mail,
    )
