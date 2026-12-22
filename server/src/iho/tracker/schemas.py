import json
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, EmailStr, Field, StringConstraints, field_validator, validate_email

from iho.tracker.names import clean_person_name


class PersonOut(BaseModel):
    id: int
    email: str
    name: str | None = None
    slack_handle: str | None = None
    active: bool = True
    adoption_exempt: bool = False

    model_config = {"from_attributes": True}

    @field_validator("name")
    @classmethod
    def _clean_name(cls, v: str | None) -> str | None:
        return clean_person_name(v)


class PersonPatch(BaseModel):
    name: str | None = None
    slack_handle: str | None = None
    active: bool | None = None
    adoption_exempt: bool | None = None


class MeOut(BaseModel):
    person: PersonOut
    via: str
    roles: list[str]
    is_admin: bool
    sees_everything: bool


WEEKDAY = r"^(seg|ter|qua|qui|sex|sab|dom)$"
HHMM = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"
FREQUENCY = r"^(weekly|biweekly|monthly)$"
FAROL = r"^(on_track|at_risk|blocked|done)$"


# kickoff e fechamento completos (LAB-266): Markdown longo, com teto para nao virar deposito de arquivo
PROJECT_MARKDOWN_MAX = 20_000


class ProjectCadence(BaseModel):
    """Kickoff e cadencia de update. Frequencia exige dia; hora padrao 18:00 (America/Sao_Paulo)."""
    kickoff_ref: str | None = Field(default=None, description="legado: link para uma pagina do projeto fora do tracker; "
                                    "o kickoff completo agora fica em kickoff")
    kickoff: str | None = Field(default=None, json_schema_extra={"maxLength": PROJECT_MARKDOWN_MAX},
                                description="kickoff completo em Markdown: problema, solucao proposta, pessoas e papeis, riscos "
                                            "e o que mais nao cabe nos campos do resumo. Texto vazio apaga; null ou ausente nao muda")
    closing: str | None = Field(default=None, json_schema_extra={"maxLength": PROJECT_MARKDOWN_MAX},
                                description="fechamento em Markdown: veredito sobre o problema (resolvido, parcialmente, nao resolvido), "
                                            "entregas frente a solucao proposta, resultado dos indicadores e plano de remedicao, "
                                            "destino das pendencias, links dos materiais. Texto vazio apaga; null ou ausente nao muda")
    objective: str | None = Field(default=None, description="objetivo em 1 ou 2 linhas: o que muda quando o projeto acabar")
    primary_goal: str | None = Field(default=None, description="a meta primaria oficial, uma so (ex.: Receita, Custo/Margem, Retencao, EBITDA, "
                                      "como no Compass); as OLs do projeto herdam esta. Sem ela, a primeira de goals vira a primaria")
    goals: list[str] | None = Field(default=None, description="metas secundarias, as outras que o projeto tambem impacta; nunca repetem a primaria")
    expected_results: str | None = Field(default=None, description="resultados esperados, curtos e mensuraveis")
    area: str | None = Field(default=None, max_length=60, description="area responsavel")
    # web screens only (tools.WEB_ONLY_ARGS): the company's own planning tool, when it has one
    radar_plan_ids: list[str] | None = Field(default=None, description="Ids of plans in the company's planning tool linked to the project; set on the web screens")
    started_at: date | None = None
    target_end_at: date | None = Field(default=None, description="termino previsto")
    update_frequency: str | None = Field(default=None, pattern=FREQUENCY,
                                         description="weekly, biweekly (a cada 2 semanas) ou monthly (primeiro dia da semana escolhido no mes); null = sem update cobrado")
    update_weekday: str | None = Field(default=None, pattern=WEEKDAY, description="dia limite do update: seg, ter, qua, qui, sex, sab ou dom")
    update_time: str | None = Field(default=None, pattern=HHMM, description="hora limite HH:MM em America/Sao_Paulo; padrao 18:00")

    @field_validator("kickoff", "closing")
    @classmethod
    def _markdown(cls, v: str | None, info) -> str | None:
        """Texto vazio (ou so espacos) vira "", que apaga; null nao muda. Acima do teto, recusa dizendo o tamanho."""
        if v is None:
            return None
        if not v.strip():
            return ""
        if len(v) > PROJECT_MARKDOWN_MAX:
            raise ValueError(f"{info.field_name} passa do limite de {PROJECT_MARKDOWN_MAX} caracteres (tem {len(v)}); "
                             "resuma e deixe os detalhes nos materiais linkados")
        return v.strip("\n")


class ProjectIn(ProjectCadence):
    """Projeto novo nasce com update semanal, sexta 18:00. update_frequency null: sem update cobrado."""
    update_frequency: str | None = Field(default="weekly", pattern=FREQUENCY,
                                         description="padrao weekly; biweekly, monthly, ou null para nao cobrar update")
    update_weekday: str | None = Field(default="sex", pattern=WEEKDAY, description="dia limite do update; padrao sex")
    update_time: str | None = Field(default="18:00", pattern=HHMM, description="hora limite HH:MM em America/Sao_Paulo; padrao 18:00")
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    name: str
    owner_email: EmailStr | None = None
    priority: int = Field(default=2, ge=1, le=3)
    status: str = "active"
    members: list[EmailStr] = []


class ProjectPatch(ProjectCadence):
    name: str | None = None
    owner_email: EmailStr | None = None
    priority: int | None = Field(default=None, ge=1, le=3)
    status: str | None = None


class ProjectUpdateIn(BaseModel):
    farol: str = Field(pattern=FAROL, description="on_track (dentro do prazo), at_risk (em risco), blocked (travado/comprometido), done (concluido)")
    summary: str = Field(min_length=1, description="o que mudou de material desde o ultimo update")
    help_needed: str | None = Field(default=None, description="decisao ou ajuda que precisa da lideranca; vazio se nada")
    next_focus: str | None = Field(default=None, description="foco ate o proximo update")
    target_end_at: date | None = Field(default=None, description="termino previsto, se mudou; atualiza o do projeto")
    source: str = Field(default="agent", pattern=r"^(agent|manual|notion)$",
                        description="agent: the assistant's draft, confirmed by the owner; manual: written by the person")
    source_ref: str | None = None
    # importacao (so admin ou C-level): data original e autor do update
    posted_at: datetime | None = None
    author_email: EmailStr | None = None


class ProjectUpdateOut(BaseModel):
    id: int
    project: str
    author: PersonOut
    posted_at: datetime
    farol: str
    summary: str
    help_needed: str | None = None
    next_focus: str | None = None
    target_end_at: date | None = None
    source: str
    source_ref: str | None = None


class UpdateStatusOut(BaseModel):
    """Onde o projeto esta no ciclo de update. state: off (sem cadencia ou projeto nao ativo),
    ok (update do ciclo feito), pending (falta, mas ainda nao e hora de lembrar), due (falta e
    ja e hora de lembrar o dono), late (o prazo do ciclo anterior passou sem update)."""
    state: str
    due_at: datetime | None = None  # prazo do ciclo atual
    remind_from: datetime | None = None  # a partir de quando o dono e lembrado
    late_since: datetime | None = None  # prazo perdido mais antigo sem update depois
    cycles_missed: int = 0
    hours_left: float | None = None  # ate due_at; negativo quando late (desde late_since)
    last_update_at: datetime | None = None
    last_farol: str | None = None


class ProjectOut(BaseModel):
    id: int
    slug: str
    name: str
    owner: PersonOut | None = None
    priority: int
    status: str
    members: list[PersonOut] = []
    updated_at: datetime
    kickoff_ref: str | None = None  # legado: link para uma pagina fora do tracker
    kickoff: str | None = None  # kickoff completo, Markdown
    closing: str | None = None  # fechamento, Markdown
    objective: str | None = None
    primary_goal: str | None = None  # meta primaria oficial; as OLs do projeto herdam
    goals: list[str] | None = None  # metas secundarias
    expected_results: str | None = None
    area: str | None = None
    radar_plan_ids: list[str] | None = None
    started_at: date | None = None
    target_end_at: date | None = None
    update_frequency: str | None = None
    update_weekday: str | None = None
    update_time: str | None = None
    update_status: UpdateStatusOut | None = None


class ProjectDetailOut(ProjectOut):
    """A pagina do projeto na interface: kickoff e fechamento tambem em HTML seguro (iho.tracker.markdown)."""
    kickoff_html: str | None = None
    closing_html: str | None = None


class ProjectUpdateDueOut(BaseModel):
    """Projeto do qual a pessoa e dona com update a fazer (digest)."""
    slug: str
    name: str
    priority: int
    update_frequency: str
    status: UpdateStatusOut
    last_update: ProjectUpdateOut | None = None


class ProjectReportItem(BaseModel):
    slug: str
    name: str
    priority: int
    owner: PersonOut | None = None
    target_end_at: date | None = None
    update_frequency: str | None = None
    status: UpdateStatusOut
    latest: ProjectUpdateOut | None = None  # ultimo update ate as_of
    previous_farol: str | None = None  # farol do update anterior ao ultimo
    farol_changed: bool = False
    end_moved: bool = False  # termino previsto mudou em relacao ao update anterior


class ProjectReportOut(BaseModel):
    as_of: datetime
    since: datetime  # updates desde (janela do report)
    projects: list[ProjectReportItem]
    missing: list[str]  # slugs sem update no ciclo (due ou late), prioridade primeiro
    late: list[str]
    help_needed: list[ProjectReportItem]  # updates da janela pedindo ajuda/decisao
    counts: dict[str, int]


def _personal_agent_ref(ref: str) -> str:
    email, _ = ref.split("/")
    if email != email.lower() or validate_email(email)[1] != email:
        raise ValueError("personal_agent exige e-mail em minusculas/slug")
    return ref


PersonalAgentRef = Annotated[str, Field(pattern=r"^[^/\s]+/[a-z][a-z0-9-]{0,63}$"), AfterValidator(_personal_agent_ref)]


def _process_ref(ref: object) -> object:
    """Aceita o caminho da pagina tambem (wiki/processes/compras.md#2 vira compras#2), sem caixa."""
    if not isinstance(ref, str):
        return ref
    slug, _, step = ref.strip().lower().partition("#")
    slug = slug.strip().removeprefix("/").removeprefix("wiki/processes/").removesuffix(".md")
    return f"{slug}#{step.strip()}" if step.strip() else slug


# processo do Playbook a que a OL pertence: o slug da pagina em wiki/processes/ e o passo opcional
ProcessRef = Annotated[str, BeforeValidator(_process_ref),
                       Field(pattern=r"^[a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)*(#[1-9][0-9]?)?$", max_length=120)]

# contexto de acao e decisao (LAB-270): Markdown com o porque, a origem e as opcoes, para o titulo e a pergunta
# ficarem curtos no pacote, nas listas e no quadro. Teto alto (LAB-432): so contra abuso; a LLM le o contexto
# inteiro em tracker_get_action, e informacao a mais nao atrapalha
ITEM_CONTEXT_MAX = 50_000
CONTEXT_DESCRIPTION = ("contexto em Markdown: por que existe, de onde veio, opcoes em jogo, o que ja se sabe. "
                       "O titulo ou a pergunta fica curto; o resto vai aqui. Sem conteudo sensivel: o contexto tem a "
                       "mesma visibilidade do item. Texto vazio apaga; null ou ausente nao muda")


def _item_context(v: str | None) -> str | None:
    """Texto vazio (ou so espacos) vira "", que apaga; null nao muda. Acima do teto, recusa dizendo o tamanho."""
    if v is None:
        return None
    if not v.strip():
        return ""
    v = v.strip("\n")
    if len(v) > ITEM_CONTEXT_MAX:
        raise ValueError(f"context passa do limite de {ITEM_CONTEXT_MAX} caracteres (tem {len(v)}); "
                         "deixe o documento no link da fonte")
    return v


ItemContext = Annotated[str | None, AfterValidator(_item_context),
                        Field(json_schema_extra={"maxLength": ITEM_CONTEXT_MAX}, description=CONTEXT_DESCRIPTION)]


# tetos altos da LAB-432: so contra abuso (o pronto, os links, o plano e as notas que a LLM le inteiros)
DONE_DEFINITION_MAX = 5_000
DoneDefinition = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=DONE_DEFINITION_MAX),
    Field(description="O que precisa ser verdade para a ação estar pronta. Vazio ou null limpa."
          "<!-- agents --> Obrigatório para delegar a um agente. Proponha e peça confirmação antes de atribuir.<!-- /agents -->"),
]
MAX_CONTEXT_LINKS = 100
LinkUrl = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]


class ContextLink(BaseModel):
    url: LinkUrl
    label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None


ContextLinks = Annotated[list[ContextLink], Field(max_length=MAX_CONTEXT_LINKS)]

# plano sugerido da OL (LAB-424): passos de uma linha, cada um com quem faz. E sugestao, nao ordem.
MAX_PLAN_STEPS = 30
PLAN_STEP_MAX = 1_000
PlanWho = Literal["agente", "agente_com_ok", "pessoa"]
SessionId = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9a-f]{4,12}$")]


class PlanStep(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=PLAN_STEP_MAX)] = Field(
        description="one step, one line")
    who: PlanWho = Field(description="agente: the agent does it and reports; agente_com_ok: the agent prepares it and "
                         "the person approves; pessoa: only the person (a conversation, a negotiation, a decision)")

    @field_validator("text")
    @classmethod
    def _one_line(cls, v: str) -> str:
        return " ".join(v.split())


class SuggestedPlanIn(BaseModel):
    steps: list[PlanStep] = Field(min_length=1, max_length=MAX_PLAN_STEPS)
    session_id: SessionId | None = Field(default=None, description="id of the conversation session the plan came from")


class SuggestedPlanOut(BaseModel):
    """O plano com quem fez e quando: o servidor grava made_by (quem chamou) e made_at."""

    steps: list[PlanStep]
    made_at: datetime
    made_by: str
    session_id: str | None = None


PLAN_DESCRIPTION = ("Suggested plan: one-line steps, each with who does it. A suggestion, not an instruction: "
                    "whoever carries out the action starts from it and decides. The server records who made it and when")


class ActionIn(BaseModel):
    type: str = Field(default="loop", pattern=r"^(loop|commitment)$")
    project: str | None = None  # slug
    requester_email: EmailStr | None = None  # default: quem chama
    waiting_on_email: EmailStr
    personal_agent: PersonalAgentRef | None = Field(default=None, description="e-mail/slug do agente pessoal; o e-mail deve ser waiting_on_email")
    title: str = Field(description="titulo curto: o que se espera e de quem. O porque, a origem e as opcoes vao em context")
    context: ItemContext = None
    done_definition: DoneDefinition | None = None
    source: str | None = None
    source_ref: str | None = None
    asked_at: date | None = None
    sev: int = Field(default=2, ge=1, le=3)
    waiting_external: str | None = Field(default=None, description="de quem de fora se espera (fornecedor, cliente, plataforma); tira o item do SLA")
    review_at: date | None = Field(default=None, description="quando reavaliar a espera de terceiro; so com waiting_external")
    due_at: date | None = Field(default=None, description="prazo de entrega combinado (YYYY-MM-DD). Com prazo, o item so vence depois dele, nao pelo SLA da sev")
    goal: str | None = Field(default=None, description="meta impactada (ex.: Receita, Custo/Margem, Retencao, EBITDA, como no Compass). "
                             "Sem ela, a OL de projeto herda a meta primaria do projeto; OL fora de projeto fica sem meta")
    process: ProcessRef | None = Field(default=None, description="processo do Playbook a que a pendencia pertence: o slug da pagina em "
                                       "wiki/processes/ (ex.: compras) e, se der, o passo (compras#2). O processo tem de existir no Playbook")
    context_links: ContextLinks | None = Field(default=None, description="Endereços dos materiais citados, com rótulo opcional")
    suggested_plan: SuggestedPlanIn | None = Field(default=None, description=PLAN_DESCRIPTION)
    allow_duplicate: bool = Field(default=False, description="true cria mesmo com pendencia aberta parecida para a mesma pessoa. "
                                  "So depois de conferir que e outro pedido: sem isso, a parecida volta como conflito e nada e gravado")


class ActionPatch(BaseModel):
    """So os campos enviados mudam; o id nunca muda. Reatribuir e update, nunca close+create.
    null so e aceito nos campos opcionais.
    context: texto vazio apaga, null ou ausente nao muda."""

    project: str | None = Field(default=None, description="slug do projeto: troca ou inclui a pendencia no projeto; null tira do projeto")
    waiting_on_email: EmailStr | None = None
    personal_agent: PersonalAgentRef | None = Field(default=None, description="e-mail/slug do agente pessoal de waiting_on_email; null remove; reatribuir exige trocar ou limpar junto")
    requester_email: EmailStr | None = None
    sev: int | None = Field(default=None, ge=1, le=3)
    title: str | None = Field(default=None, min_length=1)
    context: ItemContext = None
    done_definition: DoneDefinition | None = None
    source: str | None = None
    source_ref: str | None = None
    add_context_links: ContextLinks | None = Field(default=None, description="Adiciona links ou atualiza o rótulo pela URL")
    remove_context_links: list[LinkUrl] | None = Field(default=None, max_length=MAX_CONTEXT_LINKS,
                                                       description="URLs a remover antes das adições")
    suggested_plan: SuggestedPlanIn | None = Field(default=None, description=PLAN_DESCRIPTION + ". Replaces the "
                                                   "whole plan; null clears it; the history keeps the previous one")
    waiting_external: str | None = Field(default=None, description="preencher tira do SLA; null ou vazio volta a espera interna com SLA desde hoje")
    review_at: date | None = None
    due_at: date | None = Field(default=None, description="prazo de entrega combinado; null tira o prazo e volta ao SLA da sev")
    goal: str | None = Field(default=None, description="troca a meta impactada da OL; null volta a herdar a meta primaria do projeto "
                             "(fora de projeto, fica sem meta)")
    process: ProcessRef | None = Field(default=None, description="troca o processo do Playbook (slug ou slug#passo); null tira a OL do processo")


class ActionClose(BaseModel):
    evidence: str | None = Field(default=None, min_length=3,
                                 description="URL ou citacao da resposta que fecha. Obrigatoria, menos em wontfix com "
                                 "reason desistencia (a propria pessoa desistindo)")
    status: str = Field(default="done", pattern=r"^(done|wontfix|moved|duplicate|not_mine)$",
                        description="done feito; wontfix desistida (reason obrigatorio); moved virou issue ou outra coisa; "
                        "duplicate e o mesmo pedido de outra acao (duplicate_of obrigatorio); not_mine: quem deve nao reconhece "
                        "a pendencia (so a propria pessoa); volta para quem pediu")
    reason: Literal["desistencia", "perdeu_sentido"] | None = Field(
        default=None,
        description="Only with status wontfix, and required there: desistencia (the person will not do it; counted among "
        "the items given up) or perdeu_sentido (the context changed or it was solved another way; needs evidence and is "
        "not counted as given up). expirada is set only by the system, after 45 days without movement")
    duplicate_of: int | None = Field(default=None, description="id da acao que fica, quando status=duplicate")
    executor: Literal["human", "assisted", "agent"] | None = Field(
        default=None,
        description="so com status done: quem fez o trabalho. human: a pessoa fez (o assistente no maximo registra a "
        "evidencia); assisted: o assistente produziu o entregavel nesta conversa, com a pessoa (o e-mail que saiu, a "
        "issue, o doc), mesmo que ela tenha apertado enviar<!-- agents -->; agent: agente pessoal, que o servidor deduz da nota "
        "applied do agente e grava sozinho<!-- /agents -->. Sem executor, fica nao informado")
    expect_title_contains: str | None = Field(
        default=None,
        description="trecho distintivo do titulo que voce espera fechar, em todo fechamento; se o titulo da acao nao contem (sem caixa nem acento), nada e gravado",
    )


class ActionReopen(BaseModel):
    reason: str | None = Field(default=None, description="por que reabrir; fica no evento reopened")


class NoteOut(BaseModel):
    """Nota de andamento (evento `note` da acao): entrega parcial, contexto que o titulo ainda nao tem."""

    id: int | None = None  # id do evento: a aprovacao de uma proposta de agente aponta para ele
    kind: str = "note"  # note ou agent_approval (o ok ou a recusa do dono a uma proposta de agente)
    at: datetime
    by: str | None = None  # e-mail de quem registrou
    text: str | None = None
    evidence: str | None = None
    payload: dict = {}


class ActionOut(BaseModel):
    id: int
    url: str  # link permanente na interface: {PUBLIC_BASE_URL}/ol/{id}
    type: str
    project: str | None = None
    requester: PersonOut
    waiting_on: PersonOut
    personal_agent: str | None = None
    done_definition: str | None = None
    context_links: list[ContextLink] = Field(default_factory=list)
    suggested_plan: SuggestedPlanOut | None = None  # sugestao, com quem fez e quando (LAB-424)
    goal: str | None = None  # meta impactada: a da OL ou, sem ela, a primaria do projeto
    goal_inherited: bool = Field(default=False, description="derivado: goal veio da meta primaria do projeto")
    process: str | None = None  # processo do Playbook: "<slug>" ou "<slug>#<passo>"
    title: str
    source: str | None
    source_ref: str | None
    asked_at: date
    last_bump_at: date
    sev: int
    status: str
    closed_at: datetime | None
    closed_evidence: str | None
    # motivo do wontfix (Desistida): desistencia | expirada | perdeu_sentido; null nos outros status e nos antigos
    closed_reason: str | None = None
    # quem fez o done: human | assisted | agent; null nos outros status e quando nao foi informado
    executor: str | None = None
    # Derivados (LAB-432): calculados de outros campos na leitura. Ficam para filtro e para quem ja os usa; o estado
    # inteiro, ja calculado, vem em `state`.
    age_days: int = Field(description="derivado: dias desde asked_at")
    overdue_by: int = Field(description="derivado: dias alem do prazo (due_at) ou do SLA desde o ultimo bump; <=0 dentro; "
                            "0 se espera de terceiro")
    due_at: date | None = None  # prazo de entrega combinado
    days_to_due: int | None = Field(default=None, description="derivado: due_at - hoje; negativo = prazo passou")
    waiting_external: str | None = None
    review_at: date | None = None
    review_due: bool = Field(default=False, description="derivado: review_at <= hoje, hora de reavaliar a espera de terceiro")
    notes: list[NoteOut] = []  # ultimas notas (evento `note`), da mais nova para a mais antiga
    registered_on: date | None = Field(default=None, description="derivado: dia em que entrou no tracker; o SLA sem prazo "
                                       "conta daqui ou do ultimo bump")
    duplicate_of: int | None = None  # status=duplicate: a acao que fica
    moved_at: date | None = Field(default=None, description="derivado: ultimo movimento (bump, nota, edicao, reatribuicao, "
                                  "reabertura)")
    expires_in: int | None = Field(default=None, description="derivado: dias ate expirar sem movimento (45 dias); null "
                                   "quando isenta (prazo ou reavaliacao de terceiro no futuro) ou fechada")
    # o estado numa frase, no idioma da empresa: "atrasada 3 dias (desde 19/12); espera Bia desde 12/12; prazo sexta"
    state: str | None = None


class ActionWithContextOut(ActionOut):
    """A acao com o contexto (Markdown): resposta de create e update, e list com include_context."""
    context: str | None = None


class ActionDetailOut(ActionWithContextOut):
    """A pagina da acao na interface: o contexto tambem em HTML seguro (iho.tracker.markdown)."""
    context_html: str | None = None


class TimelineBy(BaseModel):
    """Autor de um item da linha do tempo: a pessoa; ou o agente (agent) e de quem ele e (email)."""

    email: str | None = None
    name: str | None = None
    agent: str | None = None


class TimelineEntryOut(BaseModel):
    """Um item da linha do tempo da OL (LAB-432): nota, cobranca, mudanca de campo, fechamento, reabertura...
    `type` e aberto: tipo novo (as mensagens entre agentes da LAB-429) entra como mais um valor, com `text`."""

    id: int
    at: datetime
    type: str
    by: TimelineBy | None = None  # null: o sistema (expiracao)
    text: str
    data: dict | None = None  # o payload do evento


class ActionBriefingOut(BaseModel):
    """A OL inteira (tracker_get_action e a tela /ol/N): o que e, quem pediu, quem deve, ate quando, o pronto, o
    estado numa frase, o proximo passo esperado, o plano, o contexto, os links e a linha do tempo inteira."""

    id: int
    ref: str  # OL-NNNN
    url: str
    title: str
    type: str
    status: str
    state: str
    next_step: str
    requester: PersonOut
    waiting_on: PersonOut
    personal_agent: str | None = None
    waiting_external: str | None = None
    review_at: date | None = None
    asked_at: date
    due_at: date | None = None
    sev: int
    project: str | None = None
    goal: str | None = None
    process: str | None = None
    source: str | None = None
    source_ref: str | None = None
    done_definition: str | None = None
    context: str | None = None
    context_links: list[ContextLink] = Field(default_factory=list)
    suggested_plan: SuggestedPlanOut | None = None
    closed_at: datetime | None = None
    closed_evidence: str | None = None
    closed_reason: str | None = None
    executor: str | None = None
    duplicate_of: int | None = None
    timeline: list[TimelineEntryOut]


class DecisionIn(BaseModel):
    project: str | None = None
    question: str = Field(description="pergunta curta, numa linha. O porque, a origem e as opcoes vao em context")
    context: ItemContext = None
    decider_email: EmailStr
    requester_email: EmailStr | None = None
    opened_at: date | None = None
    deadline: date | None = None
    priority: str = Field(default="media", pattern=r"^(alta|media|baixa)$")
    visibility: str = Field(default="project", pattern=r"^(project|leadership|private)$")


class DecisionPatch(BaseModel):
    """So os campos enviados mudam; o id nunca muda. deadline e project aceitam null (tira o prazo, tira do projeto).
    context: texto vazio apaga, null ou ausente nao muda."""

    project: str | None = Field(default=None, description="slug do projeto: troca ou inclui a decisao no projeto; null tira do projeto")
    decider_email: EmailStr | None = None
    requester_email: EmailStr | None = None
    deadline: date | None = None
    priority: str | None = Field(default=None, pattern=r"^(alta|media|baixa)$")
    question: str | None = Field(default=None, min_length=1)
    context: ItemContext = None
    visibility: str | None = Field(default=None, pattern=r"^(project|leadership|private)$")


class DecisionDecide(BaseModel):
    outcome: str = Field(min_length=3)
    status: str = Field(default="decided", pattern=r"^(decided|dropped)$")
    expect_question_contains: str | None = Field(
        default=None,
        description="trecho distintivo da pergunta que voce espera decidir, em toda decisao; se a pergunta nao contem (sem caixa nem acento), nada e gravado",
    )


class DecisionReopen(BaseModel):
    reason: str = Field(min_length=3, description="por que reabrir (ex.: decidida no id errado); fica no evento reopened com o desfecho anterior")


class DecisionOut(BaseModel):
    id: int
    url: str  # link permanente na interface: {PUBLIC_BASE_URL}/d/{id}
    project: str | None
    question: str
    decider: PersonOut
    requester: PersonOut
    opened_at: date
    deadline: date | None
    priority: str
    status: str
    decided_at: datetime | None
    outcome: str | None
    visibility: str
    days_to_deadline: int | None


class DecisionWithContextOut(DecisionOut):
    """A decisao com o contexto (Markdown): resposta de create e update, e list com include_context."""
    context: str | None = None


class DecisionDetailOut(DecisionWithContextOut):
    """A pagina da decisao na interface: o contexto tambem em HTML seguro (iho.tracker.markdown)."""
    context_html: str | None = None


# teto do payload de evento (LAB-432): a nota inteira, com evidencia e proposta de agente, em JSON. So contra abuso
EVENT_PAYLOAD_MAX = 50_000
APPROVAL_NOTE_MAX = 5_000


class EventIn(BaseModel):
    """Eventos que a LLM registra por fora do fluxo normal."""

    entity_type: str = Field(pattern=r"^(action|decision|project|person|suggestion)$")
    entity_id: int | None = None
    kind: str = Field(pattern=r"^(nudged|nudge_ignored|process_deviation|decision_kept_private|note|digest_missed_reason|agent_approval|agents_run)$")
    # agents_run: entity_type=person; a rotina "meus agentes" de quem chama rodou (entity_id e quem chama).
    # digest_missed_reason: entity_type=person, entity_id=id da pessoa, payload {day: AAAA-MM-DD, reason}
    # note em acao: payload {text, evidence}; volta em `notes` da acao (list, digest, snapshot).
    #   De agente pessoal: + agent (= personal_agent da acao; so o dono registra), run_url (https: a
    #   execucao que escreveu a nota; abre so para o dono) e, quando o proximo passo espera o dono,
    #   proposal {summary, tool, args, context}: o que fazer e o que ja se sabe.
    # agent_approval em acao: payload {proposal_id, decision: approved|rejected, note}; so o dono do
    #   agente; via (web ou chat) e o texto sao do servidor. Volta em `notes` como kind agent_approval.
    payload: dict | None = None

    @field_validator("payload")
    @classmethod
    def _payload_ceiling(cls, v: dict | None) -> dict | None:
        size = len(json.dumps(v, ensure_ascii=False)) if v else 0
        if size > EVENT_PAYLOAD_MAX:
            raise ValueError(f"payload passa do limite de {EVENT_PAYLOAD_MAX} caracteres (tem {size}); "
                             "deixe o documento num link")
        return v


class AgentApprovalIn(BaseModel):
    """O ok (ou a recusa) do dono a uma proposta de agente, pelo botao na tela da acao."""

    proposal_id: int = Field(ge=1)
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=APPROVAL_NOTE_MAX)


class EventOut(BaseModel):
    id: int
    at: datetime
    actor: PersonOut | None
    entity_type: str
    entity_id: int | None
    kind: str
    payload: dict | None


class MovedAwayOut(BaseModel):
    """Acao que saiu do radar da pessoa: ela deixou de ser requester/waiting_on. So informa;
    nao e pendencia dela, por isso nao traz sev, SLA nem overdue."""

    id: int
    url: str
    title: str
    project: str | None
    lost_roles: list[str]  # requester | waiting_on: o papel que a pessoa tinha
    requester: PersonOut  # dono atual
    waiting_on: PersonOut  # dono atual
    changed_by: PersonOut | None
    changed_at: datetime


class TeamMemberOut(BaseModel):
    email: str
    name: str | None = None


class TeamItemOut(BaseModel):
    """Pendencia aberta de alguem do time, vista por quem lidera (0.16.0, LAB-9). Sem notas,
    fonte nem evidencia: o titulo (neutro para item sensivel, pelo protocolo) basta para ajudar."""

    id: int
    url: str
    title: str
    type: str
    sev: int
    project: str | None = None
    side: str  # deve (waiting_on e do time) | espera (requester e do time e espera alguem de fora dele)
    member: PersonOut  # quem do time
    via: TeamMemberOut | None = None  # reporte direto do gestor por onde a pessoa entra (ela mesma, se direta)
    requester: PersonOut
    waiting_on: PersonOut
    unblocker: PersonOut  # quem destrava: quem deve (waiting_on)
    unblocker_in_team: bool
    both_in_team: bool = False  # quem pede e quem deve sao do time
    self_note: bool = False  # a pessoa anotou para si (requester = waiting_on)
    asked_at: date
    age_days: int
    band: str  # ate_7 | de_8_a_30 | mais_30 (pela idade)
    last_bump_at: date
    bumped: bool  # ja foi cobrada alguma vez
    days_without_bump: int  # desde a ultima cobranca, ou desde o pedido se nunca cobrada
    overdue: bool
    overdue_by: int
    overdue_reason: str | None = None  # due_at | sla
    due_at: date | None = None
    waiting_external: str | None = None
    review_at: date | None = None
    review_due: bool = False


class TeamBandsOut(BaseModel):
    ate_7: int = 0
    de_8_a_30: int = 0
    mais_30: int = 0


class TeamCountsOut(BaseModel):
    open: int = 0  # abertas sem espera de terceiro (cada pendencia uma vez)
    owes: int = 0  # alguem do time deve
    waits: int = 0  # alguem do time espera de outra pessoa
    overdue: int = 0
    self_notes: int = 0
    bands: TeamBandsOut = TeamBandsOut()
    external: int = 0  # espera de terceiro: a parte, nao conta como travado


class TeamPersonOut(BaseModel):
    person: TeamMemberOut
    direct: bool  # reporte direto do gestor
    via: TeamMemberOut | None = None
    counts: TeamCountsOut


class OrgInfoOut(BaseModel):
    source: str | None = None  # brain | None (sem organograma)
    synced_at: datetime | None = None
    last_error: str | None = None  # ultimo sync do escritorio que falhou (HTTP 403, URLError...)


class TeamStuckOut(BaseModel):
    gestor: TeamMemberOut | None = None  # None com all=true
    scope: str  # direto | arvore | todos
    as_of: date
    org: OrgInfoOut
    members: int
    totals: TeamCountsOut
    items: list[TeamItemOut]  # vencidas primeiro, depois a mais velha
    items_total: int
    external: list[TeamItemOut]
    people: list[TeamPersonOut]  # ordem alfabetica, nunca por volume: nao e ranking
    gestores: list[TeamMemberOut] = []  # outros gestores que quem chama pode abrir
    can_see_all: bool = False  # quem chama pode pedir all=true (C-level, admin)
    url: str  # a mesma visao na tela


class TeamSummaryOut(BaseModel):
    """Bloco `team_stuck` do digest de quem lidera: a arvore inteira, totais e os mais travados."""

    scope: str
    members: int
    totals: TeamCountsOut
    top: list[TeamItemOut]
    items_total: int
    org: OrgInfoOut
    url: str


class DigestOut(BaseModel):
    person: PersonOut
    as_of: date
    overdue_waiting_on_me: list[ActionOut]
    overdue_i_am_waiting: list[ActionOut]
    my_commitments: list[ActionOut]
    waiting_external: list[ActionOut]  # espera de terceiro: fora do SLA e dos vencidos; idade e review_at visiveis
    decisions_i_own: list[DecisionOut]
    decisions_stuck: list[DecisionOut]
    signals: list[str]
    # saiu do radar (WMS-283): reatribuidas para outra pessoa dentro da janela
    # [moved_away_since, fim de as_of]. So informa, nunca e pendencia nem vencido.
    moved_away: list[MovedAwayOut] = []
    moved_away_since: datetime | None = None
    # adocao do pacote do dia da propria pessoa (app/adoption.py): o mesmo numero que a lideranca ve
    adoption: "AdoptionOut | None" = None
    # atribuidas a voce por outra pessoa na janela (since): confirmar ou fechar como not_mine
    assigned_to_me: list[ActionOut] = []
    # voltaram para voce na janela: quem devia fechou como not_mine (nao reconhece)
    bounced: list[ActionOut] = []
    # projetos de que voce e dono com update a fazer (due) ou atrasado (late), late primeiro
    project_updates_due: list[ProjectUpdateDueOut] = []
    # que a pessoa deve e expiram em ate 15 dias sem movimento (LAB-239), a mais perto primeiro; cada uma com expires_in
    expiring_soon: list[ActionOut] = []
    # faxina: que a pessoa deve, paradas ha 14 a 29 dias (antes do aviso), a mais antiga primeiro, ate 10;
    # sai por 7 dias a que ja teve sugestao com rule faxina:*
    stale: list[ActionOut] = []
    # quem lidera (0.16.0): pendencias abertas do time inteiro, totais e as 5 mais travadas
    team_stuck: TeamSummaryOut | None = None


class ReviewSnapshotOut(BaseModel):
    """Retrato das abertas que a pessoa (ou o grupo) deve."""

    open: int = 0
    overdue: int = 0
    older_30: int = 0  # pedidas ha mais de 30 dias
    expiring_14: int = 0  # expiram (45 dias sem movimento) nos proximos 14 dias


class ReviewRateOut(BaseModel):
    """Fechadas por quem deve, e a taxa: (expirada + peso * desistencia) / fechadas que contam.
    Fora da conta: perdeu_sentido, sem_motivo (wontfix antigo), expirada_nao_assumida e fora (duplicate,
    not_mine). rate e null sem fechada que conte."""

    closed: int = 0
    done: int = 0
    desistencia: int = 0
    expirada: int = 0
    perdeu_sentido: int = 0
    sem_motivo: int = 0
    expirada_nao_assumida: int = 0
    fora: int = 0
    rate: float | None = None


class ReviewWeekOut(ReviewRateOut):
    week_start: date  # segunda-feira


class ReviewAreaOut(BaseModel):
    area: str
    people: int
    snapshot: ReviewSnapshotOut
    total: ReviewRateOut


class ReviewOut(BaseModel):
    scope: str  # me | time | empresa
    as_of: date
    people: int | None = None  # time e empresa: quantas pessoas no agregado
    snapshot: ReviewSnapshotOut
    # so em me: abertas que a pessoa deve com mais de 30 dias ou que expiram em 14, a que expira antes primeiro
    to_review: list[ActionOut] = []
    weeks: list[ReviewWeekOut] = []  # as ultimas 8 semanas, da mais antiga para a atual
    total: ReviewRateOut
    desistencia_weight: float
    by_area: list[ReviewAreaOut] = []  # so em empresa


class SuggestionIn(BaseModel):
    person_email: EmailStr | None = None  # default: quem chama
    kind: str = Field(pattern=r"^(nudge|close|escalate|decide|create_issue|schedule_1on1|promote|pre_read|external_review|adoption|pr|confirm_assignment|other)$",
                      description="pre_read: pre-leitura de reuniao; external_review: reavaliar espera de terceiro; adoption: pacote do dia; "
                      "pr: o que um PR seu pede de voce; confirm_assignment: confirmar pendencia atribuida por outra pessoa; other: so o que nao cabe")
    entity_type: str | None = Field(default=None, pattern=r"^(action|decision|project|person)$")
    entity_id: int | None = None
    project: str | None = None
    text: str = Field(min_length=3)
    rule: str | None = None


class SuggestionOutcome(BaseModel):
    outcome: str = Field(pattern=r"^(followed|deviated|ignored)$")
    note: str | None = None


class SuggestionOut(BaseModel):
    id: int
    person: PersonOut
    kind: str
    entity_type: str | None
    entity_id: int | None
    project: str | None
    text: str
    rule: str | None
    made_at: datetime
    outcome: str
    outcome_at: datetime | None
    outcome_note: str | None


class MetricsBucket(BaseModel):
    total: int
    followed: int
    deviated: int
    ignored: int
    pending: int
    expired: int = 0  # dos ignored, quantos expiraram sem evento nem resposta (nao foram ignorados de fato)
    inferred: int = 0  # dos followed+deviated, quantos vieram dos eventos da propria pessoa (0.15.0)
    adherence: float | None  # followed / (followed+deviated+ignored)
    resolved_when_followed: int
    resolved_when_deviated: int
    avg_days_to_resolve_followed: float | None
    avg_days_to_resolve_deviated: float | None


class ExecutionBucket(BaseModel):
    """Acoes done no periodo, por quem fez. As fracoes contam so as que tem executor informado."""

    done: int
    human: int
    assisted: int
    agent: int
    unknown: int  # done sem executor: nao informado ou anterior ao campo
    coverage: float | None  # (done - unknown) / done
    ai_share: float | None  # (assisted + agent) / informadas
    ai_share_weighted: float | None  # o mesmo, pesando pela sev (1 = 3, 2 = 2, 3 = 1)
    median_days_human: float | None  # pedido ate o fechamento
    median_days_ai: float | None  # assisted + agent


class ExecutionOut(BaseModel):
    overall: ExecutionBucket
    by_person: dict[str, ExecutionBucket] = {}  # por quem devia (waiting_on); so lideranca
    reading: list[str] = []


class MetricsOut(BaseModel):
    since: datetime | None
    person: str | None
    project: str | None
    overall: MetricsBucket
    by_kind: dict[str, MetricsBucket]
    by_person: dict[str, MetricsBucket]
    reading: list[str]
    execution: ExecutionOut | None = None  # quem fez as acoes done: pessoa, assistente na conversa ou agente


class AdoptionWeekOut(BaseModel):
    """Uma semana (segunda a sexta) da meta do pacote do dia: os dias uteis sem ausencia, a partir da
    primeira abertura. A meta sao esses dias menos adoption_week_misses (4 de 5; 3 de 4 com feriado)."""

    start: date
    end: date
    business_days: int
    absences: int
    expected_days: int
    target: int  # dias com pacote para bater a meta; 0 quando a semana inteira e ausencia
    opened_days: int
    missed: list[date]  # dias ja passados sem pacote, mais recente primeiro
    remaining_days: int  # dias esperados que ainda vem (hoje, enquanto nao abriu, conta aqui)
    met: bool  # ja abriu os dias da meta
    on_track: bool  # ainda da para bater: abertos + os que faltam >= meta


class AdoptionOut(BaseModel):
    """Adocao do pacote do dia: em quantos dias uteis (menos ausencias) a LLM da pessoa abriu o
    digest pelo MCP. A meta e semanal: week (a semana de as_of, ate agora) e last_week (a anterior).
    window_*, expected_days, opened_days, rate e missed sao o historico dos ultimos `days` dias uteis."""

    person: PersonOut
    as_of: date
    window_start: date | None
    window_end: date | None
    business_days: int
    absences: int
    expected_days: int
    opened_days: int
    rate: float | None
    target: int | None  # a meta desta semana em dias (week.target)
    on_track: bool  # esta semana ainda da para bater a meta (week.on_track)
    enough_data: bool  # a semana tem dia esperado; antes da primeira abertura nao se cobra
    first_open: date | None
    last_open: date | None
    missed: list[date]  # dias uteis sem pacote no historico, mais recente primeiro (ate 10)
    reasons: list[dict]  # {day, reason} registrados pela LLM (digest_missed_reason)
    week: AdoptionWeekOut | None = None
    last_week: AdoptionWeekOut | None = None
    # dias sem pacote desta semana e da anterior sem motivo registrado, mais recente primeiro: o bomdia
    # pergunta por eles no topo do pacote, antes de Hoje
    unexplained: list[date] = []


class AbsenceIn(BaseModel):
    email: EmailStr | None = None  # default: quem chama
    start: date
    end: date | None = None
    reason: str | None = Field(default=None, max_length=120)


class AbsenceOut(BaseModel):
    id: int
    person: PersonOut
    day: date
    reason: str | None
