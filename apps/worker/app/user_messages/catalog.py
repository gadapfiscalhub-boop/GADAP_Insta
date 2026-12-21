"""Centralized executive PT-BR messages produced by the worker.

Strictly free of internal module codes, raw status/role enums, and database keys.
"""

from __future__ import annotations

WORKER_MEDIA_INVALID_TYPE = (
    "O arquivo enviado não corresponde a um formato de mídia aceito."
)
WORKER_MEDIA_TOO_LARGE = (
    "O arquivo excede o tamanho máximo permitido para processamento."
)
WORKER_MEDIA_DURATION_EXCEEDED = (
    "A duração do vídeo ultrapassa o limite permitido para este formato."
)
WORKER_DISK_QUOTA_EXCEEDED = (
    "O espaço temporário da marca atingiu o limite configurado. Libere arquivos brutos."
)
WORKER_LGPD_CONSENT_REQUIRED = (
    "Esta peça exige consentimento LGPD ativo de imagem ou voz antes da síntese e publicação."
)
WORKER_JOB_CANCELLED_ON_EDIT = (
    "Processamento interrompido automaticamente porque o conteúdo foi editado ou arquivado."
)
WORKER_JOB_TIMEOUT = (
    "O processamento excedeu o tempo máximo permitido para a etapa atual."
)
WORKER_META_BLOCKED_NON_PROD = (
    "Publicação real no Instagram bloqueada fora do ambiente de produção."
)
WORKER_FALLBACK_ZIP_READY = (
    "Publicação automática indisponível após 30 minutos. "
    "Pacote manual em arquivo compactado pronto."
)
WORKER_TOKEN_EXPIRING_15D = (
    "A conexão com o Instagram vence em até 15 dias. Renove o acesso para evitar interrupções."
)
WORKER_TOKEN_EXPIRING_7D = (
    "Atenção: a conexão com o Instagram vence em até 7 dias."
)
WORKER_TOKEN_EXPIRING_24H = (
    "Alerta crítico: a conexão com o Instagram vence em menos de 24 horas."
)
WORKER_TOKEN_EXPIRED = (
    "Alerta crítico: a conexão com o Instagram expirou. Renove imediatamente."
)
WORKER_HEARTBEAT_STALE = (
    "O serviço de renderização de vídeo não envia sinal de saúde há mais de 10 minutos."
)
WORKER_PUBLIC_API_DEGRADED = (
    "Consulta pública gratuita com falhas consecutivas. Preenchimento manual ativo."
)
