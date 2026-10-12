import os
from threading import Lock
import firebase_admin
from firebase_admin import auth
from fastapi import Request
from app.errors import ApiError

_lock = Lock()


def verify_token(token: str) -> dict:
    try:
        # Application default credentials / GOOGLE_APPLICATION_CREDENTIALS stay server-side.
        with _lock:
            try:
                firebase_admin.get_app()
            except ValueError:
                project = os.getenv("FIREBASE_PROJECT_ID", "").strip()
                if not project:
                    raise ApiError(503, "NOT_CONFIGURED", "Firebase authentication is not configured.")
                if os.getenv("FIREBASE_AUTH_EMULATOR_HOST") and os.getenv("ENVIRONMENT", "development") != "development":
                    raise ApiError(503, "NOT_CONFIGURED", "Authentication emulator is development-only.")
                firebase_admin.initialize_app(options={"projectId": project})
        return auth.verify_id_token(token, check_revoked=True)
    except ApiError:
        raise
    except (auth.InvalidIdTokenError, auth.RevokedIdTokenError, auth.UserDisabledError, auth.UserNotFoundError, ValueError):
        raise ApiError(401, "UNAUTHENTICATED", "Valid Firebase credentials required.") from None
    except Exception:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Authentication temporarily unavailable.") from None


def identity(request: Request):
    parts = request.headers.get("Authorization", "").split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or len(parts[1]) > 16384:
        raise ApiError(401, "UNAUTHENTICATED", "Valid Firebase credentials required.")
    claims = verify_token(parts[1])
    uid = claims.get("uid")
    if not isinstance(uid, str) or not 0 < len(uid) <= 128:
        raise ApiError(401, "UNAUTHENTICATED", "Valid Firebase credentials required.")
    from app.limits import limiter
    limiter.check("user:" + uid, int(os.getenv("USER_RPM", "120")))
    return claims
