"""Pickup credential primitives (FR_01, NFR_02).

* Pickup codes are 6-digit PINs created by the deposit flow (UC3). Only
  HMAC-SHA256(PICKUP_CODE_SECRET, pin) as hex is stored, so a database leak
  alone does not reveal live PINs, while the terminal can still look a PIN up
  in a single indexed query (NFR_03). This must stay byte-for-byte identical
  to UC3's ``PickupCodeIssuer.hash_code``.
* A successful verify opens a pickup session (``pickup_sessions`` row) and
  returns a short-lived signed token naming it. The terminal presents the
  token to retry the unlock or to confirm collection, so knowing a parcel ID
  is not enough to open a door, mark a parcel collected or free a compartment.
  The signature proves the token was issued here; the row decides whether the
  session is still the active one.
"""
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
from pydantic import SecretStr

from app.config import Settings
from app.schemas.deposit import IssuedPickupCode

PICKUP_SESSION_TTL = timedelta(minutes=10)
_SESSION_AUDIENCE = 'smart-locker-terminal-pickup'


class PickupCodeHasher:
    def __init__(self, secret: SecretStr):
        self._key = secret.get_secret_value().encode('utf-8')

    def hash(self, code: str) -> str:
        return hmac.new(self._key, code.encode('ascii'), hashlib.sha256).hexdigest()


class InvalidPickupSession(Exception):
    """The pickup session token is missing, forged, expired or for another parcel."""


@dataclass(frozen=True)
class PickupSessionClaims:
    session_id: UUID
    parcel_id: UUID
    compartment_id: UUID
    locker_id: UUID


class PickupSessionTokens:
    def __init__(self, settings: Settings):
        self._secret = settings.jwt_secret.get_secret_value()
        self._issuer = settings.jwt_issuer

    def issue(self, session: PickupSessionClaims, now: datetime | None = None) -> str:
        now = now or datetime.now(timezone.utc)
        return jwt.encode(
            {
                'sid': str(session.session_id),
                'sub': str(session.parcel_id),
                'cmp': str(session.compartment_id),
                'lkr': str(session.locker_id),
                'iss': self._issuer,
                'aud': _SESSION_AUDIENCE,
                'iat': now,
                'exp': now + PICKUP_SESSION_TTL,
            },
            self._secret,
            algorithm='HS256',
        )

    def verify(self, token: str) -> PickupSessionClaims:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=['HS256'],
                issuer=self._issuer,
                audience=_SESSION_AUDIENCE,
                options={'require': ['sid', 'sub', 'cmp', 'lkr', 'iss', 'aud', 'iat', 'exp']},
            )
            return PickupSessionClaims(UUID(claims['sid']), UUID(claims['sub']), UUID(claims['cmp']),
                                       UUID(claims['lkr']))
        except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError) as exc:
            raise InvalidPickupSession() from exc


class PickupCodeIssuer:
    """Create a six-digit PIN and a keyed hash suitable for storage."""

    def __init__(self, secret: SecretStr | str | bytes) -> None:
        if isinstance(secret, SecretStr):
            secret_bytes = secret.get_secret_value().encode("utf-8")
        elif isinstance(secret, str):
            secret_bytes = secret.encode("utf-8")
        else:
            secret_bytes = secret

        if len(secret_bytes) < 32:
            raise ValueError("pickup-code secret must be at least 32 bytes")
        self._secret = secret_bytes

    def issue(self) -> IssuedPickupCode:
        plaintext = f"{secrets.randbelow(1_000_000):06d}"
        return IssuedPickupCode(
            code_id=uuid4(),
            plaintext=plaintext,
            code_hash=self.hash_code(plaintext),
        )

    def hash_code(self, plaintext: str) -> str:
        """Hash a PIN using the format UC4 must use when verifying it."""
        if not re.fullmatch(r"[0-9]{6}", plaintext):
            raise ValueError("pickup code must contain exactly six digits")
        return hmac.new(
            self._secret, plaintext.encode("ascii"), hashlib.sha256
        ).hexdigest()

    def verify(self, plaintext: str, expected_hash: str) -> bool:
        """Constant-time verification helper for the UC4 pickup service."""
        if not re.fullmatch(r"[0-9]{6}", plaintext):
            return False
        return hmac.compare_digest(self.hash_code(plaintext), expected_hash)