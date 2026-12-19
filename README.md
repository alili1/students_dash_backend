# Запуск серверной части (Django)

Серверная часть предоставляет JSON API для дашборда анализа данных OULAD. Для работы необходимы Python 3.11 или новее и PostgreSQL.

Команды ниже предназначены для Windows PowerShell. Откройте терминал в корне серверного репозитория, в каталоге с файлами `manage.py` и `requirements.txt`.

## Первичная настройка

Создайте виртуальное окружение и установите зависимости:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Запустите PostgreSQL и создайте пустую базу `student_db`, например, с помощью pgAdmin:

```sql
CREATE DATABASE student_db;
```

В том же терминале укажите параметры подключения к своей базе. Имя пользователя и пароль должны соответствовать настройкам установленного PostgreSQL:

```powershell
$env:POSTGRES_DB = 'student_db'
$env:POSTGRES_USER = 'postgres'
$env:POSTGRES_PASSWORD = 'ВАШ_ПАРОЛЬ'
$env:POSTGRES_HOST = 'localhost'
$env:POSTGRES_PORT = '5432'
```

Создайте структуру базы данных и импортируйте датасет OULAD:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py import_oulad
```

Импорт автоматически загружает CSV-файлы из Kaggle. Для загрузки из локального ZIP-архива поместите его в корень серверного репозитория под именем `oulad.zip` и выполните вместо предыдущей команды импорта:

```powershell
.\.venv\Scripts\python.exe manage.py import_oulad --source .\oulad.zip
```

Датасет импортируется один раз. Для уже заполненной базы повторный импорт не требуется.

## Запуск приложения

В корне серверного репозитория после задания переменных окружения выполните:

```powershell
.\.venv\Scripts\python.exe manage.py runserver
```

Проверочный адрес API — [http://localhost:8000/api/options/](http://localhost:8000/api/options/). При успешном подключении сервер возвращает JSON со справочниками фильтров.

Оставьте сервер запущенным и откройте отдельный терминал в корне клиентского репозитория для запуска React. После запуска обеих частей дашборд доступен по адресу [http://localhost:5173/studentdb/](http://localhost:5173/studentdb/).

Для последующих запусков достаточно указать параметры подключения в терминале и выполнить `manage.py runserver`. Для остановки сервера нажмите `Ctrl+C`.

## Возможные ошибки

- `No module named 'django'` — установите зависимости из `requirements.txt` в используемом виртуальном окружении.
- Ошибка подключения к базе — проверьте, что PostgreSQL запущен и параметры подключения указаны корректно.
- `OULAD data already exists` — импорт данных ранее выполнен, можно переходить к запуску сервера.
