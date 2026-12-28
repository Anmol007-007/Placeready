from datetime import datetime, timedelta, timezone

import jwt
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from app.config import settings

# The method used to sign our session tokens. HS256 uses one shared secret.
ALGORITHM = "HS256"


def verify_google_token(token: str) -> dict:
    # Checks Google's signature, the expiry time, and that the token was issued for our Client ID.
    # Raises ValueError if any check fails.
    return id_token.verify_oauth2_token(
        token,
        google_requests.Request(),
        settings.google_client_id,
    )


def create_session_token(user_id: int) -> str:
    # Our own token. It holds only the user's ID and expiry time, not the role.
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),  # "subject": whom the token is about
        "iat": now,           # "issued at"
        "exp": now + timedelta(minutes=settings.session_ttl_minutes),  # "expires"
    }
    return jwt.encode(payload, settings.session_secret, algorithm=ALGORITHM)


def decode_session_token(token: str) -> dict:
    # Raises an error if the signature is wrong or the token has expired.
    return jwt.decode(token, settings.session_secret, algorithms=[ALGORITHM])