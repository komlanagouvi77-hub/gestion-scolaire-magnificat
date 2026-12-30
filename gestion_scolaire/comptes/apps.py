from django.apps import AppConfig


class ComptesConfig(AppConfig):
    name = 'comptes'

    def ready(self):
        from . import alertes, signaux, tentatives
        signaux.connecter()
        tentatives.connecter()
        alertes.connecter()
