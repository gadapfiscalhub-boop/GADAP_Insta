"""Email Hub business service: audience segregation, suppression, idempotency & staging redirect."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status

from app.core.config import Settings
from app.core.repository import PlatformRepository
from app.core.user_messages import catalog as msg
from app.modules.email_hub.templates.catalog import BUILTIN_TEMPLATES, render_email_template
from app.modules.email_hub.transport import EmailMessage, EmailTransportAdapter


def seed_builtin_templates(repo: PlatformRepository) -> None:
    for tpl in BUILTIN_TEMPLATES:
        if repo.get_email_template(tpl["template_key"]) is None:
            repo.create_email_template(dict(tpl))


class EmailHubService:
    def __init__(
        self,
        *,
        settings: Settings,
        repo: PlatformRepository,
        transport: EmailTransportAdapter,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.transport = transport

    def send_templated_email(
        self,
        *,
        template_key: str,
        expected_audience: str,
        intended_recipient: str,
        context: dict[str, Any],
        idempotency_key: str,
        actor_user_id: UUID | None = None,
        actor_role: str | None = None,
        brand_profile_id: UUID | None = None,
    ) -> dict[str, Any]:
        # 1. Idempotency check
        existing = self.repo.get_email_queue_by_idempotency_key(idempotency_key)
        if existing is not None:
            return existing

        # 2. Template lookup & strict audience segregation
        template = self.repo.get_email_template(template_key)
        if template is None or not template.get("is_active", True):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=msg.EMAIL_TEMPLATE_NOT_FOUND,
            )

        if template["audience"] != expected_audience:
            self.repo.append_audit_log(
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                brand_profile_id=brand_profile_id,
                action="email.audience_mismatch_blocked",
                resource_type="email_template",
                resource_id=template_key,
                http_status=400,
                metadata={
                    "expected_audience": expected_audience,
                    "template_audience": template["audience"],
                },
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=msg.EMAIL_AUDIENCE_MISMATCH,
            )

        normalized_intended = intended_recipient.strip().lower()

        # 3. Suppression check
        if self.repo.is_email_suppressed(normalized_intended):
            entry = self.repo.create_email_queue_entry(
                {
                    "brand_profile_id": brand_profile_id,
                    "template_key": template_key,
                    "audience": expected_audience,
                    "intended_recipient": normalized_intended,
                    "actual_recipient": normalized_intended,
                    "redirected_to_staging": False,
                    "idempotency_key": idempotency_key,
                    "status": "SUPPRESSED",
                }
            )
            self.repo.append_audit_log(
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                brand_profile_id=brand_profile_id,
                action="email.suppressed",
                resource_type="email_queue",
                resource_id=str(entry["id"]),
                metadata={"template_key": template_key, "audience": expected_audience},
            )
            return entry

        # 4. Non-production mandatory 100% redirect (fail closed when target is empty)
        redirected = False
        actual_recipient = normalized_intended
        subject_prefix = ""
        if not self.settings.is_production:
            test_target = self.settings.super_admin_test_email.strip().lower()
            if not test_target:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=msg.EMAIL_STAGING_TARGET_REQUIRED,
                )
            redirected = True
            actual_recipient = test_target
            env_tag = "HOMOLOGAÇÃO" if self.settings.app_env == "staging" else "DESENVOLVIMENTO"
            subject_prefix = f"[{env_tag}] "

        subject, html_body, text_body = render_email_template(
            subject_template=template["subject_template"],
            html_template=template["html_template"],
            text_template=template["text_template"],
            context=context,
        )
        final_subject = f"{subject_prefix}{subject}"

        entry = self.repo.create_email_queue_entry(
            {
                "brand_profile_id": brand_profile_id,
                "template_key": template_key,
                "audience": expected_audience,
                "intended_recipient": normalized_intended,
                "actual_recipient": actual_recipient,
                "redirected_to_staging": redirected,
                "idempotency_key": idempotency_key,
                "status": "QUEUED",
            }
        )

        message = EmailMessage(
            sender_email=self.settings.email_from_address,
            sender_name=self.settings.email_from_name,
            recipient_email=actual_recipient,
            subject=final_subject,
            html_body=html_body,
            text_body=text_body,
            idempotency_key=idempotency_key,
            headers={"X-Gadap-Audience": expected_audience},
        )

        try:
            result = self.transport.send(message)
        except Exception as exc:
            updated = self.repo.update_email_queue_entry(
                entry["id"],
                {"status": "FAILED", "error_message": str(exc)[:300]},
            )
            self.repo.append_audit_log(
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                brand_profile_id=brand_profile_id,
                action="email.failed",
                resource_type="email_queue",
                resource_id=str(entry["id"]),
                metadata={
                    "template_key": template_key,
                    "driver": self.transport.driver_name,
                    "redirected_to_staging": redirected,
                },
            )
            if updated is not None:
                return updated
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=msg.EMAIL_DELIVERY_FAILED,
            ) from exc

        final_status = "REDIRECTED_STAGING" if redirected else "SENT"
        updated = self.repo.update_email_queue_entry(
            entry["id"],
            {
                "status": final_status,
                "provider_message_id": result.provider_message_id,
                "sent_at": datetime.now(UTC),
            },
        )
        self.repo.append_audit_log(
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            brand_profile_id=brand_profile_id,
            action="email.dispatched",
            resource_type="email_queue",
            resource_id=str(entry["id"]),
            metadata={
                "template_key": template_key,
                "audience": expected_audience,
                "driver": result.driver,
                "status": final_status,
                "redirected_to_staging": redirected,
            },
        )
        return updated or entry
