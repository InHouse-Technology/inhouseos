/* Quadro da pessoa (0.8.0; em duas linhas na 0.8.1). Colunas = de quem é a vez, não status;
   não há arrastar, é só leitura. Cada card é um link comum para o detalhe (/ol/{id} ou /d/{id}).
   Linha "Open loops": Comigo | Esperando alguém da empresa | Esperando alguém de fora.
   Linha "Decisões":   Decisões comigo | Decisões que pedi | Decisões recentes.
   Abaixo, a faixa "Saiu do seu radar". Cada coluna mostra até COL_LIMIT cards e um
   "ver mais N" que só expande no lugar (estado local).
   Alternativa: a lista em seções da 0.7.0 ("Quadro | Lista", lembrada no navegador).
   Dados: /api/digest (espera de terceiro, decisões comigo, saiu do radar, sinais)
   + /api/actions?waiting_on= e ?requester= (tudo que está aberto, não só vencido)
   + /api/decisions?decider=&status=all e ?requester=&status=all (as pedidas em aberto e,
   filtradas aqui por decided_at, as decididas/descartadas nos últimos RECENT_DAYS). Só GET.
   Terceira visão "Concluídos" (0.9.8): tudo que já fechou, sem janela, mais recente
   primeiro. Ações por /api/actions?...&status=all (só na primeira vez que a visão abre);
   decisões das mesmas listas status=all que o quadro já buscou. */
"use strict";

(function () {
  const { h } = T;
  const RADAR_DAYS = 7;  // janela do "saiu do meu radar" (o digest, sem since, usa 24h)
  const RECENT_DAYS = 14;  // janela de "decisões recentes" (decididas ou descartadas)
  const COL_LIMIT = 6;  // cards por coluna antes do "ver mais"
  const DONE_LIMIT = 30;  // linhas por seção de "Concluídos" antes do "ver mais"
  const VIEW_KEY = "tracker.view";
  const VIEWS = ["board", "list", "done"];
  const state = { groups: [], entries: [], pid: null, mine: true, target: null, decs: null, done: null };

  const params = new URLSearchParams(location.search);
  const viewAs = (params.get("como") || "").trim().toLowerCase();

  // ------------------------------------------------------------ texto curto
  const isMe = (p) => !!p && p.id === state.pid;
  const nm = (p) => (isMe(p) && state.mine ? "você" : T.first(p));
  const ageTxt = (n) => (n <= 0 ? "hoje" : `há ${T.days(n)}`);
  const lateD = (d) => d.days_to_deadline !== null && d.days_to_deadline < 0;

  function searchText(...xs) { return T.fold(xs.filter(Boolean).join(" ")); }
  function actionText(a) {
    return searchText(T.aid(a.id), a.id, a.title, a.waiting_on.email, a.requester.email, a.waiting_on.name, a.requester.name, a.project, a.waiting_external,
      a.goal ? `meta ${a.goal}` : null, T.agentOf(a) ? `agente ${T.agentOf(a)}` : null);
  }
  function decisionText(d) {
    return searchText(T.did(d.id), d.id, d.question, d.decider.email, d.requester.email, d.decider.name, d.requester.name, d.project);
  }

  // ------------------------------------------------------------ selos
  function actionBadges(a) {
    const b = [];
    if (T.agentOf(a)) b.push(T.agentTag(T.agentOf(a)));
    if (a.overdue_by > 0) b.push(h("span", { class: "tag late" }, `vencido há ${T.days(a.overdue_by)}`));
    else if (!a.waiting_external && a.overdue_by === 0) b.push(h("span", { class: "tag warn" }, "vence hoje"));
    else if (!a.waiting_external && a.overdue_by === -1) b.push(h("span", { class: "tag" }, "vence amanhã"));
    if (a.review_due) b.push(h("span", { class: "tag warn" }, "reavaliar"));
    if (a.due_at && a.overdue_by < -1) b.push(h("span", { class: `tag${a.days_to_due <= 2 ? " warn" : ""}`, title: `prazo em ${T.days(a.days_to_due)}` }, `prazo ${T.dm(a.due_at)}`));
    b.push(h("span", { class: `tag sev${a.sev}` }, `sev${a.sev}`));
    if (a.type === "commitment") b.push(h("span", { class: "tag" }, "compromisso"));
    return b;
  }
  function decisionBadges(d) {
    const b = [];
    const n = d.days_to_deadline;
    if (d.deadline) {
      b.push(n < 0 ? h("span", { class: "tag late", title: `prazo era ${T.dm(d.deadline)}` }, `vencida há ${T.days(-n)}`)
        : n === 0 ? h("span", { class: "tag warn" }, "prazo hoje")
        : h("span", { class: `tag${n <= 2 ? " warn" : ""}`, title: `prazo em ${T.days(n)}` }, `prazo ${T.dm(d.deadline)}`));
    }
    if (d.priority === "alta") b.push(h("span", { class: "tag sev1" }, "alta"));
    if (d.visibility !== "project") b.push(h("span", { class: "tag" }, d.visibility === "private" ? "privada" : "liderança"));
    return b;
  }

  // ------------------------------------------------------------ cards (quadro)
  /* linha "quem" do card: uma frase curtíssima de quem é a vez e há quanto tempo */
  function actionWho(a, col) {
    const W = a.waiting_on, R = a.requester, age = ageTxt(a.age_days);
    if (col === "ext") {
      const parts = [h("b", {}, a.waiting_external), age];
      if (a.review_at && !a.review_due) parts.push(`reavaliar ${T.dm(a.review_at)}`);
      if (!isMe(W)) parts.push(`acompanha ${T.first(W)}`);
      return parts;
    }
    if (col === "wait") return [h("b", {}, T.first(W)), ` deve ${age}`];
    // comigo
    if (W.id === R.id) return [`anotado ${age}`];
    if (a.type === "commitment") return ["com ", h("b", {}, T.first(R)), ` ${age}`];
    return [h("b", {}, T.first(R)), ` pediu ${age}`];
  }

  function decisionWho(d, col) {
    const age = ageTxt(T.daysSince(d.opened_at));
    if (col === "dask") return [h("b", {}, T.first(d.decider)), ` decide · aberta ${age}`];
    if (d.requester.id === d.decider.id) return [`aberta ${age}`];
    return [h("b", {}, T.first(d.requester)), ` pediu ${age}`];
  }

  function card({ kind, n, href, title, badges, who, project, goal, late, review }) {
    const whoLine = h("span", { class: "card-who" });
    const parts = who.flat();
    parts.forEach((p, i) => {
      // strings soltas depois do primeiro item viram " · x"
      if (i > 0 && typeof p === "string" && !p.startsWith(" ")) whoLine.append(" · ");
      whoLine.append(p);
    });
    return h("a", { class: `card${late ? " is-late" : review ? " is-review" : ""}`, href, "data-kind": kind, "data-n": String(n) },
      h("span", { class: "card-top" }, h("span", { class: "id" }, T.ref(kind, n)), h("span", { class: "badges" }, badges)),
      h("span", { class: "card-title" }, title),
      h("span", { class: "card-meta" }, whoLine, goal, project ? h("span", { class: "tag proj" }, project) : null));
  }

  function actionCard(a, col) {
    return {
      kind: "a", n: a.id, text: actionText(a),
      el: card({ kind: "a", n: a.id, href: T.url("a", a.id), title: a.title, badges: actionBadges(a), who: actionWho(a, col),
        project: a.project, goal: T.goalTag(a), late: a.overdue_by > 0, review: a.review_due }),
    };
  }
  function decisionCard(d, col) {
    return {
      kind: "d", n: d.id, text: decisionText(d),
      el: card({ kind: "d", n: d.id, href: T.url("d", d.id), title: d.question, badges: decisionBadges(d), who: decisionWho(d, col),
        project: d.project, late: lateD(d) }),
    };
  }
  /* decisão já resolvida: selo, quem decidiu e quando, começo do desfecho. Só informa.
     "Quem decidiu" é quem decide na decisão (o autor do evento só vem no histórico). */
  function recentWho(d) {
    const verb = d.status === "dropped" ? "descartou" : "decidiu";
    return `${T.cap(nm(d.decider))} ${verb} em ${T.dm(d.decided_at)}`;
  }
  function recentBadge(d) {
    return d.status === "dropped" ? h("span", { class: "tag" }, "descartada") : h("span", { class: "tag decided" }, "decidida");
  }
  function recentCard(d) {
    const el = h("a", { class: "card is-recent", href: T.url("d", d.id), "data-kind": "d", "data-n": String(d.id) },
      h("span", { class: "card-top" }, h("span", { class: "id" }, T.did(d.id)), h("span", { class: "badges" }, recentBadge(d))),
      h("span", { class: "card-title" }, d.question),
      h("span", { class: "card-meta" }, h("span", { class: "card-who" }, recentWho(d)), d.project ? h("span", { class: "tag proj" }, d.project) : null),
      d.outcome ? h("span", { class: "card-outcome", title: d.outcome }, d.outcome) : null);
    return { kind: "d", n: d.id, text: searchText(decisionText(d), d.outcome), el };
  }
  function recentRow(d) {
    const el = h("li", {},
      h("div", { class: "row-main" }, h("a", { class: "id", href: T.url("d", d.id) }, T.did(d.id)), h("span", { class: "title" }, d.question)),
      h("div", { class: "meta" },
        recentBadge(d),
        h("span", {}, recentWho(d)),
        d.outcome ? h("span", { class: "outcome", title: d.outcome }, T.short(d.outcome, 90)) : null,
        d.project ? h("span", { class: "tag" }, d.project) : null));
    return { el, kind: "d", n: d.id, text: searchText(decisionText(d), d.outcome) };
  }
  /* faixa do radar: uma linha por item, sem card */
  function radarLine(m) {
    const to = m.lost_roles.includes("waiting_on") ? m.waiting_on : m.requester;
    const by = m.changed_by ? `mudou por ${T.person(m.changed_by)}` : "mudou";
    const el = h("li", {},
      h("a", { class: "id", href: T.url("a", m.id) }, T.aid(m.id)),
      h("a", { class: "r-title", href: T.url("a", m.id) }, m.title),
      h("span", { class: "r-to" }, `→ ${T.first(to)}`),
      h("span", { class: "r-when", title: `${by} em ${T.dateTimeBR(m.changed_at)}` }, T.dm(m.changed_at)));
    return { el, kind: "a", n: m.id, text: searchText(T.aid(m.id), m.id, m.title, m.project, T.person(to), to && to.email) };
  }

  // ------------------------------------------------------------ linhas (lista, como na 0.7.0)
  function actionRow(a, opts = {}) {
    const late = a.overdue_by > 0;
    const review = a.review_due;
    const meta = [];
    if (T.agentOf(a)) meta.push(T.agentTag(T.agentOf(a)));
    if (!isMe(a.waiting_on)) meta.push(h("span", {}, "deve: ", h("b", {}, T.person(a.waiting_on))));
    if (!isMe(a.requester)) meta.push(h("span", {}, "pediu: ", T.person(a.requester)));
    if (a.waiting_external) meta.push(h("span", {}, "de fora: ", h("b", {}, a.waiting_external)));
    meta.push(h("span", { class: `tag sev${a.sev}` }, T.SEV[a.sev] || `sev${a.sev}`));
    meta.push(h("span", { title: `pedido em ${T.dateBR(a.asked_at)}` }, T.age(a.age_days)));
    if (late) meta.push(h("span", { class: "late" }, `vencido há ${T.days(a.overdue_by)}`));
    if (a.due_at && !late) meta.push(h("span", { class: a.days_to_due <= 2 ? "warn" : "" }, `prazo ${T.dateBR(a.due_at)}`));
    if (a.waiting_external && a.review_at) {
      meta.push(h("span", { class: review ? "warn" : "" }, review ? `reavaliar (${T.dateBR(a.review_at)})` : `reavaliar em ${T.dateBR(a.review_at)}`));
    }
    if (a.type === "commitment" && opts.showType) meta.push(h("span", { class: "tag" }, "compromisso"));
    if (a.project) meta.push(T.projectTag(a.project));
    const el = h("li", { class: late ? "is-late" : review ? "is-review" : null },
      h("div", { class: "row-main" }, h("a", { class: "id", href: T.url("a", a.id) }, T.aid(a.id)), h("span", { class: "title" }, a.title)),
      h("div", { class: "meta" }, meta));
    return { el, kind: "a", n: a.id, text: actionText(a) };
  }

  function decisionRow(d) {
    const late = lateD(d);
    const meta = [
      !isMe(d.decider) ? h("span", {}, "decide: ", h("b", {}, T.person(d.decider))) : null,
      !isMe(d.requester) ? h("span", {}, "pediu: ", T.person(d.requester)) : null,
      h("span", { class: `tag${d.priority === "alta" ? " sev1" : ""}` }, `prioridade ${d.priority}`),
      h("span", { title: `aberta em ${T.dateBR(d.opened_at)}` }, T.age(T.daysSince(d.opened_at))),
    ];
    if (d.deadline) {
      const n = d.days_to_deadline;
      meta.push(late ? h("span", { class: "late" }, `prazo vencido há ${T.days(-n)}`)
        : h("span", {}, n === 0 ? "prazo hoje" : `prazo em ${T.days(n)} (${T.dateBR(d.deadline)})`));
    }
    if (d.visibility !== "project") meta.push(h("span", { class: "tag" }, d.visibility));
    if (d.project) meta.push(T.projectTag(d.project));
    const el = h("li", { class: late ? "is-late" : null },
      h("div", { class: "row-main" }, h("a", { class: "id", href: T.url("d", d.id) }, T.did(d.id)), h("span", { class: "title" }, d.question)),
      h("div", { class: "meta" }, meta));
    return { el, kind: "d", n: d.id, text: decisionText(d) };
  }

  /* ação fechada: como fechou, quando, com quem e a evidência (link ou começo da citação) */
  function doneActionRow(a) {
    const ev = a.closed_evidence;
    const meta = [
      h("span", { class: `tag${a.status === "done" ? " done" : ""}` }, T.statusOf(a)),
      h("span", { title: `fechado em ${T.dateTimeBR(a.closed_at)}` }, `fechado em ${T.dm(a.closed_at)}`),
    ];
    if (!isMe(a.waiting_on)) meta.push(h("span", {}, "deve: ", h("b", {}, T.person(a.waiting_on))));
    if (!isMe(a.requester)) meta.push(h("span", {}, "pediu: ", T.person(a.requester)));
    if (a.waiting_external) meta.push(h("span", {}, "de fora: ", a.waiting_external));
    if (ev) {
      meta.push(T.isUrl(ev)
        ? h("a", { class: "outcome", href: ev.trim(), target: "_blank", rel: "noopener noreferrer" }, "evidência")
        : h("span", { class: "outcome", title: ev }, T.short(ev, 90)));
    }
    if (a.project) meta.push(T.projectTag(a.project));
    const el = h("li", {},
      h("div", { class: "row-main" }, h("a", { class: "id", href: T.url("a", a.id) }, T.aid(a.id)), h("span", { class: "title" }, a.title)),
      h("div", { class: "meta" }, meta));
    return { el, kind: "a", n: a.id, text: searchText(actionText(a), ev) };
  }

  function movedRow(m) {
    const roles = m.lost_roles.map((r) => (r === "requester" ? "quem pede" : "quem deve"));
    const now = m.lost_roles.includes("waiting_on") ? `agora deve: ${T.person(m.waiting_on)}` : `agora pede: ${T.person(m.requester)}`;
    const el = h("li", {},
      h("div", { class: "row-main" }, h("a", { class: "id", href: T.url("a", m.id) }, T.aid(m.id)), h("span", { class: "title" }, m.title)),
      h("div", { class: "meta" },
        h("span", {}, now),
        h("span", {}, `${state.mine ? "você era" : "era"} ${roles.join(" e ")}`),
        h("span", {}, `mudou: ${T.person(m.changed_by)} em ${T.dateTimeBR(m.changed_at)}`),
        T.projectTag(m.project)));
    return { el, kind: "a", n: m.id, text: searchText(T.aid(m.id), m.id, m.title, m.project) };
  }

  // ------------------------------------------------------------ grupos (coluna ou seção)
  function column({ key, title, tab, hint, empty, entries, late }) {
    const count = h("span", { class: `count${late ? " late" : ""}`, title: late ? `${late} vencido(s)` : null }, String(entries.length));
    const list = h("div", { class: "cards", id: `cards-${key}` }, entries.map((e) => e.el));
    const emptyEl = h("p", { class: "empty" }, empty);
    // "ver mais N": só expande a coluna no lugar; nada sai da página
    const more = h("button", { type: "button", class: "more", "aria-controls": `cards-${key}`, "aria-expanded": "false" });
    const el = h("section", { class: "col", id: `col-${key}`, "aria-label": title },
      h("h2", {}, h("span", { class: "col-title" }, title), count),
      hint ? h("p", { class: "hint" }, hint) : null,
      list, more, emptyEl);
    const tabCount = h("span", { class: `count${late ? " late" : ""}` }, String(entries.length));
    const tabBtn = h("button", { type: "button", class: "coltab", "aria-controls": `col-${key}` }, tab, tabCount);
    const g = { el, entries, count, list, empty: emptyEl, tabBtn, tabCount, more, limit: COL_LIMIT, open: false };
    more.addEventListener("click", () => { g.open = !g.open; applyFilter(); });
    state.groups.push(g);
    state.entries.push(...entries);
    return g;
  }

  /* limit (opcional): mostra até limit linhas e um "ver mais N" que expande no lugar */
  function section(title, hint, entries, late, limit) {
    const count = h("span", { class: `count${late ? " late" : ""}`, title: late ? `${late} vencido(s)` : null }, String(entries.length));
    const list = h("ul", { class: "rows" }, entries.map((r) => r.el));
    const empty = h("p", { class: "empty" }, "Nada aqui.");
    const more = limit ? h("button", { type: "button", class: "more", "aria-expanded": "false" }) : null;
    const el = h("section", { class: "sec" }, h("h2", {}, title, count, hint ? h("span", { class: "hint" }, hint) : null), list, more, empty);
    const g = { el, entries, count, list, empty, more, limit, open: false };
    if (more) more.addEventListener("click", () => { g.open = !g.open; applyFilter(); });
    state.groups.push(g);
    state.entries.push(...entries);
    return g;
  }

  /* faixa "Saiu do seu radar" abaixo da grade: discreta, some quando não há item */
  function radarStrip(title, entries) {
    const count = h("span", { class: "r-count" }, String(entries.length));
    const list = h("ul", { class: "radar-list" }, entries.map((e) => e.el));
    const el = h("section", { class: "radar", id: "radar", "aria-label": title },
      h("h2", {}, title, " (", count, ")", h("span", { class: "r-hint" }, ` · últimos ${RADAR_DAYS} dias · só informa`)),
      list);
    const g = { el, entries, count, list, empty: h("span"), hideEmpty: true };
    state.groups.push(g);
    state.entries.push(...entries);
    return g;
  }

  function applyFilter() {
    const raw = document.getElementById("q").value;
    const q = T.fold(raw);
    const ref = T.parseRef(raw);
    for (const g of state.groups) {
      let shown = 0;
      for (const e of g.entries) {
        const hit = !q || (ref ? e.n === ref.n && (!ref.kind || ref.kind === e.kind) : e.text.includes(q));
        // coluna do quadro: além do filtro, até g.limit cards enquanto não expandida
        e.el.hidden = !hit || (g.limit && !g.open && shown >= g.limit);
        if (hit) shown++;
      }
      if (g.more) {
        const extra = shown - g.limit;
        g.more.hidden = extra <= 0;
        g.more.textContent = g.open ? "ver menos" : `ver mais ${extra}`;
        g.more.setAttribute("aria-expanded", String(g.open));
      }
      const label = q ? `${shown}/${g.entries.length}` : String(g.entries.length);
      g.count.textContent = label;
      if (g.tabCount) g.tabCount.textContent = label;
      if (g.hideEmpty) g.el.hidden = shown === 0;
      g.empty.hidden = shown > 0;
      g.list.hidden = shown === 0;
      g.el.classList.toggle("is-empty", shown === 0);
      if (g.tabBtn) g.tabBtn.classList.toggle("is-empty", shown === 0);
    }
  }

  const byOverdue = (a, b) => (b.overdue_by > 0) - (a.overdue_by > 0) || b.overdue_by - a.overdue_by || a.sev - b.sev || a.asked_at.localeCompare(b.asked_at);
  const byDeadline = (a, b) => lateD(b) - lateD(a) || (a.days_to_deadline ?? 1e9) - (b.days_to_deadline ?? 1e9) || a.opened_at.localeCompare(b.opened_at);
  const ts = (s) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(String(s)) ? String(s) : s + "Z").getTime();  // sem fuso = UTC
  /* itens fechados (fechado em `at`) sem repetir (o mesmo pode vir nas duas listas),
     mais recentes primeiro; days = janela em dias, ou null para tudo */
  function closedItems(xs, at, days) {
    const cut = days ? Date.now() - days * 86400000 : -Infinity;
    const seen = new Map();
    for (const x of xs) {
      if (x.status === "open" || !x[at] || seen.has(x.id)) continue;
      const t = ts(x[at]);
      if (t >= cut) seen.set(x.id, { x, t });
    }
    return [...seen.values()].sort((a, b) => b.t - a.t || b.x.id - a.x.id).map((v) => v.x);
  }
  /* decididas ou descartadas nos últimos RECENT_DAYS em que a pessoa decide ou pediu */
  const recentDecisions = (xs) => closedItems(xs, "decided_at", RECENT_DAYS);
  const countLate = (xs) => xs.filter((a) => a.overdue_by > 0).length;
  const countLateD = (xs) => xs.filter(lateD).length;

  // ------------------------------------------------------------ Quadro | Lista | Concluídos
  function currentView() { const v = T.load(VIEW_KEY); return VIEWS.includes(v) ? v : "board"; }
  function setView(v) {
    for (const x of VIEWS) document.body.classList.toggle(`view-${x}`, v === x);
    document.getElementById("board-wrap").hidden = v !== "board";
    document.getElementById("list").hidden = v !== "list";
    document.getElementById("done").hidden = v !== "done";
    for (const b of document.querySelectorAll("#viewtoggle button")) b.setAttribute("aria-pressed", String(b.dataset.view === v));
    T.save(VIEW_KEY, v);
    if (v === "done") loadDone();
  }
  for (const b of document.querySelectorAll("#viewtoggle button")) b.addEventListener("click", () => setView(b.dataset.view));
  setView(currentView());

  // ------------------------------------------------------------ abas das colunas (tela estreita)
  function setupTabs(cols) {
    const board = document.getElementById("board");
    const tabs = document.getElementById("coltabs");
    tabs.replaceChildren(...cols.map((c) => c.tabBtn));
    cols.forEach((c) => c.tabBtn.addEventListener("click", () => {
      // posição da coluna relativa ao quadro, independente do offsetParent
      const left = board.scrollLeft + c.el.getBoundingClientRect().left - board.getBoundingClientRect().left;
      board.scrollTo({ left, behavior: "smooth" });
      if (board.getBoundingClientRect().top < 0) board.scrollIntoView({ block: "start" });
    }));
    const mark = () => {
      let best = 0, dist = Infinity;
      cols.forEach((c, i) => {
        const d = Math.abs(c.el.getBoundingClientRect().left - board.getBoundingClientRect().left);
        if (d < dist) { dist = d; best = i; }
      });
      cols.forEach((c, i) => c.tabBtn.setAttribute("aria-current", i === best ? "true" : "false"));
      // aba ativa visível na faixa de abas (só rolagem horizontal da faixa, não da página)
      const t = cols[best].tabBtn, tr = t.getBoundingClientRect(), br = tabs.getBoundingClientRect();
      if (tr.left < br.left || tr.right > br.right) tabs.scrollLeft += tr.left - br.left - 8;
    };
    let raf = 0;
    board.addEventListener("scroll", () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(mark); }, { passive: true });
    mark();
  }

  // ------------------------------------------------------------ carregar
  /* Adoção do pacote do dia (0.9.0): o mesmo número que a liderança vê, na visão da pessoa.
     Vem em digest.adoption. Só informa: quem abre o pacote é a LLM da pessoa, pelo MCP. */
  function renderAdoption(a, mine, who) {
    const box = document.getElementById("adoption");
    if (!a) { box.replaceChildren(); return; }
    const subj = mine ? "Seu pacote do dia" : `Pacote do dia de ${who}`;
    if (!a.first_open) {
      box.replaceChildren(h("section", { class: "adoption late" },
        h("b", {}, subj), ": nunca aberto. ", h("span", { class: "muted" }, "Combinado: 4 de 5 dias úteis por semana.")));
      return;
    }
    const w = a.week, lw = a.last_week;
    const cls = !w || !w.expected_days ? "" : w.met ? "ok" : w.on_track ? "" : "late";
    const parts = [h("b", {}, subj)];
    if (w && w.expected_days) {
      parts.push(`: nesta semana, ${w.opened_days} de ${w.expected_days} dias úteis`);
      parts.push(h("span", { class: "muted" }, ` · meta ${w.target}`));
      if (w.met) parts.push(h("span", { class: "muted" }, " · meta batida"));
      else if (!w.on_track) parts.push(h("span", { class: "muted" }, " · a meta já não dá mais"));
      else if (w.remaining_days) parts.push(h("span", { class: "muted" }, ` · faltam ${w.remaining_days} dia(s)`));
      if (w.absences) parts.push(h("span", { class: "muted" }, ` · ${w.absences} dia(s) de ausência fora da conta`));
    } else {
      parts.push(": nesta semana, sem dia útil a contar");
    }
    if (lw && lw.expected_days) {
      parts.push(h("span", { class: "muted" }, ` · semana passada ${lw.opened_days} de ${lw.expected_days}${lw.met ? " (bateu)" : " (abaixo da meta)"}`));
    }
    const days = w ? w.missed : [];
    const missed = days.length ? h("div", { class: "adoption-missed muted" }, "Sem pacote nesta semana: ", days.map((d) => T.dm(d)).join(", ")) : null;
    const reasons = a.reasons.length ? h("ul", { class: "adoption-reasons muted" }, a.reasons.map((r) => h("li", {}, `${T.dm(r.day)}: ${r.reason}`))) : null;
    box.replaceChildren(h("section", { class: `adoption ${cls}` }, h("div", {}, parts), missed, reasons));
  }

  async function load() {
    const status = document.getElementById("status");
    let me;
    try {
      me = await T.frame();
    } catch (e) {
      T.showError(status, e);
      return;
    }
    const target = viewAs || me.person.email;
    setupViewAs(me, target);

    const since = new Date(Date.now() - RADAR_DAYS * 86400000).toISOString();
    const enc = encodeURIComponent;
    let digest, waitingOn, requested, decReq, decOwn;
    try {
      [digest, waitingOn, requested, decReq, decOwn] = await Promise.all([
        T.get(`/api/digest?since=${enc(since)}${viewAs ? `&person=${enc(target)}` : ""}`),
        T.get(`/api/actions?waiting_on=${enc(target)}`),
        T.get(`/api/actions?requester=${enc(target)}`),
        T.get(`/api/decisions?requester=${enc(target)}&status=all`),
        T.get(`/api/decisions?decider=${enc(target)}&status=all`),
      ]);
    } catch (e) {
      T.showError(status, e);
      return;
    }
    const pid = digest.person.id;
    state.pid = pid;
    const internal = (a) => !a.waiting_external;

    const waitingMe = waitingOn.filter((a) => internal(a) && a.type === "loop").sort(byOverdue);
    const commitments = waitingOn.filter((a) => internal(a) && a.type === "commitment").sort(byOverdue);
    const withMe = [...waitingMe, ...commitments].sort(byOverdue);
    const iWait = requested.filter((a) => internal(a) && a.waiting_on.id !== pid).sort(byOverdue);
    const external = digest.waiting_external;  // já vem com reavaliação vencida primeiro
    const decMine = [...digest.decisions_i_own].sort(byDeadline);
    const decAsked = decReq.filter((d) => d.status === "open" && d.decider.id !== pid).sort(byDeadline);
    const recent = recentDecisions([...decOwn, ...decReq]);
    const moved = digest.moved_away;

    const mine = !viewAs || target === me.person.email;
    state.mine = mine;
    const who = mine ? null : T.first(digest.person);
    status.textContent = mine ? "" : `Vendo como ${T.person(digest.person)} (${digest.person.email}).`;
    status.hidden = mine;

    if (digest.signals.length) {
      document.getElementById("signals").replaceChildren(h("ul", { class: "signals" }, digest.signals.map((s) => h("li", {}, s))));
    }
    renderAdoption(digest.adoption, mine, who);

    const loops = [
      column({ key: "comigo", tab: mine ? "Comigo" : `Com ${who}`, title: mine ? "Comigo" : `Com ${who}`, hint: "vencidos no topo",
        empty: mine ? "Nada esperando por você." : "Nada esperando.", entries: withMe.map((a) => actionCard(a, "comigo")), late: countLate(withMe) }),
      column({ key: "empresa", tab: "{{empresa}}", title: "Esperando alguém da {{empresa}}", hint: mine ? "eu estou esperando" : `${who} está esperando`,
        empty: "Sem espera por alguém da {{empresa}}.", entries: iWait.map((a) => actionCard(a, "wait")), late: countLate(iWait) }),
      column({ key: "fora", tab: "De fora", title: "Esperando alguém de fora", hint: "fora do SLA; reavaliar vencido no topo",
        empty: "Nenhuma espera de terceiro.", entries: external.map((a) => actionCard(a, "ext")), late: 0 }),
    ];
    const decs = [
      column({ key: "decido", tab: mine ? "Decisões comigo" : `Decisões com ${who}`, title: mine ? "Decisões comigo" : `Decisões com ${who}`, hint: "prazo vencido no topo",
        empty: "Nenhuma decisão esperando.", entries: decMine.map((d) => decisionCard(d, "dme")), late: countLateD(decMine) }),
      column({ key: "pedi", tab: mine ? "Decisões que pedi" : `Decisões que ${who} pediu`, title: mine ? "Decisões que pedi" : `Decisões que ${who} pediu`, hint: "outra pessoa decide",
        empty: "Nenhuma decisão pedida em aberto.", entries: decAsked.map((d) => decisionCard(d, "dask")), late: countLateD(decAsked) }),
      column({ key: "recentes", tab: "Decisões recentes", title: "Decisões recentes", hint: `decididas ou descartadas; últimos ${RECENT_DAYS} dias`,
        empty: `Nada decidido nos últimos ${RECENT_DAYS} dias.`, entries: recent.map(recentCard), late: 0 }),
    ];
    const rowLabel = (text) => h("h2", { class: "rowlabel" }, text);
    document.getElementById("board").replaceChildren(
      rowLabel("Open loops"), ...loops.map((c) => c.el),
      rowLabel("Decisões"), ...decs.map((c) => c.el));
    const strip = radarStrip(mine ? "Saiu do seu radar" : `Saiu do radar de ${who}`, moved.map(radarLine));
    document.getElementById("radar-wrap").replaceChildren(strip.el);
    setupTabs([...loops, ...decs]);

    const whoL = mine ? "mim" : who;
    const secs = [
      section(`Esperando por ${whoL}`, "vencidos primeiro", waitingMe.map((a) => actionRow(a)), countLate(waitingMe)),
      section(mine ? "Eu estou esperando" : `${who} está esperando`, "vencidos primeiro", iWait.map((a) => actionRow(a, { showType: true })), countLate(iWait)),
      section(mine ? "Meus compromissos" : `Compromissos de ${who}`, null, commitments.map((a) => actionRow(a)), countLate(commitments)),
      section("Aguardando terceiro", "fora do SLA; reavaliar primeiro", external.map((a) => actionRow(a)), 0),
      section(mine ? "Decisões comigo" : `Decisões com ${who}`, null, decMine.map((d) => decisionRow(d)), countLateD(decMine)),
      section(mine ? "Decisões que pedi" : `Decisões que ${who} pediu`, null, decAsked.map((d) => decisionRow(d)), countLateD(decAsked)),
      section("Decisões recentes", `decididas ou descartadas; últimos ${RECENT_DAYS} dias`, recent.map(recentRow), 0),
      section(mine ? "Saiu do meu radar" : `Saiu do radar de ${who}`, `últimos ${RADAR_DAYS} dias; só informa`, moved.map(movedRow), 0),
    ];
    document.getElementById("list").replaceChildren(...secs.map((s) => s.el));
    state.target = target;
    state.who = who;
    state.decs = [...decOwn, ...decReq];
    document.body.classList.add("loaded");
    applyFilter();
    if (currentView() === "done") loadDone();
  }

  /* "Concluídos": busca as ações fechadas só quando a visão abre pela primeira vez */
  async function loadDone() {
    if (!state.decs || state.done) return;
    state.done = "loading";
    const box = document.getElementById("done");
    const status = h("p", { class: "muted" }, "Carregando concluídos…");
    box.replaceChildren(status);
    const enc = encodeURIComponent;
    let waitingOn, requested;
    try {
      [waitingOn, requested] = await Promise.all([
        T.get(`/api/actions?waiting_on=${enc(state.target)}&status=all`),
        T.get(`/api/actions?requester=${enc(state.target)}&status=all`),
      ]);
    } catch (e) {
      state.done = null;  // tenta de novo na próxima vez que a visão abrir
      T.showError(status, e);
      return;
    }
    const actions = closedItems([...waitingOn, ...requested], "closed_at", null);
    const decisions = closedItems(state.decs, "decided_at", null);
    const secs = [
      section(state.mine ? "Open loops concluídos" : `Open loops concluídos de ${state.who}`, "feito, desistiu ou movido; mais recentes primeiro",
        actions.map(doneActionRow), 0, DONE_LIMIT),
      section(state.mine ? "Decisões concluídas" : `Decisões concluídas de ${state.who}`, "decididas ou descartadas; mais recentes primeiro",
        decisions.map(recentRow), 0, DONE_LIMIT),
    ];
    box.replaceChildren(...secs.map((s) => s.el));
    state.done = "ready";
    applyFilter();
  }

  // ------------------------------------------------------------ ver como
  function setupViewAs(me, target) {
    if (!me.sees_everything) return;  // o digest de outra pessoa só para liderança/visão total
    const form = document.getElementById("viewas");
    const input = document.getElementById("viewas-email");
    const reset = document.getElementById("viewas-reset");
    form.hidden = false;
    input.value = viewAs;
    reset.hidden = !viewAs;
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const v = input.value.trim().toLowerCase();
      location.search = v && v !== me.person.email ? `?como=${encodeURIComponent(v)}` : "";
    });
    reset.addEventListener("click", () => { location.search = ""; });
    T.get("/api/people").then((people) => {
      document.getElementById("people").replaceChildren(...people.map((p) => h("option", { value: p.email }, p.name || p.email)));
    }).catch(() => {});
  }

  // ------------------------------------------------------------ busca
  const q = document.getElementById("q");
  q.addEventListener("input", applyFilter);
  document.getElementById("search").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const ref = T.parseRef(q.value);
    if (!ref) return;
    // só número: se o quadro tem OL ou D com esse número, vai nele; senão, ação
    const hit = state.entries.find((e) => e.n === ref.n && e.kind === "a") || state.entries.find((e) => e.n === ref.n);
    location.href = T.url(ref.kind || (hit ? hit.kind : "a"), ref.n);
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "/" && document.activeElement !== q && !(document.activeElement instanceof HTMLInputElement)) {
      ev.preventDefault();
      q.focus();
    }
  });

  load();
})();
