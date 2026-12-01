/* Brain: a árvore de pastas rola até a página aberta. Só isso; a tela funciona sem script. */
(function () {
  var col = document.querySelector(".tree-col");
  var here = col && col.querySelector('[aria-current="page"], summary.here');
  if (!here || col.scrollHeight <= col.clientHeight) return;
  var top = here.getBoundingClientRect().top - col.getBoundingClientRect().top + col.scrollTop;
  col.scrollTop = Math.max(0, top - col.clientHeight / 3);
})();
