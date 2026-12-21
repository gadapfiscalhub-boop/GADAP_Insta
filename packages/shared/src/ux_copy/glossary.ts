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

export const CLIENTS_BRANDS_COPY = {
  pageTitle: "Clientes & Marcas",
  pageSubtitle:
    "Pré-cadastro por ramo, limites mensais, tabela de preços, consentimento LGPD, arquivos, conectores e encerramento limpo.",
  presetLabel: "Pré-cadastro sugerido por ramo",
  timezoneLabel: "Fuso horário IANA da marca",
  twoPersonReviewLabel: "Revisão por duas pessoas distintas",
  twoPersonReviewHint:
    "Quando ativado, o aprovador final deve ser diferente do revisor editorial.",
  budgetCapTitle: "Limite mensal da marca",
  budgetCapAlert80: "Limite mensal da marca atingiu 80%.",
  budgetCapAlert100: "Limite mensal da marca atingiu 100%.",
  manualFallbackNotice:
    "Consulta automática indisponível no momento. Preencha os campos manualmente para continuar.",
  lgpdTitle: "Aceite LGPD de Imagem e Voz",
  lgpdPreservationNotice:
    "Exportações e anonimizações atuam apenas sobre dados pessoais editáveis, preservando integralmente o Histórico de Auditoria e os extratos fechados.",
  pricingTitle: "Tabela de Preços da Marca",
  pricingSnapshotNotice:
    "Reajustes valem apenas para novos fechamentos e nunca recalculam extratos consolidados.",
  uploadsTitle: "Upload Direto Seguro",
  integrationsTitle: "Conectores de Pasta (Somente Leitura)",
  integrationsReadOnlyNotice:
    "Google Drive e OneDrive operam exclusivamente em modo somente leitura, restritos à pasta da marca.",
  offboardTitle: "Encerramento da Marca",
  offboardWarning:
    "Ao encerrar a marca, agendamentos futuros e processamentos ativos serão cancelados, integrações serão revogadas e sessões ativas serão encerradas. O Histórico de Auditoria e os extratos consolidados permanecem preservados.",
  offboardConfirmLabel: "Confirmar encerramento da marca",
} as const;

export const STUDIO_COPY = {
  pageTitle: "Estúdio de Produção & Revisão",
  pageSubtitle:
    "Criação multi-formato, folha de estilo, prévia econômica 540×960, verificação automática de qualidade e aprovação dupla.",
  styleSheetTitle: "Folha de Estilo da Marca",
  styleSheetIntegrityNotice:
    "Alterar a folha de estilo ou o texto após aprovação invalida a versão protegida, retorna a peça para Rascunho e pausa agendamentos.",
  previewActionLabel: "Gerar prévia econômica (540×960)",
  finalRenderActionLabel: "Solicitar render final (1080×1920)",
  assistantTitle: "Assistente de Produção & Qualidade",
  safeZoneLabel: "Margem segura 9:16",
  draftSavedNotice: "Rascunho local salvo de forma isolada nesta marca.",
  optimisticConflictNotice:
    "Este conteúdo foi atualizado por outra pessoa. Recarregue para ver a versão mais recente.",
} as const;

export const SERIES_COPY = {
  pageTitle: "Séries & Temporadas",
  pageSubtitle:
    "Bíblia da temporada, referências visuais ancoradas, resumo de retomada, gancho final e ordem encadeada.",
  nextEpisodeAlertBanner:
    "O gancho final do episódio anterior foi atualizado. Revise a retomada antes de aprovar.",
  chainedOrderTitle: "Ordem encadeada de publicação",
} as const;

export const CALENDAR_COPY = {
  pageTitle: "Calendário de Publicações",
  pageSubtitle:
    "Agendamento com referência internacional e exibição no fuso da marca, intervalo mínimo de 3 horas no feed, janela de silêncio, feriados e pacote manual.",
  healthAlertsTitle: "Saúde & Alertas Proativos",
  healthAlertsEmpty: "Nenhum alerta operacional ativo para esta marca.",
  scheduleFormTitle: "Novo Agendamento",
  quietHoursLabel: "Confirmo agendamento dentro da janela de silêncio (22:00 às 07:00)",
  feedIntervalHint: "Intervalo mínimo de 3 horas entre publicações no feed (Stories são livres).",
  holidayNotice: "Atenção: data coincide com feriado nacional.",
  dayRolloverNotice: "Aviso: a data internacional difere do dia local da marca.",
  fallbackActionLabel: "Gerar pacote manual",
  fallbackPackageTitle: "Pacote Manual em Arquivo Compactado",
  nonProdBlockNotice:
    "Fora de produção, disparos reais no Instagram permanecem bloqueados por segurança.",
} as const;

export const BILLING_COPY = {
  pageTitle: "Faturamento & Extratos",
  pageSubtitle:
    "Fechamento em dois momentos (estimado e consolidado), agrupamento por série, corte no fuso da marca e valores congelados.",
  estimateActionLabel: "Calcular Fechamento Estimado",
  consolidateActionLabel: "Consolidar Fechamento",
  frozenNotice:
    "Após consolidado, o extrato fica imutável. Novos reajustes de preço não recalculam períodos fechados.",
  timezoneCutoffNotice:
    "A competência mensal considera sempre a virada de mês no fuso horário IANA da marca ativa.",
  clientPriceLabel: "Valor ao Cliente",
  internalCostLabel: "Custo Interno",
  tokenCostLabel: "Consumo de IA",
  marginLabel: "Margem Operacional",
  emptyPeriods: "Nenhum período de faturamento registrado para a marca ativa.",
  standaloneSeriesLabel: "Avulsos",
} as const;

export const CLIENT_PORTAL_COPY = {
  pageTitle: "Portal do Cliente",
  pageSubtitle:
    "Acompanhamento transparente de conteúdos aprovados, extratos mensais e comunicados da marca.",
  statementsTitle: "Extratos da Marca",
  contentTitle: "Conteúdos da Marca",
  noticesTitle: "Comunicados Recentes",
  emptyStatements: "Nenhum extrato disponível para consulta no momento.",
  emptyContent: "Nenhum conteúdo ativo encontrado para esta marca.",
  emptyNotices: "Nenhum comunicado disponível no momento.",
} as const;

export const NOTIFICATIONS_COPY = {
  title: "Central de Avisos",
  empty: "Nenhum aviso para o filtro selecionado.",
  markReadLabel: "Marcar como lido",
  allCategoriesLabel: "Todos",
  categories: {
    critical: "Críticos",
    approvals: "Aprovações",
    billing: "Financeiro",
    series: "Séries",
    system: "Sistema",
  },
} as const;

export const HELP_COPY = {
  triggerLabel: "Ajuda contextual",
  drawerTitle: "Guia Rápido da Tela",
  checklistTitle: "Lista de Verificação",
  glossaryTitle: "Glossário Executivo",
  tourTitle: "Tour Guiado",
  tourNextLabel: "Próximo passo",
  tourPrevLabel: "Anterior",
  tourDoneLabel: "Concluir tour",
} as const;

export const COMMAND_PALETTE_COPY = {
  triggerLabel: "Buscar ou navegar",
  placeholder: "Digite uma tela ou conteúdo da marca ativa...",
  empty: "Nenhum resultado encontrado para sua permissão e marca ativa.",
  closeLabel: "Fechar busca rápida",
  shortcutHint: "Ctrl+K",
} as const;
