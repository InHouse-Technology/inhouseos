/* Projetos (0.12.0): /p lista os projetos por estado do ciclo de update; /p/{slug} e a pagina do
   projeto: kickoff (resumo e, quando ha, o kickoff completo), fechamento, cadencia e estado do ciclo, updates,
   OLs e decisoes do projeto e o historico. So leitura por design, como o resto da interface:
   mudar e pelo Claude (frases prontas no fim). OLs e decisoes seguem a visibilidade da API:
   quem nao e do projeto ve so as que pede ou deve. */
"use strict";

(function () {
  const { h } = T;
  const m = location.pathname.match(/^\/p\/([^/]+)\/?$/);
  const slug = m ? decodeURIComponent(m[1]) : null;
  const UPDATES_SHOWN = 4;
  const CLOSED_SHOWN = 10;
  // onde abrir um plano do Radar: o servidor preenche com IHO_RADAR_PLANS_URL; vazio, o id fica sem link
  const RADAR_PLANS = "";
  const STATE_ORDER = { late: 0, due: 1, pending: 2, ok: 3, off: 4 };
  const KIND = {
    created: "Projeto criado", priority_changed: "Prioridade mudou", cadence_changed: "Cadência mudou", goal_changed: "Meta primária mudou",
    update_posted: "Update registrado", member_added: "Membro entrou", member_removed: "Membro saiu",
  };

  // ------------------------------------------------------------ pecas
  function field(label, value) {
    const empty = value === null || value === undefined || value === "" || (Array.isArray(value) && !value.length);
    return [h("dt", {}, label), h("dd", {}, empty ? h("span", { class: "muted" }, "—") : value)];
  }
  function farolTag(f) {
    return f ? h("span", { class: `tag ${T.FAROL_CLASS[f] || ""}` }, T.FAROL[f] || f) : null;
  }
  function cycleTag(st) {
    return st ? h("span", { class: `tag ${T.CYCLE_CLASS[st.state] || ""}` }, T.CYCLE[st.state] || st.state) : null;
  }
  function cadenceText(p) {
    if (!p.update_frequency) return "sem update cobrado";
    return `${T.FREQ[p.update_frequency] || p.update_frequency}, até ${T.WEEKDAY[p.update_weekday] || p.update_weekday} ${p.update_time || ""}`.trim();
  }
  function whenText(st) {
    if (!st || !st.due_at) return null;
    if (st.state === "late") {
      const n = st.cycles_missed;
      return `atrasado desde ${T.dateTimeBR(st.late_since)}${n > 1 ? ` (${n} prazos sem update)` : ""}`;
    }
    return `prazo ${T.dateTimeBR(st.due_at)}`;
  }
  /* due: o dono ja esta sendo lembrado no pacote; pending: falta, mas o lembrete ainda nao comecou */
  function remindText(st) {
    if (!st) return null;
    if (st.state === "due") return "lembrete ativo no pacote do dono";
    if (st.state === "pending" && st.remind_from) return `lembrete a partir de ${T.wdm(st.remind_from)}`;
    return null;
  }
  function people(list) {
    return list && list.length ? list.map((p) => T.person(p)).join(", ") : null;
  }
  /* kickoff e fechamento: o servidor (iho.tracker.markdown) renderiza o Markdown com HTML cru desligado,
     o texto escapado e so links http(s); aqui o HTML pronto so entra na pagina */
  function markdown(html) {
    if (!html) return null;
    const div = h("div", { class: "md" });
    div.innerHTML = html;
    return div;
  }
  function safeHref(url) {
    return /^https?:\/\//i.test(String(url || ""));
  }
  function multiline(text) {
    return text ? h("span", { class: "long" }, T.linkify(text)) : null;
  }

  // ------------------------------------------------------------ lista (/p)
  function projectRow(p, openCount) {
    const st = p.update_status || {};
    const meta = [
      h("span", {}, "dono: ", h("b", {}, T.person(p.owner))),
      h("span", { class: "tag" }, `P${p.priority}`),
      p.status !== "active" ? h("span", { class: "tag" }, T.PSTATUS[p.status] || p.status) : null,
      p.status === "active" ? cycleTag(st) : null,
      st.last_farol ? farolTag(st.last_farol) : null,
      st.last_update_at ? h("span", {}, `último update ${T.dm(st.last_update_at)}`) : null,
      p.status === "active" && st.state !== "off" ? h("span", { class: st.state === "late" ? "late" : st.state === "due" ? "warn" : "" }, whenText(st)) : null,
      p.status === "active" ? (remindText(st) ? h("span", {}, remindText(st)) : null) : null,
      openCount ? h("span", {}, `${openCount} OL${openCount > 1 ? "s" : ""} aberta${openCount > 1 ? "s" : ""}`) : null,
    ];
    const el = h("li", { class: st.state === "late" && p.status === "active" ? "is-late" : st.state === "due" && p.status === "active" ? "is-review" : null },
      h("div", { class: "row-main" }, h("a", { class: "title", href: T.projectUrl(p.slug) }, p.name), h("span", { class: "muted id" }, p.slug)),
      h("div", { class: "meta" }, meta));
    return { el, text: T.fold([p.name, p.slug, p.owner && p.owner.name, p.owner && p.owner.email, p.area].join(" ")) };
  }

  function group(title, hint, rows, late) {
    return h("section", { class: `sec${rows.length ? "" : " is-empty"}` },
      h("h2", {}, title, h("span", { class: `count${late && rows.length ? " late" : ""}` }, String(rows.length)), hint ? h("span", { class: "hint" }, hint) : null),
      rows.length ? h("ul", { class: "rows" }, rows.map((r) => r.el)) : h("p", { class: "empty" }, "Nenhum."));
  }

  async function loadList(root, status) {
    document.title = "Projetos · Tracker {{empresa}}";
    const [projects, open] = await Promise.all([T.get("/api/projects"), T.get("/api/actions?status=open")]);
    const counts = {};
    for (const a of open) if (a.project) counts[a.project] = (counts[a.project] || 0) + 1;
    const active = projects.filter((p) => p.status === "active")
      .sort((a, b) => (STATE_ORDER[a.update_status.state] - STATE_ORDER[b.update_status.state]) || (a.priority - b.priority) || a.slug.localeCompare(b.slug));
    const rows = (list) => list.map((p) => projectRow(p, counts[p.slug]));
    const late = rows(active.filter((p) => p.update_status.state === "late"));
    const todo = rows(active.filter((p) => ["due", "pending"].includes(p.update_status.state)));
    const reminded = active.filter((p) => p.update_status.state === "due").length;
    const fine = rows(active.filter((p) => p.update_status.state === "ok"));
    const noCadence = rows(projects.filter((p) => ["not-started", "paused"].includes(p.status) || (p.status === "active" && p.update_status.state === "off")));
    const closed = rows(projects.filter((p) => ["done", "archived"].includes(p.status)));
    const all = [...late, ...todo, ...fine, ...noCadence, ...closed];
    status.hidden = true;
    root.replaceChildren(
      h("div", { class: "item-head" },
        h("h1", {}, "Projetos"),
        h("p", { class: "summary" }, `${active.length} ativos: ${late.length} com update atrasado, ${todo.length} com update a fazer neste ciclo `,
          `(${reminded} já com lembrete) e ${fine.length} em dia. `,
          "O dono é lembrado no pacote do dia antes do prazo: P1 dois dias úteis antes, P2 um, P3 no dia.")),
      group("Update atrasado", "o prazo passou sem update", late, true),
      group("Update a fazer neste ciclo", "falta o update deste ciclo; o dono é lembrado conforme a prioridade", todo, false),
      group("Em dia", "update deste ciclo já feito", fine, false),
      group("Sem cobrança de update", "sem cadência, não iniciados e pausados", noCadence, false),
      group("Concluídos", null, closed, false));
    const q = document.getElementById("q");
    q.addEventListener("input", () => {
      const f = T.fold(q.value);
      for (const r of all) r.el.hidden = !!f && !r.text.includes(f);
    });
  }

  // ------------------------------------------------------------ pagina (/p/{slug})
  function summary(p, updates, actions) {
    const st = p.update_status || {};
    const parts = [`Dono: ${T.person(p.owner)}.`];
    if (p.status !== "active") parts.push(`Projeto ${T.PSTATUS[p.status] || p.status}: sem cobrança de update.`);
    else if (p.update_frequency) {
      parts.push(`Update ${cadenceText(p)}.`);
      const last = updates[0];
      if (last) parts.push(`O último foi em ${T.dm(last.posted_at)} (${T.FAROL[last.farol] || last.farol}).`);
      else parts.push("Ainda sem update.");
      if (st.state === "late") parts.push(`Atrasado desde ${T.dm(st.late_since)}.`);
      else if (st.state === "due") parts.push(`Falta o deste ciclo, até ${T.dateTimeBR(st.due_at)}; o dono já está sendo lembrado.`);
      else if (st.state === "pending") parts.push(`Falta o deste ciclo, até ${T.dateTimeBR(st.due_at)}; o lembrete ao dono começa ${T.wdm(st.remind_from)}.`);
      else if (st.state === "ok") parts.push(`O deste ciclo já entrou; próximo prazo ${T.dm(st.due_at)}.`);
    } else parts.push("Sem cadência de update.");
    const open = actions.filter((a) => a.status === "open");
    const late = open.filter((a) => a.overdue_by > 0);
    parts.push(open.length ? `${open.length} OL${open.length > 1 ? "s" : ""} aberta${open.length > 1 ? "s" : ""}${late.length ? `, ${late.length} vencida${late.length > 1 ? "s" : ""}` : ""}.` : "Nenhuma OL aberta que você veja.");
    return parts.join(" ");
  }

  function updateItem(u) {
    const body = [];
    body.push(h("li", {}, h("span", { class: "k" }, "o que mudou: "), multiline(u.summary)));
    if (u.help_needed) body.push(h("li", { class: "help" }, h("span", { class: "k" }, "ajuda da liderança: "), multiline(u.help_needed)));
    if (u.next_focus) body.push(h("li", {}, h("span", { class: "k" }, "foco: "), multiline(u.next_focus)));
    if (u.target_end_at) body.push(h("li", {}, h("span", { class: "k" }, "término previsto: "), T.dateBR(u.target_end_at)));
    return h("li", {},
      h("div", { class: "ev-head" },
        h("span", { class: "ev-kind" }, T.dateBR(u.posted_at)),
        farolTag(u.farol),
        h("span", { class: "ev-when" }, `${T.person(u.author)}${u.source === "notion" ? " · importado do Notion" : u.source === "agent" ? " · montado pelo agente" : ""}`)),
      h("ul", { class: "ev-body" }, body));
  }

  function actionRow(a) {
    const late = a.overdue_by > 0;
    const open = a.status === "open";
    const meta = [T.agentTag(T.agentOf(a)), h("span", {}, "deve: ", h("b", {}, T.person(a.waiting_on))), h("span", {}, "pediu: ", T.person(a.requester))];
    if (open) {
      meta.push(h("span", { class: `tag sev${a.sev}` }, T.SEV[a.sev] || `sev${a.sev}`));
      meta.push(h("span", { title: `pedido em ${T.dateBR(a.asked_at)}` }, T.age(a.age_days)));
      if (late) meta.push(h("span", { class: "late" }, `vencido há ${T.days(a.overdue_by)}`));
      if (a.due_at && !late) meta.push(h("span", {}, `prazo ${T.dateBR(a.due_at)}`));
      if (a.waiting_external) meta.push(h("span", {}, "de fora: ", a.waiting_external));
    } else {
      meta.unshift(h("span", { class: `tag${a.status === "done" ? " done" : ""}` }, T.statusOf(a)));
      if (a.closed_at) meta.push(h("span", {}, `fechado em ${T.dm(a.closed_at)}`));
    }
    return h("li", { class: late ? "is-late" : null },
      h("div", { class: "row-main" }, h("a", { class: "id", href: T.url("a", a.id) }, T.aid(a.id)), h("span", { class: "title" }, a.title)),
      h("div", { class: "meta" }, meta));
  }

  function decisionRow(d) {
    const late = d.status === "open" && d.deadline && d.days_to_deadline < 0;
    const meta = [h("span", {}, "decide: ", h("b", {}, T.person(d.decider)))];
    if (d.status === "open") {
      meta.push(h("span", { class: `tag${d.priority === "alta" ? " sev1" : ""}` }, `prioridade ${d.priority}`));
      if (d.deadline) meta.push(h("span", { class: late ? "late" : "" }, `prazo ${T.dateBR(d.deadline)}`));
    } else {
      meta.unshift(h("span", { class: `tag${d.status === "decided" ? " decided" : ""}` }, T.STATUS[d.status] || d.status));
      if (d.outcome) meta.push(h("span", { class: "outcome", title: d.outcome }, T.short(d.outcome, 90)));
    }
    return h("li", { class: late ? "is-late" : null },
      h("div", { class: "row-main" }, h("a", { class: "id", href: T.url("d", d.id) }, T.did(d.id)), h("span", { class: "title" }, d.question)),
      h("div", { class: "meta" }, meta));
  }

  /* secao com "ver mais": mostra `limit` e o resto num clique */
  function listSection(title, items, render, { limit = 50, late = 0, empty = "Nenhuma.", hint = null } = {}) {
    const ul = h("ul", { class: "rows" }, items.slice(0, limit).map(render));
    const sec = h("section", { class: `sec${items.length ? "" : " is-empty"}` },
      h("h2", {}, title, h("span", { class: `count${late ? " late" : ""}` }, String(items.length)), hint ? h("span", { class: "hint" }, hint) : null),
      items.length ? ul : h("p", { class: "empty" }, empty));
    if (items.length > limit) {
      const more = h("button", { type: "button", class: "more" }, `ver mais ${items.length - limit}`);
      more.addEventListener("click", () => { ul.append(...items.slice(limit).map(render)); more.remove(); });
      sec.append(more);
    }
    return sec;
  }

  function eventItem(e) {
    const p = e.payload || {};
    const body = [];
    if (e.kind === "cadence_changed" && p.changes) {
      for (const [f, c] of Object.entries(p.changes)) body.push(h("li", {}, h("span", { class: "k" }, `${f.replace("update_", "")}: `), h("del", {}, String(c.from ?? "vazio")), " → ", h("b", {}, String(c.to ?? "vazio"))));
    } else if (e.kind === "goal_changed") {
      body.push(h("li", {}, h("del", {}, String(p.from ?? "sem meta")), " → ", h("b", {}, String(p.to ?? "sem meta"))));
    } else if (e.kind === "priority_changed") {
      body.push(h("li", {}, h("del", {}, `P${p.from}`), " → ", h("b", {}, `P${p.to}`)));
    } else if (e.kind === "update_posted") {
      body.push(h("li", {}, farolTag(p.farol), p.source === "notion" ? " importado do Notion" : ""));
      if (p.target_end_at) body.push(h("li", {}, h("span", { class: "k" }, "término: "), h("del", {}, T.dateBR(p.target_end_at.from)), " → ", h("b", {}, T.dateBR(p.target_end_at.to))));
    } else if (p.email) {
      body.push(h("li", {}, T.personEmail(p.email)));
    }
    return h("li", {},
      h("div", { class: "ev-head" },
        h("span", { class: "ev-kind" }, KIND[e.kind] || e.kind),
        h("span", { class: "ev-when" }, `${T.dateTimeBR(e.at)} · ${e.actor ? T.person(e.actor) : "sistema"}`)),
      body.length ? h("ul", { class: "ev-body" }, body) : null);
  }

  async function loadProject(root, status) {
    let p;
    try {
      p = await T.get(`/api/projects/${encodeURIComponent(slug)}`);
    } catch (e) {
      T.showError(status, e);
      document.title = `${slug} · Tracker {{empresa}}`;
      return;
    }
    const enc = encodeURIComponent(slug);
    const [updates, actions, decisions, allEvents] = await Promise.all([
      T.get(`/api/projects/${enc}/updates?limit=200`),
      T.get(`/api/actions?project=${enc}&status=all`),
      T.get(`/api/decisions?project=${enc}&status=all`),
      T.get(`/api/projects/${enc}/events`),
    ]);
    // os updates tem secao propria; o historico fica com o que muda o projeto (dono, cadencia, prioridade, membros)
    const events = allEvents.filter((e) => e.kind !== "update_posted" || (e.payload && e.payload.target_end_at));
    const st = p.update_status || {};
    document.title = `${p.name} · Tracker {{empresa}}`;
    status.hidden = true;

    const openA = actions.filter((a) => a.status === "open").sort((a, b) => (b.overdue_by > 0) - (a.overdue_by > 0) || a.sev - b.sev || b.overdue_by - a.overdue_by);
    const closedA = actions.filter((a) => a.status !== "open").sort((a, b) => String(b.closed_at).localeCompare(String(a.closed_at)));
    const openD = decisions.filter((d) => d.status === "open");
    const doneD = decisions.filter((d) => d.status !== "open");

    const updList = h("ol", { class: "timeline" }, updates.slice(0, UPDATES_SHOWN).map(updateItem));
    const updBox = h("section", { class: "box" }, h("h2", {}, `Updates (${updates.length})`),
      updates.length ? updList : h("p", { class: "empty" }, "Nenhum update ainda."));
    if (updates.length > UPDATES_SHOWN) {
      const more = h("button", { type: "button", class: "more" }, `ver os outros ${updates.length - UPDATES_SHOWN}`);
      more.addEventListener("click", () => { updList.append(...updates.slice(UPDATES_SHOWN).map(updateItem)); more.remove(); });
      updBox.append(more);
    }

    const kickoff = [
      ...field("Objetivo", multiline(p.objective)),
      ...field("Meta primária", p.primary_goal),
      ...field("Metas secundárias", p.goals && p.goals.length ? p.goals.join(" · ") : null),
      ...field("Resultados esperados", multiline(p.expected_results)),
      ...field("Área", p.area),
      ...field("Início", p.started_at ? T.dateBR(p.started_at) : null),
      ...field("Término previsto", p.target_end_at ? T.dateBR(p.target_end_at) : null),
      ...field("Dono", p.owner ? h("span", { title: p.owner.email }, T.person(p.owner)) : null),
      ...field("Membros", people(p.members.filter((x) => !p.owner || x.email !== p.owner.email))),
      ...field("Planos no Radar", p.radar_plan_ids && p.radar_plan_ids.length
        ? h("span", {}, p.radar_plan_ids.map((id, i) => [i ? " · " : "", RADAR_PLANS
          ? h("a", { href: RADAR_PLANS + encodeURIComponent(id), target: "_blank", rel: "noopener noreferrer" }, id)
          : id]))
        : null),
      // legado: kickoff numa pagina fora do tracker; so aparece enquanto o kickoff completo nao esta aqui
      ...(p.kickoff_html || !p.kickoff_ref ? [] : field("Kickoff completo", safeHref(p.kickoff_ref)
        ? h("a", { href: p.kickoff_ref, target: "_blank", rel: "noopener noreferrer" }, "página do projeto (link antigo)")
        : p.kickoff_ref)),
    ];
    const cadence = [
      ...field("Cadência", cadenceText(p)),
      ...field("Estado do ciclo", p.status === "active" ? h("span", {}, cycleTag(st), " ", whenText(st) || "") : `projeto ${T.PSTATUS[p.status] || p.status}`),
      ...field("Último update", st.last_update_at ? h("span", {}, T.dateTimeBR(st.last_update_at), " ", farolTag(st.last_farol)) : null),
      ...field("Lembrete ao dono", st.remind_from && p.status === "active" ? `a partir de ${T.dateTimeBR(st.remind_from)}, no pacote do dia` : null),
    ];

    root.replaceChildren(
      h("p", {}, h("a", { href: "/p", class: "back" }, "← Projetos")),
      h("div", { class: "item-head" },
        h("span", { class: "id" }, p.slug),
        h("h1", {}, p.name),
        h("div", { class: "tags" },
          h("span", { class: "tag" }, `P${p.priority}`),
          h("span", { class: `tag ${p.status === "active" ? "open" : ""}` }, T.PSTATUS[p.status] || p.status),
          p.status === "active" ? cycleTag(st) : null,
          farolTag(st.last_farol)),
        h("p", { class: "summary", "aria-label": "Resumo" }, summary(p, updates, actions))),
      h("section", { class: "box" }, h("h2", {}, "Kickoff"), h("dl", { class: "fields" }, kickoff), markdown(p.kickoff_html)),
      p.closing_html ? h("section", { class: "box" }, h("h2", {}, "Fechamento"), markdown(p.closing_html)) : null,
      h("section", { class: "box" }, h("h2", {}, "Update"), h("dl", { class: "fields" }, cadence)),
      updBox,
      listSection("OLs abertas", openA, actionRow, { late: openA.filter((a) => a.overdue_by > 0).length, empty: "Nenhuma OL aberta que você veja.", hint: "vencidas primeiro" }),
      listSection("Decisões", [...openD, ...doneD], decisionRow, { limit: 20, empty: "Nenhuma decisão que você veja." }),
      listSection("OLs fechadas", closedA, actionRow, { limit: CLOSED_SHOWN, empty: "Nenhuma." }),
      h("section", { class: "box" }, h("h2", {}, `Histórico do projeto (${events.length})`),
        events.length ? h("ol", { class: "timeline" }, [...events].reverse().map(eventItem)) : h("p", { class: "empty" }, "Sem eventos.")),
      h("p", { class: "muted note" }, "OLs e decisões seguem a visibilidade do tracker: quem não é do projeto vê só as que pede ou deve."),
      T.askBox([
        `/atualizar-projeto ${p.slug}`,
        `Muda a cadência do projeto ${p.slug} para `,
        `Abre uma pendência no projeto ${p.slug}: `,
        `Atualiza o kickoff do projeto ${p.slug}: `,
      ]));
  }

  // ------------------------------------------------------------ carregar
  async function load() {
    const status = document.getElementById("status");
    const root = document.getElementById("project");
    try {
      await T.frame();
      if (slug) await loadProject(root, status);
      else await loadList(root, status);
    } catch (e) {
      T.showError(status, e);
      status.hidden = false;
    }
  }

  document.getElementById("search").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const ref = T.parseRef(document.getElementById("q").value);
    if (ref) location.href = T.url(ref.kind || "a", ref.n);
  });

  load();
})();
