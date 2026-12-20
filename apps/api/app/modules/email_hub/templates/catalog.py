"""Built-in executive email templates in PT-BR.

Strictly segregated by audience (`INTERNAL` vs `CLIENT_PORTAL`) and free of
internal codes, raw database keys, or raw enums.
"""

from __future__ import annotations

import html
import re
from typing import Any

PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")

INTERNAL_AUDIENCE = "INTERNAL"
CLIENT_AUDIENCE = "CLIENT_PORTAL"

BUILTIN_TEMPLATES: tuple[dict[str, str], ...] = (
    {
        "template_key": "internal_invite",
        "audience": INTERNAL_AUDIENCE,
        "subject_template": "Convite de acesso ao GADAP Studio — {{role_label}}",
        "html_template": (
            "<div style='font-family:Inter,Arial,sans-serif;color:#0f172a;line-height:1.6'>"
            "<h2>Bem-vindo(a) ao GADAP Studio</h2>"
            "<p>Você recebeu um convite para atuar como <strong>{{role_label}}</strong> "
            "na marca <strong>{{brand_name}}</strong>.</p>"
            "<p>Por segurança, nunca enviamos senhas por e-mail. Use o link exclusivo abaixo "
            "(válido por {{expires_hours}} horas):</p>"
            "<p><a href='{{action_url}}' style='display:inline-block;padding:12px 20px;"
            "background:#1e293b;color:#fff;text-decoration:none;border-radius:8px'>"
            "Ativar meu acesso</a></p>"
            "<p style='font-size:12px;color:#475569'>Se você não esperava este convite, "
            "ignore esta mensagem.</p></div>"
        ),
        "text_template": (
            "Bem-vindo(a) ao GADAP Studio.\n\n"
            "Você recebeu um convite para atuar como {{role_label}} na marca {{brand_name}}.\n"
            "Por segurança, nunca enviamos senhas por e-mail. Acesse o link de uso único "
            "(válido por {{expires_hours}} horas):\n{{action_url}}\n"
        ),
    },
    {
        "template_key": "client_portal_invite",
        "audience": CLIENT_AUDIENCE,
        "subject_template": "Acesso ao Portal do Cliente — {{brand_name}}",
        "html_template": (
            "<div style='font-family:Inter,Arial,sans-serif;color:#0f172a;line-height:1.6'>"
            "<h2>Seu acesso ao Portal do Cliente</h2>"
            "<p>Acompanhe as aprovações, entregas e fechamentos da marca "
            "<strong>{{brand_name}}</strong> pelo GADAP Studio.</p>"
            "<p>Para ativar seu acesso sem senha por e-mail, utilize o link exclusivo abaixo "
            "(válido por {{expires_hours}} horas):</p>"
            "<p><a href='{{action_url}}' style='display:inline-block;padding:12px 20px;"
            "background:#0f766e;color:#fff;text-decoration:none;border-radius:8px'>"
            "Acessar Portal do Cliente</a></p>"
            "<p style='font-size:12px;color:#475569'>Este link é pessoal e de uso único.</p></div>"
        ),
        "text_template": (
            "Seu acesso ao Portal do Cliente — {{brand_name}}.\n\n"
            "Acompanhe aprovações, entregas e fechamentos no GADAP Studio.\n"
            "Ative seu acesso pelo link de uso único (válido por {{expires_hours}} horas):\n"
            "{{action_url}}\n"
        ),
    },
    {
        "template_key": "password_reset_internal",
        "audience": INTERNAL_AUDIENCE,
        "subject_template": "Link seguro de redefinição de acesso — GADAP Studio",
        "html_template": (
            "<div style='font-family:Inter,Arial,sans-serif;color:#0f172a;line-height:1.6'>"
            "<h2>Redefinição de acesso</h2>"
            "<p>Recebemos uma solicitação para redefinir o acesso da sua conta no GADAP Studio.</p>"
            "<p>Por segurança, nenhuma senha é enviada por e-mail. Utilize o link abaixo "
            "(válido por 30 minutos):</p>"
            "<p><a href='{{action_url}}' style='display:inline-block;padding:12px 20px;"
            "background:#1e293b;color:#fff;text-decoration:none;border-radius:8px'>"
            "Definir novo acesso</a></p></div>"
        ),
        "text_template": (
            "Redefinição de acesso no GADAP Studio.\n\n"
            "Utilize o link de uso único abaixo (válido por 30 minutos):\n{{action_url}}\n"
        ),
    },
    {
        "template_key": "password_reset_client",
        "audience": CLIENT_AUDIENCE,
        "subject_template": "Link seguro para recuperar seu acesso ao Portal do Cliente",
        "html_template": (
            "<div style='font-family:Inter,Arial,sans-serif;color:#0f172a;line-height:1.6'>"
            "<h2>Recuperação de acesso</h2>"
            "<p>Utilize o link exclusivo abaixo (válido por 30 minutos) para retornar ao "
            "Portal do Cliente do GADAP Studio.</p>"
            "<p><a href='{{action_url}}' style='display:inline-block;padding:12px 20px;"
            "background:#0f766e;color:#fff;text-decoration:none;border-radius:8px'>"
            "Recuperar acesso</a></p></div>"
        ),
        "text_template": (
            "Recuperação de acesso ao Portal do Cliente.\n\n"
            "Utilize o link de uso único (válido por 30 minutos):\n{{action_url}}\n"
        ),
    },
    {
        "template_key": "admin_test_email",
        "audience": INTERNAL_AUDIENCE,
        "subject_template": "Teste de envio — Central de E-mail GADAP Studio",
        "html_template": (
            "<div style='font-family:Inter,Arial,sans-serif;color:#0f172a;line-height:1.6'>"
            "<h2>Teste de conectividade concluído</h2>"
            "<p>Este é um disparo de validação da Central de E-mail do GADAP Studio.</p>"
            "<p><strong>Ambiente:</strong> {{environment_label}}</p>"
            "<p><strong>Provedor ativo:</strong> {{driver_label}}</p></div>"
        ),
        "text_template": (
            "Teste de conectividade da Central de E-mail do GADAP Studio.\n"
            "Ambiente: {{environment_label}}\n"
            "Provedor ativo: {{driver_label}}\n"
        ),
    },
)


def render_email_template(
    *,
    subject_template: str,
    html_template: str,
    text_template: str,
    context: dict[str, Any],
) -> tuple[str, str, str]:
    """Render placeholders safely, HTML-escaping values inside the HTML body."""

    def replace_plain(match: re.Match[str]) -> str:
        key = match.group(1)
        return str(context.get(key, ""))

    def replace_html(match: re.Match[str]) -> str:
        key = match.group(1)
        return html.escape(str(context.get(key, "")), quote=True)

    subject = PLACEHOLDER_RE.sub(replace_plain, subject_template)
    html_body = PLACEHOLDER_RE.sub(replace_html, html_template)
    text_body = PLACEHOLDER_RE.sub(replace_plain, text_template)
    return subject, html_body, text_body
