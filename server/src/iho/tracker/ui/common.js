/* Tracker: utilitarios compartilhados. So leitura por design: toda chamada aqui e GET.
   Toda escrita (criar, cobrar, fechar, editar, decidir) e pelo Claude via MCP. */
"use strict";

const T = {
  // ---------------------------------------------------------------- API (so GET)
  async get(path) {
    const r = await fetch(path, { method: "GET", credentials: "same-origin", headers: { Accept: "application/json" } });
    let body = null;
    try { body = await r.json(); } catch (_) { /* sem corpo */ }
    if (!r.ok) {
      const detail = body && (typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail || body));
      const err = new Error(detail || `HTTP ${r.status}`);
      err.status = r.status;
      throw err;
    }
    return body;
  },
  /** a unica escrita do navegador: o dono responde a proposta do seu agente (plano Agents). */
  async post(path, data) {
    const r = await fetch(path, { method: "POST", credentials: "same-origin",
      headers: { Accept: "application/json", "Content-Type": "application/json" }, body: JSON.stringify(data) });
    let body = null;
    try { body = await r.json(); } catch (_) { /* sem corpo */ }
    if (!r.ok) {
      const d = body && body.detail;
      const err = new Error((d && (d.message || (typeof d === "string" ? d : JSON.stringify(d)))) || `HTTP ${r.status}`);
      err.status = r.status;
      throw err;
    }
    return body;
  },

  // ---------------------------------------------------------------- DOM
  h(tag, attrs, ...children) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) {
      if (c === null || c === undefined || c === false) continue;
      el.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return el;
  },

  // ---------------------------------------------------------------- ids
  pad(n) { return String(n).padStart(4, "0"); },
  aid(n) { return `OL-${T.pad(n)}`; },
  did(n) { return `D-${T.pad(n)}`; },
  ref(kind, n) { return kind === "d" ? T.did(n) : T.aid(n); },
  /** caminho canonico do card: /ol/19 (acao) ou /d/7 (decisao). */
  url(kind, n) { return kind === "d" ? `/d/${n}` : `/ol/${n}`; },
  /** "OL-19" | "ol0019" | "D-7" | "19" -> {kind: "a"|"d"|null, n}; senao null. */
  parseRef(s) {
    const m = String(s || "").trim().match(/^(?:(ol|d)\s*-?\s*)?0*(\d{1,9})$/i);
    if (!m) return null;
    const p = (m[1] || "").toLowerCase();
    return { kind: p === "ol" ? "a" : p === "d" ? "d" : null, n: parseInt(m[2], 10) };
  },

  // ---------------------------------------------------------------- texto
  fold(s) {
    return String(s || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/\s+/g, " ").trim();
  },
  person(p) {
    if (!p) return "—";
    return p.name || p.email || "—";
  },
  /** primeiro nome, para frases ("Bruno deve isso a voce"). */
  first(p) {
    const full = T.person(p);
    if (full === "—" || !p.name) return full;
    return full.split(/\s+/)[0];
  },
  cap(s) { return s ? s[0].toUpperCase() + s.slice(1) : s; },
  short(s, max = 60) {
    s = String(s || "").trim();
    if (s.length <= max) return s;
    const cut = s.slice(0, max);
    return cut.slice(0, cut.lastIndexOf(" ") > max / 2 ? cut.lastIndexOf(" ") : max).trim() + "…";
  },
  personEmail(email) {
    return email ? String(email).split("@")[0] : "—";
  },
  isUrl(s) { return /^https?:\/\/\S+$/i.test(String(s || "").trim()); },
  /** texto com URLs viram links (so http/https). */
  linkify(s) {
    const out = [];
    const re = /https?:\/\/[^\s<>"')\]]+/gi;
    let last = 0, m;
    const str = String(s || "");
    while ((m = re.exec(str))) {
      if (m.index > last) out.push(str.slice(last, m.index));
      out.push(T.h("a", { href: m[0], target: "_blank", rel: "noopener noreferrer" }, m[0]));
      last = m.index + m[0].length;
    }
    if (last < str.length) out.push(str.slice(last));
    return out;
  },

  // ---------------------------------------------------------------- datas
  dateBR(iso) {
    if (!iso) return "—";
    const [y, m, d] = String(iso).slice(0, 10).split("-");
    return `${d}/${m}/${y}`;
  },
  dateTimeBR(iso) {
    if (!iso) return "—";
    const s = String(iso);
    const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : s + "Z");  // sem fuso = UTC
    if (isNaN(d)) return s;
    return d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
  },
  /** "21/09" (ano corrente) ou "21/09/2025"; aceita data (AAAA-MM-DD) ou data e hora (UTC sem fuso). */
  dm(iso) {
    if (!iso) return "—";
    const s = String(iso);
    let y, m, d;
    if (s.length <= 10) {
      [y, m, d] = s.slice(0, 10).split("-");
    } else {
      const dt = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : s + "Z");
      if (isNaN(dt)) return s;
      y = String(dt.getFullYear());
      m = String(dt.getMonth() + 1).padStart(2, "0");
      d = String(dt.getDate()).padStart(2, "0");
    }
    return y === String(new Date().getFullYear()) ? `${d}/${m}` : `${d}/${m}/${y}`;
  },
  /** hoje + n dias, AAAA-MM-DD (UTC). */
  plusDays(n) {
    return new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
  },
  daysSince(iso, asOf) {
    const a = new Date(String(iso).slice(0, 10) + "T00:00:00Z");
    const b = asOf ? new Date(String(asOf).slice(0, 10) + "T00:00:00Z") : new Date(new Date().toISOString().slice(0, 10) + "T00:00:00Z");
    return Math.round((b - a) / 86400000);
  },
  days(n) { return n === 1 ? "1 dia" : `${n} dias`; },
  age(n) { return n <= 0 ? "hoje" : `há ${T.days(n)}`; },

  // ---------------------------------------------------------------- rotulos
  STATUS: {
    open: "aberto", done: "feito", wontfix: "desistida", moved: "movido", duplicate: "duplicada", not_mine: "não reconhecida",
    decided: "decidida", dropped: "descartada",
  },
  // motivo do wontfix (LAB-238): aparece ao lado de "desistida"
  REASON: { desistencia: "desistência", expirada: "expirou sem movimento", perdeu_sentido: "perdeu o sentido" },
  /** "desistida (perdeu o sentido)"; os outros status, so o rotulo. wontfix antigo fica sem motivo. */
  statusOf(a) {
    const label = T.STATUS[a.status] || a.status;
    return a.status === "wontfix" && a.closed_reason ? `${label} (${T.REASON[a.closed_reason] || a.closed_reason})` : label;
  },
  SEV: { 1: "sev1", 2: "sev2", 3: "sev3" },
  // projetos (0.12.0)
  FAROL: { on_track: "dentro do prazo", at_risk: "em risco", blocked: "travado", done: "concluído" },
  FAROL_CLASS: { on_track: "done", at_risk: "warn", blocked: "late", done: "open" },
  // pending e due sao os dois "a fazer": a diferenca e so se o dono ja esta sendo lembrado
  CYCLE: { ok: "update em dia", pending: "update a fazer", due: "update a fazer", late: "update atrasado", off: "sem cadência" },
  CYCLE_CLASS: { ok: "done", pending: "", due: "warn", late: "late", off: "" },
  /** "qui 15/10" (data e hora em UTC vira o dia local). */
  wdm(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    return `${d.toLocaleDateString("pt-BR", { weekday: "short" }).replace(".", "")} ${T.dm(iso)}`;
  },
  FREQ: { weekly: "semanal", biweekly: "quinzenal", monthly: "mensal" },
  WEEKDAY: { seg: "segunda", ter: "terça", qua: "quarta", qui: "quinta", sex: "sexta", sab: "sábado", dom: "domingo" },
  PSTATUS: { active: "ativo", paused: "pausado", "not-started": "não iniciado", done: "concluído", archived: "arquivado" },
  projectUrl(slug) { return `/p/${encodeURIComponent(slug)}`; },
  /** etiqueta do projeto que leva para a pagina dele (fora de card: card ja e link). */
  projectTag(slug) { return slug ? T.h("a", { class: "tag", href: T.projectUrl(slug) }, slug) : null; },
  /** meta impactada da OL: a dela ou, herdada, a primaria do projeto */
  goalTag(a) {
    return a.goal ? T.h("span", { class: "tag goal", title: a.goal_inherited ? "Meta impactada, herdada da meta primária do projeto" : "Meta impactada" },
      `meta: ${a.goal}`) : null;
  },
  /** agente pessoal: a referencia e "<e-mail do dono>/<slug>". So aparece com o plano Agents
      (o servidor marca <body data-agents="on">); sem ele, a acao segue sem a etiqueta. */
  agentOf(a) { return document.body.dataset.agents === "on" && a.personal_agent ? a.personal_agent : null; },
  agentSlug(ref) { return ref ? ref.slice(ref.indexOf("/") + 1) : ""; },
  agentOwner(ref) { return ref ? ref.slice(0, ref.indexOf("/")) : ""; },
  /** etiqueta de OL pedida a um agente pessoal: quem faz e o agente, com o acesso do dono. */
  agentTag(ref) {
    return ref ? T.h("span", { class: "tag agent", title: `Pedido ao agente pessoal ${ref}. Roda com o acesso do dono (${T.agentOwner(ref)}), que aprova as gravações e responde pelo resultado.` },
      `agente: ${T.agentSlug(ref)}`) : null;
  },

  // ---------------------------------------------------------------- guardar preferencia (pode falhar)
  load(key) {
    try { return localStorage.getItem(key); } catch (_) { return null; }
  },
  save(key, value) {
    try { localStorage.setItem(key, value); } catch (_) { /* janela privada, bloqueado */ }
  },

  // ---------------------------------------------------------------- moldura
  async frame() {
    // rodape com versao e commit; nao bloqueia a pagina se falhar
    T.get("/health").then((h) => {
      const commit = (h.commit || h.commit_sha || "unknown").slice(0, 7);
      document.getElementById("foot").textContent = `Tracker {{empresa}} · v${h.version} · ${commit} · só leitura: mudanças são pelo Claude`;
    }).catch(() => {});
    const me = await T.get("/api/me");
    document.getElementById("who").textContent = T.person(me.person);
    document.getElementById("who").title = me.person.email;
    return me;
  },

  // ---------------------------------------------------------------- pedir ao Claude (copiar e local)
  async copy(text, btn) {
    try {
      await navigator.clipboard.writeText(text);
    } catch (_) {
      const ta = T.h("textarea", { class: "offscreen", readonly: true });
      ta.value = text;
      document.body.append(ta);
      ta.select();
      try { document.execCommand("copy"); } catch (__) { /* sem area de transferencia */ }
      ta.remove();
    }
    const old = btn.textContent;
    btn.textContent = "Copiado";
    setTimeout(() => { btn.textContent = old; }, 1500);
  },

  askBox(asks, note) {
    return T.h("section", { class: "box ask" },
      T.h("h2", {}, "Para mudar, peça ao Claude"),
      T.h("p", { class: "ask-note" }, note || "Esta tela só mostra. Criar, cobrar, fechar, editar e decidir é pelo Claude, que segue o protocolo do InHouseOS. Copie e complete:"),
      T.h("ul", { class: "asks" }, asks.map((text) => {
        const btn = T.h("button", { type: "button" }, "Copiar");
        btn.addEventListener("click", () => T.copy(text, btn));
        return T.h("li", {}, T.h("code", {}, text), btn);
      })));
  },

  errorText(err) {
    return err && err.status === 404 ? "Não encontrado ou sem acesso." : `Erro: ${err && err.message ? err.message : err}`;
  },

  showError(where, err) {
    const msg = T.errorText(err);
    where.replaceChildren(T.h("p", { class: "error", role: "alert" }, msg));
  },
};
