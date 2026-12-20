export const MODULE_COPY = {
  access: {
    title: "Acesso & Seleção de Marca",
    loginPath: "/acesso",
    invitePath: "/acesso/convite",
    twoFactorSetupPath: "/acesso/configurar-mfa",
    brandSelectPath: "/selecionar-marca",
  },
  platformAdmin: {
    title: "Administração da Plataforma",
    path: "/administracao",
  },
  studio: {
    title: "Estúdio de Produção & Revisão",
    path: "/estudio",
  },
  billing: {
    title: "Faturamento & Extratos",
    path: "/faturamento",
  },
  clientsBrands: {
    title: "Clientes & Marcas",
    path: "/clientes-marcas",
  },
  calendar: {
    title: "Calendário de Publicações",
    path: "/calendario",
  },
  series: {
    title: "Séries & Temporadas",
    path: "/series",
  },
} as const;

export const ROLE_COPY = {
  platformAdmin: "Administrador da Plataforma",
  operationDirector: "Diretor da Operação",
  contentProducer: "Produtor de Conteúdo",
  editorialReviewer: "Revisor Editorial",
  finalApprover: "Aprovador Final",
  financialManager: "Gestor Financeiro",
  client: "Cliente",
} as const;

export const CONTENT_STATUS_COPY = {
  draft: "Rascunho",
  pendingEditorial: "Aguardando Revisão Editorial",
  pendingFinal: "Aguardando Aprovação Visual",
  published: "Publicado",
  rejected: "Ajustes Solicitados",
  pausedOnEdit: "Agendamento Pausado por Edição",
  failedFallback: "Disponível para Publicação Manual",
} as const;

export const CONTENT_FORMAT_COPY = {
  reel: "Reel",
  carousel: "Carrossel",
  image: "Imagem",
  story: "Story",
} as const;

export const BILLING_STATUS_COPY = {
  estimated: "Fechamento Estimado",
  consolidated: "Fechamento Consolidado",
} as const;

export const ENV_BANNER_COPY = {
  development: {
    badge: "DESENVOLVIMENTO",
    message:
      "Ambiente de desenvolvimento: publicações reais no Instagram estão bloqueadas e 100% dos e-mails são redirecionados para a caixa de testes da administração.",
  },
  staging: {
    badge: "HOMOLOGAÇÃO",
    message:
      "Ambiente de homologação: publicações reais no Instagram estão bloqueadas e 100% dos e-mails são redirecionados para a caixa de testes da administração.",
  },
} as const;

export const SECURITY_COPY = {
  twoFactorTitle: "Configuração Obrigatória de Verificação em Duas Etapas",
  twoFactorSubtitle:
    "Seu perfil possui acesso sensível e exige verificação em duas etapas ativa antes de acessar os dados operacionais ou administrativos.",
  twoFactorActiveBadge: "Verificação em duas etapas ativa",
  inviteHeading: "Aceitar Convite de Acesso",
  inviteNoPasswordNotice:
    "Por segurança, o GADAP Studio nunca gera ou envia senhas por e-mail. Seu acesso é validado exclusivamente por link de uso único e expiração curta.",
  passwordResetHeading: "Solicitar Link de Redefinição",
  passwordResetSuccess:
    "Se o e-mail informado estiver cadastrado, enviaremos um link seguro de uso único válido por 30 minutos.",
  brandSwitchSuccess: "Contexto da marca atualizado com limpeza completa da sessão local.",
  killSwitchTitle: "Encerramento Imediato de Sessões",
  killSwitchWarning:
    "Esta ação invalida imediatamente as sessões ativas do escopo selecionado. Os usuários precisarão autenticar novamente.",
  killSwitchConfirmLabel: "Confirmar encerramento de sessões",
} as const;
