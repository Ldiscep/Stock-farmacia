"""Configuración de Django para Farmacia - Control de Stock.

Los datos (base, clave secreta, respaldos) viven en la carpeta `datos/`
junto al proyecto, o en la que indique la variable FARMACIA_DATOS.
"""
import os
import secrets
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATOS_DIR = Path(os.environ.get("FARMACIA_DATOS", BASE_DIR / "datos"))
DATOS_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
RESPALDOS_DIR = DATOS_DIR / "respaldos"
if "test" in sys.argv:  # los tests no deben tocar los respaldos reales
    import tempfile
    RESPALDOS_DIR = Path(tempfile.mkdtemp(prefix="farmacia_test_respaldos_"))


def _clave_secreta():
    archivo = DATOS_DIR / "clave_secreta.txt"
    if not archivo.exists():
        # Creación atómica y solo legible por el dueño (en Linux/macOS; en Windows
        # hereda los permisos de la carpeta del usuario).
        try:
            fd = os.open(archivo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass  # otro proceso la creó al mismo tiempo
        else:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(secrets.token_urlsafe(50))
    return archivo.read_text(encoding="utf-8").strip()


SECRET_KEY = _clave_secreta()
DEBUG = os.environ.get("FARMACIA_DEBUG") == "1"
# App de red local: se accede por IP o nombre de la PC servidor.
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "stock",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "stock.middleware.TareasDiariasMiddleware",
    "stock.middleware.LoginObligatorioMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "stock.contexto.globales",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATOS_DIR / "farmacia.sqlite3",
        "OPTIONS": {
            # Varias personas a la vez: WAL + transacciones IMMEDIATE evitan
            # errores de "database is locked".
            "timeout": 20,
            "transaction_mode": "IMMEDIATE",
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
        },
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Sin requisitos de largo ni complejidad: cada usuario elige su contraseña.
AUTH_PASSWORD_VALIDATORS = []

LANGUAGE_CODE = "es-ar"
TIME_ZONE = "America/Argentina/Buenos_Aires"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = DATOS_DIR / "static_compilado"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

if "test" in sys.argv:  # en tests no hay collectstatic
    STORAGES["staticfiles"]["BACKEND"] = "django.contrib.staticfiles.storage.StaticFilesStorage"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "inicio"
LOGOUT_REDIRECT_URL = "login"
SESSION_COOKIE_AGE = 60 * 60 * 12          # la sesión dura un turno
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

# --- Reglas del negocio ----------------------------------------------------
DIAS_AVISO_VENCIMIENTO = 30     # "vence pronto" en tablero y listados
DIAS_ALERTA_VENCIMIENTO = 7     # "vence muy pronto" (rojo/naranja)
RESPALDOS_A_CONSERVAR = 30

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "archivo": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": DATOS_DIR / "farmacia.log",
            "maxBytes": 2_000_000,
            "backupCount": 3,
            "encoding": "utf-8",
        },
        "consola": {"class": "logging.StreamHandler"},
    },
    "root": {"handlers": ["archivo", "consola"], "level": "INFO"},
    "loggers": {"django.request": {"handlers": ["archivo"], "level": "ERROR", "propagate": False}},
}
