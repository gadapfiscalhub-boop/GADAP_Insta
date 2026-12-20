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
