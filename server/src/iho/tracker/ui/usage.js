/* Uso: /usage junta, semana a semana, a adocao do pacote do dia (quem abriu o /bomdia) e quem fez as
   acoes concluidas: a pessoa, o assistente na conversa com ela ou o agente pessoal. A pessoa ve a si
   mesma; quem lidera, o time; C-level, todo mundo. Pessoas em ordem alfabetica: nao e ranking. So
   leitura, como o resto da interface; os numeros vem de /api/usage. */
"use strict";

(function () {
  const { h } = T;
  const params = new URLSearchParams(location.search);
  const WEEKS = [4, 8, 12];
  const state = { weeks: WEEKS.includes(Number(params.get("weeks"))) ? Number(params.get("weeks")) : 8, q: "" };
  const KIND = { human: "pessoa", assisted: "assistente", agent: "agente", unknown: "sem informação" };
  let data = null;

  const pct = (x) => (x === null || x === undefined ? "—" : `${Math.round(x * 100)}%`);
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

  function sync() {
    history.replaceState(null, "", state.weeks === 8 ? "/usage" : `/usage?weeks=${state.weeks}`);
  }

  function band(value, label, cls) {
    return h("div", { class: `band${cls ? ` ${cls}` : ""}` }, h("b", {}, value), h("span", {}, label));
  }

  /* barra empilhada de quem fez; a largura vai pelo CSSOM (a CSP nao aceita atributo style) */
  function stack(b) {
    const bar = h("div", { class: "stack", role: "img",
      "aria-label": ["human", "assisted", "agent", "unknown"].map((k) => `${KIND[k]}: ${b[k]}`).join(", ") });
    if (!b.done) return bar;
    for (const k of ["human", "assisted", "agent", "unknown"]) {
      if (!b[k]) continue;
      const seg = h("span", { class: `seg-${k}`, title: `${KIND[k]}: ${b[k]}` });
      seg.style.width = `${(100 * b[k]) / b.done}%`;
      bar.append(seg);
    }
    return bar;
  }

  function legend() {
    return h("p", { class: "legend muted" }, ["human", "assisted", "agent", "unknown"].map((k) =>
      h("span", {}, h("i", { class: `dot seg-${k}` }), KIND[k])));
  }

  function lastClosedWeek() {
    const closed = data.weeks.filter((w) => !w.in_progress);
    return closed.length ? closed[closed.length - 1] : null;
  }

  function weekLabel(w) {
    return `${T.dm(w.start)} a ${T.dm(w.end)}`;
  }

  function weeksTable() {
    const rows = data.weeks.slice().reverse().map((w) => {
      const a = w.adoption, e = w.execution;
      return h("tr", { class: w.in_progress ? "muted" : null },
        h("td", { class: "wk" }, weekLabel(w), w.in_progress ? h("span", { class: "tag" }, "em andamento") : null),
        h("td", {}, a.people ? `${a.met} de ${a.people}` : "—"),
        h("td", {}, String(e.done)),
        h("td", { class: "mix" }, stack(e)),
        h("td", { class: "detail" }, String(e.human)), h("td", { class: "detail" }, String(e.assisted)),
        h("td", { class: "detail" }, String(e.agent)), h("td", { class: "detail" }, String(e.unknown)),
        h("td", {}, pct(e.ai_share)));
    });
    return h("section", { class: "sec box" },
      h("h2", {}, "Semana a semana", h("span", { class: "hint" }, "a mais recente primeiro")),
      h("div", { class: "people-wrap" }, h("table", { class: "people" },
        h("thead", {}, h("tr", {}, h("th", {}, "Semana"), h("th", { title: "Pessoas que bateram a meta do pacote do dia na semana" }, "pacote na meta"),
          h("th", {}, "concluídas"), h("th", {}, "quem fez"), h("th", { class: "detail" }, KIND.human), h("th", { class: "detail" }, KIND.assisted),
          h("th", { class: "detail" }, KIND.agent), h("th", { class: "detail" }, KIND.unknown), h("th", { title: "Assistente + agente, sobre as concluídas que dizem quem fez" }, "com IA"))),
        h("tbody", {}, rows))),
      legend());
  }

  function peopleTable() {
    const rows = data.people.map((p) => {
      const a = p.adoption, e = p.execution, lw = a.last_week;
      return h("tr", { "data-q": T.fold(`${p.name || ""} ${p.email} ${p.area || ""}`) },
        h("td", {}, p.name || p.email, p.area ? h("span", { class: "muted sub" }, p.area) : null),
        h("td", { class: lw && !lw.met ? "late" : null }, lw ? `${lw.opened_days} de ${lw.expected_days}` : "—"),
        h("td", { class: "detail" }, a.weeks_counted ? `${a.weeks_met} de ${a.weeks_counted}` : "—"),
        h("td", {}, String(e.done)),
        h("td", { class: "mix" }, stack(e)),
        h("td", {}, pct(e.ai_share)),
        h("td", { class: "detail" }, pct(e.coverage)));
    });
    return h("details", { class: "sec box", open: true },
      h("summary", {}, `Por pessoa (${data.people.length}, em ordem alfabética)`),
      h("div", { class: "people-wrap" }, h("table", { class: "people", id: "people" },
        h("thead", {}, h("tr", {}, h("th", {}, "Pessoa"), h("th", { title: "Dias com pacote na última semana fechada, de dias esperados" }, "pacote semana passada"),
          h("th", { class: "detail", title: "Semanas fechadas em que bateu a meta" }, "semanas na meta"), h("th", {}, "concluídas"), h("th", {}, "quem fez"),
          h("th", {}, "com IA"), h("th", { class: "detail", title: "Concluídas que dizem quem fez" }, "informadas"))),
        h("tbody", {}, rows))));
  }

  function controls() {
    const who = data.scope === "all" ? `Todo mundo (${plural(data.people.length, "pessoa", "pessoas")})`
      : data.scope === "team" ? `Você e seu time (${plural(data.people.length, "pessoa", "pessoas")})` : "Você";
    const seg = h("div", { class: "seg", role: "group", "aria-label": "Semanas" });
    for (const n of WEEKS) {
      const b = h("button", { type: "button", "aria-pressed": String(state.weeks === n) }, `${n} semanas`);
      b.addEventListener("click", () => { state.weeks = n; load(); });
      seg.append(b);
    }
    return h("div", { class: "team-head" }, h("h1", {}, "Uso"), h("span", { class: "muted" }, who), seg);
  }

  function summary() {
    const e = data.execution;
    const parts = [`Em ${state.weeks} semanas, ${plural(e.done, "ação concluída", "ações concluídas")}`];
    if (e.done && e.ai_share !== null) parts.push(`; ${pct(e.ai_share)} das que dizem quem fez foram feitas com o assistente ou um agente`);
    parts.push(". ");
    return h("p", { class: "summary" }, parts.join(""), "Para ver como o uso evolui, não para comparar pessoas.");
  }

  function render(root) {
    const lw = lastClosedWeek();
    const e = data.execution;
    const lowCoverage = e.done && e.coverage !== null && e.coverage < 0.7;
    root.replaceChildren(...[
      controls(),
      summary(),
      h("div", { class: "bands" },
        band(lw && lw.adoption.people ? `${lw.adoption.met} de ${lw.adoption.people}` : "—", "pacote do dia na meta, semana passada"),
        band(String(e.done), "ações concluídas"),
        band(pct(e.ai_share), "feitas com assistente ou agente"),
        band(pct(e.coverage), "dizem quem fez", lowCoverage ? "warn" : null)),
      lowCoverage ? h("p", { class: "muted note" }, "Menos de 70% das concluídas dizem quem fez: a fração com IA ainda é indicativa. O campo é novo; as ações antigas ficam sem informação.") : null,
      weeksTable(),
      data.people.length > 1 ? peopleTable() : null,
      h("p", { class: "muted note" },
        "Pacote na meta: abriu o /bomdia nos dias úteis da semana menos um (feriados e ausências saem da conta). ",
        "Quem fez: pessoa, quando ela fez e o assistente só registrou; assistente, quando o Claude (ou outro assistente) produziu a entrega na conversa com ela; agente, quando um agente pessoal aplicou um passo aprovado pelo dono. ",
        "Cada ação conta para quem a devia."),
      T.askBox([
        "Quantas pendências o Claude fechou comigo nas últimas semanas?",
        "Quem do meu time ainda não abre o pacote do dia?",
        "Que tipo de pendência eu poderia pedir para um agente pessoal fazer?",
      ], "Esta tela só mostra. Para agir, peça ao Claude. Copie e complete:"),
    ].filter(Boolean));
    filter();
  }

  function filter() {
    const q = T.fold(state.q);
    for (const tr of document.querySelectorAll("#people tbody > tr")) tr.hidden = q && !(tr.dataset.q || "").includes(q);
  }

  async function load() {
    const status = document.getElementById("status");
    const root = document.getElementById("usage");
    status.hidden = false;
    status.textContent = "Carregando…";
    try {
      await meP;
      sync();
      data = await T.get(`/api/usage?weeks=${state.weeks}`);
      status.hidden = true;
      render(root);
    } catch (e) {
      root.replaceChildren();
      T.showError(status, e);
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
