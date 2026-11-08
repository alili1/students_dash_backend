import os

from django.core.wsgi import get_wsgi_application

# Загружает настройки проекта и создаёт WSGI-приложение для веб-сервера.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "student_project.settings")
application = get_wsgi_application()
