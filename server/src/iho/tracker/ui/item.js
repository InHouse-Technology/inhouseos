/* Detalhe de acao (/ol/{id}) ou decisao (/d/{id}): resumo, contexto, campos, status e historico.
   So leitura por design, com uma excecao: com o plano Agents, o dono responde (Aprovar/Recusar)
   a proposta do seu agente pessoal. O resto, frases prontas para pedir ao Claude (copiar e so
   area de transferencia local).
   O resumo e deterministico (sem LLM): sai dos campos do item e dos eventos. Regras em
   summarizeAction / summarizeDecision. */
"use strict";

(function () {
  const { h } = T;
  const m = location.pathname.match(/^\/(ol|d)\/(\d{1,9})\/?$/);
  const kind = m ? (m[1] === "ol" ? "a" : "d") : null;
  const n = m ? parseInt(m[2], 10) : null;

  const FIELD = {
    personal_agent: "agente pessoal", done_definition: "definição de pronto", context_links: "links de contexto",
    suggested_plan: "plano sugerido",
    waiting_on: "quem deve", requester: "quem pediu", decider: "quem decide", title: "título",
    question: "pergunta", sev: "sev", source: "fonte", source_ref: "link da fonte",
    waiting_external: "de fora", review_at: "reavaliar em", last_bump_at: "último bump", due_at: "prazo de entrega",
    deadline: "prazo", priority: "prioridade", visibility: "visibilidade", status: "status",
    evidence: "evidência", open_days: "dias aberta", late_days: "dias além do prazo",
    reason: "motivo", previous_reason: "motivo anterior", last_moved_at: "último movimento", days: "dias",
    accepted: "assumida por quem deve", previous_status: "status anterior", previous_evidence: "evidência anterior",
    previous_outcome: "desfecho anterior", previous_decided_at: "decidida antes em",
    process_ref: "processo", text: "texto", note: "nota", goal: "meta impactada", context: "contexto",
  };
  const KIND = {
    created: "Criado", updated: "Editado", bumped: "Cobrado (bump)", closed: "Fechado", reopened: "Reaberto",
    decided: "Decidida", dropped: "Descartada", nudged: "Cobrança registrada", nudge_ignored: "Cobrança sem resposta",
    process_deviation: "Processo não seguido", decision_kept_private: "Mantida privada", note: "Nota",
    priority_changed: "Prioridade mudou", agent_approval: "Resposta do dono ao agente",
    expired: "Expirou (45 dias sem movimento)",
    // linha do tempo da OL (LAB-432): os nomes neutros que o servidor usa
    follow_up_sent: "Cobrança registrada", follow_up_unanswered: "Cobrança sem resposta",
    process_step_changed: "Processo não seguido",
  };
  const PEOPLE_FIELDS = new Set(["waiting_on", "requester", "decider"]);
  // plano sugerido (LAB-424): quem faz cada passo
  const PLAN_WHO = { agente: "agente", agente_com_ok: "agente com ok", pessoa: "só a pessoa" };
  function planSteps(steps) {
    return h("ol", { class: "plan" }, ...steps.map((s) =>
      h("li", {}, s.text, " ", h("span", { class: "muted" }, `(${PLAN_WHO[s.who] || s.who})`))));
  }
  function planNode(plan) {
    if (!plan || !plan.steps || !plan.steps.length) return null;
    const by = [`Sugestão de ${T.personEmail(plan.made_by)} em ${T.dateTimeBR(plan.made_at)}`];
    if (plan.session_id) by.push(`sessão ${plan.session_id}`);
    return h("div", {}, planSteps(plan.steps),
      h("p", { class: "muted" }, `${by.join(" · ")}. É sugestão, não ordem: quem executa decide.`));
  }
  const VISIBILITY = { project: "projeto", leadership: "liderança", private: "privada" };

  function val(field, v) {
    if (v === null || v === undefined || v === "") return h("span", { class: "muted" }, "vazio");
    // contexto: o historico guarda so o tamanho (o texto fica no item)
    if ((field === "context" || field === "done_definition") && typeof v === "number") return v === 1 ? "1 caractere" : `${v} caracteres`;
    // plano sugerido: o created guarda quantos passos; o updated, os passos de antes e de depois
    if (field === "suggested_plan" && typeof v === "number") return v === 1 ? "1 passo" : `${v} passos`;
    if (field === "suggested_plan" && Array.isArray(v)) return planSteps(v);
    if (PEOPLE_FIELDS.has(field)) return h("span", { title: v }, T.personEmail(v));
    if (field === "status" || field === "previous_status") return T.STATUS[v] || v;
    if ((field === "reason" || field === "previous_reason") && T.REASON[v]) return T.REASON[v];
    if (typeof v === "boolean") return v ? "sim" : "não";
    if (field === "visibility") return VISIBILITY[v] || v;
    if (/(_at|deadline)$/.test(field) && /^\d{4}-\d\d-\d\d/.test(String(v))) return String(v).length > 10 ? T.dateTimeBR(v) : T.dateBR(v);
    if (typeof v === "object") return JSON.stringify(v);
    return T.linkify(String(v));
  }

  const short = T.short;

  /* contexto (LAB-270): o servidor (iho.tracker.markdown) renderiza o Markdown com HTML cru desligado,
     o texto escapado e so links http(s); aqui o HTML pronto so entra na pagina, como o kickoff do projeto */
  function contextBox(html) {
    if (!html) return [];  // lista: entra espalhada no replaceChildren, que escreveria "null"
    const div = h("div", { class: "md" });
    div.innerHTML = html;
    return [h("section", { class: "box" }, h("h2", {}, "Contexto"), div)];
  }

  // ------------------------------------------------------------ campos
  function field(label, value) {
    return [h("dt", {}, label), h("dd", {}, value === null || value === undefined || value === "" ? h("span", { class: "muted" }, "—") : value)];
  }
  function link(v, label) {
    if (T.isUrl(v)) return h("a", { href: v.trim(), target: "_blank", rel: "noopener noreferrer" }, label || v.trim());
    return h("span", { class: "long" }, label ? label + " — " : "", T.linkify(v));
  }
  function personNode(p) {
    return p ? h("span", {}, T.person(p), " ", h("span", { class: "muted" }, `<${p.email}>`)) : null;
  }

  function actionView(a) {
    const id = T.aid(a.id);
    const open = a.status === "open";
    const tags = [
      h("span", { class: `tag ${open ? "open" : "done"}` }, T.statusOf(a)),
      h("span", { class: "tag" }, a.type === "commitment" ? "compromisso" : "open loop"),
      h("span", { class: `tag sev${a.sev}` }, `sev${a.sev}`),
      a.overdue_by > 0 ? h("span", { class: "tag late" }, `vencido há ${T.days(a.overdue_by)}`) : null,
      open && a.expires_in !== null && a.expires_in !== undefined && a.expires_in <= 15
        ? h("span", { class: "tag warn", title: "45 dias sem movimento fecha como desistida (expirada)" },
            a.expires_in <= 0 ? "expira hoje" : `expira em ${T.days(a.expires_in)}`) : null,
      a.review_due ? h("span", { class: "tag warn" }, "reavaliar") : null,
      T.agentTag(T.agentOf(a)),
      T.goalTag(a),
      T.projectTag(a.project),
    ];
    const ag = T.agentOf(a);
    const note = !ag ? null : h("p", { class: "agent-note" },
      "Pedido ao agente pessoal ", h("b", {}, T.agentSlug(ag)), " de ", h("b", {}, T.personEmail(T.agentOwner(ag))),
      ". Ele roda com o acesso do dono, que aprova antes de qualquer gravação e responde pelo resultado. "
      + "O que o agente fez fica no histórico, como notas.");
    const dueTxt = !a.due_at ? null : open && a.days_to_due < 0 ? h("span", { class: "late" }, `${T.dateBR(a.due_at)} (passou há ${T.days(-a.days_to_due)})`)
      : open ? `${T.dateBR(a.due_at)} (${a.days_to_due === 0 ? "hoje" : `em ${T.days(a.days_to_due)}`})` : T.dateBR(a.due_at);
    const sla = !open ? null : a.waiting_external ? "fora do SLA (espera de terceiro)"
      : a.due_at && !(a.last_bump_at > a.due_at && a.last_bump_at > a.asked_at) ? (a.overdue_by > 0 ? h("span", { class: "late" }, `prazo vencido há ${T.days(a.overdue_by)}`) : "pelo prazo de entrega, não pelo SLA")
      : a.overdue_by > 0 ? h("span", { class: "late" }, `vencido há ${T.days(a.overdue_by)}`)
      : a.overdue_by === 0 ? "dentro do SLA (último dia)"
      : `dentro do SLA (${-a.overdue_by === 1 ? "sobra 1 dia" : `sobram ${-a.overdue_by} dias`})`;
    const fields = [
      ...(a.done_definition ? field("Definição de pronto", a.done_definition) : []),
      ...(a.context_links?.length ? field("Links de contexto", a.context_links.map(({ url, label }) =>
        h("div", {}, link(url, label)))) : []),
      ...(a.suggested_plan ? field("Plano sugerido", planNode(a.suggested_plan)) : []),
      ...field("Quem deve", personNode(a.waiting_on)),
      ...(ag ? field("Agente pessoal", h("span", { title: ag }, T.agentSlug(ag), " ", h("span", { class: "muted" }, `(dono: ${T.agentOwner(ag)})`))) : []),
      ...field("Quem pediu", personNode(a.requester)),
      ...field("Status", T.statusOf(a)),
      ...field("Pedido em", `${T.dateBR(a.asked_at)} (${T.age(a.age_days)})`),
      ...field("Último bump", T.dateBR(a.last_bump_at)),
      ...field("Último movimento", a.moved_at ? T.dateBR(a.moved_at) : null),
      ...field("Prazo de entrega", dueTxt),
      ...(open ? field("SLA", sla) : []),
      ...field("De fora (terceiro)", a.waiting_external),
      ...field("Reavaliar em", a.review_at ? `${T.dateBR(a.review_at)}${a.review_due ? " (chegou)" : ""}` : null),
      ...field("Projeto", a.project ? h("a", { href: T.projectUrl(a.project) }, a.project) : null),
      ...field("Meta impactada", !a.goal ? null : a.goal_inherited
        ? h("span", {}, a.goal, " ", h("span", { class: "muted" }, "(meta primária do projeto)")) : a.goal),
      ...field("Fonte", a.source),
      ...field("Link da fonte", a.source_ref ? link(a.source_ref) : null),
      ...(open ? [] : field("Fechado em", T.dateTimeBR(a.closed_at))),
      ...(open ? [] : field("Evidência", a.closed_evidence ? link(a.closed_evidence) : null)),
      ...field("Link permanente", h("a", { href: T.url("a", a.id) }, a.url)),
    ];
    const t = short(a.title);
    const asks = open ? [
      ...(ag ? [`Rode o agente ${T.agentSlug(ag)} no ${id} (${t})`] : []),
      `Feche o ${id} (${t}) com a evidência: …`,
      `Cobre o ${id} (${t})`,
      `Reatribua o ${id} (${t}) para …`,
    ] : [
      `Reabra o ${id} (${t}). Motivo: …`,
    ];
    return { id, title: a.title, tags, fields, asks, note };
  }

  function decisionView(d) {
    const id = T.did(d.id);
    const open = d.status === "open";
    const late = d.days_to_deadline !== null && d.days_to_deadline < 0;
    const tags = [
      h("span", { class: `tag ${open ? "open" : "decided"}` }, T.STATUS[d.status] || d.status),
      h("span", { class: "tag" }, "decisão"),
      h("span", { class: `tag${d.priority === "alta" ? " sev1" : ""}` }, `prioridade ${d.priority}`),
      open && late ? h("span", { class: "tag late" }, `prazo vencido há ${T.days(-d.days_to_deadline)}`) : null,
      d.visibility !== "project" ? h("span", { class: "tag" }, d.visibility) : null,
      T.projectTag(d.project),
    ];
    const deadline = !d.deadline ? null : !open ? T.dateBR(d.deadline)
      : late ? h("span", { class: "late" }, `${T.dateBR(d.deadline)} (vencido há ${T.days(-d.days_to_deadline)})`)
      : `${T.dateBR(d.deadline)} (${d.days_to_deadline === 0 ? "hoje" : `em ${T.days(d.days_to_deadline)}`})`;
    const fields = [
      ...field("Quem decide", personNode(d.decider)),
      ...field("Quem pediu", personNode(d.requester)),
      ...field("Status", T.STATUS[d.status] || d.status),
      ...field("Aberta em", `${T.dateBR(d.opened_at)} (${T.age(T.daysSince(d.opened_at))})`),
      ...field("Prazo", deadline),
      ...field("Prioridade", d.priority),
      ...field("Visibilidade", VISIBILITY[d.visibility] || d.visibility),
      ...field("Projeto", d.project ? h("a", { href: T.projectUrl(d.project) }, d.project) : null),
      ...(open ? [] : field("Decidida em", T.dateTimeBR(d.decided_at))),
      ...(open ? [] : field("Desfecho", d.outcome ? h("span", { class: "long" }, T.linkify(d.outcome)) : null)),
      ...field("Link permanente", h("a", { href: T.url("d", d.id) }, d.url)),
    ];
    const t = short(d.question);
    const asks = open ? [
      `Registre a decisão do ${id} (${t}): …`,
      `Mude o prazo do ${id} (${t}) para …`,
      `Passe o ${id} (${t}) para … decidir`,
    ] : [
      `Reabra o ${id} (${t}). Motivo: …`,
    ];
    return { id, title: d.question, tags, fields, asks };
  }

  // ------------------------------------------------------------ resumo (deterministico)
  /* Frases curtas a partir dos campos e dos eventos; nada inventado, sem LLM. "você" = quem
     está logado; os outros pelo primeiro nome. Datas curtas (21/09; ano só se não for o
     corrente). Ordem:
     ação aberta     -> quem deve a quem e há quanto tempo | cobranças (e sem resposta) |
                        sev e SLA | reatribuição, reabertura
     espera de fora  -> de quem se espera e há quanto tempo; reavaliação | quem acompanha
     ação fechada    -> quem devia a quem | como fechou, quando, por quem, em quantos dias |
                        evidência | quantas cobranças
     decisão aberta  -> quem decide e o prazo | quem pediu | prioridade alta | prazo mudou,
                        reabertura
     decisão fechada -> decidida/descartada, quando, por quem, em quantos dias, prazo
                        cumprido? | desfecho ou motivo */
  const BUMPS = ["bumped", "nudged", "follow_up_sent"];
  const UNANSWERED = ["nudge_ignored", "follow_up_unanswered"];

  function summaryCtx(me, events) {
    const email = String((me && me.person && me.person.email) || "").toLowerCase();
    const isMe = (p) => !!p && String(p.email || "").toLowerCase() === email;
    return {
      isMe,
      subj: (p) => (isMe(p) ? "você" : T.first(p)),
      last(kinds) {
        for (let i = events.length - 1; i >= 0; i--) if (kinds.includes(events[i].kind)) return events[i];
        return null;
      },
      count: (kinds) => events.filter((e) => kinds.includes(e.kind)).length,
      changes: (f) => events.filter((e) => e.kind === "updated" && e.payload && e.payload.changes && e.payload.changes[f]),
    };
  }

  const vezes = (n) => (n === 1 ? "1 vez" : `${n} vezes`);
  const ageTxt = (n) => (n <= 0 ? "desde hoje" : `há ${T.days(n)}`);
  const between = (from, to) => Math.max(0, T.daysSince(from, String(to).slice(0, 10)));
  const endDot = (s) => (/[.!?…]$/.test(s) ? "" : ".");

  function evidenceNodes(ev) {
    if (!ev) return [];
    const v = String(ev).trim();
    if (T.isUrl(v)) {
      const label = T.short(v.replace(/^https?:\/\//i, ""), 48);
      return ["Evidência: ", h("a", { href: v, target: "_blank", rel: "noopener noreferrer", title: v }, label), "."];
    }
    return [`Evidência: “${T.short(v, 90)}”.`];
  }

  function slaTxt(a) {
    const o = a.overdue_by;
    const when = o > 0 ? `vencido há ${T.days(o)}` : o === 0 ? "vence hoje" : o === -1 ? "vence amanhã"
      : `vence em ${T.days(-o)} (${T.dm(T.plusDays(-o))})`;
    if (a.due_at && !(a.last_bump_at > a.due_at && a.last_bump_at > a.asked_at)) return `prazo ${T.dm(a.due_at)}: ${when}.`;
    return `sev${a.sev}: ${when}.`;
  }

  function actionExtras(c, a) {
    const out = [];
    const moves = c.changes("waiting_on");
    if (moves.length) {
      const last = moves[moves.length - 1];
      const from = last.payload.changes.waiting_on.from;
      const times = moves.length > 1 ? ` ${vezes(moves.length)}, a última` : "";
      const before = !from ? "" : c.isMe({ email: from }) ? " (antes com você)" : ` (antes com ${T.personEmail(from)})`;
      out.push(`Reatribuído${times} em ${T.dm(last.at)}${before}.`);
    }
    if (a.status === "open") {
      const re = c.last(["reopened"]);
      const why = re && re.payload && re.payload.reason;
      if (re) out.push(`Reaberto em ${T.dm(re.at)}${why ? `: “${T.short(why, 70)}”` : ""}.`);
    }
    return out;
  }

  function summarizeAction(a, events, me) {
    const c = summaryCtx(me, events);
    const W = a.waiting_on, R = a.requester;
    const self = W.id === R.id;
    const bumps = c.count(BUMPS);
    const lastBump = c.last(BUMPS);
    const ignored = c.count(UNANSWERED);
    const out = [];

    if (a.status !== "open") {
      const ev = c.last(["closed", "expired"]);
      const how = a.status === "done" ? "Fechado como feito"
        : a.status === "wontfix" && a.closed_reason === "expirada" ? "Expirou: 45 dias sem nenhum movimento"
        : a.status === "wontfix" && a.closed_reason === "perdeu_sentido" ? "Desistida: perdeu o sentido"
        : a.status === "wontfix" ? "Desistida (encerrada sem fazer)"
        : a.status === "duplicate" ? `Encerrado como duplicada${a.duplicate_of ? ` de OL-${String(a.duplicate_of).padStart(4, "0")}` : ""}`
        : a.status === "not_mine" ? "Encerrado: quem devia não reconhece a pendência"
        : "Encerrado como movido";
      const who = a.waiting_external ? `Esperava ${a.waiting_external}.`
        : self ? null
        : `${T.cap(c.subj(W))} ${a.type === "commitment" ? "tinha se comprometido com" : "devia isso a"} ${c.subj(R)}.`;
      const took = a.closed_at ? between(a.asked_at, a.closed_at) : null;
      const tail = [
        [a.closed_at ? `em ${T.dm(a.closed_at)}` : null, ev && ev.actor ? `por ${c.subj(ev.actor)}` : null].filter(Boolean).join(" "),
        took === null ? null : took === 0 ? "no mesmo dia do pedido" : `${T.days(took)} depois do pedido`,
      ].filter(Boolean).join(", ");
      if (who) out.push(who);
      out.push(`${how}${tail ? ` ${tail}` : ""}.`);
      out.push(...evidenceNodes(a.closed_evidence));
      if (bumps) out.push(`Tinha sido cobrado ${vezes(bumps)}.`);
      return spaced(out);
    }

    if (a.waiting_external) {
      let s = `Esperando ${a.waiting_external} ${ageTxt(a.age_days)}`;
      if (!a.review_at) s += "; sem data para reavaliar.";
      else {
        const d = T.daysSince(T.plusDays(0), a.review_at);  // dias até review_at
        s += d > 0 ? `; reavaliar em ${T.dm(a.review_at)} (em ${T.days(d)}).`
          : d === 0 ? "; reavaliar hoje."
          : `; era para reavaliar em ${T.dm(a.review_at)}: confirmar se segue esperando ou mudar o plano.`;
      }
      out.push(s);
      const follow = c.isMe(W) ? "Você acompanha" : `${T.first(W)} acompanha`;
      const asked = self ? "" : c.isMe(R) ? ", a seu pedido" : `, a pedido de ${T.first(R)}`;
      out.push(`${follow}${asked}; fora do SLA enquanto espera.`);
      out.push(...actionExtras(c, a));
      return spaced(out);
    }

    if (self) out.push(`${c.isMe(W) ? "Você" : T.first(W)} anotou isso para si ${ageTxt(a.age_days)}.`);
    else if (a.type === "commitment") out.push(`${T.cap(c.subj(W))} se comprometeu com ${c.subj(R)} ${ageTxt(a.age_days)}.`);
    else out.push(`${T.cap(c.subj(W))} deve isso a ${c.subj(R)} ${ageTxt(a.age_days)}.`);
    if (bumps === 1) out.push(`Cobrado 1 vez, em ${T.dm(lastBump.at)}.`);
    else if (bumps > 1) out.push(`Cobrado ${bumps} vezes, a última em ${T.dm(lastBump.at)}.`);
    else if (!self && a.age_days > 0) out.push("Ainda não foi cobrado.");
    if (ignored) out.push(ignored === 1 ? "1 cobrança ficou sem resposta." : `${ignored} cobranças ficaram sem resposta.`);
    out.push(slaTxt(a));
    out.push(...actionExtras(c, a));
    return spaced(out);
  }

  function summarizeDecision(d, events, me) {
    const c = summaryCtx(me, events);
    const D = d.decider, R = d.requester;
    const opened = T.daysSince(d.opened_at);
    const out = [];

    if (d.status !== "open") {
      const ev = c.last(["decided", "dropped"]);
      const at = d.decided_at || (ev && ev.at);
      const took = at ? between(d.opened_at, at) : null;
      const parts = [
        [at ? `em ${T.dm(at)}` : null, `por ${c.subj(ev && ev.actor ? ev.actor : D)}`].filter(Boolean).join(" "),
        took === null ? null : took === 0 ? "no mesmo dia em que foi aberta" : `${T.days(took)} depois de aberta`,
      ];
      if (d.deadline && at) {
        const day = String(at).slice(0, 10);
        parts.push(day > d.deadline ? `${T.days(between(d.deadline, day))} depois do prazo` : "dentro do prazo");
      }
      out.push(`${d.status === "dropped" ? "Descartada" : "Decidida"} ${parts.filter(Boolean).join(", ")}.`);
      if (d.outcome) {
        const o = T.short(d.outcome, 160);
        out.push(`${d.status === "dropped" ? "Motivo" : "Desfecho"}: `, ...T.linkify(o), endDot(o));
      }
      return spaced(out);
    }

    const n = d.days_to_deadline;
    const who = T.cap(c.subj(D));
    if (!d.deadline) out.push(`${who} decide, sem prazo; aberta ${ageTxt(opened)}.`);
    else if (n < 0) out.push(`${who} decide; o prazo era ${T.dm(d.deadline)} e venceu há ${T.days(-n)}.`);
    else if (n === 0) out.push(`${who} decide até hoje.`);
    else out.push(`${who} decide até ${T.dm(d.deadline)} (em ${T.days(n)}).`);
    if (R.id !== D.id) out.push(`Pedido por ${c.subj(R)}${d.deadline ? ` ${ageTxt(opened)}` : ""}.`);
    else if (d.deadline) out.push(`Aberta ${ageTxt(opened)}.`);
    if (d.priority === "alta") out.push("Prioridade alta.");
    const moved = c.changes("deadline");
    if (moved.length) out.push(`O prazo já mudou ${vezes(moved.length)}.`);
    const re = c.last(["reopened"]);
    if (re) {
      const prev = re.payload && re.payload.previous_outcome;
      out.push(`Reaberta em ${T.dm(re.at)}${prev ? ` (antes: “${T.short(prev, 60)}”)` : ""}.`);
    }
    return spaced(out);
  }

  /** junta frases (strings) e nós com espaço entre frases; nada de espaço dentro de "Evidência: <a>." */
  function spaced(parts) {
    const out = [];
    let prevEndsSentence = false;
    for (const p of parts) {
      if (p === "" || p === null) continue;
      if (out.length && prevEndsSentence) out.push(" ");
      out.push(p);
      prevEndsSentence = typeof p === "string" && /[.!?…]$/.test(p);
    }
    return out;
  }

  // ------------------------------------------------------------ historico
  // ------------------------------------------------------------ agente pessoal: notas, proposta, resposta do dono
  const AGENT_KEYS = new Set(["agent", "run_url", "proposal"]);
  function pretty(obj) {
    return h("pre", { class: "agent-json" }, JSON.stringify(obj, null, 2));
  }
  /** Proposta do agente: o que ele quer fazer, com o que ja resolveu, e (para o dono) os botoes. */
  function proposalBox(e, ctx) {
    const pr = e.payload.proposal;
    const answer = ctx.answers.get(e.id);
    const box = h("div", { class: "agent-proposal" },
      h("div", { class: "agent-proposal-head" }, h("b", {}, "Proposta: "), pr.summary),
      h("div", { class: "muted" }, "Ferramenta: ", h("code", {}, pr.tool)),
      pr.args && Object.keys(pr.args).length ? [h("div", { class: "muted" }, "Argumentos"), pretty(pr.args)] : null,
      pr.context && Object.keys(pr.context).length ? [h("div", { class: "muted" }, "Contexto já resolvido"), pretty(pr.context)] : null);
    if (answer) {
      box.append(h("p", { class: `agent-answer ${answer.decision}` }, answer.text));
    } else if (ctx.canDecide) {
      const note = h("input", { type: "text", maxlength: "5000", placeholder: "Comentário (opcional)", "aria-label": "Comentário" });
      const msg = h("span", { class: "muted", role: "status" });
      const decide = async (decision, btn) => {
        btn.disabled = true;
        msg.textContent = "Gravando…";
        try {
          await T.post(`/api/actions/${ctx.n}/agent-approval`, { proposal_id: e.id, decision, note: note.value.trim() || null });
          location.reload();
        } catch (err) {
          msg.textContent = `Não gravou: ${err.message}`;
          btn.disabled = false;
        }
      };
      const ok = h("button", { type: "button", class: "primary" }, "Aprovar");
      const no = h("button", { type: "button" }, "Recusar");
      ok.addEventListener("click", () => decide("approved", ok));
      no.addEventListener("click", () => decide("rejected", no));
      box.append(h("div", { class: "agent-actions" }, note, ok, no, msg),
        h("p", { class: "muted small" }, "Aprovar autoriza o agente a fazer este passo na próxima execução, refazendo a prévia antes."));
    } else {
      box.append(h("p", { class: "muted" }, "Aguardando o ok do dono do agente."));
    }
    return box;
  }

  function eventItem(e, ctx) {
    const p = e.payload || {};
    const body = [];
    const agentNote = e.kind === "note" && ctx.agentsOn && typeof p.agent === "string";
    if (e.kind === "agent_approval") {
      body.push(h("li", {}, p.text || ""));
    } else if (agentNote) {
      if (p.text) body.push(h("li", { class: "long" }, T.linkify(String(p.text))));
      if (p.evidence) body.push(h("li", {}, h("span", { class: "k" }, "evidência: "), val("evidence", p.evidence)));
      for (const [k, v] of Object.entries(p)) {
        if (AGENT_KEYS.has(k) || k === "text" || k === "evidence" || v === null || v === undefined || v === "") continue;
        body.push(h("li", {}, h("span", { class: "k" }, `${FIELD[k] || k}: `), val(k, v)));
      }
    } else if (e.kind === "updated" && p.changes) {
      for (const [f, c] of Object.entries(p.changes)) {
        body.push(h("li", {}, h("span", { class: "k" }, `${FIELD[f] || f}: `), h("del", {}, val(f, c.from)), " → ", h("b", {}, val(f, c.to))));
      }
    } else {
      for (const [k, v] of Object.entries(p)) {
        if (v === null || v === undefined || v === "") continue;
        body.push(h("li", {}, h("span", { class: "k" }, `${FIELD[k] || k}: `), val(k, v)));
      }
    }
    const who = e.actor ? T.person(e.actor) : "sistema";
    const run = agentNote && typeof p.run_url === "string" && /^https:\/\//.test(p.run_url)
      ? h("a", { href: p.run_url, target: "_blank", rel: "noopener noreferrer", title: "Abre só para o dono do agente" }, "ver execução")
      : null;
    return h("li", { class: agentNote ? "ev-agent" : null },
      h("div", { class: "ev-head" },
        h("span", { class: "ev-kind" }, agentNote ? "Nota do agente" : (KIND[e.kind] || e.kind)),
        agentNote ? T.agentTag(p.agent) : null,
        h("span", { class: "ev-when" }, agentNote ? `${T.dateTimeBR(e.at)} · em nome de ${who}` : `${T.dateTimeBR(e.at)} · ${who}`),
        run),
      body.length ? h("ul", { class: "ev-body" }, body) : null,
      agentNote && p.proposal && typeof p.proposal === "object" ? proposalBox(e, ctx) : null);
  }

  /** Item da linha do tempo da OL (LAB-432): o tipo, quem (pessoa, ou agente e de quem) e quando, e o texto que o
      servidor montou, o mesmo que tracker_get_action devolve. A mudanca de campo mostra o antes e o depois. */
  function timelineItem(e, ctx) {
    const p = e.data || {};
    const by = e.by || null;
    const agentNote = !!(by && by.agent) && ctx.agentsOn;
    const who = by ? T.person(by) : "sistema";
    const body = [];
    if (e.type === "updated" && p.changes) {
      for (const [f, c] of Object.entries(p.changes)) {
        body.push(h("li", {}, h("span", { class: "k" }, `${FIELD[f] || f}: `), h("del", {}, val(f, c.from)), " → ", h("b", {}, val(f, c.to))));
      }
    } else if (e.text) {
      body.push(h("li", { class: "long" }, T.linkify(String(e.text))));
    }
    const run = agentNote && typeof p.run_url === "string" && /^https:\/\//.test(p.run_url)
      ? h("a", { href: p.run_url, target: "_blank", rel: "noopener noreferrer", title: "Abre só para o dono do agente" }, "ver execução")
      : null;
    return h("li", { class: agentNote ? "ev-agent" : null, "data-type": e.type },
      h("div", { class: "ev-head" },
        h("span", { class: "ev-kind" }, agentNote ? "Nota do agente" : (KIND[e.type] || e.type)),
        agentNote ? T.agentTag(by.agent) : null,
        h("span", { class: "ev-when" }, agentNote ? `${T.dateTimeBR(e.at)} · em nome de ${who}` : `${T.dateTimeBR(e.at)} · ${who}`),
        run),
      body.length ? h("ul", { class: "ev-body" }, body) : null,
      agentNote && p.proposal && typeof p.proposal === "object" ? proposalBox(asEvent(e), ctx) : null);
  }

  /** O resumo e as respostas do dono leem os itens da linha do tempo pelos nomes dos eventos. */
  function asEvent(e) {
    return { id: e.id, at: e.at, kind: e.type, actor: e.by, payload: e.data || {} };
  }

  const askBox = T.askBox;

  // ------------------------------------------------------------ carregar
  async function load() {
    const status = document.getElementById("status");
    const root = document.getElementById("item");
    let me;
    try {
      me = await T.frame();
    } catch (e) {
      T.showError(status, e);
      return;
    }
    if (!kind) {
      T.showError(status, { status: 404 });
      return;
    }
    const base = kind === "a" ? `/api/actions/${n}` : `/api/decisions/${n}`;
    // OL: o briefing (a linha do tempo unica e o proximo passo, os mesmos do MCP); decisao: o historico
    let item, events, brief = null;
    try {
      if (kind === "a") {
        [item, brief] = await Promise.all([T.get(base), T.get(`${base}/briefing`)]);
        events = brief.timeline.map(asEvent);
      } else {
        [item, events] = await Promise.all([T.get(base), T.get(`${base}/events`)]);
      }
    } catch (e) {
      T.showError(status, e);
      document.title = `${kind === "a" ? T.aid(n) : T.did(n)} · Tracker {{empresa}}`;
      return;
    }
    const v = kind === "a" ? actionView(item) : decisionView(item);
    // agente pessoal (plano Agents): respostas do dono por proposta, e se quem olha pode responder
    const ag = kind === "a" ? T.agentOf(item) : null;
    const answers = new Map();
    for (const e of events) {
      if (e.kind === "agent_approval" && e.payload && e.payload.proposal_id) answers.set(e.payload.proposal_id, e.payload);
    }
    const ctx = { n, answers, agentsOn: !!ag,
      canDecide: !!ag && item.status === "open" && me && me.person && me.person.email === T.agentOwner(ag) };
    const summary = kind === "a" ? summarizeAction(item, events, me) : summarizeDecision(item, events, me);
    document.title = `${v.id} · Tracker {{empresa}}`;
    status.hidden = true;
    root.replaceChildren(
      h("div", { class: "item-head" },
        h("span", { class: "id" }, v.id),
        h("h1", {}, v.title),
        h("div", { class: "tags" }, v.tags),
        h("p", { class: "summary", id: "summary", "aria-label": "Resumo" }, summary),
        brief && item.status === "open" ? h("p", { class: "next-step", id: "next-step" }, h("b", {}, "Próximo passo: "), brief.next_step) : null,
        v.note || null),
      ...contextBox(item.context_html),
      h("section", { class: "box" }, h("h2", {}, "Campos"), h("dl", { class: "fields" }, v.fields)),
      brief
        ? h("section", { class: "box" }, h("h2", {}, `Linha do tempo (${brief.timeline.length})`),
          brief.timeline.length ? h("ol", { class: "timeline" }, brief.timeline.map((e) => timelineItem(e, ctx))) : h("p", { class: "empty" }, "Sem eventos."))
        : h("section", { class: "box" }, h("h2", {}, `Histórico (${events.length})`),
          events.length ? h("ol", { class: "timeline" }, events.map((e) => eventItem(e, ctx))) : h("p", { class: "empty" }, "Sem eventos.")),
      askBox(v.asks));
  }

  const q = document.getElementById("q");
  document.getElementById("search").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const ref = T.parseRef(q.value);
    if (ref) location.href = T.url(ref.kind || kind || "a", ref.n);  // so numero: mesmo tipo da pagina atual
  });

  load();
})();
