/* O que dá para fazer: /recursos mostra o catalogo de recursos do InHouseOS para quem olha (iho.features):
   o que e novo, o que a pessoa ainda nao usa e o que ja usa, cada um com um pedido para copiar, e o que ja
   mostraram para ela, quando e por onde. So leitura, como o resto da interface; os itens vem de /api/features
   e ver a tela fica registrado como mostrado (canal tela), para a dica nao repetir. */
"use strict";

(function () {
  const { h } = T;
  const VIA = { nota: "nota do dia", pacote: "pacote do dia", sextou: "/sextou", tela: "esta tela",
    pergunta: "pergunta na conversa" };
  let data = null;

  const via = (v) => VIA[v] || `/${v}`;

  function item(f) {
    const btn = h("button", { type: "button" }, "Copiar");
    btn.addEventListener("click", () => T.copy(f.ask, btn));
    const meta = [];
    if (f.news) meta.push(h("span", { class: "tag" }, "novo"));
    meta.push(h("span", {}, `desde ${T.dm(f.added)}`));
    if (f.shown) meta.push(h("span", {}, `mostrado em ${T.dm(f.shown.at.slice(0, 10))} (${via(f.shown.via)})`));
    if (f.not_now) meta.push(h("span", {}, `"agora não" em ${T.dm(f.not_now)}`));
    return h("li", { "data-q": T.fold(`${f.title} ${f.what} ${f.ask}`) },
      h("div", { class: "row-main" }, h("b", { class: "title" }, f.title)),
      h("p", { class: "what" }, f.what),
      h("ul", { class: "asks" }, h("li", {}, h("code", {}, f.ask), btn)),
      h("div", { class: "meta" }, meta));
  }

  function section(title, items, hint, empty) {
    return h("section", { class: `sec box${items.length ? "" : " is-empty"}` },
      h("h2", {}, title, h("span", { class: "count" }, String(items.length)), hint ? h("span", { class: "hint" }, hint) : null),
      items.length ? h("ul", { class: "rows features" }, items.map(item)) : h("p", { class: "empty" }, empty));
  }

  function render(root) {
    const unused = data.items.filter((f) => !f.used);
    const used = data.items.filter((f) => f.used);
    root.replaceChildren(...[
      h("div", { class: "team-head" }, h("h1", {}, "O que dá para fazer"),
        h("span", { class: "muted" }, "com o InHouseOS, no Claude ou no ChatGPT")),
      h("p", { class: "summary" }, "Copie um pedido e cole na conversa. Os novos e os que você ainda não usa vêm primeiro."),
      data.tips ? null : h("p", { class: "muted note" }, "Você pediu sem dicas: nada daqui chega sozinho na conversa. Para voltar, diga ao Claude \"quero as dicas de novo\"."),
      section("Ainda não usa", unused, "os novos primeiro", "Você já usa tudo o que está no catálogo."),
      section("Você já usa", used, null, "Nada ainda: comece pelo primeiro da lista acima."),
      h("p", { class: "muted note" },
        "Já usa: o servidor viu você usar (o ritual, a ferramenta ou a pasta no seu brain). ",
        "Mostrado: quando e por onde o InHouseOS já falou do recurso com você, para não repetir. ",
        "Para não receber dicas, diga ao Claude \"sem dicas\"; esta tela continua aqui."),
    ].filter(Boolean));
    filter();
  }

  function filter() {
    const q = T.fold(document.getElementById("q").value || "");
    for (const li of document.querySelectorAll("ul.features > li")) li.hidden = q && !(li.dataset.q || "").includes(q);
  }

  async function load() {
    const status = document.getElementById("status");
    const root = document.getElementById("features");
    try {
      await meP;
      data = await T.get("/api/features");
      status.hidden = true;
      render(root);
    } catch (e) {
      root.replaceChildren();
      T.showError(status, e);
      status.hidden = false;
    }
  }

  const meP = T.frame();
  document.getElementById("q").addEventListener("input", filter);
  document.getElementById("search").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const ref = T.parseRef(document.getElementById("q").value);
    if (ref) location.href = T.url(ref.kind || "a", ref.n);
  });
  load();
})();
