import json
import os
import sys

import firebase_admin
import httpx
from firebase_admin import auth, credentials


# -----------------------------------
# Firebase Admin initialization
# -----------------------------------

service_account = json.loads(
    os.environ["FIREBASE_SERVICE_ACCOUNT_JSON"]
)

cred = credentials.Certificate(service_account)

firebase_admin.initialize_app(
    cred,
    {
        "projectId": service_account["project_id"],
    },
)

UID = "ride-saathi-backend-test"


# -----------------------------------
# Create test user if it doesn't exist
# -----------------------------------

try:
    user = auth.get_user(UID)
    print(
        f"Using existing Firebase user: {user.uid}",
        file=sys.stderr,
    )

except auth.UserNotFoundError:
    user = auth.create_user(
        uid=UID,
        email="backend-test@ridesaathi.local",
        email_verified=True,
        display_name="Ride Saathi Test User",
    )

    print(
        f"Created Firebase user: {user.uid}",
        file=sys.stderr,
    )


# -----------------------------------
# Generate custom token
# -----------------------------------

custom_token = auth.create_custom_token(UID).decode()


# -----------------------------------
# Exchange custom token for ID token
# -----------------------------------

api_key = os.environ["FIREBASE_WEB_API_KEY"]

response = httpx.post(
    (
        "https://identitytoolkit.googleapis.com/v1/"
        f"accounts:signInWithCustomToken?key={api_key}"
    ),
    json={
        "token": custom_token,
        "returnSecureToken": True,
    },
    timeout=10,
)


if response.is_error:
    print(
        f"Firebase token exchange failed: "
        f"{response.status_code} {response.text}",
        file=sys.stderr,
    )

response.raise_for_status()

data = response.json()

# Keep stdout ONLY as the token
print(data["idToken"])
