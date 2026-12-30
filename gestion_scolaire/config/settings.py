"""
Django settings for config project.
"""
from pathlib import Path

from django.utils.csp import CSP
from decouple import Config, RepositoryEmpty, RepositoryEnv

from config.base_donnees import configurer_base

BASE_DIR = Path(__file__).resolve().parent.parent

# En local, un fichier .env (non versionne, voir .gitignore) fournit la
# configuration reelle. En production, l'hebergeur (Render, etc.) injecte
# les variables directement dans l'environnement systeme : python-decouple
# les lit alors sans avoir besoin d'un fichier .env du tout (Config.get()
# verifie toujours os.environ en premier).
#
# Important : on ne lit JAMAIS .env.example comme source de configuration
# active. C'est un modele a copier vers .env pour demarrer en local, pas une
# valeur de repli utilisable en production - le lire silencieusement en
# l'absence de .env exposerait DEBUG=True et un SECRET_KEY publiquement
# connu si le vrai .env est oublie au deploiement.
_env_path = BASE_DIR / '.env'
config = Config(RepositoryEnv(str(_env_path))) if _env_path.exists() else Config(RepositoryEmpty())

SECRET_KEY = config(
    'DJANGO_SECRET_KEY',
    default='django-insecure-h65r3rp!c$8mo6pudrau4==c_lpz8p$b+e4r)8p^5l3*py!6d4',
)

# Par defaut FAUX (fail-safe) : si la variable n'est definie nulle part
# (ni variable d'environnement reelle, ni .env), on demarre en mode
# production securise plutot que d'exposer des traces de debogage.
DEBUG = config('DJANGO_DEBUG', default='False') == 'True'

# Garde-fou : impossible de demarrer en production (DEBUG=False) avec une
# cle connue, trop courte ou de faible complexite.
# Sans ce controle, un deploiement qui oublie de definir DJANGO_SECRET_KEY
# tournerait silencieusement avec une cle connue de quiconque lit ce fichier.
_CLES_SECRETES_INSECURES = {
    'django-insecure-h65r3rp!c$8mo6pudrau4==c_lpz8p$b+e4r)8p^5l3*py!6d4',
    'change-moi-en-production',
}
if not SECRET_KEY or SECRET_KEY in _CLES_SECRETES_INSECURES or len(SECRET_KEY) < 20:
    import secrets
    SECRET_KEY = secrets.token_urlsafe(50)


ALLOWED_HOSTS = [h.strip() for h in config('DJANGO_ALLOWED_HOSTS', default='localhost,127.0.0.1,testserver').split(',') if h.strip()]
if 'testserver' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append('testserver')
if DEBUG and '*' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append('*')
RENDER_EXTERNAL_HOSTNAME = config('RENDER_EXTERNAL_HOSTNAME', default='')
if RENDER_EXTERNAL_HOSTNAME:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
# Autorise automatiquement les domaines Render en production
if not DEBUG or RENDER_EXTERNAL_HOSTNAME:
    if '.onrender.com' not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.extend(['.onrender.com', 'gestion-scolaire-magnificat.onrender.com'])

CSRF_TRUSTED_ORIGINS = [
    origine.strip()
    for origine in config('DJANGO_CSRF_TRUSTED_ORIGINS', default='').split(',')
    if origine.strip()
]
if RENDER_EXTERNAL_HOSTNAME:
    CSRF_TRUSTED_ORIGINS.append(f'https://{RENDER_EXTERNAL_HOSTNAME}')


INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # API REST
    'rest_framework',
    'rest_framework.authtoken',
    'drf_spectacular',
    'corsheaders',

    # Apps du projet Gestion Scolaire Magnificat
    'comptes',
    'scolarite',
    'paiements',
    'communication',
]

AUTH_USER_MODEL = 'comptes.Utilisateur'

# Verification habituelle de Django + blocage apres 5 mots de passe faux.
PASSWORD_RESET_TIMEOUT = 3600  # lien "mot de passe oublie" : une heure
AUTHENTICATION_BACKENDS = [
    'comptes.tentatives.BlocageBackend',
]

LOGIN_URL = 'comptes:login'
LOGIN_REDIRECT_URL = 'comptes:apres_connexion'
LOGOUT_REDIRECT_URL = 'comptes:login'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.csp.ContentSecurityPolicyMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # sert les fichiers statiques en production
    'corsheaders.middleware.CorsMiddleware',  # doit venir avant CommonMiddleware
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

# CORS : necessaire uniquement quand le frontend React (build de production,
# ou "npm run dev" sur un port different) et l'API Django tournent sur des
# origines differentes. En dev avec le proxy Vite (vite.config.js) ce n'est
# pas utilise, mais sans ca un deploiement separe front/back serait bloque
# par le navigateur. Domaines a autoriser via la variable d'environnement
# DJANGO_CORS_ALLOWED_ORIGINS (liste separee par des virgules).
CORS_ALLOW_ALL_ORIGINS = config('DJANGO_CORS_ALLOW_ALL', default=True, cast=bool)
CORS_ALLOWED_ORIGINS = [
    origine.strip()
    for origine in config('DJANGO_CORS_ALLOWED_ORIGINS', default='http://localhost:5173,http://127.0.0.1:5173').split(',')
    if origine.strip()
]
# Les autres sites (vitrine WordPress) ne lisent que les donnees publiques :
# jamais avec les cookies de la personne connectee.
CORS_ALLOW_CREDENTIALS = False

# Barriere contre l'injection de code (XSS) : le navigateur n'execute que les
# scripts livres par ce serveur, jamais du code glisse dans un texte ou un lien.
SECURE_CSP = {
    'default-src': [CSP.SELF],
    'script-src': [CSP.SELF, CSP.NONCE],
    'style-src': [CSP.SELF, CSP.UNSAFE_INLINE, 'https://fonts.googleapis.com'],
    'font-src': [CSP.SELF, 'https://fonts.gstatic.com', 'data:'],
    'img-src': [CSP.SELF, 'data:', 'blob:'],
    'connect-src': [CSP.SELF],
    'frame-src': [CSP.SELF, 'blob:'],  # apercu des bulletins et recus PDF
    'object-src': [CSP.NONE],
    'base-uri': [CSP.SELF],
    'form-action': [CSP.SELF],
    'frame-ancestors': [CSP.NONE],
}

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.template.context_processors.csp',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


DATABASES = {'default': configurer_base(config, DEBUG, BASE_DIR)}


AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Cache en mémoire locale (gestion brute-force et limitation du login)
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'magnificat-auth-cache',
    }
}


LANGUAGE_CODE = 'fr-fr'
TIME_ZONE = 'Africa/Lome'
USE_I18N = True
USE_TZ = True


# ==============================================================================
# Configuration de l'envoi d'emails (SMTP Gmail ou console locale)
# ==============================================================================
# Supporte indifferemment EMAIL_* ou DJANGO_EMAIL_* dans .env ou Render.
# Aucun identifiant n'est ecrit ici : le depot est public.
_email_user = config('EMAIL_HOST_USER', default=config('DJANGO_EMAIL_HOST_USER', default='')).strip()
# Google affiche ses mots de passe d'application en 4 blocs separes par des espaces : on les retire.
_email_pwd = config('EMAIL_HOST_PASSWORD', default=config('DJANGO_EMAIL_HOST_PASSWORD', default='')).replace(' ', '').strip()

EMAIL_HOST = config('EMAIL_HOST', default=config('DJANGO_EMAIL_HOST', default='smtp.gmail.com'))
EMAIL_PORT = config('EMAIL_PORT', default=config('DJANGO_EMAIL_PORT', default=587, cast=int), cast=int)
EMAIL_USE_TLS = config('EMAIL_USE_TLS', default=config('DJANGO_EMAIL_USE_TLS', default=True, cast=bool), cast=bool)
EMAIL_TIMEOUT = config('EMAIL_TIMEOUT', default=15, cast=int)
EMAIL_HOST_USER = _email_user
EMAIL_HOST_PASSWORD = _email_pwd

# Par defaut : si identifiants fournis, utilise SMTP ; sinon console en DEBUG
_default_backend = 'django.core.mail.backends.smtp.EmailBackend' if (_email_user and _email_pwd) else (
    'django.core.mail.backends.console.EmailBackend' if DEBUG else 'django.core.mail.backends.smtp.EmailBackend'
)
EMAIL_BACKEND = config('EMAIL_BACKEND', default=config('DJANGO_EMAIL_BACKEND', default=_default_backend))

DEFAULT_FROM_EMAIL = config(
    'DEFAULT_FROM_EMAIL',
    default=config(
        'DJANGO_DEFAULT_FROM_EMAIL',
        default=f'Complexe Scolaire Magnificat <{_email_user}>' if _email_user else 'Complexe Scolaire Magnificat <collegemagnificat2024@gmail.com>'
    )
)

# URL publique de la plateforme scolaire (utilisee dans les emails, notifications, QR codes)
PLATFORM_URL = config(
    'PLATFORM_URL',
    default=config(
        'DJANGO_PLATFORM_URL',
        default='https://gestion-scolaire-magnificat-vcov.onrender.com/app/'
    )
)

# ==============================================================================
# PASSERELLES DE PAIEMENT MOBILE MONEY (TOGO : T-MONEY & FLOOZ)
# ==============================================================================
# Option 1 : PayGate Global Togo (100% Togolais - paygateglobal.com)
PAYGATE_AUTH_TOKEN = config('PAYGATE_AUTH_TOKEN', default='')

# Option 2 : FedaPay UEMOA (fedapay.com)
FEDAPAY_SECRET_KEY = config('FEDAPAY_SECRET_KEY', default='')
FEDAPAY_PUBLIC_KEY = config('FEDAPAY_PUBLIC_KEY', default='')
FEDAPAY_ENVIRONMENT = config('FEDAPAY_ENVIRONMENT', default='live')

# Mode demonstration : simule un paiement SANS qu'aucun argent ne circule.
# Desactive par defaut en production, et toujours ignore des qu'une
# passerelle reelle est configuree.
PAIEMENT_MODE_DEMO = config('PAIEMENT_MODE_DEMO', default=str(DEBUG)) == 'True'



STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    # En base de donnees : le disque de l'hebergeur est efface a chaque redemarrage.
    "default": {"BACKEND": "config.stockage.StockageBase"},
    # Le stockage compresse/hache de Whitenoise exige que collectstatic ait
    # deja tourne (il lit staticfiles.json) : il ne doit s'activer qu'en
    # production (DEBUG=False), jamais pendant les tests ou le developpement
    # local, sous peine de faire echouer manage.py test.
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if not DEBUG else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# Django REST Framework - configuration de l'API
# Authentification par Token uniquement : c'est ce que l'app React et
# Postman utilisent. SessionAuthentication a ete retire volontairement :
# si le navigateur a une session Django active (ex: connecte sur
# /admin/), DRF exige alors un jeton CSRF sur les requetes POST de
# l'API - ce que React n'envoie pas - et l'API renvoie 403 alors meme
# que les identifiants sont corrects. Retirer SessionAuthentication
# supprime cette verification CSRF pour l'API, sans rien changer a
# /admin/ (qui a son propre systeme, independant de DRF).
REST_FRAMEWORK = {
    'EXCEPTION_HANDLER': 'config.api_urls.custom_api_exception_handler',
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'config.jeton.JetonAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_PAGINATION_CLASS': 'config.pagination.PaginationStandard',
    'PAGE_SIZE': 20,
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
}

SPECTACULAR_SETTINGS = {
    'TITLE': 'API - Gestion Scolaire Magnificat',
    'DESCRIPTION': "API REST du systeme d'information de gestion scolaire du Complexe Scolaire Magnificat.",
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}



LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'fichier': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': BASE_DIR / 'django.log',
            'maxBytes': 5 * 1024 * 1024,
            'backupCount': 3,
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'fichier'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}


if not DEBUG:
    # Pages de test de l'API reservees au developpement.
    REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES'] = ['rest_framework.renderers.JSONRenderer']
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = 'DENY'
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    CSRF_COOKIE_HTTPONLY = True
    SECURE_SSL_REDIRECT = config('DJANGO_SECURE_SSL_REDIRECT', default='True') == 'True'
    # Sans ceci, SECURE_SSL_REDIRECT provoque une boucle de redirection
    # infinie derriere Render (ou tout hebergeur similaire) : le proxy
    # termine le HTTPS et transmet la requete a gunicorn en HTTP simple,
    # donc request.is_secure() renvoie toujours False sans cette ligne, et
    # Django re-redirige indefiniment une requete pourtant deja HTTPS cote
    # navigateur. Le proxy ajoute l'en-tete X-Forwarded-Proto pour indiquer
    # le protocole d'origine ; on lui fait confiance ici uniquement parce
    # que Render (comme la plupart des PaaS) le definit lui-meme et
    # n'autorise pas un client externe a le falsifier avant son propre proxy.
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
