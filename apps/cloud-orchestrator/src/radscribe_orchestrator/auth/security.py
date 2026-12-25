"""Identity Platform / Firebase JWT verification, RBAC, and Workstation Pairing Token lifecycle."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable, Optional

from fastapi import Depends, Header, HTTPException, status
from radscribe_schemas import PairingToken, UserProfile, UserRole, generate_uuidv7

from ..settings import Settings, get_settings
from ..store import StateStore


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user_id: str
    email: str
    roles: tuple[UserRole, ...]
    workstation_id: Optional[str] = None
    is_device_token: bool = False
    display_name: str = ""
    auth_source: str = "dev_bypass"


def _strip_iap_email_prefix(raw_email: str) -> str:
    cleaned = raw_email.strip()
    if ":" in cleaned:
        cleaned = cleaned.split(":", 1)[1].strip()
    return cleaned.lower()


def _derive_user_id_from_email(email: str) -> str:
    local_part = email.split("@", 1)[0].lower()
    slug = re.sub(r"[^a-z0-9]+", "_", local_part).strip("_") or "clinician"
    return f"iap_{slug}"


def _derive_display_name_from_email(email: str) -> str:
    local_part = email.split("@", 1)[0]
    parts = [p.capitalize() for p in re.split(r"[._-]+", local_part) if p]
    return " ".join(parts) if parts else email


def _resolve_iap_principal(
    raw_iap_email: str,
    store: StateStore,
    settings: Settings,
) -> AuthenticatedPrincipal:
    email = _strip_iap_email_prefix(raw_iap_email)
    if "@" not in email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed IAP email header")

    if settings.iap_allowed_domain and not email.endswith(f"@{settings.iap_allowed_domain}"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Domain restricted to @{settings.iap_allowed_domain}",
        )

    existing = next((u for u in store.list_users() if u.email.lower() == email), None)
    if existing:
        return AuthenticatedPrincipal(
            user_id=existing.user_id,
            email=existing.email,
            roles=tuple(existing.roles),
            display_name=existing.display_name,
            auth_source="iap",
        )

    is_admin = email in settings.admin_emails
    default_roles = (
        [UserRole.SUPER_ADMIN, UserRole.DEMO_PRESENTER, UserRole.RADIOLOGIST, UserRole.DATASET_CURATOR]
        if is_admin
        else [UserRole.RADIOLOGIST]
    )
    new_user = UserProfile(
        user_id=_derive_user_id_from_email(email),
        email=email,
        display_name=_derive_display_name_from_email(email),
        roles=default_roles,
        created_at=datetime.now(timezone.utc),
    )
    saved = store.upsert_user(new_user)
    return AuthenticatedPrincipal(
        user_id=saved.user_id,
        email=saved.email,
        roles=tuple(saved.roles),
        display_name=saved.display_name,
        auth_source="iap",
    )


def _verify_google_oidc_scheduler(raw_token: str, settings: Settings) -> Optional[AuthenticatedPrincipal]:
    try:
        from google.auth.transport import requests as google_requests  # type: ignore
        from google.oauth2 import id_token as google_id_token  # type: ignore

        claims = google_id_token.verify_oauth2_token(raw_token, google_requests.Request())
        email = str(claims.get("email", "")).strip().lower()
        if email and claims.get("email_verified") and email == settings.trusted_scheduler_sa:
            return AuthenticatedPrincipal(
                user_id="cloud_scheduler",
                email=email,
                roles=(UserRole.SUPER_ADMIN,),
                display_name="Cloud Scheduler",
                auth_source="oidc_scheduler",
            )
    except Exception:
        return None
    return None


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
        x_goog_authenticated_user_email: Optional[str] = Header(default=None),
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
                display_name=str(device_rec.get("workstation_label") or verified["user_id"]),
                auth_source="device_token",
            )

        # 2. Direct IAP identity forwarded by trusted private Cloud Run web proxy
        if x_goog_authenticated_user_email and (settings.trust_iap_headers or settings.auth_dev_bypass):
            return _resolve_iap_principal(x_goog_authenticated_user_email, store, settings)

        # 3. Cloud Scheduler OIDC ID token or Firebase / Identity Platform Bearer JWT
        if authorization and authorization.lower().startswith("bearer "):
            raw_token = authorization.split(" ", 1)[1].strip()
            scheduler_principal = _verify_google_oidc_scheduler(raw_token, settings)
            if scheduler_principal is not None:
                return scheduler_principal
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
                        display_name=decoded.get("name", ""),
                        auth_source="firebase_jwt",
                    )
                except Exception as exc:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail=f"JWT verification failed: {exc}",
                    ) from exc

        # 4. Local dev/test bypass (strictly disabled in production Terraform)
        if settings.auth_dev_bypass:
            uid = x_dev_user or "admin_demo"
            if x_dev_roles:
                roles = tuple(UserRole(r.strip()) for r in x_dev_roles.split(",") if r.strip())
                display_name = uid
                email = f"{uid}@radscribe.local"
            else:
                user = store.get_user(uid)
                roles = tuple(user.roles) if user else (UserRole.SUPER_ADMIN, UserRole.RADIOLOGIST)
                display_name = user.display_name if user else uid
                email = user.email if user else f"{uid}@radscribe.local"
            return AuthenticatedPrincipal(
                user_id=uid,
                email=email,
                roles=roles,
                display_name=display_name,
                auth_source="dev_bypass",
            )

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
