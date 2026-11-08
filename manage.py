import os
import sys

from django.core.management import execute_from_command_line

# Запускает команды Django с настройками проекта при вызове manage.py.
if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "student_project.settings")
    execute_from_command_line(sys.argv)
