"""Gestión: insumos, destinos y usuarios."""
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .. import permisos as P
from .. import servicios
from ..forms import DestinoForm, InsumoForm, UsuarioForm
from ..models import Destino, Insumo
from .comun import filtro_texto, paginar

Usuario = get_user_model()


# --- Insumos -----------------------------------------------------------------

@P.requiere_permiso(P.INSUMOS_GESTIONAR)
def insumos(request):
    form = InsumoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            insumo = servicios.guardar_insumo(form.cleaned_data["nombre"], form.cleaned_data["codigo"])
        except servicios.StockError as e:
            form.add_error(None, str(e))
        else:
            messages.success(request, f"Insumo {insumo.nombre} creado con código {insumo.codigo}.")
            return redirect("insumos")
    qs = filtro_texto(Insumo.objects.con_stock(), request.GET.get("q"), "nombre", "codigo")
    if request.GET.get("inactivos") != "1":
        qs = qs.filter(activo=True)
    pagina, params = paginar(request, qs.order_by("-activo", "nombre"), 100)
    return render(request, "stock/insumos.html", {"form": form, "pagina": pagina, "params": params})


@P.requiere_permiso(P.INSUMOS_GESTIONAR)
def insumo_editar(request, pk):
    insumo = get_object_or_404(Insumo.objects.con_stock(), pk=pk)
    form = InsumoForm(request.POST or None, initial={"nombre": insumo.nombre, "codigo": insumo.codigo})
    if request.method == "POST" and form.is_valid():
        try:
            servicios.guardar_insumo(form.cleaned_data["nombre"], form.cleaned_data["codigo"], insumo)
        except servicios.StockError as e:
            form.add_error(None, str(e))
        else:
            messages.success(request, "Insumo actualizado. Todo su historial se conserva.")
            return redirect("insumos")
    return render(request, "stock/insumo_form.html", {"form": form, "insumo": insumo})


@require_POST
@P.requiere_permiso(P.INSUMOS_GESTIONAR)
def insumo_activar(request, pk):
    insumo = get_object_or_404(Insumo.objects.con_stock(), pk=pk)
    if insumo.activo and insumo.stock > 0:
        messages.error(request, f"{insumo} tiene {insumo.stock} u. en stock: sacalas antes de desactivarlo.")
    else:
        insumo.activo = not insumo.activo
        insumo.save()
        messages.success(request, f"{insumo} {'reactivado' if insumo.activo else 'desactivado'}.")
    return redirect("insumos")


# --- Destinos ----------------------------------------------------------------

@P.requiere_permiso(P.INSUMOS_GESTIONAR)
def destinos(request):
    form = DestinoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            destino = servicios.guardar_destino(form.cleaned_data["nombre"])
        except servicios.StockError as e:
            form.add_error("nombre", str(e))
        else:
            messages.success(request, f"Destino «{destino}» agregado.")
            return redirect("destinos")
    return render(request, "stock/destinos.html", {"form": form, "destinos": Destino.objects.all()})


@require_POST
@P.requiere_permiso(P.INSUMOS_GESTIONAR)
def destino_editar(request, pk):
    destino = get_object_or_404(Destino, pk=pk)
    accion = request.POST.get("accion")
    try:
        if accion == "renombrar":
            servicios.guardar_destino(request.POST.get("nombre"), destino)
            messages.success(request, "Destino renombrado.")
        elif accion == "activar":
            destino.activo = not destino.activo
            destino.save()
            messages.success(request, f"Destino «{destino}» {'activado' if destino.activo else 'desactivado'}.")
    except servicios.StockError as e:
        messages.error(request, str(e))
    return redirect("destinos")


# --- Usuarios ----------------------------------------------------------------

@P.requiere_permiso(P.USUARIOS_GESTIONAR)
def usuarios(request):
    lista = Usuario.objects.select_related("perfil").order_by("-is_active", "first_name", "username")
    for u in lista:
        u.lista_permisos = [P.PERMISOS[p][0] for p in P.PERMISOS if p in P.permisos_de(u)] if u.is_active else []
        u.nombre_rol = "Superusuario" if u.is_superuser else dict(P.ROLES_CHOICES).get(u.perfil.rol, "")
    return render(request, "stock/usuarios.html", {"usuarios": lista, "total_permisos": len(P.PERMISOS)})


def _form_usuario(request, usuario=None):
    form = UsuarioForm(request.POST or None, instance=usuario, editor=request.user)
    if request.method == "POST" and form.is_valid():
        guardado = form.save()
        messages.success(request, f"Usuario {guardado.username} guardado.")
        return redirect("usuarios")
    roles_js = {k: v[1] for k, v in P.ROLES.items()}
    return render(request, "stock/usuario_form.html", {
        "form": form, "usuario_editado": usuario, "roles_js": roles_js,
        "descripciones": {k: v[1] for k, v in P.PERMISOS.items()},
    })


@P.requiere_permiso(P.USUARIOS_GESTIONAR)
def usuario_nuevo(request):
    return _form_usuario(request)


@P.requiere_permiso(P.USUARIOS_GESTIONAR)
def usuario_editar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    # Un superusuario tiene acceso total (incluida la administración avanzada):
    # solo otro superusuario puede cambiar su contraseña o permisos.
    if usuario.is_superuser and not request.user.is_superuser:
        messages.error(request, "Solo un superusuario puede editar a otro superusuario.")
        return redirect("usuarios")
    return _form_usuario(request, usuario)
