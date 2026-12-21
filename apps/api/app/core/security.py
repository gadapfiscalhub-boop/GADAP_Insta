"""JWT validation, MFA aal2 double barrier, brand context & 403 audit helpers."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings
from app.core.db import current_rls_claims
from app.core.repository import PlatformRepository
from app.core.user_messages import catalog as msg

MFA_ONBOARDING_PATH = "/acesso/configurar-mfa"
SENSITIVE_BRAND_ROLES = frozenset({"ADMIN_MASTER", "FINANCEIRO"})
BRAND_HEADER_NAME = "X-Brand-Profile-Id"

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthPrincipal:
    user_id: UUID
    email: str
    full_name: str
    aal: Literal["aal1", "aal2"]
    iat: int
    session_id: str | None
    is_super_admin: bool
    status: str
    memberships: dict[UUID, str]
    raw_claims: dict[str, Any]

    @property
    def is_aal2(self) -> bool:
        return self.aal == "aal2"

    @property
    def requires_mfa_onboarding(self) -> bool:
        if self.is_aal2:
            return False
        if self.is_super_admin:
            return True
        return any(role in SENSITIVE_BRAND_ROLES for role in self.memberships.values())

    @property
    def primary_role_label(self) -> str:
        if self.is_super_admin:
            return "SUPER_ADMIN"
        if self.memberships:
            return next(iter(self.memberships.values()))
        return "NONE"


@dataclass(frozen=True)
class BrandContext:
    principal: AuthPrincipal
    brand_profile_id: UUID
    role: str | None
    request: Request
    repo: PlatformRepository

    def assert_resource_brand(
        self, resource_brand_id: UUID, resource_type: str = "resource"
    ) -> None:
        if resource_brand_id != self.brand_profile_id:
            record_forbidden_audit(
                self.repo,
                self.request,
                self.principal,
                action="brand.cross_brand_denied",
                resource_type=resource_type,
                resource_id=str(resource_brand_id),
                brand_profile_id=self.brand_profile_id,
                reason="header_resource_mismatch",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=msg.BRAND_MISMATCH_DENIED,
            )


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_repository(request: Request) -> PlatformRepository:
    return request.app.state.repo


ASYMMETRIC_JWT_ALGS = frozenset({"ES256", "RS256", "EdDSA"})


@lru_cache(maxsize=8)
def _get_jwk_client(jwks_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(jwks_url, cache_keys=True)


def decode_supabase_jwt(token: str, settings: Settings) -> dict[str, Any]:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=msg.AUTH_INVALID_TOKEN,
        ) from exc

    alg = str(header.get("alg", ""))
    jwks_url = settings.effective_supabase_jwks_url

    try:
        if alg in ASYMMETRIC_JWT_ALGS and jwks_url:
            signing_key = _get_jwk_client(jwks_url).get_signing_key_from_jwt(token)
            claims: dict[str, Any] = jwt.decode(
                token,
                signing_key.key,
                algorithms=[alg],
                options={"require": ["sub", "exp"], "verify_aud": False},
            )
            return claims

        if alg == "HS256" and settings.supabase_jwt_secret:
            claims = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                options={"require": ["sub", "exp"], "verify_aud": False},
            )
            return claims
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=msg.AUTH_INVALID_TOKEN,
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=msg.AUTH_INVALID_TOKEN,
    )


def record_forbidden_audit(
    repo: PlatformRepository,
    request: Request,
    principal: AuthPrincipal | None,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    brand_profile_id: UUID | None = None,
    reason: str = "",
) -> None:
    ip_address = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    repo.append_audit_log(
        actor_user_id=principal.user_id if principal else None,
        actor_role=principal.primary_role_label if principal else None,
        brand_profile_id=brand_profile_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        http_status=403,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "path": request.url.path,
            "method": request.method,
            "reason": reason,
        },
    )


def get_current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    repo: PlatformRepository = Depends(get_repository),
    settings: Settings = Depends(get_settings),
) -> AuthPrincipal:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=msg.AUTH_REQUIRED,
        )

    # Authorization never trusts user_metadata inside the JWT — roles come from the DB.
    claims = decode_supabase_jwt(credentials.credentials, settings)
    try:
        user_id = UUID(str(claims["sub"]))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=msg.AUTH_INVALID_TOKEN,
        ) from exc

    profile = repo.get_user_profile(user_id)
    if not profile or profile.get("status") != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=msg.AUTH_ACCOUNT_INACTIVE,
        )

    raw_aal = str(claims.get("aal", "aal1"))
    aal: Literal["aal1", "aal2"] = "aal2" if raw_aal == "aal2" else "aal1"
    iat = int(claims.get("iat", 0))
    session_id = str(claims["session_id"]) if claims.get("session_id") else None

    memberships_rows = repo.list_user_memberships(user_id)
    memberships: dict[UUID, str] = {
        row["brand_profile_id"]: str(row["role"]) for row in memberships_rows
    }

    if repo.is_session_revoked(
        user_id=user_id,
        brand_profile_ids=list(memberships.keys()),
        token_iat=iat,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=msg.AUTH_SESSION_REVOKED,
        )

    current_rls_claims.set(
        {"sub": str(user_id), "aal": aal, "role": "authenticated"}
    )

    return AuthPrincipal(
        user_id=user_id,
        email=str(profile["email"]),
        full_name=str(profile["full_name"]),
        aal=aal,
        iat=iat,
        session_id=session_id,
        is_super_admin=bool(profile.get("is_super_admin", False)),
        status=str(profile["status"]),
        memberships=memberships,
        raw_claims=claims,
    )


def require_aal2(
    request: Request,
    principal: AuthPrincipal = Depends(get_current_principal),
    repo: PlatformRepository = Depends(get_repository),
) -> AuthPrincipal:
    """Mandatory MFA aal2 gate for all sensitive endpoints (introspected in CI)."""
    if not principal.is_aal2:
        record_forbidden_audit(
            repo,
            request,
            principal,
            action="mfa.aal2_required_denied",
            resource_type="endpoint",
            resource_id=request.url.path,
            reason="aal1_blocked_on_sensitive_route",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.MFA_REQUIRED,
            headers={"X-MFA-Setup-Required": MFA_ONBOARDING_PATH},
        )
    return principal


def require_super_admin(
    request: Request,
    principal: AuthPrincipal = Depends(require_aal2),
    repo: PlatformRepository = Depends(get_repository),
) -> AuthPrincipal:
    """Restricts Platform Administration & Email Hub to SUPER_ADMIN with aal2."""
    if not principal.is_super_admin:
        record_forbidden_audit(
            repo,
            request,
            principal,
            action="platform_admin.denied",
            resource_type="endpoint",
            resource_id=request.url.path,
            reason="not_super_admin",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.PLATFORM_ADMIN_REQUIRED,
        )
    return principal


def require_brand_context(
    request: Request,
    x_brand_profile_id: str | None = Header(default=None, alias=BRAND_HEADER_NAME),
    principal: AuthPrincipal = Depends(get_current_principal),
    repo: PlatformRepository = Depends(get_repository),
) -> BrandContext:
    """Validates mandatory X-Brand-Profile-Id against memberships and MFA aal2 rules."""
    if not x_brand_profile_id:
        record_forbidden_audit(
            repo,
            request,
            principal,
            action="brand.header_missing",
            resource_type="brand_context",
            reason="missing_x_brand_profile_id",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.BRAND_HEADER_REQUIRED,
        )

    try:
        brand_id = UUID(x_brand_profile_id.strip())
    except ValueError as exc:
        record_forbidden_audit(
            repo,
            request,
            principal,
            action="brand.header_invalid",
            resource_type="brand_context",
            resource_id=x_brand_profile_id,
            reason="invalid_uuid",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg.BRAND_HEADER_INVALID,
        ) from exc

    brand = repo.get_brand(brand_id)
    if not brand:
        record_forbidden_audit(
            repo,
            request,
            principal,
            action="brand.access_denied",
            resource_type="brand_profile",
            resource_id=str(brand_id),
            brand_profile_id=brand_id,
            reason="brand_not_found_or_denied",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.BRAND_ACCESS_DENIED,
        )

    if principal.is_super_admin:
        if not principal.is_aal2:
            record_forbidden_audit(
                repo,
                request,
                principal,
                action="mfa.aal2_required_denied",
                resource_type="brand_profile",
                resource_id=str(brand_id),
                brand_profile_id=brand_id,
                reason="super_admin_aal1_brand_access",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=msg.MFA_REQUIRED,
                headers={"X-MFA-Setup-Required": MFA_ONBOARDING_PATH},
            )
        return BrandContext(
            principal=principal,
            brand_profile_id=brand_id,
            role="SUPER_ADMIN",
            request=request,
            repo=repo,
        )

    role = principal.memberships.get(brand_id)
    if role is None:
        record_forbidden_audit(
            repo,
            request,
            principal,
            action="brand.cross_brand_denied",
            resource_type="brand_profile",
            resource_id=str(brand_id),
            brand_profile_id=brand_id,
            reason="no_active_membership",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.BRAND_ACCESS_DENIED,
        )

    if role in SENSITIVE_BRAND_ROLES and not principal.is_aal2:
        record_forbidden_audit(
            repo,
            request,
            principal,
            action="mfa.aal2_required_denied",
            resource_type="brand_profile",
            resource_id=str(brand_id),
            brand_profile_id=brand_id,
            reason="sensitive_role_aal1_blocked",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=msg.MFA_REQUIRED,
            headers={"X-MFA-Setup-Required": MFA_ONBOARDING_PATH},
        )

    return BrandContext(
        principal=principal,
        brand_profile_id=brand_id,
        role=role,
        request=request,
        repo=repo,
    )
