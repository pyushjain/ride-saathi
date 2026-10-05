"""Firebase Admin verification; no HTTP request or database dependencies."""

import json
import os
from threading import Lock

import firebase_admin
from firebase_admin import auth, credentials

from app.core.errors import ApiError
from app.core.security import unauthenticated

_init_lock = Lock()


def verify_firebase(token: str) -> dict:
    try:
        with _init_lock:
            try:
                firebase_admin.get_app()
            except ValueError:
                account_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")
                credential = (
                    credentials.Certificate(json.loads(account_json))
                    if account_json
                    else None
                )
                firebase_admin.initialize_app(credential=credential)
    except Exception:
        raise ApiError(
            503, "SERVICE_UNAVAILABLE", "Authentication service unavailable."
        ) from None
    try:
        return auth.verify_id_token(token, check_revoked=True)
    except auth.CertificateFetchError:
        raise ApiError(
            503, "SERVICE_UNAVAILABLE", "Authentication service unavailable."
        ) from None
    except (
        auth.InvalidIdTokenError,
        auth.RevokedIdTokenError,
        auth.UserDisabledError,
        auth.UserNotFoundError,
        ValueError,
    ):
        raise unauthenticated() from None
    except Exception:
        raise ApiError(
            503, "SERVICE_UNAVAILABLE", "Authentication service unavailable."
        ) from None
