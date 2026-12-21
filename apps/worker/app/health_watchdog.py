"""Proactive health alert watchdog (Meta tokens, FFmpeg heartbeat, public APIs)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from app.user_messages import catalog as msg

AlertSeverity = Literal["MEDIUM", "HIGH", "CRITICAL"]


@dataclass(frozen=True)
class HealthAlert:
    code: str
    severity: AlertSeverity
    title: str
    message: str


def evaluate_health_alerts(
    *,
    meta_token_expires_at: datetime | None = None,
    worker_last_heartbeat_at: datetime | None = None,
    public_api_heartbeats: list[dict[str, Any]] | None = None,
    now_utc: datetime | None = None,
    worker_timeout_seconds: int = 600,
    public_api_failure_threshold: int = 3,
) -> list[HealthAlert]:
    ts = now_utc or datetime.now(UTC)
    alerts: list[HealthAlert] = []

    if meta_token_expires_at is not None:
        remaining = meta_token_expires_at - ts
        if remaining <= timedelta(0):
            alerts.append(
                HealthAlert(
                    code="meta_token_expired",
                    severity="CRITICAL",
                    title="Conexão com o Instagram expirada",
                    message=msg.WORKER_TOKEN_EXPIRED,
                )
            )
        elif remaining <= timedelta(hours=24):
            alerts.append(
                HealthAlert(
                    code="meta_token_24h",
                    severity="CRITICAL",
                    title="Conexão com o Instagram vence em até 24h",
                    message=msg.WORKER_TOKEN_EXPIRING_24H,
                )
            )
        elif remaining <= timedelta(days=7):
            alerts.append(
                HealthAlert(
                    code="meta_token_7d",
                    severity="HIGH",
                    title="Conexão com o Instagram vence em até 7 dias",
                    message=msg.WORKER_TOKEN_EXPIRING_7D,
                )
            )
        elif remaining <= timedelta(days=15):
            alerts.append(
                HealthAlert(
                    code="meta_token_15d",
                    severity="MEDIUM",
                    title="Conexão com o Instagram vence em até 15 dias",
                    message=msg.WORKER_TOKEN_EXPIRING_15D,
                )
            )

    if worker_last_heartbeat_at is not None:
        if (ts - worker_last_heartbeat_at) > timedelta(seconds=worker_timeout_seconds):
            alerts.append(
                HealthAlert(
                    code="worker_heartbeat_stale",
                    severity="CRITICAL",
                    title="Processador de vídeo sem resposta",
                    message=msg.WORKER_HEARTBEAT_STALE,
                )
            )

    for hb in public_api_heartbeats or []:
        failures = int(hb.get("consecutive_failures") or 0)
        if failures >= public_api_failure_threshold:
            raw_service = str(hb.get("service_name") or "consulta pública")
            if raw_service.startswith("public_api:"):
                service = raw_service.split(":", 1)[1]
            else:
                service = raw_service
            alerts.append(
                HealthAlert(
                    code=f"public_api_degraded:{service}",
                    severity="HIGH",
                    title="Instabilidade em consulta pública gratuita",
                    message=msg.WORKER_PUBLIC_API_DEGRADED,
                )
            )

    return alerts
