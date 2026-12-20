"""Tests for Email Hub adapters, staging redirect, suppression, idempotency & audience split."""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from uuid import UUID

import httpx
import pytest
from app.core.config import Settings
from app.core.repository import InMemoryPlatformRepository
from app.modules.email_hub.service import EmailHubService, seed_builtin_templates
from app.modules.email_hub.transport import (
    ApiTransactionalAdapter,
    EmailMessage,
    InMemoryEmailTransport,
    MicrosoftGraphOAuth2Adapter,
    SmtpTlsAdapter,
)
from fastapi import HTTPException
from fastapi.testclient import TestClient


def _sample_message() -> EmailMessage:
    return EmailMessage(
        sender_email="noreply@gadap.test",
        sender_name="GADAP Studio",
        recipient_email="dest@gadap.test",
        subject="Teste",
        html_body="<p>Olá</p>",
        text_body="Olá",
        idempotency_key="idem-1",
    )


def test_smtp_tls_adapter_calls_starttls_and_send() -> None:
    adapter = SmtpTlsAdapter(
        host="smtp.zoho.com",
        port=587,
        user="user@gadap.test",
        app_password="p",
        use_tls=True,
    )
    fake_smtp = MagicMock()
    with patch("app.modules.email_hub.transport.smtplib.SMTP") as smtp_cls:
        smtp_cls.return_value.__enter__.return_value = fake_smtp
        result = adapter.send(_sample_message())
    assert result.driver == "smtp_tls"
    fake_smtp.starttls.assert_called_once()
    fake_smtp.login.assert_called_once()
    fake_smtp.send_message.assert_called_once()


def test_ms_graph_oauth2_adapter_uses_oauth_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "oauth2/v2.0/token" in str(request.url):
            return httpx.Response(200, json={"access_token": "tok-123"})
        assert request.headers.get("Authorization") == "Bearer tok-123"
        return httpx.Response(202, headers={"request-id": "graph-req-1"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = MicrosoftGraphOAuth2Adapter(
        tenant_id="tenant-1",
        client_id="client-1",
        client_secret="s",
        sender_upn="noreply@gadap.test",
        http_client=client,
    )
    res = adapter.send(_sample_message())
    assert res.driver == "microsoft_graph_oauth2"
    assert res.provider_message_id == "graph-req-1"


def test_api_transactional_adapter_sends_payload() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "api.resend.com" in str(request.url)
        return httpx.Response(200, json={"id": "resend-123"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = ApiTransactionalAdapter(
        provider="resend",
        api_key="k",
        http_client=client,
    )
    res = adapter.send(_sample_message())
    assert res.driver == "api_transactional"
    assert res.provider_message_id == "resend-123"


def test_staging_redirects_100_percent_and_fails_closed_without_target() -> None:
    repo = InMemoryPlatformRepository()
    seed_builtin_templates(repo)
    transport = InMemoryEmailTransport()

    # Fail closed outside production if test inbox is missing
    missing_target = EmailHubService(
        settings=Settings(app_env="staging", super_admin_test_email=""),
        repo=repo,
        transport=transport,
    )
    with pytest.raises(HTTPException) as exc:
        missing_target.send_templated_email(
            template_key="admin_test_email",
            expected_audience="INTERNAL",
            intended_recipient="real@cliente.com",
            context={"environment_label": "Homologação", "driver_label": "memory"},
            idempotency_key="fail-closed-1",
        )
    assert exc.value.status_code == 503
    assert len(transport.sent_messages) == 0

    # Redirect 100% when target configured
    staging = EmailHubService(
        settings=Settings(app_env="staging", super_admin_test_email="qa@gadap.test"),
        repo=repo,
        transport=transport,
    )
    queued = staging.send_templated_email(
        template_key="admin_test_email",
        expected_audience="INTERNAL",
        intended_recipient="real@cliente.com",
        context={"environment_label": "Homologação", "driver_label": "memory"},
        idempotency_key="redir-1",
    )
    assert queued["status"] == "REDIRECTED_STAGING"
    assert queued["redirected_to_staging"] is True
    assert queued["actual_recipient"] == "qa@gadap.test"
    assert transport.sent_messages[0].recipient_email == "qa@gadap.test"
    assert "[HOMOLOGAÇÃO]" in transport.sent_messages[0].subject

    # Idempotency skips duplicate dispatch
    dup = staging.send_templated_email(
        template_key="admin_test_email",
        expected_audience="INTERNAL",
        intended_recipient="real@cliente.com",
        context={"environment_label": "Homologação", "driver_label": "memory"},
        idempotency_key="redir-1",
    )
    assert dup["id"] == queued["id"]
    assert len(transport.sent_messages) == 1


def test_suppression_audience_segregation_and_no_secret_in_config(
    client: TestClient,
    repo: InMemoryPlatformRepository,
    email_transport: InMemoryEmailTransport,
    seeded: dict[str, UUID],
    make_jwt,
) -> None:
    token = make_jwt(seeded["super_admin"], aal="aal2")
    headers = {"Authorization": f"Bearer {token}"}

    # Config endpoint must never return secrets or passwords
    cfg = client.get("/api/v1/admin/email/config", headers=headers)
    assert cfg.status_code == 200
    body_text = cfg.text.lower()
    for forbidden_key in ("password", "secret", "api_key", "service_role"):
        assert forbidden_key not in body_text

    # Suppression blocks dispatch
    sup = client.post(
        "/api/v1/admin/email/suppressions",
        headers=headers,
        json={"email": "bloqueado@example.com", "reason": "BOUNCE"},
    )
    assert sup.status_code == 201

    sent = client.post(
        "/api/v1/admin/email/test-send",
        headers=headers,
        json={"recipient_email": "bloqueado@example.com"},
    )
    assert sent.status_code == 200
    assert sent.json()["status"] == "SUPPRESSED"
    assert len(email_transport.sent_messages) == 0

    # Audience mismatch blocked
    service = EmailHubService(
        settings=Settings(app_env="production"),
        repo=repo,
        transport=email_transport,
    )
    with pytest.raises(HTTPException) as exc:
        service.send_templated_email(
            template_key="internal_invite",
            expected_audience="CLIENT_PORTAL",
            intended_recipient="client@gadap.test",
            context={
                "brand_name": "Alpha",
                "role_label": "Cliente",
                "expires_hours": 24,
                "action_url": "#",
            },
            idempotency_key="aud-mismatch-1",
        )
    assert exc.value.status_code == 400
