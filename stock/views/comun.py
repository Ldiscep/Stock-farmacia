from django.core.paginator import Paginator
from django.db.models import Q

from ..forms import fecha_param

POR_PAGINA = 50


def paginar(request, queryset, por_pagina=POR_PAGINA):
    pagina = Paginator(queryset, por_pagina).get_page(request.GET.get("pagina"))
    params = request.GET.copy()
    params.pop("pagina", None)
    return pagina, params.urlencode()


def filtro_texto(queryset, texto, *campos):
    texto = (texto or "").strip()
    if not texto:
        return queryset
    condicion = Q()
    for campo in campos:
        condicion |= Q(**{f"{campo}__icontains": texto})
    return queryset.filter(condicion)


def filtro_fechas(request, queryset, campo):
    """Aplica ?desde=YYYY-MM-DD&hasta=YYYY-MM-DD sobre un campo fecha u hora."""
    desde, hasta = fecha_param(request.GET.get("desde")), fecha_param(request.GET.get("hasta"))
    sufijo = "__date" if campo.endswith("hora") else ""
    if desde:
        queryset = queryset.filter(**{f"{campo}{sufijo}__gte": desde})
    if hasta:
        queryset = queryset.filter(**{f"{campo}{sufijo}__lte": hasta})
    return queryset
