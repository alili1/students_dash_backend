import os

# Основные параметры Django и допустимые локальные адреса.
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "student-dashboard-local-development")
DEBUG = os.getenv("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

# Подключает модели OULAD и промежуточные обработчики HTTP-запросов.
INSTALLED_APPS = ["oulad"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "student_project.urls"
WSGI_APPLICATION = "student_project.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Настройки подключения к PostgreSQL берутся из переменных окружения.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "student_db"),
        "USER": os.getenv("POSTGRES_USER", "postgres"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", "postgres"),
        "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
    }
}
