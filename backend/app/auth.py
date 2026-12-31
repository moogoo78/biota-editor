import hashlib
import hmac
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User

bearer = HTTPBearer(auto_error=False)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def _verify_werkzeug_scrypt(pw: str, hashed: str) -> bool:
    """Check a hash made by werkzeug's generate_password_hash (the old Biota app):
    ``scrypt:N:r:p$salt$hexdigest``."""
    try:
        method, salt, digest = hashed.split("$", 2)
        _, n, r, p = method.split(":")
        n, r, p = int(n), int(r), int(p)
        calc = hashlib.scrypt(
            pw.encode(), salt=salt.encode(), n=n, r=r, p=p, maxmem=132 * n * r * p, dklen=64
        ).hex()
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calc, digest)


def is_legacy_hash(hashed: str) -> bool:
    return hashed.startswith("scrypt:")


def verify_password(pw: str, hashed: str) -> bool:
    if is_legacy_hash(hashed):
        return _verify_werkzeug_scrypt(pw, hashed)
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.token_ttl_hours)
    return jwt.encode({"sub": str(user.id), "exp": exp}, settings.secret_key, algorithm="HS256")


def _token_user(token: str, db: Session) -> User | None:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
    return user if user and user.is_active else None


def optional_user(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User | None:
    """For public pages: who is signed in, if anyone. A stale token reads as nobody."""
    return _token_user(cred.credentials, db) if cred else None


def current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if cred is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    user = _token_user(cred.credentials, db)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    return user
