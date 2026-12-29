from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination


class PaginationStandard(PageNumberPagination):
    """
    20 elements par page par defaut ; l'application peut en demander jusqu'a
    500 (?page_size=500) pour charger une liste complete en peu d'appels.
    Un ordre stable est impose : sans lui, PostgreSQL peut renvoyer deux fois
    la meme ligne sur deux pages et en oublier une autre.
    """

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 500

    def paginate_queryset(self, queryset, request, view=None):
        if hasattr(queryset, "ordered"):
            queryset = queryset.order_by(*(queryset.query.order_by or queryset.model._meta.ordering), "pk")
        return super().paginate_queryset(queryset, request, view)


class FiltresUrlMixin:
    """
    Filtres simples dans l'adresse (?eleve=3&trimestre=1). Ils s'appliquent
    APRES get_queryset() : ils ne peuvent que reduire ce que l'utilisateur a
    deja le droit de voir.
    """

    filtres_url = {}

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        for parametre, champ in self.filtres_url.items():
            valeur = self.request.query_params.get(parametre)
            if valeur:
                if not (valeur.isascii() and valeur.isdigit() and len(valeur) < 10):
                    raise ValidationError({parametre: "Valeur numérique attendue."})
                queryset = queryset.filter(**{champ: int(valeur)})
        return queryset
