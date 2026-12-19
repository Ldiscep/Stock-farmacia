from datetime import datetime

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password

from . import permisos as P
from .models import Destino, Ingreso, Insumo, Lote

Usuario = get_user_model()


class FechaInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%d", **kwargs)


def _insumos_activos():
    return Insumo.objects.filter(activo=True).order_by("nombre")


class InsumoChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.nombre} · {obj.codigo}"


class IngresoForm(forms.Form):
    insumo = InsumoChoiceField(queryset=_insumos_activos(), empty_label="Elegí un producto…",
                               widget=forms.Select(attrs={"data-buscador": ""}))
    marca = forms.CharField(max_length=80, widget=forms.TextInput(attrs={"list": "marcas-conocidas", "autocomplete": "off"}))
    numero_lote = forms.CharField(label="N° de lote", max_length=60)
    fecha_vencimiento = forms.DateField(label="Fecha de vencimiento", widget=FechaInput())
    cantidad_recibida = forms.IntegerField(label="Cantidad recibida", min_value=1)
    cantidad_no_conforme = forms.IntegerField(
        label="No conforme (rotura)", min_value=0, initial=0, required=False,
        help_text="Unidades que llegaron rotas o dañadas. No entran al stock.")
    consulta_anmat = forms.ChoiceField(
        label="Consulta ANMAT (pedido de retiro)", choices=Ingreso.ANMAT_OPCIONES,
        widget=forms.RadioSelect,
        help_text="¿Se consultó en ANMAT si el lote tiene pedido de retiro? Si lo tiene, elegí Devolución.")
    observaciones = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["insumo"].queryset = _insumos_activos()

    def clean(self):
        datos = super().clean()
        if datos.get("cantidad_no_conforme") is None:
            datos["cantidad_no_conforme"] = 0
        return datos


class EgresoForm(forms.Form):
    insumo = InsumoChoiceField(queryset=_insumos_activos(), empty_label="Elegí un producto…",
                               widget=forms.Select(attrs={"data-buscador": "", "data-lotes-destino": "id_lote"}))
    cantidad = forms.IntegerField(min_value=1)
    lote = forms.ModelChoiceField(queryset=Lote.objects.filter(cantidad__gt=0), required=False,
                                  empty_label="Automático (primero el que vence antes)")
    destino = forms.ModelChoiceField(queryset=Destino.objects.filter(activo=True), empty_label="Elegí el destino…",
                                     help_text="Adónde va la mercadería.")
    observaciones = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["insumo"].queryset = _insumos_activos()
        self.fields["destino"].queryset = Destino.objects.filter(activo=True)
        insumo = self.data.get("insumo") or getattr(self.initial.get("insumo"), "pk", None)
        self.fields["lote"].queryset = (Lote.objects.filter(insumo_id=insumo, cantidad__gt=0)
                                        if str(insumo or "").isdigit() else Lote.objects.none())

    def clean(self):
        datos = super().clean()
        lote, insumo = datos.get("lote"), datos.get("insumo")
        if lote and insumo and lote.insumo_id != insumo.pk:
            self.add_error("lote", "Ese lote no corresponde al producto elegido.")
        return datos


class PedidoForm(forms.Form):
    proveedor = forms.CharField(max_length=120, widget=forms.TextInput(attrs={"list": "proveedores-conocidos", "autocomplete": "off"}))
    numero_comprobante = forms.CharField(label="N° de comprobante / orden de compra", max_length=60, required=False)
    observaciones = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))


class PedidoItemForm(forms.Form):
    insumo = InsumoChoiceField(queryset=_insumos_activos(), required=False, empty_label="Elegí un producto…",
                               widget=forms.Select(attrs={"data-buscador": ""}))
    cantidad = forms.IntegerField(min_value=1, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["insumo"].queryset = _insumos_activos()

    def clean(self):
        datos = super().clean()
        if datos.get("insumo") and not datos.get("cantidad"):
            self.add_error("cantidad", "Indicá la cantidad.")
        if datos.get("cantidad") and not datos.get("insumo"):
            self.add_error("insumo", "Elegí el producto.")
        return datos


PedidoItemFormSet = forms.formset_factory(PedidoItemForm, extra=0, min_num=1)


class InsumoForm(forms.Form):
    nombre = forms.CharField(max_length=120)
    codigo = forms.CharField(label="Código", max_length=30, required=False,
                             help_text="Si lo dejás vacío se genera uno automático (AUTO-001…).")


class DestinoForm(forms.Form):
    nombre = forms.CharField(max_length=60)


class RecuperarVencidoForm(forms.Form):
    motivo = forms.CharField(max_length=200, help_text="Por ejemplo: la fecha de vencimiento se cargó mal.")


class UsuarioForm(forms.ModelForm):
    rol = forms.ChoiceField(choices=P.ROLES_CHOICES, help_text="Plantilla de permisos. Después podés ajustar cada permiso.")
    permisos = forms.MultipleChoiceField(
        choices=[(k, v[0]) for k, v in P.PERMISOS.items()],
        widget=forms.CheckboxSelectMultiple, required=False)
    password1 = forms.CharField(label="Contraseña", widget=forms.PasswordInput, required=False)
    password2 = forms.CharField(label="Repetir contraseña", widget=forms.PasswordInput, required=False)

    class Meta:
        model = Usuario
        fields = ["username", "first_name", "last_name", "is_active"]
        labels = {"username": "Usuario", "first_name": "Nombre", "last_name": "Apellido", "is_active": "Activo"}
        help_texts = {"username": "Con este nombre se inicia sesión. Letras, números y . _ -",
                      "is_active": "Un usuario inactivo no puede iniciar sesión (su historial se conserva)."}

    def __init__(self, *args, editor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.editor = editor
        self.es_nuevo = self.instance.pk is None
        if not self.es_nuevo:
            perfil = self.instance.perfil
            self.fields["rol"].initial = perfil.rol
            self.fields["permisos"].initial = perfil.permisos
            self.fields["password1"].help_text = "Dejalo vacío para no cambiarla."
        else:
            self.fields["password1"].required = True
            self.fields["password2"].required = True
            self.fields["rol"].initial = "consulta"
        self.fields["first_name"].required = True

    def clean(self):
        datos = super().clean()
        p1, p2 = datos.get("password1"), datos.get("password2")
        if p1 or p2:
            if p1 != p2:
                self.add_error("password2", "Las contraseñas no coinciden.")
            else:
                try:
                    validate_password(p1, self.instance)
                except forms.ValidationError as e:
                    self.add_error("password1", e)
        if self.editor and self.instance.pk == self.editor.pk:
            if not datos.get("is_active"):
                self.add_error("is_active", "No podés desactivar tu propio usuario.")
            if P.USUARIOS_GESTIONAR not in datos.get("permisos", []) and not self.editor.is_superuser:
                self.add_error("permisos", "No podés quitarte el permiso de gestionar usuarios.")
        return datos

    def save(self, commit=True):
        usuario = super().save(commit=False)
        if self.cleaned_data.get("password1"):
            usuario.set_password(self.cleaned_data["password1"])
        usuario.save()
        perfil = usuario.perfil
        perfil.rol = self.cleaned_data["rol"]
        perfil.permisos = [p for p in P.PERMISOS if p in self.cleaned_data["permisos"]]
        perfil.save()
        return usuario


class PrimerUsuarioForm(forms.Form):
    first_name = forms.CharField(label="Tu nombre", max_length=150)
    username = forms.CharField(label="Usuario", max_length=150)
    password1 = forms.CharField(label="Contraseña", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Repetir contraseña", widget=forms.PasswordInput)

    def clean(self):
        datos = super().clean()
        if datos.get("password1") != datos.get("password2"):
            self.add_error("password2", "Las contraseñas no coinciden.")
        elif datos.get("password1"):
            try:
                validate_password(datos["password1"])
            except forms.ValidationError as e:
                self.add_error("password1", e)
        return datos


def fecha_param(valor):
    """Lee una fecha YYYY-MM-DD de la URL; inválida -> None."""
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date() if valor else None
    except ValueError:
        return None
