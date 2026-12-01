/* Time (0.16.0, LAB-9): /team mostra ha quanto tempo cada pendencia aberta do time de quem lidera
   esta travada, para ajudar a destravar, nao para cobrar. Arvore inteira (padrao) ou so os diretos;
   C-level escolhe outro gestor ou "todos". Pessoas em ordem alfabetica: nao e ranking. Espera de
   terceiro fica a parte. So leitura, como o resto da interface; o organograma vem do escritorio. */
"use strict";

(function () {
  const { h } = T;
  const params = new URLSearchParams(location.search);
  const state = {
    gestor: params.get("gestor") || "",
    scope: params.get("scope") === "direto" ? "direto" : "arvore",
    all: params.get("all") === "1",
    q: "",
  };
  const BAND = { ate_7: "até 7 dias", de_8_a_30: "8 a 30 dias", mais_30: "mais de 30 dias" };
  let data = null;

  function sync() {
    const q = new URLSearchParams();
    if (state.all) q.set("all", "1");
    else {
      if (state.gestor) q.set("gestor", state.gestor);
      if (state.scope === "direto") q.set("scope", "direto");
    }
    const s = q.toString();
    history.replaceState(null, "", s ? `/team?${s}` : "/team");
    return s;
  }

  function who(p) { return T.first(p); }

  /* uma frase: quem do time, de que lado, ha quanto tempo, e quem destrava */
  function sentence(i) {
    if (i.self_note) return `${who(i.member)} anotou para si ${T.age(i.age_days)}`;
    if (i.side === "deve") return `${who(i.requester)} espera ${who(i.member)} ${T.age(i.age_days)}`;
    return `${who(i.member)} espera ${who(i.waiting_on)} ${T.age(i.age_days)}`;
  }

  function itemRow(i) {
    const meta = [h("span", {}, sentence(i))];
    meta.push(h("span", {}, i.bumped ? `sem cobrança há ${T.days(i.days_without_bump)}` : "nunca cobrada"));
    if (i.overdue) meta.push(h("span", { class: "late" }, i.overdue_reason === "due_at" ? `prazo vencido há ${T.days(i.overdue_by)}` : `vencida há ${T.days(i.overdue_by)}`));
    meta.push(h("span", { class: `tag sev${i.sev}` }, T.SEV[i.sev] || `sev${i.sev}`));
    if (!i.self_note) meta.push(h("span", {}, "destrava: ", h("b", {}, T.person(i.unblocker)), i.unblocker_in_team ? "" : " (fora do time)"));
    if (i.via && i.via.email !== i.member.email) meta.push(h("span", {}, `time de ${T.first(i.via)}`));
    if (i.project) meta.push(T.projectTag(i.project));
    return h("li", { class: i.overdue ? "is-late" : null, "data-q": T.fold(`${i.title} ${T.person(i.member)} ${T.person(i.unblocker)} ${T.aid(i.id)}`) },
      h("div", { class: "row-main" }, h("a", { class: "id", href: T.url("a", i.id) }, T.aid(i.id)), h("span", { class: "title" }, i.title)),
      h("div", { class: "meta" }, meta));
  }

  function externalRow(i) {
    const meta = [h("span", {}, `${who(i.member)} acompanha, esperando ${i.waiting_external} ${T.age(i.age_days)}`)];
    if (i.review_due) meta.push(h("span", { class: "warn" }, "reavaliar"));
    else if (i.review_at) meta.push(h("span", {}, `reavaliar em ${T.dateBR(i.review_at)}`));
    return h("li", { class: i.review_due ? "is-review" : null, "data-q": T.fold(`${i.title} ${T.person(i.member)} ${i.waiting_external} ${T.aid(i.id)}`) },
      h("div", { class: "row-main" }, h("a", { class: "id", href: T.url("a", i.id) }, T.aid(i.id)), h("span", { class: "title" }, i.title)),
      h("div", { class: "meta" }, meta));
  }

  function section(title, items, render, { late = 0, empty, hint, limit = 50 } = {}) {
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

  function band(n, label, cls) {
    return h("div", { class: `band${cls ? ` ${cls}` : ""}` }, h("b", {}, String(n)), h("span", {}, label));
  }

  function peopleTable(people) {
    const rows = people.map((p) => h("tr", {},
      h("td", {}, T.person(p.person), p.via ? h("span", { class: "muted" }, ` · time de ${T.first(p.via)}`) : null),
      h("td", {}, String(p.counts.owes)), h("td", {}, String(p.counts.waits)),
      h("td", { class: p.counts.overdue ? "late" : null }, String(p.counts.overdue)),
      h("td", {}, String(p.counts.bands.mais_30)), h("td", {}, String(p.counts.external))));
    return h("details", { class: "sec box" },
      h("summary", {}, `Por pessoa (${people.length}, em ordem alfabética)`),
      h("div", { class: "people-wrap" }, h("table", { class: "people" },
        h("thead", {}, h("tr", {}, h("th", {}, "Pessoa"), h("th", {}, "deve"), h("th", {}, "espera"), h("th", {}, "vencidas"), h("th", {}, "+30 dias"), h("th", {}, "terceiro"))),
        h("tbody", {}, rows))));
  }

  function controls() {
    const head = h("div", { class: "team-head" });
    const title = state.all ? "Todo mundo" : data.gestor && data.gestor.email !== data.me ? `Time de ${T.person(data.gestor)}` : "Seu time";
    head.append(h("h1", {}, title));
    if (!state.all) {
      const seg = h("div", { class: "seg", role: "group", "aria-label": "Escopo" });
      for (const [k, label] of [["arvore", "Árvore inteira"], ["direto", "Só diretos"]]) {
        const b = h("button", { type: "button", "aria-pressed": String(state.scope === k) }, label);
        b.addEventListener("click", () => { state.scope = k; load(); });
        seg.append(b);
      }
      head.append(seg);
    }
    const options = data.gestores || [];
    if (options.length || data.can_all) {
      const sel = h("select", { "aria-label": "Gestor" });
      sel.append(h("option", { value: "" }, "Meu time"));
      for (const g of options) if (g.email !== data.me) sel.append(h("option", { value: g.email }, T.person(g)));
      // gestor aberto pela URL que nao esta na lista (ex.: organograma ainda sem ele): entra como opcao
      if (!state.all && data.gestor && data.gestor.email !== data.me && !options.some((g) => g.email === data.gestor.email))
        sel.append(h("option", { value: data.gestor.email }, T.person(data.gestor)));
      if (data.can_all) sel.append(h("option", { value: "*" }, "Todo mundo"));
      sel.value = state.all ? "*" : state.gestor && state.gestor !== data.me ? state.gestor : "";
      sel.addEventListener("change", () => {
        state.all = sel.value === "*";
        state.gestor = state.all ? "" : sel.value;
        load();
      });
      head.append(sel);
    }
    return head;
  }

  function render(root) {
    const t = data.totals;
    const org = data.org || {};
    const orgTxt = org.synced_at
      ? `Time conforme o organograma do Playbook, lido em ${T.dateTimeBR(org.synced_at)}.`
      : "Organograma ainda não carregado.";
    const err = org.last_error ? ` Última tentativa de ler o escritório falhou (${org.last_error}).` : "";
    // replaceChildren escreve null como texto "null": so entra o que existe
    root.replaceChildren(...[
      controls(),
      h("p", { class: "summary" },
        `${data.members} pessoa${data.members === 1 ? "" : "s"}, ${t.open} pendência${t.open === 1 ? "" : "s"} aberta${t.open === 1 ? "" : "s"}`,
        t.overdue ? `, ${t.overdue} vencida${t.overdue === 1 ? "" : "s"}` : "", ". ",
        "Para ajudar a destravar, não para cobrar."),
      h("div", { class: "bands" },
        band(t.bands.ate_7, BAND.ate_7), band(t.bands.de_8_a_30, BAND.de_8_a_30), band(t.bands.mais_30, BAND.mais_30, t.bands.mais_30 ? "late" : null),
        band(t.overdue, "vencidas", t.overdue ? "late" : null), band(t.external, "esperando terceiro")),
      section("Travadas", data.items, itemRow, { late: t.overdue, empty: "Nada aberto no time.", hint: "vencidas primeiro, depois a mais antiga" }),
      section("Esperando terceiro", data.external, externalRow, { empty: "Nenhuma espera de fora.", hint: "fora do SLA: não conta como travado" }),
      data.people.length ? peopleTable(data.people) : null,
      h("p", { class: "muted note" }, orgTxt, err, " Títulos de itens sensíveis já entram neutros no tracker."),
      T.askBox([
        "Me ajuda a destravar a OL-",
        "Quem pode destravar as pendências do meu time com mais de 30 dias?",
        "Abre a visão do time só com os meus diretos",
      ], "Esta tela só mostra. Para agir, peça ao Claude. Copie e complete:"),
    ].filter(Boolean));
    filter();
  }

  function filter() {
    const q = T.fold(state.q);
    for (const li of document.querySelectorAll("#team ul.rows > li")) li.hidden = q && !(li.dataset.q || "").includes(q);
  }

  async function load() {
    const status = document.getElementById("status");
    const root = document.getElementById("team");
    status.hidden = false;
    status.textContent = "Carregando…";
    try {
      const me = await meP;
      const qs = sync();
      const out = await T.get(`/api/team/stuck?limit=1000${qs ? `&${qs}` : ""}`);
      data = { ...out, me: me.person.email, can_all: !!out.can_see_all };
      status.hidden = true;
      render(root);
    } catch (e) {
      root.replaceChildren();
      if (e.status === 403) status.textContent = e.message.includes("lidera") ? "A visão do time é para quem lidera. O organograma do escritório não mostra reportes seus." : e.message;
      else T.showError(status, e);
      status.hidden = false;
    }
  }

  const meP = T.frame();
  document.getElementById("q").addEventListener("input", (ev) => { state.q = ev.target.value; filter(); });
  document.getElementById("search").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const ref = T.parseRef(document.getElementById("q").value);
    if (ref) location.href = T.url(ref.kind || "a", ref.n);
  });
  load();
})();
