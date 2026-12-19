/* Tutorial guiado: ilumina cada parte de la pantalla y explica para qué sirve.
   Los pasos se leen de #tour-pasos (ver base.html). Sin dependencias. */
(function () {
  "use strict";

  function leerPasos() {
    var cont = document.getElementById("tour-pasos");
    if (!cont) return [];
    return Array.prototype.map.call(cont.querySelectorAll("[data-titulo]"), function (p) {
      return { objetivo: p.getAttribute("data-objetivo"), titulo: p.getAttribute("data-titulo"), html: p.innerHTML };
    }).filter(function (paso) {
      if (!paso.objetivo) return true;
      var el = document.querySelector(paso.objetivo);
      return el && el.getClientRects().length > 0;
    });
  }

  var estado = null;

  function crear(tag, clase) {
    var el = document.createElement(tag);
    if (clase) el.className = clase;
    return el;
  }

  function iniciar() {
    var pasos = leerPasos();
    if (!pasos.length) {
      window.location.href = window.FARMACIA.urlAyuda;
      return;
    }
    cerrar();
    var velo = crear("div", "tour-velo");
    var foco = crear("div", "tour-foco");
    var globo = crear("div", "tour-globo");
    globo.setAttribute("role", "dialog");
    globo.setAttribute("aria-modal", "true");
    globo.setAttribute("aria-labelledby", "tour-titulo");
    document.body.append(velo, foco, globo);
    velo.addEventListener("click", cerrar);
    estado = { pasos: pasos, i: 0, velo: velo, foco: foco, globo: globo, anterior: document.activeElement };
    document.addEventListener("keydown", teclas);
    window.addEventListener("resize", ubicar);
    window.addEventListener("scroll", ubicar, true);
    mostrar(0);
  }

  function mostrar(i) {
    var e = estado;
    e.i = i;
    var paso = e.pasos[i];
    var ultimo = i === e.pasos.length - 1;
    e.globo.innerHTML =
      '<h3 id="tour-titulo"></h3><p></p>' +
      '<div class="tour-pie"><span class="paso">' + (i + 1) + " de " + e.pasos.length + "</span>" +
      (i > 0 ? '<button type="button" class="btn btn-chico" data-t="atras">Atrás</button>' : "") +
      '<button type="button" class="btn btn-chico btn-primario" data-t="sig">' + (ultimo ? "Terminar" : "Siguiente") + "</button>" +
      '<button type="button" class="btn btn-chico btn-texto" data-t="cerrar" aria-label="Cerrar tutorial">Salir</button></div>' +
      (ultimo ? '<p class="chico tenue" style="margin:.8rem 0 0">¿Querés más detalle? <a href="' + window.FARMACIA.urlAyuda + '">Abrí la guía completa</a>.</p>' : "");
    e.globo.querySelector("h3").textContent = paso.titulo;
    e.globo.querySelector("p").innerHTML = paso.html;
    e.globo.querySelector('[data-t="sig"]').addEventListener("click", function () { ultimo ? terminar() : mostrar(i + 1); });
    var atras = e.globo.querySelector('[data-t="atras"]');
    if (atras) atras.addEventListener("click", function () { mostrar(i - 1); });
    e.globo.querySelector('[data-t="cerrar"]').addEventListener("click", cerrar);

    var el = paso.objetivo ? document.querySelector(paso.objetivo) : null;
    if (el) {
      var r = el.getBoundingClientRect();
      if (r.top < 70 || r.bottom > window.innerHeight - 20) {
        el.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
      }
    }
    ubicar();
    setTimeout(ubicar, 350);
    e.globo.querySelector('[data-t="sig"]').focus();
  }

  function ubicar() {
    if (!estado) return;
    var e = estado, paso = e.pasos[e.i];
    var el = paso.objetivo ? document.querySelector(paso.objetivo) : null;
    var g = e.globo, margen = 12, ancho = g.offsetWidth, alto = g.offsetHeight;
    if (!el) {
      e.foco.style.cssText = "top:50%;left:50%;width:0;height:0";
      g.style.left = Math.max(margen, (window.innerWidth - ancho) / 2) + "px";
      g.style.top = Math.max(margen, (window.innerHeight - alto) / 2) + "px";
      return;
    }
    var r = el.getBoundingClientRect(), pad = 6;
    e.foco.style.cssText = "top:" + (r.top - pad) + "px;left:" + (r.left - pad) + "px;width:" +
      (r.width + pad * 2) + "px;height:" + (r.height + pad * 2) + "px";
    // Globo: debajo si entra; si no, arriba; si no, al costado.
    var top, left;
    if (r.bottom + pad + alto + margen < window.innerHeight) top = r.bottom + pad + 10;
    else if (r.top - pad - alto - margen > 0) top = r.top - pad - alto - 10;
    else top = Math.max(margen, Math.min(window.innerHeight - alto - margen, r.top));
    left = Math.min(Math.max(margen, r.left), window.innerWidth - ancho - margen);
    if (top === r.top && r.right + ancho + 20 < window.innerWidth) left = r.right + 16;
    g.style.top = top + "px";
    g.style.left = left + "px";
  }

  function teclas(ev) {
    if (!estado) return;
    if (ev.key === "Escape") cerrar();
    else if (ev.key === "ArrowRight") estado.i < estado.pasos.length - 1 ? mostrar(estado.i + 1) : terminar();
    else if (ev.key === "ArrowLeft" && estado.i > 0) mostrar(estado.i - 1);
  }

  function marcarVisto() {
    fetch(window.FARMACIA.urlVisto, { method: "POST", headers: { "X-CSRFToken": window.FARMACIA.csrf } }).catch(function () {});
  }

  function terminar() { marcarVisto(); cerrar(); }

  function cerrar() {
    if (!estado) return;
    estado.velo.remove(); estado.foco.remove(); estado.globo.remove();
    document.removeEventListener("keydown", teclas);
    window.removeEventListener("resize", ubicar);
    window.removeEventListener("scroll", ubicar, true);
    if (estado.anterior && estado.anterior.focus) estado.anterior.focus();
    estado = null;
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-tour-iniciar]").forEach(function (b) { b.addEventListener("click", iniciar); });

    var dlg = document.getElementById("bienvenida");
    if (dlg && dlg.showModal) {
      dlg.showModal();
      dlg.addEventListener("click", function (ev) {
        var accion = ev.target.getAttribute("data-bienvenida");
        if (!accion) return;
        dlg.close();
        marcarVisto();  // la bienvenida se muestra una sola vez
        if (accion === "tour") iniciar();
      });
      dlg.addEventListener("cancel", marcarVisto);
    }
  });

  window.Tutorial = { iniciar: iniciar };
})();
