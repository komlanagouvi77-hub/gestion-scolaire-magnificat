"""Choix de la base de donnees (utilise par settings.py)."""
import dj_database_url
from django.core.exceptions import ImproperlyConfigured


def configurer_base(config, debug, base_dir):
    """
    DATABASE_URL (hebergeur), sinon DB_NAME/DB_USER/..., sinon SQLite en developpement.

    En production, jamais de repli sur SQLite : chez Render ce fichier est
    efface a chaque redemarrage, les donnees de l'ecole seraient perdues sans
    qu'aucune erreur ne s'affiche.
    """
    url = config("DATABASE_URL", default="").strip()
    if url:
        if not debug and url.startswith("sqlite"):
            raise ImproperlyConfigured("DATABASE_URL doit designer une base PostgreSQL en production, pas SQLite.")
        return dj_database_url.parse(
            url,
            conn_max_age=600,
            conn_health_checks=True,
            ssl_require=not url.startswith("sqlite") and (not debug or "render.com" in url),
        )
    if config("DB_NAME", default=""):
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": config("DB_NAME"),
            "USER": config("DB_USER", default="postgres"),
            "PASSWORD": config("DB_PASSWORD", default=""),
            "HOST": config("DB_HOST", default="localhost"),
            "PORT": config("DB_PORT", default="5432"),
        }
    if debug:
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": base_dir / "db.sqlite3"}
    raise ImproperlyConfigured(
        "Aucune base de donnees configuree : definissez DATABASE_URL (Render > Environment). "
        "Sans elle, les donnees de l'ecole ne seraient pas conservees."
    )
