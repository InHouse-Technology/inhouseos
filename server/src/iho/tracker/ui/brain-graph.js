/* Brain: o grafo de links entre as páginas. Layout de forças (Fruchterman-Reingold) sem biblioteca,
   desenhado em SVG. Os dados vêm do servidor em <script type="application/json" id="graph-data">. */
(function () {
  "use strict";
  var holder = document.getElementById("graph-data");
  var svg = document.getElementById("graph");
  if (!holder || !svg) return;
  var data = JSON.parse(holder.textContent);
  var nodes = data.nodes, edges = data.edges, n = nodes.length;
  if (n < 2) return;
  var NS = "http://www.w3.org/2000/svg";

  function el(name, attrs) {
    var e = document.createElementNS(NS, name);
    for (var key in attrs) e.setAttribute(key, attrs[key]);
    return e;
  }

  // ------------------------------------------------------------ layout
  var rect = svg.getBoundingClientRect();
  var W = Math.max(rect.width, 320), H = Math.max(rect.height, 320);
  var k = Math.min(140, Math.max(28, Math.sqrt((W * H) / n) * 0.85)); // distância ideal entre vizinhos
  var adj = nodes.map(function () { return []; });
  edges.forEach(function (e) { adj[e[0]].push(e[1]); adj[e[1]].push(e[0]); });

  // começo determinístico: espiral pelo ângulo de ouro, o foco no centro
  nodes.forEach(function (d, i) {
    var r = d.focus ? 0 : k * 0.6 * Math.sqrt(i + 0.5), a = i * 2.399963;
    d.x = r * Math.cos(a);
    d.y = r * Math.sin(a);
  });
  var ticks = n > 300 ? 180 : 300, temp = k * 3, dx = new Float64Array(n), dy = new Float64Array(n);
  var reach = (5 * k) * (5 * k); // repulsão só até 5k: partes soltas do grafo não se afastam para sempre
  for (var t = 0; t < ticks; t++) {
    dx.fill(0); dy.fill(0);
    for (var i = 0; i < n; i++) {
      var a = nodes[i];
      for (var j = i + 1; j < n; j++) {
        var b = nodes[j], ex = a.x - b.x, ey = a.y - b.y, d2 = ex * ex + ey * ey + 0.01;
        if (d2 > reach) continue;
        var f = (k * k) / d2;
        dx[i] += ex * f; dy[i] += ey * f; dx[j] -= ex * f; dy[j] -= ey * f;
      }
    }
    for (var m = 0; m < edges.length; m++) {
      var s = edges[m][0], u = edges[m][1], p = nodes[s], q = nodes[u];
      var fx = p.x - q.x, fy = p.y - q.y, dist = Math.sqrt(fx * fx + fy * fy) + 0.01, g = dist / k;
      dx[s] -= fx * g; dy[s] -= fy * g; dx[u] += fx * g; dy[u] += fy * g;
    }
    for (var v = 0; v < n; v++) {
      var node = nodes[v];
      if (node.focus) continue;
      dx[v] -= node.x * 0.04; dy[v] -= node.y * 0.04; // gravidade: componentes soltos não fogem
      var len = Math.sqrt(dx[v] * dx[v] + dy[v] * dy[v]);
      if (len > 0) {
        var step = Math.min(len, temp) / len;
        node.x += dx[v] * step;
        node.y += dy[v] * step;
      }
    }
    temp = Math.max(k * 0.02, temp * 0.975);
  }

  // nós não se sobrepõem: alguns passes empurrando pares próximos demais (o foco fica parado)
  var radius = nodes.map(function (d) { return d.focus ? 9 : 4 + Math.min(7, Math.sqrt(d.deg) * 1.5); });
  for (var pass = 0; pass < 40; pass++) {
    var moved = false;
    for (var i2 = 0; i2 < n; i2++) {
      for (var j2 = i2 + 1; j2 < n; j2++) {
        var p2 = nodes[i2], q2 = nodes[j2], ox = q2.x - p2.x, oy = q2.y - p2.y;
        var need = radius[i2] + radius[j2] + (p2.focus || q2.focus ? 34 : 8), have = Math.sqrt(ox * ox + oy * oy);
        if (have >= need) continue;
        if (have < 0.01) { ox = 1; oy = 0; have = 1; }
        var push = (need - have) / have;
        if (p2.focus) { q2.x += ox * push; q2.y += oy * push; }
        else if (q2.focus) { p2.x -= ox * push; p2.y -= oy * push; }
        else { p2.x -= ox * push / 2; p2.y -= oy * push / 2; q2.x += ox * push / 2; q2.y += oy * push / 2; }
        moved = true;
      }
    }
    if (!moved) break;
  }

  // ------------------------------------------------------------ drawing
  var labeled = {};
  if (n <= 40) nodes.forEach(function (d, i) { labeled[i] = true; });
  else {
    nodes.map(function (d, i) { return i; })
      .sort(function (x, y) { return nodes[y].deg - nodes[x].deg; })
      .slice(0, 12).forEach(function (i) { labeled[i] = true; });
    nodes.forEach(function (d, i) { if (d.focus) adj[i].concat([i]).forEach(function (j) { labeled[j] = true; }); });
  }
  var view = el("g", {});
  svg.appendChild(view);
  var lines = edges.map(function (e) {
    var line = el("line", { "class": "edge", x1: nodes[e[0]].x, y1: nodes[e[0]].y, x2: nodes[e[1]].x, y2: nodes[e[1]].y });
    view.appendChild(line);
    return line;
  });
  var incident = nodes.map(function () { return []; });
  edges.forEach(function (e, m) { incident[e[0]].push(m); incident[e[1]].push(m); });
  var groups = nodes.map(function (d, i) {
    var r = radius[i];
    var link = el("a", { href: d.url, "class": "node c" + d.c + (d.focus ? " focus" : "") + (labeled[i] ? " label" : "") });
    var g = el("g", { transform: "translate(" + d.x.toFixed(1) + "," + d.y.toFixed(1) + ")" });
    var title = el("title", {});
    title.textContent = d.title + "\n" + d.id;
    var text = d.focus  // o nome do foco vai embaixo dele, para não bater nos vizinhos
      ? el("text", { x: 0, y: r + 4, "dominant-baseline": "hanging", "text-anchor": "middle" })
      : el("text", { x: r + 4, y: 0, "dominant-baseline": "central" });
    text.textContent = d.title.length > 48 ? d.title.slice(0, 46) + "…" : d.title;
    g.appendChild(el("circle", { r: r }));
    g.appendChild(text);
    g.appendChild(title);
    link.appendChild(g);
    view.appendChild(link);
    link.addEventListener("mouseenter", function () { highlight(i); });
    link.addEventListener("focus", function () { highlight(i); });
    link.addEventListener("mouseleave", clear);
    link.addEventListener("blur", clear);
    return link;
  });

  function highlight(i) {
    svg.classList.add("hovering");
    svg.classList.toggle("many", adj[i].length > 30); // muitos vizinhos: só o nome da página sob o mouse
    groups[i].classList.add("hi", "self");
    adj[i].forEach(function (j) { groups[j].classList.add("hi"); });
    incident[i].forEach(function (m) { lines[m].classList.add("hi"); });
  }
  function clear() {
    svg.classList.remove("hovering");
    svg.classList.remove("many");
    svg.querySelectorAll(".hi").forEach(function (e) { e.classList.remove("hi", "self"); });
  }

  // ------------------------------------------------------------ zoom and pan (viewBox)
  var vb = { x: 0, y: 0, w: W, h: H };
  function apply() {
    svg.setAttribute("viewBox", [vb.x, vb.y, vb.w, vb.h].map(function (x) { return x.toFixed(1); }).join(" "));
    // o texto fica do mesmo tamanho na tela, com qualquer zoom
    svg.style.setProperty("--fs", (11 * vb.w / W).toFixed(2) + "px");
    svg.style.setProperty("--halo", (3 * vb.w / W).toFixed(2) + "px");
    // com até 40 páginas à vista, todos os nomes aparecem
    var visible = 0;
    for (var c = 0; c < n; c++) {
      var d = nodes[c];
      if (d.x >= vb.x && d.x <= vb.x + vb.w && d.y >= vb.y && d.y <= vb.y + vb.h) visible++;
    }
    svg.classList.toggle("near", visible <= 40);
  }
  function fit() {
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    nodes.forEach(function (d) { x0 = Math.min(x0, d.x); y0 = Math.min(y0, d.y); x1 = Math.max(x1, d.x); y1 = Math.max(y1, d.y); });
    var pad = 30, w = x1 - x0 + 2 * pad + 120, h = y1 - y0 + 2 * pad; // 120: room for the labels on the right
    var scale = Math.max(w / W, h / H, 0.6);                             // never zoom in past 1/0.6 to fit
    vb.w = W * scale; vb.h = H * scale;
    vb.x = (x0 + x1 + 120) / 2 - vb.w / 2; vb.y = (y0 + y1) / 2 - vb.h / 2;
    apply();
  }
  function zoom(factor, cx, cy) {
    if (cx === undefined) { cx = vb.x + vb.w / 2; cy = vb.y + vb.h / 2; }
    vb.x = cx - (cx - vb.x) * factor; vb.y = cy - (cy - vb.y) * factor;
    vb.w *= factor; vb.h *= factor;
    apply();
  }
  function toSvg(evt) {
    var r = svg.getBoundingClientRect();
    return { x: vb.x + (evt.clientX - r.left) * vb.w / r.width, y: vb.y + (evt.clientY - r.top) * vb.h / r.height };
  }
  svg.setAttribute("preserveAspectRatio", "none");
  fit();
  svg.addEventListener("wheel", function (evt) {
    evt.preventDefault();
    var p = toSvg(evt);
    zoom(evt.deltaY > 0 ? 1.12 : 1 / 1.12, p.x, p.y);
  }, { passive: false });
  var drag = null;
  svg.addEventListener("pointerdown", function (evt) {
    if (evt.target.closest && evt.target.closest("a")) return;
    drag = { x: evt.clientX, y: evt.clientY, vx: vb.x, vy: vb.y };
    svg.setPointerCapture(evt.pointerId);
    svg.classList.add("dragging");
  });
  svg.addEventListener("pointermove", function (evt) {
    if (!drag) return;
    var r = svg.getBoundingClientRect();
    vb.x = drag.vx - (evt.clientX - drag.x) * vb.w / r.width;
    vb.y = drag.vy - (evt.clientY - drag.y) * vb.h / r.height;
    apply();
  });
  function stop() { drag = null; svg.classList.remove("dragging"); }
  svg.addEventListener("pointerup", stop);
  svg.addEventListener("pointercancel", stop);
  document.querySelectorAll("[data-zoom]").forEach(function (button) {
    button.addEventListener("click", function () {
      var what = button.getAttribute("data-zoom");
      if (what === "fit") fit(); else zoom(what === "in" ? 1 / 1.3 : 1.3);
    });
  });
  window.addEventListener("resize", function () {
    var r = svg.getBoundingClientRect();
    if (r.width && r.height) { W = r.width; H = r.height; fit(); }
  });
})();
