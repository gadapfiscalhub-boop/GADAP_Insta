"""Email Hub administration router — strictly SUPER_ADMIN with MFA aal2."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.config import Settings
from app.core.repository import PlatformRepository
from app.core.security import (
    AuthPrincipal,
    get_repository,
    get_settings,
    require_aal2,
    require_super_admin,
)
from app.core.user_messages import catalog as msg
from app.modules.email_hub.service import EmailHubService
from app.modules.email_hub.transport import has_transport_credentials

router = APIRouter(prefix="/api/v1/admin/email", tags=["email-hub"])


class EmailDomainCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    domain_name: str = Field(min_length=3, max_length=255)
    transport_driver: Literal["smtp_tls", "microsoft_graph_oauth2", "api_transactional"]
    spf_verified: bool = False
    dkim_verified: bool = False
    dmarc_verified: bool = False


class EmailTemplateCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_key: str = Field(min_length=3, max_length=100)
    audience: Literal["INTERNAL", "CLIENT_PORTAL"]
    subject_template: str = Field(min_length=3, max_length=240)
    html_template: str = Field(min_length=1)
    text_template: str = Field(min_length=1)


class EmailSuppressionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    reason: Literal["BOUNCE", "COMPLAINT", "OPT_OUT", "ADMIN_BLOCK"] = "ADMIN_BLOCK"


class EmailTestSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_email: EmailStr


def get_email_hub(request: Request) -> EmailHubService:
    return request.app.state.email_hub


@router.get("/config")
def get_email_config(
    _aal2: AuthPrincipal = Depends(require_aal2),
    _admin: AuthPrincipal = Depends(require_super_admin),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    return {
        "driver": settings.email_transport,
        "app_env": settings.app_env,
        "from_address": settings.email_from_address,
        "from_name": settings.email_from_name,
        "staging_redirect_active": not settings.is_production,
        "staging_redirect_target": settings.super_admin_test_email or None,
        "has_credentials_configured": has_transport_credentials(settings),
    }


@router.get("/domains")
def list_domains(
    _aal2: AuthPrincipal = Depends(require_aal2),
    _admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    return repo.list_email_domains()


@router.post("/domains", status_code=status.HTTP_201_CREATED)
def create_domain(
    payload: EmailDomainCreateRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    try:
        domain = repo.create_email_domain(payload.model_dump())
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=msg.EMAIL_DOMAIN_DUPLICATE,
        ) from exc
    repo.append_audit_log(
        actor_user_id=admin.user_id,
        actor_role="SUPER_ADMIN",
        brand_profile_id=None,
        action="email.domain_created",
        resource_type="email_domain",
        resource_id=str(domain["id"]),
        metadata={"domain_name": domain["domain_name"], "driver": domain["transport_driver"]},
    )
    return domain


@router.get("/templates")
def list_templates(
    _aal2: AuthPrincipal = Depends(require_aal2),
    _admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    return [
        {
            "id": t["id"],
            "template_key": t["template_key"],
            "audience": t["audience"],
            "subject_template": t["subject_template"],
            "is_active": t["is_active"],
        }
        for t in repo.list_email_templates()
    ]


@router.post("/templates", status_code=status.HTTP_201_CREATED)
def create_template(
    payload: EmailTemplateCreateRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    try:
        tpl = repo.create_email_template(payload.model_dump())
    except FileExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=msg.EMAIL_TEMPLATE_DUPLICATE,
        ) from exc
    repo.append_audit_log(
        actor_user_id=admin.user_id,
        actor_role="SUPER_ADMIN",
        brand_profile_id=None,
        action="email.template_created",
        resource_type="email_template",
        resource_id=str(tpl["template_key"]),
        metadata={"audience": tpl["audience"]},
    )
    return {
        "id": tpl["id"],
        "template_key": tpl["template_key"],
        "audience": tpl["audience"],
        "subject_template": tpl["subject_template"],
        "is_active": tpl["is_active"],
    }


@router.get("/suppressions")
def list_suppressions(
    _aal2: AuthPrincipal = Depends(require_aal2),
    _admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    return repo.list_email_suppressions()


@router.post("/suppressions", status_code=status.HTTP_201_CREATED)
def create_suppression(
    payload: EmailSuppressionCreateRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> dict[str, Any]:
    sup = repo.create_email_suppression(
        {
            "email": str(payload.email),
            "reason": payload.reason,
            "created_by": admin.user_id,
        }
    )
    repo.append_audit_log(
        actor_user_id=admin.user_id,
        actor_role="SUPER_ADMIN",
        brand_profile_id=None,
        action="email.suppression_added",
        resource_type="email_suppression",
        resource_id=str(sup["id"]),
        metadata={"reason": sup["reason"]},
    )
    return sup


@router.delete("/suppressions/{suppression_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_suppression(
    suppression_id: UUID,
    _aal2: AuthPrincipal = Depends(require_aal2),
    admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> None:
    removed = repo.delete_email_suppression(suppression_id)
    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=msg.EMAIL_SUPPRESSION_NOT_FOUND,
        )
    repo.append_audit_log(
        actor_user_id=admin.user_id,
        actor_role="SUPER_ADMIN",
        brand_profile_id=None,
        action="email.suppression_removed",
        resource_type="email_suppression",
        resource_id=str(suppression_id),
    )


@router.get("/queue")
def list_queue(
    limit: int = 100,
    _aal2: AuthPrincipal = Depends(require_aal2),
    _admin: AuthPrincipal = Depends(require_super_admin),
    repo: PlatformRepository = Depends(get_repository),
) -> list[dict[str, Any]]:
    bounded = max(1, min(limit, 500))
    return repo.list_email_queue(limit=bounded)


@router.post("/test-send")
def send_test_email(
    payload: EmailTestSendRequest,
    _aal2: AuthPrincipal = Depends(require_aal2),
    admin: AuthPrincipal = Depends(require_super_admin),
    settings: Settings = Depends(get_settings),
    email_hub: EmailHubService = Depends(get_email_hub),
) -> dict[str, Any]:
    env_label = {
        "development": "Desenvolvimento",
        "staging": "Homologação",
        "production": "Produção",
    }[settings.app_env]
    return email_hub.send_templated_email(
        template_key="admin_test_email",
        expected_audience="INTERNAL",
        intended_recipient=str(payload.recipient_email),
        context={
            "environment_label": env_label,
            "driver_label": settings.email_transport,
        },
        idempotency_key=f"admin-test-{uuid4()}",
        actor_user_id=admin.user_id,
        actor_role="SUPER_ADMIN",
    )
