"""Sanitize optional trusted identity claims before persistence."""

from urllib.parse import urlparse


def optional_text(value, maximum, strip=False):
    if not isinstance(value, str):
        return None
    if strip:
        value = value.strip()
    return value if 0 < len(value) <= maximum else None


def trusted_claims(claims):
    photo = optional_text(claims.get("picture"), 2048)
    try:
        if photo and (
            not photo.isascii() or urlparse(photo).scheme != "https" or any(c.isspace() for c in photo)
        ):
            photo = None
    except ValueError:
        photo = None
    return dict(
        email=optional_text(claims.get("email"), 320),
        email_verified=claims.get("email_verified") is True,
        photo_url=photo,
    )
