"""Identity Platform / Firebase JWT verification, RBAC, and Workstation Pairing Token lifecycle."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable, Optional

from fastapi import Depends, Header, HTTPException, status
from radscribe_schemas import PairingToken, UserRole, generate_uuidv7

from ..settings import Settings, get_settings
from ..store import StateStore


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user_id: str
    email: str
    roles: tuple[UserRole, ...]
    workstation_id: Optional[str] = None
    is_device_token: bool = False


def sign_device_token(workstation_id: str, user_id: str, secret: str) -> str:
    payload = json.dumps({"wid": workstation_id, "uid": user_id}, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(payload).decode("ascii") + "." + base64.urlsafe_b64encode(sig).decode("ascii")


def verify_device_token(token: str, secret: str) -> Optional[dict[str, str]]:
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        payload = base64.urlsafe_b64decode(payload_b64.encode("ascii"))
        expected_sig = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).digest()
        provided_sig = base64.urlsafe_b64decode(sig_b64.encode("ascii"))
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        data = json.loads(payload.decode("utf-8"))
        return {"workstation_id": str(data["wid"]), "user_id": str(data["uid"])}
    except Exception:
        return None


def issue_pairing_token(
    store: StateStore,
    user_id: str,
    workstation_label: str = "Reading Room Workstation",
    ttl_minutes: int = 5,
) -> PairingToken:
    code = f"RS-{secrets.token_hex(3).upper()}"
    token = PairingToken(
        code=code,
        user_id=user_id,
        workstation_label=workstation_label,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes),
        used=False,
        revoked=False,
    )
    return store.save_pairing_token(token)


def exchange_pairing_token(
    store: StateStore,
    code: str,
    secret: str,
    now: Optional[datetime] = None,
) -> dict[str, str]:
    now = now or datetime.now(timezone.utc)
    token = store.get_pairing_token(code.strip().upper())
    if not token:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid pairing code")
    if token.revoked:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Pairing code revoked")
    if token.used:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Pairing code already consumed (single-use)")
    if now >= token.expires_at:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Pairing code expired")

    workstation_id = f"ws_{generate_uuidv7()[:12]}"
    updated = token.model_copy(update={"used": True, "workstation_id": workstation_id})
    store.save_pairing_token(updated)

    device_token = sign_device_token(workstation_id=workstation_id, user_id=token.user_id, secret=secret)
    store.save_paired_device(
        workstation_id,
        {
            "workstation_id": workstation_id,
            "user_id": token.user_id,
            "workstation_label": token.workstation_label,
            "paired_at": now.isoformat(),
            "revoked": False,
        },
    )
    return {
        "workstation_id": workstation_id,
        "user_id": token.user_id,
        "device_token": device_token,
    }


def make_auth_dependency(get_store: Callable[[], StateStore], settings_provider: Callable[[], Settings] = get_settings):
    def _authenticate(
        authorization: Optional[str] = Header(default=None),
        x_device_token: Optional[str] = Header(default=None),
        x_dev_user: Optional[str] = Header(default=None),
        x_dev_roles: Optional[str] = Header(default=None),
    ) -> AuthenticatedPrincipal:
        settings = settings_provider()
        store = get_store()

        # 1. Scoped workstation device token path
        if x_device_token:
            verified = verify_device_token(x_device_token, settings.device_token_secret)
            if not verified:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid workstation device token")
            device_rec = store.get_paired_device(verified["workstation_id"])
            if not device_rec or device_rec.get("revoked"):
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Workstation device revoked")
            return AuthenticatedPrincipal(
                user_id=verified["user_id"],
                email=f"{verified['user_id']}@device.local",
                roles=(UserRole.RADIOLOGIST,),
                workstation_id=verified["workstation_id"],
                is_device_token=True,
            )

        # 2. Firebase / Identity Platform Bearer JWT verification
        if authorization and authorization.lower().startswith("bearer "):
            raw_token = authorization.split(" ", 1)[1].strip()
            if not settings.auth_dev_bypass:
                try:
                    from firebase_admin import auth as fb_auth  # type: ignore

                    decoded = fb_auth.verify_id_token(raw_token)
                    raw_roles = decoded.get("roles") or [UserRole.RADIOLOGIST.value]
                    roles = tuple(UserRole(r) for r in raw_roles)
                    return AuthenticatedPrincipal(
                        user_id=decoded["uid"],
                        email=decoded.get("email", ""),
                        roles=roles,
                    )
                except Exception as exc:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail=f"JWT verification failed: {exc}",
                    ) from exc

        # 3. Local dev/test bypass (strictly disabled in production Terraform)
        if settings.auth_dev_bypass:
            uid = x_dev_user or "admin_demo"
            if x_dev_roles:
                roles = tuple(UserRole(r.strip()) for r in x_dev_roles.split(",") if r.strip())
            else:
                user = store.get_user(uid)
                roles = tuple(user.roles) if user else (UserRole.SUPER_ADMIN, UserRole.RADIOLOGIST)
            return AuthenticatedPrincipal(user_id=uid, email=f"{uid}@radscribe.local", roles=roles)

        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication credentials")

    return _authenticate


def require_roles(
    auth_dep: Callable[..., AuthenticatedPrincipal],
    allowed: Iterable[UserRole],
) -> Callable[..., AuthenticatedPrincipal]:
    allowed_set = set(allowed)

    def _checker(principal: AuthenticatedPrincipal = Depends(auth_dep)) -> AuthenticatedPrincipal:
        if not any(role in allowed_set for role in principal.roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient role. Required one of: {[r.value for r in allowed_set]}",
            )
        return principal

    return _checker
