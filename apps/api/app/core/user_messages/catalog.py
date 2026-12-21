"""Centralized executive PT-BR messages returned to users.

Must never contain internal documentation codes, raw database column names,
or raw enum tokens.
"""

from __future__ import annotations

AUTH_REQUIRED = "É necessário estar autenticado para continuar."
AUTH_INVALID_TOKEN = "Sua sessão não pôde ser validada. Faça login novamente."
AUTH_SESSION_REVOKED = "Sua sessão foi encerrada por segurança. Entre novamente para continuar."
AUTH_ACCOUNT_INACTIVE = "Sua conta não está ativa no momento. Fale com a administração."

MFA_REQUIRED = (
    "Esta operação exige verificação em duas etapas ativa. "
    "Conclua a configuração em /acesso/configurar-mfa."
)

PLATFORM_ADMIN_REQUIRED = (
    "Esta área é restrita à Administração da Plataforma com verificação em duas etapas ativa."
)
BRAND_HEADER_REQUIRED = "Selecione uma marca ativa antes de continuar."
BRAND_HEADER_INVALID = "O identificador da marca ativa enviado é inválido."
BRAND_ACCESS_DENIED = "Você não possui acesso à marca solicitada."
BRAND_MISMATCH_DENIED = (
    "A operação foi bloqueada porque o registro pertence a outra marca."
)
ADMIN_ROLE_REQUIRED = "Esta ação exige permissão de Diretor da Operação ou superior."
BRAND_NOT_FOUND = "A marca informada não foi encontrada."

INVITE_INVALID_OR_EXPIRED = "Este link de acesso é inválido ou já expirou."
INVITE_ALREADY_USED = "Este convite já foi utilizado anteriormente."
INVITE_REVOKED = "Este convite foi revogado pela administração."
INVITE_PASSWORD_FORBIDDEN = (
    "O envio de senhas não é permitido. Utilize apenas o link seguro de uso único."
)
INVITE_SCOPE_INVALID = (
    "Informe a marca e o papel do convite, ou marque como Administrador da Plataforma."
)
INVITE_NOT_FOUND = "O convite informado não foi encontrado."

PASSWORD_RESET_ACCEPTED = (
    "Se o e-mail informado estiver cadastrado, enviaremos um link seguro "
    "de uso único válido por 30 minutos."
)

ORG_CNPJ_INVALID = (
    "Informe um CNPJ válido com 14 caracteres alfanuméricos sem pontuação."
)
ORG_CNPJ_DUPLICATE = "Já existe uma empresa cadastrada com este CNPJ."
ORG_NOT_FOUND = "A empresa informada não foi encontrada."
BRAND_SLUG_DUPLICATE = "Já existe uma marca cadastrada com este identificador curto."
USER_NOT_FOUND = "Usuário não encontrado."
LAST_SUPER_ADMIN_PROTECTED = (
    "Não é possível remover o último Administrador da Plataforma ativo."
)
KILL_SWITCH_SCOPE_INVALID = (
    "Informe o alvo correspondente ao escopo escolhido para encerramento de sessões."
)

EMAIL_STAGING_TARGET_REQUIRED = (
    "Configure o endereço de testes da administração antes de disparar e-mails fora de produção."
)
EMAIL_AUDIENCE_MISMATCH = (
    "O modelo selecionado não corresponde ao público-alvo desta mensagem."
)
EMAIL_TEMPLATE_NOT_FOUND = "O modelo de e-mail solicitado não foi encontrado."
EMAIL_TEMPLATE_DUPLICATE = "Já existe um modelo cadastrado com esta chave."
EMAIL_DOMAIN_DUPLICATE = "Este domínio de envio já está cadastrado."
EMAIL_SUPPRESSION_NOT_FOUND = "Registro de supressão não encontrado."
EMAIL_SUPPRESSED = (
    "O envio foi bloqueado porque o destinatário está na lista de supressão."
)
EMAIL_DELIVERY_FAILED = (
    "Não foi possível concluir o envio do e-mail agora. Tente novamente mais tarde."
)

TIMEZONE_INVALID = "Informe um fuso horário IANA válido (ex.: America/Sao_Paulo)."
PRICING_RULE_INVALID = "Informe um valor unitário válido e uma data de vigência."
BUDGET_CAP_EXCEEDED = "Limite mensal da marca atingiu 100%. Solicite ajuste à direção."
BUDGET_CAP_80_TITLE = "Limite mensal da marca atingiu 80%"
BUDGET_CAP_100_TITLE = "Limite mensal da marca atingiu 100%"
LGPD_CONSENT_RECORDED = "Consentimento de imagem/voz registrado com sucesso."
LGPD_SUBJECT_NOT_FOUND = "Titular não encontrado nesta marca."
INTEGRATION_READ_ONLY_REQUIRED = (
    "Conectores Google Drive e OneDrive operam exclusivamente em modo somente leitura."
)
INTEGRATION_FOLDER_REQUIRED = (
    "Informe o identificador da pasta da marca para restringir o acesso somente leitura."
)
INTEGRATION_NOT_FOUND = "Integração não encontrada para esta marca."
R2_TTL_OUT_OF_RANGE = "O prazo de validade do link temporário deve ficar entre 5 e 15 minutos."
R2_CROSS_BRAND_KEY_DENIED = (
    "Acesso bloqueado: o arquivo solicitado não pertence à marca ativa."
)
BRAND_ALREADY_OFFBOARDED = "Esta marca já passou pelo processo de encerramento."
PUBLIC_API_DEGRADED_TITLE = "Instabilidade em consulta pública gratuita"
CLIENT_PORTAL_FORBIDDEN = "Esta operação é restrita à equipe interna da operação."
PUBLIC_CNPJ_INVALID = "Informe um CNPJ válido com 14 caracteres alfanuméricos sem pontuação."
PUBLIC_CEP_INVALID = "Informe um CEP válido com 8 dígitos."
PUBLIC_UF_INVALID = "Informe uma UF válida com 2 letras."

OPTIMISTIC_CONFLICT = (
    "Este conteúdo foi atualizado por outra pessoa. "
    "Recarregue para ver a versão mais recente."
)
STRICT_FOUR_EYES_VIOLATION = (
    "A revisão por duas pessoas distintas está ativa para esta marca: "
    "o aprovador final deve ser diferente do revisor editorial."
)
FINAL_APPROVAL_REQUIRES_EDITORIAL = (
    "A aprovação visual exige aprovação editorial prévia da mesma versão."
)
FINAL_RENDER_REQUIRES_EDITORIAL = (
    "A renderização final exige aprovação editorial prévia. "
    "Use a prévia econômica antes da revisão."
)
LGPD_CONSENT_REQUIRED_FOR_RENDER = (
    "Esta peça exige consentimento LGPD ativo de imagem ou voz antes da renderização final."
)
EPISODE_RECAP_REQUIRED = (
    "Episódios seguintes precisam de resumo de retomada antes da aprovação visual."
)
CONTENT_NOT_FOUND = "Peça de conteúdo não encontrada nesta marca."
SEASON_NOT_FOUND = "Temporada não encontrada nesta marca."
EPISODE_NOT_FOUND = "Episódio não encontrado nesta marca."
STYLE_SHEET_NOT_FOUND = "Folha de estilo não encontrada nesta marca."
APPROVAL_ROLE_REQUIRED = "Seu perfil não possui permissão para esta etapa de aprovação."
INVALID_STATE_TRANSITION = "Esta transição de etapa não é permitida no estado atual da peça."
RENDER_CANCELLED_ON_EDIT = (
    "Processamento cancelado automaticamente porque a peça foi alterada."
)
NEXT_EPISODE_ALERT_TITLE = "Continuidade de episódio requer revisão"

SCHEDULE_NOT_FOUND = "Agendamento não encontrado nesta marca."
SCHEDULE_REQUIRES_DOUBLE_APPROVAL = (
    "O agendamento exige aprovação editorial e aprovação visual válidas da mesma versão."
)
SCHEDULE_MIN_FEED_INTERVAL = (
    "Respeite o intervalo mínimo de 3 horas entre publicações no feed desta marca."
)
SCHEDULE_QUIET_HOURS_CONFIRMATION = (
    "Este horário está dentro da janela de silêncio (22:00 às 07:00 no fuso da marca). "
    "Confirme expressamente para continuar."
)
SCHEDULE_QUIET_HOURS_WARNING = (
    "Atenção: publicação agendada na janela de silêncio (22:00 às 07:00 no fuso da marca)."
)
SCHEDULE_HOLIDAY_WARNING = "Atenção: a data selecionada coincide com um feriado nacional."
SCHEDULE_DAY_ROLLOVER_WARNING = (
    "Aviso de fuso horário: a data de referência internacional difere do dia local da marca."
)
SCHEDULE_LGPD_REQUIRED = (
    "Esta peça exige consentimento LGPD ativo de imagem ou voz antes do agendamento."
)
SCHEDULE_CANNOT_CANCEL = "Este agendamento já foi finalizado e não pode ser cancelado."
META_PUBLISH_BLOCKED_NON_PROD = (
    "Publicações reais no Instagram estão bloqueadas fora do ambiente de produção."
)
FALLBACK_NOT_ELIGIBLE = (
    "O pacote manual em arquivo compactado fica disponível automaticamente após 30 minutos de "
    "falha ou mediante acionamento manual pela direção."
)
FALLBACK_ZIP_READY_TITLE = "Publicação disponível em pacote manual"
FALLBACK_ZIP_READY_BODY = (
    "A publicação automática não pôde ser concluída após 30 minutos. "
    "Baixe o pacote manual com a mídia final e a legenda."
)
RENDER_JOB_NOT_FOUND = "Processamento de vídeo não encontrado nesta marca."
RENDER_JOB_CANCELLED = "Processamento de vídeo cancelado com sucesso."
HEALTH_META_EXPIRED = "A conexão com o Instagram expirou. Renove imediatamente."
HEALTH_META_24H = "A conexão com o Instagram vence em menos de 24 horas."
HEALTH_META_7D = "A conexão com o Instagram vence em até 7 dias."
HEALTH_META_15D = "A conexão com o Instagram vence em até 15 dias."
HEALTH_WORKER_STALE = (
    "O serviço de renderização de vídeo não envia sinal de saúde há mais de 10 minutos."
)

BILLING_ROLE_REQUIRED = (
    "Esta área é restrita ao Gestor Financeiro, Diretor da Operação ou Administração da Plataforma."
)
BILLING_PERIOD_NOT_FOUND = "Período de faturamento não encontrado nesta marca."
BILLING_PERIOD_CONSOLIDATED_IMMUTABLE = (
    "Este fechamento já está consolidado e não pode ser recalculado ou alterado."
)
BILLING_MONTH_INVALID = "Informe o primeiro dia do mês de competência (ex.: 2026-12-01)."
BILLING_NO_ELIGIBLE_ITEMS = (
    "Nenhuma peça elegível encontrada para o mês de competência selecionado."
)
NOTIFICATION_NOT_FOUND = "Aviso não encontrado para a marca ativa."
BILLING_CONSOLIDATED_CLIENT_TITLE = "Fechamento consolidado disponível"
BILLING_CONSOLIDATED_CLIENT_BODY = (
    "O extrato mensal consolidado da marca já está disponível para consulta no Portal do Cliente."
)
