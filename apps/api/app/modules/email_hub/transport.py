"""Email transport adapter supporting SMTP TLS, Microsoft Graph OAuth2 & transactional API."""

from __future__ import annotations

import smtplib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from email.message import EmailMessage as MimeEmailMessage
from uuid import uuid4

import httpx

from app.core.config import Settings


@dataclass(frozen=True)
class EmailMessage:
    sender_email: str
    sender_name: str
    recipient_email: str
    subject: str
    html_body: str
    text_body: str
    idempotency_key: str
    headers: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class TransportResult:
    provider_message_id: str
    driver: str


class EmailTransportAdapter(ABC):
    """Pluggable outbound email transport interface."""

    driver_name: str

    @abstractmethod
    def send(self, message: EmailMessage) -> TransportResult:
        """Dispatch an email message and return the provider reference."""


class InMemoryEmailTransport(EmailTransportAdapter):
    """Local/test transport storing dispatched messages in memory."""

    driver_name = "memory"

    def __init__(self) -> None:
        self.sent_messages: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> TransportResult:
        self.sent_messages.append(message)
        return TransportResult(provider_message_id=f"mem-{uuid4()}", driver=self.driver_name)


class SmtpTlsAdapter(EmailTransportAdapter):
    """SMTP with mandatory STARTTLS (e.g. Zoho Mail with App Password or generic SMTP)."""

    driver_name = "smtp_tls"

    def __init__(
        self,
        *,
        host: str,
        port: int,
        user: str,
        app_password: str,
        use_tls: bool = True,
    ) -> None:
        self.host = host
        self.port = port
        self.user = user
        self.app_password = app_password
        self.use_tls = use_tls

    def send(self, message: EmailMessage) -> TransportResult:
        mime = MimeEmailMessage()
        mime["From"] = f"{message.sender_name} <{message.sender_email}>"
        mime["To"] = message.recipient_email
        mime["Subject"] = message.subject
        msg_id = f"<{uuid4()}@{self.host or 'localhost'}>"
        mime["Message-ID"] = msg_id
        for key, value in message.headers.items():
            mime[key] = value
        mime.set_content(message.text_body)
        mime.add_alternative(message.html_body, subtype="html")

        with smtplib.SMTP(self.host, self.port, timeout=15) as smtp:
            if self.use_tls:
                smtp.starttls()
            if self.user and self.app_password:
                smtp.login(self.user, self.app_password)
            smtp.send_message(mime)
        return TransportResult(provider_message_id=msg_id, driver=self.driver_name)


class MicrosoftGraphOAuth2Adapter(EmailTransportAdapter):
    """Microsoft Graph OAuth 2.0 client_credentials sender (Outlook / M365, no Basic Auth)."""

    driver_name = "microsoft_graph_oauth2"

    def __init__(
        self,
        *,
        tenant_id: str,
        client_id: str,
        client_secret: str,
        sender_upn: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.sender_upn = sender_upn
        self._http_client = http_client

    def _fetch_access_token(self, client: httpx.Client) -> str:
        token_url = f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token"
        response = client.post(
            token_url,
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "scope": "https://graph.microsoft.com/.default",
                "grant_type": "client_credentials",
            },
            timeout=15.0,
        )
        response.raise_for_status()
        payload = response.json()
        return str(payload["access_token"])

    def send(self, message: EmailMessage) -> TransportResult:
        own_client = self._http_client is None
        client = self._http_client or httpx.Client()
        try:
            access_token = self._fetch_access_token(client)
            send_url = f"https://graph.microsoft.com/v1.0/users/{self.sender_upn}/sendMail"
            body = {
                "message": {
                    "subject": message.subject,
                    "body": {"contentType": "HTML", "content": message.html_body},
                    "toRecipients": [
                        {"emailAddress": {"address": message.recipient_email}}
                    ],
                },
                "saveToSentItems": True,
            }
            response = client.post(
                send_url,
                headers={"Authorization": f"Bearer {access_token}"},
                json=body,
                timeout=15.0,
            )
            response.raise_for_status()
            request_id = response.headers.get("request-id") or f"msgraph-{uuid4()}"
            return TransportResult(provider_message_id=request_id, driver=self.driver_name)
        finally:
            if own_client:
                client.close()


class ApiTransactionalAdapter(EmailTransportAdapter):
    """HTTP transactional email API driver (ZeptoMail / Resend / SES-compatible)."""

    driver_name = "api_transactional"

    def __init__(
        self,
        *,
        provider: str,
        api_key: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.provider = (provider or "resend").strip().lower()
        self.api_key = api_key
        self._http_client = http_client

    def _endpoint_and_payload(self, message: EmailMessage) -> tuple[str, dict[str, str], object]:
        if self.provider == "zeptomail":
            url = "https://api.zeptomail.com/v1.1/email"
            headers = {"Authorization": f"Zoho-enczapikey {self.api_key}"}
            payload = {
                "from": {"address": message.sender_email, "name": message.sender_name},
                "to": [{"email_address": {"address": message.recipient_email}}],
                "subject": message.subject,
                "htmlbody": message.html_body,
                "textbody": message.text_body,
            }
            return url, headers, payload

        url = "https://api.resend.com/emails"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Idempotency-Key": message.idempotency_key,
        }
        payload = {
            "from": f"{message.sender_name} <{message.sender_email}>",
            "to": [message.recipient_email],
            "subject": message.subject,
            "html": message.html_body,
            "text": message.text_body,
        }
        return url, headers, payload

    def send(self, message: EmailMessage) -> TransportResult:
        own_client = self._http_client is None
        client = self._http_client or httpx.Client()
        try:
            url, headers, payload = self._endpoint_and_payload(message)
            response = client.post(url, headers=headers, json=payload, timeout=15.0)
            response.raise_for_status()
            data = response.json() if response.content else {}
            provider_id = str(data.get("id") or data.get("request_id") or f"api-{uuid4()}")
            return TransportResult(provider_message_id=provider_id, driver=self.driver_name)
        finally:
            if own_client:
                client.close()


def has_transport_credentials(settings: Settings) -> bool:
    if settings.email_transport == "memory":
        return True
    if settings.email_transport == "smtp_tls":
        return bool(settings.smtp_host and settings.smtp_user and settings.smtp_app_password)
    if settings.email_transport == "microsoft_graph_oauth2":
        return bool(
            settings.ms_graph_tenant_id
            and settings.ms_graph_client_id
            and settings.ms_graph_client_secret
            and settings.ms_graph_sender_upn
        )
    if settings.email_transport == "api_transactional":
        return bool(settings.email_api_key)
    return False


def build_email_transport(settings: Settings) -> EmailTransportAdapter:
    if settings.email_transport == "smtp_tls":
        return SmtpTlsAdapter(
            host=settings.smtp_host,
            port=settings.smtp_port,
            user=settings.smtp_user,
            app_password=settings.smtp_app_password,
            use_tls=settings.smtp_use_tls,
        )
    if settings.email_transport == "microsoft_graph_oauth2":
        return MicrosoftGraphOAuth2Adapter(
            tenant_id=settings.ms_graph_tenant_id,
            client_id=settings.ms_graph_client_id,
            client_secret=settings.ms_graph_client_secret,
            sender_upn=settings.ms_graph_sender_upn,
        )
    if settings.email_transport == "api_transactional":
        return ApiTransactionalAdapter(
            provider=settings.email_api_provider,
            api_key=settings.email_api_key,
        )
    return InMemoryEmailTransport()
