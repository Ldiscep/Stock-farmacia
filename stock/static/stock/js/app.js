/* Comportamientos de la interfaz. Sin dependencias externas. */
(function () {
  "use strict";

  function $(sel, raiz) { return (raiz || document).querySelector(sel); }
  function $$(sel, raiz) { return Array.prototype.slice.call((raiz || document).querySelectorAll(sel)); }
  function normalizar(t) { return (t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }

  /* ---------- Menú en pantallas chicas y avisos ---------- */
  function menuMovil() {
    var app = $("#app");
    $$("[data-menu-movil]").forEach(function (b) {
      b.addEventListener("click", function (ev) { ev.stopPropagation(); app.classList.toggle("menu-abierto"); });
    });
    document.addEventListener("click", function (ev) {
      if (app.classList.contains("menu-abierto") && !ev.target.closest(".lateral")) app.classList.remove("menu-abierto");
    });
    $$("[data-cerrar-mensaje]").forEach(function (b) {
      b.addEventListener("click", function () { b.closest(".mensaje").remove(); });
    });
  }

  /* ---------- Confirmaciones ---------- */
  function confirmaciones() {
    $$("form[data-confirmar]").forEach(function (f) {
      f.addEventListener("submit", function (ev) {
        if (!window.confirm(f.getAttribute("data-confirmar"))) ev.preventDefault();
      });
    });
  }

  /* ---------- Selector con búsqueda (reemplaza visualmente al <select>) ---------- */
  var contadorBuscadores = 0;

  function buscadorSelect(select) {
    if (select.dataset.mejorado) return;
    select.dataset.mejorado = "1";
    var id = "bl-" + (++contadorBuscadores);
    var envoltura = document.createElement("div");
    envoltura.className = "buscador-select";
    var input = document.createElement("input");
    input.type = "text";
    input.autocomplete = "off";
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-controls", id);
    input.placeholder = (select.options[0] && !select.options[0].value) ? select.options[0].text : "Buscar…";
    if (select.id) { input.id = select.id + "_buscar"; var lbl = $('label[for="' + select.id + '"]'); if (lbl) lbl.htmlFor = input.id; }
    input.disabled = select.disabled;
    var lista = document.createElement("ul");
    lista.className = "buscador-lista";
    lista.id = id;
    lista.setAttribute("role", "listbox");
    lista.hidden = true;
    select.parentNode.insertBefore(envoltura, select);
    envoltura.append(input, lista, select);
    select.hidden = true;
    select.tabIndex = -1;

    var opciones = [], activo = -1;

    function textoDe(opt) { return opt.value ? opt.text : ""; }
    function sincronizar() { input.value = textoDe(select.options[select.selectedIndex] || {}); }

    function filtrar() {
      var q = normalizar(input.value).trim();
      var palabras = q.split(/\s+/).filter(Boolean);
      opciones = Array.prototype.filter.call(select.options, function (o) {
        if (!o.value) return false;
        var t = normalizar(o.text);
        return palabras.every(function (p) { return t.indexOf(p) !== -1; });
      }).slice(0, 80);
      lista.innerHTML = "";
      if (!opciones.length) {
        var li = document.createElement("li");
        li.className = "sin-resultados";
        li.textContent = "Sin resultados para «" + input.value + "»";
        lista.append(li);
      }
      opciones.forEach(function (o, i) {
        var li = document.createElement("li");
        li.setAttribute("role", "option");
        li.id = id + "-" + i;
        var partes = o.text.split(" · ");
        li.textContent = partes[0];
        if (partes[1]) { var s = document.createElement("small"); s.textContent = partes[1]; li.append(s); }
        li.addEventListener("mousedown", function (ev) { ev.preventDefault(); elegir(i); });
        lista.append(li);
      });
      marcar(opciones.length ? 0 : -1);
    }

    function marcar(i) {
      activo = i;
      $$("li", lista).forEach(function (li, j) { li.setAttribute("aria-selected", j === i ? "true" : "false"); });
      if (i >= 0) { var li = lista.children[i]; input.setAttribute("aria-activedescendant", li.id); li.scrollIntoView({ block: "nearest" }); }
    }

    function abrir() { filtrar(); lista.hidden = false; input.setAttribute("aria-expanded", "true"); }
    function cerrarLista() { lista.hidden = true; input.setAttribute("aria-expanded", "false"); }

    function elegir(i) {
      var o = opciones[i];
      if (!o) return;
      select.value = o.value;
      select.dispatchEvent(new Event("change", { bubbles: true }));
      sincronizar();
      cerrarLista();
    }

    input.addEventListener("focus", function () { input.select(); abrir(); });
    input.addEventListener("input", abrir);
    input.addEventListener("blur", function () { cerrarLista(); sincronizar(); });
    input.addEventListener("keydown", function (ev) {
      if (ev.key === "ArrowDown") { ev.preventDefault(); if (lista.hidden) abrir(); else marcar(Math.min(activo + 1, opciones.length - 1)); }
      else if (ev.key === "ArrowUp") { ev.preventDefault(); marcar(Math.max(activo - 1, 0)); }
      else if (ev.key === "Enter") { if (!lista.hidden) { ev.preventDefault(); elegir(activo); } }
      else if (ev.key === "Escape") { cerrarLista(); sincronizar(); }
    });
    select.addEventListener("change", sincronizar);
    sincronizar();
  }

  /* ---------- Egreso: lotes disponibles del producto elegido ---------- */
  function lotesDeEgreso() {
    var select = $("select[data-lotes-destino]");
    if (!select) return;
    var lote = document.getElementById(select.getAttribute("data-lotes-destino"));
    var info = $("#info-stock");
    var cantidad = $("#id_cantidad");
    var elegido = lote.value;

    function cargar() {
      if (!select.value) { lote.innerHTML = '<option value="">Elegí primero el producto</option>'; if (info) info.textContent = ""; return; }
      fetch("/api/insumos/" + select.value + "/lotes/", { credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          lote.innerHTML = "";
          var auto = new Option(d.lotes.length ? "Automático (primero el que vence antes)" : "Sin stock disponible", "");
          lote.append(auto);
          d.lotes.forEach(function (l) {
            var o = new Option(l.texto + (l.vencido ? " (VENCIDO, recuperado)" : ""), l.id);
            o.dataset.cantidad = l.cantidad;
            lote.append(o);
          });
          if (elegido && $('option[value="' + elegido + '"]', lote)) lote.value = elegido;
          elegido = "";
          if (info) {
            info.textContent = d.stock ? "Stock disponible: " + d.stock + " u." : "Este producto no tiene stock.";
            info.dataset.stock = d.stock;
          }
          if (cantidad) cantidad.max = lote.selectedOptions[0] && lote.selectedOptions[0].dataset.cantidad || d.stock || "";
        });
    }
    select.addEventListener("change", cargar);
    lote.addEventListener("change", function () {
      var o = lote.selectedOptions[0];
      if (cantidad) cantidad.max = (o && o.dataset.cantidad) || (info && info.dataset.stock) || "";
    });
    cargar();
  }

  /* ---------- Ingreso: resumen en vivo de lo que entra al stock ---------- */
  function resumenIngreso() {
    var caja = $("#resumen-ingreso");
    if (!caja) return;
    var recibida = $("#id_cantidad_recibida"), rota = $("#id_cantidad_no_conforme");
    function n(el) { var v = parseInt(el && el.value, 10); return isNaN(v) ? 0 : v; }
    function actualizar() {
      var anmat = $('input[name="consulta_anmat"]:checked');
      var devolucion = anmat && anmat.value === "devolucion";
      var r = n(recibida), x = Math.min(n(rota), r);
      $("[data-r=recibida]", caja).textContent = r;
      $("[data-r=rota]", caja).textContent = x;
      $("[data-r=entra]", caja).textContent = devolucion ? 0 : r - x;
      $("[data-r=entra-label]", caja).textContent = devolucion ? "Entra al stock (devolución)" : "Entra al stock";
      caja.classList.toggle("devolucion", !!devolucion);
    }
    [recibida, rota].forEach(function (el) { if (el) el.addEventListener("input", actualizar); });
    $$('input[name="consulta_anmat"]').forEach(function (el) { el.addEventListener("change", actualizar); });
    actualizar();
  }

  /* ---------- Nota de pedido: agregar / quitar productos ---------- */
  function itemsPedido() {
    var cont = $("#items-pedido");
    if (!cont) return;
    var molde = $("#molde-item");
    var total = $("#id_items-TOTAL_FORMS");

    function renumerar() {
      var filas = $$(".item-fila", cont);
      filas.forEach(function (fila, i) {
        $$("[name], [id], label[for]", fila).forEach(function (el) {
          ["name", "id", "for"].forEach(function (attr) {
            var v = el.getAttribute(attr);
            if (v) el.setAttribute(attr, v.replace(/items-(\d+|__prefix__)-/, "items-" + i + "-"));
          });
        });
      });
      total.value = filas.length;
      filas.forEach(function (f) { $("[data-quitar]", f).disabled = filas.length === 1; });
    }

    function agregar() {
      var nuevo = molde.content.firstElementChild.cloneNode(true);
      cont.append(nuevo);
      renumerar();
      $$("select[data-buscador]", nuevo).forEach(buscadorSelect);
      var input = $(".buscador-select input", nuevo);
      if (input) input.focus();
    }

    cont.addEventListener("click", function (ev) {
      var b = ev.target.closest("[data-quitar]");
      if (!b) return;
      b.closest(".item-fila").remove();
      renumerar();
    });
    $("#agregar-item").addEventListener("click", agregar);
    renumerar();
  }

  /* ---------- Usuario: el rol tilda sus permisos ---------- */
  function rolesUsuario() {
    var datos = $("#roles-permisos");
    var rol = $("#id_rol");
    if (!datos || !rol) return;
    var roles = JSON.parse(datos.textContent);
    var checks = $$('input[name="permisos"]');
    var cambiandoRol = false;
    rol.addEventListener("change", function () {
      if (!roles[rol.value]) return;
      cambiandoRol = true;
      checks.forEach(function (c) { c.checked = roles[rol.value].indexOf(c.value) !== -1; });
      cambiandoRol = false;
    });
    checks.forEach(function (c) {
      c.addEventListener("change", function () {
        if (cambiandoRol) return;
        var marcados = checks.filter(function (x) { return x.checked; }).map(function (x) { return x.value; }).sort().join();
        var coincide = Object.keys(roles).filter(function (k) { return roles[k].slice().sort().join() === marcados; })[0];
        rol.value = coincide || "personalizado";
      });
    });
  }

  /* ---------- Regla de vencimientos: globo con detalle ---------- */
  function reglaVencimientos() {
    var tip = null;
    $$(".regla-lote").forEach(function (m) {
      function mostrar() {
        tip = tip || document.body.appendChild(Object.assign(document.createElement("div"), { className: "regla-tip" }));
        tip.textContent = m.getAttribute("data-detalle");
        var r = m.getBoundingClientRect();
        tip.style.left = Math.min(r.left, window.innerWidth - 300) + "px";
        tip.style.top = (r.top - tip.offsetHeight - 8) + "px";
        tip.hidden = false;
      }
      function ocultar() { if (tip) tip.hidden = true; }
      m.addEventListener("mouseenter", mostrar);
      m.addEventListener("focus", mostrar);
      m.addEventListener("mouseleave", ocultar);
      m.addEventListener("blur", ocultar);
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    menuMovil();
    confirmaciones();
    $$("select[data-buscador]").forEach(function (s) { if (!s.closest("template")) buscadorSelect(s); });
    lotesDeEgreso();
    resumenIngreso();
    itemsPedido();
    rolesUsuario();
    reglaVencimientos();
  });
})();
