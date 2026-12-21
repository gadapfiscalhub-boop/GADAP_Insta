import { BILLING_STATUS_COPY, NOTIFICATIONS_COPY } from "../ux_copy/glossary";

export type BillingStatusWire = "ESTIMATED" | "CONSOLIDATED";
export type NotificationCategoryWire =
  | "CRITICAL"
  | "APPROVALS"
  | "BILLING"
  | "SERIES"
  | "SYSTEM";

export interface BillingPeriodRecord {
  id: string;
  brand_profile_id: string;
  billing_month: string;
  status: BillingStatusWire;
  closed_at?: string | null;
  total_client_price_cents: number;
  total_internal_cost_cents: number;
  total_token_cost_cents: number;
  total_margin_cents: number;
}

export interface BillingItemRecord {
  id: string;
  billing_period_id: string;
  content_item_id: string;
  series_id?: string | null;
  item_title: string;
  item_format: string;
  unit_price_cents: number;
  internal_cost_cents?: number;
  token_cost_cents?: number;
  margin_cents?: number;
}

export interface ClientPortalPeriodRecord {
  id: string;
  brand_profile_id: string;
  billing_month: string;
  status: BillingStatusWire;
  closed_at?: string | null;
  total_client_price_cents: number;
}

export interface ClientPortalSeriesGroupRecord {
  series_id: string | null;
  series_title: string;
  total_client_price_cents: number;
  items: Array<{
    id: string;
    item_title: string;
    item_format: string;
    unit_price_cents: number;
  }>;
}

export interface NotificationItemRecord {
  id: string;
  category: NotificationCategoryWire;
  title: string;
  body: string;
  quick_action_url?: string | null;
  read_at?: string | null;
  created_at: string;
}

export interface CommandEntry {
  id: string;
  label: string;
  href: string;
  description: string;
  requiresInternal?: boolean;
  requiresFinance?: boolean;
  requiresPlatformAdmin?: boolean;
  requiresTwoFactor?: boolean;
}

export interface ContextualHelpTopic {
  title: string;
  summary: string;
  checklist: string[];
  glossary: Array<{ term: string; meaning: string }>;
  tourSteps: string[];
}

export const BILLING_STATUS_WIRE_TO_LABEL: Record<BillingStatusWire, string> = {
  ESTIMATED: BILLING_STATUS_COPY.estimated,
  CONSOLIDATED: BILLING_STATUS_COPY.consolidated,
};

export const NOTIFICATION_CATEGORY_WIRE_TO_LABEL: Record<NotificationCategoryWire, string> = {
  CRITICAL: NOTIFICATIONS_COPY.categories.critical,
  APPROVALS: NOTIFICATIONS_COPY.categories.approvals,
  BILLING: NOTIFICATIONS_COPY.categories.billing,
  SERIES: NOTIFICATIONS_COPY.categories.series,
  SYSTEM: NOTIFICATIONS_COPY.categories.system,
};

export function mapBillingStatusLabel(status: string): string {
  return BILLING_STATUS_WIRE_TO_LABEL[status as BillingStatusWire] ?? status;
}

export function mapNotificationCategoryLabel(category: string): string {
  return NOTIFICATION_CATEGORY_WIRE_TO_LABEL[category as NotificationCategoryWire] ?? category;
}

export function formatBrlFromCents(cents: number): string {
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
  }).format((cents || 0) / 100);
}

const ALL_COMMANDS: CommandEntry[] = [
  {
    id: "brands",
    label: "Selecionar Marca",
    href: "/selecionar-marca",
    description: "Trocar o contexto ativo com limpeza completa da sessão local.",
  },
  {
    id: "portal",
    label: "Portal do Cliente",
    href: "/portal",
    description: "Visualizar conteúdos aprovados, extratos e comunicados.",
  },
  {
    id: "studio",
    label: "Estúdio de Produção & Revisão",
    href: "/estudio",
    description: "Editar roteiros, folha de estilo, prévia econômica e aprovação dupla.",
    requiresInternal: true,
  },
  {
    id: "series",
    label: "Séries & Temporadas",
    href: "/series",
    description: "Gerenciar bíblia, episódios e ordem encadeada.",
    requiresInternal: true,
  },
  {
    id: "calendar",
    label: "Calendário de Publicações",
    href: "/calendario",
    description: "Programar horários com intervalo mínimo de 3h e alertas proativos.",
    requiresInternal: true,
  },
  {
    id: "clients",
    label: "Clientes & Marcas",
    href: "/clientes-marcas",
    description: "Configurar marcas, limites mensais, tabela de preços e LGPD.",
    requiresInternal: true,
  },
  {
    id: "billing",
    label: "Faturamento & Extratos",
    href: "/faturamento",
    description: "Calcular fechamento estimado e consolidar períodos.",
    requiresFinance: true,
    requiresTwoFactor: true,
  },
  {
    id: "admin",
    label: "Administração da Plataforma",
    href: "/administracao",
    description: "Empresas, administradores, encerramento de sessões e Central de E-mail.",
    requiresPlatformAdmin: true,
    requiresTwoFactor: true,
  },
];

export function filterCommandsForUser(params: {
  role?: string | null;
  isPlatformAdmin?: boolean;
  twoFactorActive?: boolean;
  query?: string;
}): CommandEntry[] {
  const isClient = params.role === "CLIENTE_PORTAL";
  const isFinanceOrDirector =
    Boolean(params.isPlatformAdmin) ||
    params.role === "FINANCEIRO" ||
    params.role === "ADMIN_MASTER";
  const normalizedQuery = (params.query ?? "").trim().toLowerCase();

  return ALL_COMMANDS.filter((cmd) => {
    if (cmd.requiresInternal && isClient) return false;
    if (cmd.requiresFinance && !isFinanceOrDirector) return false;
    if (cmd.requiresPlatformAdmin && !params.isPlatformAdmin) return false;
    if (cmd.requiresTwoFactor && !params.twoFactorActive) return false;
    if (!normalizedQuery) return true;
    return (
      cmd.label.toLowerCase().includes(normalizedQuery) ||
      cmd.description.toLowerCase().includes(normalizedQuery)
    );
  });
}

export function getContextualHelpForPath(
  pathname: string,
  isClientView = false,
): ContextualHelpTopic {
  const baseGlossary = [
    {
      term: "Revisão por duas pessoas distintas",
      meaning: "Quando ativa, o aprovador final deve ser diferente do revisor editorial.",
    },
    {
      term: "Versão aprovada e protegida",
      meaning: "Editar texto ou folha de estilo pós-aprovação retorna a peça para Rascunho.",
    },
    {
      term: "Fechamento Consolidado",
      meaning: "Extrato mensal congelado; novos reajustes não recalculam períodos fechados.",
    },
  ];
  const tourSteps = [
    "1. Confirme a marca ativa no seletor superior antes de editar ou aprovar.",
    "2. Use a Central de Avisos no sininho para acompanhar aprovações e alertas críticos.",
    "3. Pressione Ctrl+K para navegar rapidamente entre telas permitidas ao seu perfil.",
    "4. Consulte este painel de ajuda (?) em qualquer tela para revisar os passos essenciais.",
  ];

  if (isClientView || pathname.startsWith("/portal")) {
    return {
      title: "Portal do Cliente",
      summary:
        "Consulte conteúdos aprovados, extratos mensais e comunicados da marca ativa.",
      checklist: [
        "Confira o extrato consolidado agrupado por série.",
        "Acompanhe os comunicados recentes no painel principal.",
      ],
      glossary: baseGlossary,
      tourSteps,
    };
  }
  if (pathname.startsWith("/faturamento")) {
    return {
      title: "Faturamento & Extratos",
      summary:
        "Gere o fechamento estimado no fuso da marca e consolide para congelar os valores.",
      checklist: [
        "Valide o mês de competência no fuso IANA da marca.",
        "Revise totais agrupados por série antes de consolidar.",
        "Confirme a verificação em duas etapas ativa para operações financeiras.",
      ],
      glossary: baseGlossary,
      tourSteps,
    };
  }
  if (pathname.startsWith("/calendario")) {
    return {
      title: "Calendário de Publicações",
      summary:
        "Programe publicações com intervalo mínimo de 3 horas no feed e alertas proativos.",
      checklist: [
        "Confirme expressamente se precisar publicar entre 22:00 e 07:00.",
        "Verifique alertas de feriados nacionais e virada de dia local.",
        "Acompanhe a saúde das conexões e do processador de vídeo.",
      ],
      glossary: baseGlossary,
      tourSteps,
    };
  }
  if (pathname.startsWith("/estudio")) {
    return {
      title: "Estúdio de Produção & Revisão",
      summary:
        "Gerencie folha de estilo, prévia econômica, verificação de qualidade e aprovação dupla.",
      checklist: [
        "Use a prévia econômica 540×960 antes da revisão editorial.",
        "Valide o consentimento LGPD quando houver voz ou imagem identificável.",
        "Lembre-se: alterações pós-aprovação pausam agendamentos automaticamente.",
      ],
      glossary: baseGlossary,
      tourSteps,
    };
  }
  return {
    title: "Navegação Geral",
    summary:
      "Todas as telas, buscas e notificações operam de forma isolada pela marca ativa.",
    checklist: [
      "Mantenha a verificação em duas etapas ativa para perfis sensíveis.",
      "Troque de marca pelo seletor superior sempre que mudar de cliente.",
    ],
    glossary: baseGlossary,
    tourSteps,
  };
}
