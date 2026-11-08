import csv
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

from psycopg import Error as PostgreSQLError

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection, transaction

KAGGLE_DATASET = "anlgrbz/student-demographics-online-education-dataoulad"
# Указывает поля, в которых пустые значения CSV преобразуются в SQL NULL.
NULLABLE_COLUMNS = {
    "studentInfo.csv": "imd_band",
    "studentRegistration.csv": "date_registration, date_unregistration",
    "assessments.csv": "date",
    "studentAssessment.csv": "score",
    "vle.csv": "week_from, week_to",
}


# Для каждого CSV задаёт порядок столбцов и SQL для записи связанных строк.
STEPS = [
    ("courses.csv", """
        code_module text, code_presentation text, module_presentation_length smallint
    """, """
        INSERT INTO oulad_presentation (module_code, presentation_code, length_days)
        SELECT code_module, code_presentation, module_presentation_length FROM import_rows
    """),
    ("studentInfo.csv", """
        code_module text, code_presentation text, id_student integer, gender text,
        region text, highest_education text, imd_band text, age_band text,
        num_of_prev_attempts smallint, studied_credits smallint, disability text, final_result text
    """, """
        INSERT INTO oulad_student (id) SELECT DISTINCT id_student FROM import_rows;
        INSERT INTO oulad_enrollment (
            presentation_id, student_id, gender, region, highest_education, imd_band,
            age_band, previous_attempts, studied_credits, disability, final_result
        )
        SELECT p.id, r.id_student, r.gender, r.region, r.highest_education, NULLIF(r.imd_band, ''),
               r.age_band, r.num_of_prev_attempts, r.studied_credits, r.disability, r.final_result
        FROM import_rows r
        JOIN oulad_presentation p
          ON (p.module_code, p.presentation_code) = (r.code_module, r.code_presentation)
    """),
    ("studentRegistration.csv", """
        code_module text, code_presentation text, id_student integer,
        date_registration smallint, date_unregistration smallint
    """, """
        INSERT INTO oulad_registration (enrollment_id, registered_day, unregistered_day)
        SELECT e.id, r.date_registration, r.date_unregistration
        FROM import_rows r
        JOIN oulad_presentation p
          ON (p.module_code, p.presentation_code) = (r.code_module, r.code_presentation)
        JOIN oulad_enrollment e ON (e.presentation_id, e.student_id) = (p.id, r.id_student)
    """),
    ("assessments.csv", """
        code_module text, code_presentation text, id_assessment integer,
        assessment_type text, date smallint, weight numeric
    """, """
        INSERT INTO oulad_assessment (id, presentation_id, assessment_type, due_day, weight)
        SELECT r.id_assessment, p.id, r.assessment_type, r.date, r.weight
        FROM import_rows r
        JOIN oulad_presentation p
          ON (p.module_code, p.presentation_code) = (r.code_module, r.code_presentation)
    """),
    ("studentAssessment.csv", """
        id_assessment integer, id_student integer, date_submitted smallint,
        is_banked boolean, score smallint
    """, """
        INSERT INTO oulad_submission (enrollment_id, assessment_id, submitted_day, is_banked, score)
        SELECT e.id, a.id, r.date_submitted, r.is_banked, r.score
        FROM import_rows r
        JOIN oulad_assessment a ON a.id = r.id_assessment
        JOIN oulad_enrollment e ON (e.presentation_id, e.student_id) = (a.presentation_id, r.id_student)
    """),
    ("vle.csv", """
        id_site integer, code_module text, code_presentation text,
        activity_type text, week_from smallint, week_to smallint
    """, """
        INSERT INTO oulad_resource (presentation_id, site_id, activity_type, week_from, week_to)
        SELECT p.id, r.id_site, r.activity_type, r.week_from, r.week_to
        FROM import_rows r
        JOIN oulad_presentation p
          ON (p.module_code, p.presentation_code) = (r.code_module, r.code_presentation)
    """),
    ("studentVle.csv", """
        code_module text, code_presentation text, id_student integer,
        id_site integer, date smallint, sum_click integer
    """, """
        INSERT INTO oulad_activity (enrollment_id, resource_id, day, clicks)
        SELECT e.id, v.id, r.date, r.sum_click
        FROM import_rows r
        JOIN oulad_presentation p
          ON (p.module_code, p.presentation_code) = (r.code_module, r.code_presentation)
        JOIN oulad_enrollment e ON (e.presentation_id, e.student_id) = (p.id, r.id_student)
        JOIN oulad_resource v ON (v.presentation_id, v.site_id) = (p.id, r.id_site)
    """),
]


# Открывает папку или ZIP как источник файлов и закрывает архив после чтения.
@contextmanager
def csv_sources(path):
    if path.is_dir():
        files = [(p.name, p) for p in path.rglob("*.csv")]
        yield resolve_files(files), lambda file: file.open("rb")
    else:
        with ZipFile(path) as archive:
            files = [(PurePosixPath(p.filename).name, p) for p in archive.infolist() if not p.is_dir()]
            yield resolve_files(files), archive.open


# Проверяет, что каждый обязательный CSV найден в одном экземпляре.
def resolve_files(files):
    found = {}
    for name, _, _ in STEPS:
        candidates = [path for basename, path in files if basename.casefold() == name.casefold()]
        if len(candidates) != 1:
            raise CommandError(f"Expected exactly one {name}, found {len(candidates)}.")
        found[name] = candidates[0]
    return found


# Проверяет заголовок CSV и загружает строки через временную таблицу.
def import_csv(cursor, name, columns, insert, source):
    expected = [field.split()[0] for field in columns.split(",")]
    header = next(csv.reader([source.readline().decode("utf-8-sig").strip()]))
    if header != expected:
        raise CommandError(f"{name} has unexpected columns. Expected {', '.join(expected)}.")
    cursor.execute(f"CREATE TEMP TABLE import_rows ({columns}) ON COMMIT DROP")
    nullable = NULLABLE_COLUMNS.get(name)
    copy_options = f"FORMAT csv, FORCE_NULL ({nullable})" if nullable else "FORMAT csv"
    # Передаёт данные в PostgreSQL порциями, чтобы ограничить расход памяти.
    with cursor.copy(f"COPY import_rows FROM STDIN WITH ({copy_options})") as copy:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            copy.write(chunk)
    cursor.execute("SELECT COUNT(*) FROM import_rows")
    expected_rows = cursor.fetchone()[0]
    if not expected_rows:
        raise CommandError(f"{name} contains no data rows.")
    cursor.execute("ANALYZE import_rows")
    for statement in insert.strip().split(";"):
        cursor.execute(statement)
    # Проверяет, что при соединении таблиц сохранились все исходные строки.
    if cursor.rowcount != expected_rows:
        raise CommandError(
            f"{name}: imported {cursor.rowcount:,} of {expected_rows:,} rows. "
            "Check that the source files belong to the same OULAD release."
        )
    cursor.execute("DROP TABLE import_rows")
    return expected_rows


# Регистрирует команду manage.py import_oulad.
class Command(BaseCommand):
    help = "Load all seven OULAD CSV files into PostgreSQL in one transaction."

    # Добавляет параметр для импорта из локальной папки или ZIP.
    def add_arguments(self, parser):
        parser.add_argument("--source", type=Path, help="Path to a CSV directory or a ZIP archive.")

    # Выбирает источник и выполняет весь импорт в одной транзакции.
    def handle(self, *args, **options):
        path = options["source"]
        if path is None:
            try:
                import kagglehub

                path = Path(kagglehub.dataset_download(KAGGLE_DATASET))
            except Exception as exc:
                raise CommandError("Kaggle download failed. Download the ZIP and pass --source.") from exc

        try:
            with csv_sources(path) as (files, open_file), transaction.atomic(), connection.cursor() as db:
                # Блокировка защищает от одновременных импортов, проверка предотвращает повторную загрузку.
                db.execute("LOCK TABLE oulad_presentation IN SHARE ROW EXCLUSIVE MODE")
                db.execute("SELECT EXISTS (SELECT 1 FROM oulad_presentation)")
                if db.fetchone()[0]:
                    raise CommandError("OULAD data already exists in this database.")
                db.execute("SET CONSTRAINTS ALL IMMEDIATE")
                # Курсор Psycopg позволяет передавать CSV через PostgreSQL COPY.
                with connection.connection.cursor() as cursor:
                    for name, columns, insert in STEPS:
                        with open_file(files[name]) as source:
                            count = import_csv(cursor, name, columns, insert, source)
                        self.stdout.write(f"{name}: {count:,} rows loaded")
                        if name in {"courses.csv", "studentInfo.csv", "assessments.csv", "vle.csv"}:
                            cursor.execute("ANALYZE oulad_presentation, oulad_enrollment, "
                                           "oulad_assessment, oulad_resource")
                    # Сохраняет сумму кликов на запись об обучении для дашборда и графиков.
                    cursor.execute("""
                        UPDATE oulad_enrollment e
                        SET total_clicks = totals.clicks
                        FROM (SELECT enrollment_id, SUM(clicks) AS clicks
                              FROM oulad_activity GROUP BY enrollment_id) totals
                        WHERE e.id = totals.enrollment_id
                    """)
                    # Сохраняет среднее по записанным баллам, пропуски исключаются.
                    cursor.execute("""
                        UPDATE oulad_enrollment e
                        SET mean_score = scores.mean_score
                        FROM (SELECT enrollment_id, AVG(score) AS mean_score
                              FROM oulad_submission GROUP BY enrollment_id) scores
                        WHERE e.id = scores.enrollment_id
                    """)
        except (OSError, BadZipFile, UnicodeError, csv.Error, DatabaseError, PostgreSQLError) as exc:
            raise CommandError(f"OULAD import failed: {exc}") from exc

        self.stdout.write(self.style.SUCCESS("OULAD import committed."))
