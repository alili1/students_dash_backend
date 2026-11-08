from django.db import models


# Конкретное проведение модуля, уникальное по паре кодов модуля и проведения.
class Presentation(models.Model):
    module_code = models.CharField(max_length=16)
    presentation_code = models.CharField(max_length=16)
    length_days = models.PositiveSmallIntegerField()

    class Meta:
        db_table = "oulad_presentation"
        constraints = [
            models.UniqueConstraint(
                fields=["module_code", "presentation_code"], name="oulad_unique_presentation"
            ),
        ]


# Анонимный идентификатор студента, общий для всех его записей об обучении.
class Student(models.Model):
    id = models.PositiveIntegerField(primary_key=True)

    class Meta:
        db_table = "oulad_student"


# Запись о студенте в конкретном проведении модуля с демографией и результатом.
class Enrollment(models.Model):
    # Допустимые значения итогового результата обучения.
    class Result(models.TextChoices):
        DISTINCTION = "Distinction"
        PASS = "Pass"
        FAIL = "Fail"
        WITHDRAWN = "Withdrawn"

    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    presentation = models.ForeignKey(Presentation, on_delete=models.CASCADE)
    gender = models.CharField(max_length=8)
    region = models.CharField(max_length=64)
    highest_education = models.CharField(max_length=64)
    imd_band = models.CharField(max_length=16, null=True)
    age_band = models.CharField(max_length=16)
    previous_attempts = models.PositiveSmallIntegerField()
    studied_credits = models.PositiveSmallIntegerField()
    disability = models.CharField(max_length=8)
    final_result = models.CharField(max_length=16, choices=Result.choices)
    # Импорт один раз рассчитывает сводки, чтобы страницы обходились без повторной агрегации активности.
    total_clicks = models.PositiveBigIntegerField(default=0, db_default=0)
    mean_score = models.FloatField(null=True)

    class Meta:
        db_table = "oulad_enrollment"
        constraints = [
            models.UniqueConstraint(
                fields=["presentation", "student"], name="oulad_unique_enrollment"
            ),
        ]


# Даты регистрации и отмены регистрации относительно начала проведения модуля.
class Registration(models.Model):
    enrollment = models.OneToOneField(Enrollment, primary_key=True, on_delete=models.CASCADE)
    registered_day = models.SmallIntegerField(null=True)
    unregistered_day = models.SmallIntegerField(null=True)

    class Meta:
        db_table = "oulad_registration"


# Работа или экзамен с типом, сроком сдачи и весом оценки.
class Assessment(models.Model):
    id = models.PositiveIntegerField(primary_key=True)
    presentation = models.ForeignKey(Presentation, on_delete=models.CASCADE)
    assessment_type = models.CharField(max_length=16)
    due_day = models.SmallIntegerField(null=True)
    weight = models.DecimalField(max_digits=7, decimal_places=3)

    class Meta:
        db_table = "oulad_assessment"


# Запись о сдаче работы с баллом и признаком переноса оценки.
class Submission(models.Model):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE)
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE)
    submitted_day = models.SmallIntegerField()
    is_banked = models.BooleanField()
    score = models.PositiveSmallIntegerField(null=True)

    class Meta:
        db_table = "oulad_submission"
        constraints = [
            models.UniqueConstraint(
                fields=["enrollment", "assessment"], name="oulad_unique_submission"
            ),
        ]


# Учебный ресурс виртуальной среды в рамках конкретного проведения модуля.
class Resource(models.Model):
    presentation = models.ForeignKey(Presentation, on_delete=models.CASCADE)
    site_id = models.PositiveIntegerField()
    activity_type = models.CharField(max_length=32)
    week_from = models.SmallIntegerField(null=True)
    week_to = models.SmallIntegerField(null=True)

    class Meta:
        db_table = "oulad_resource"
        constraints = [
            models.UniqueConstraint(
                fields=["presentation", "site_id"], name="oulad_unique_resource"
            ),
        ]


# Число кликов по ресурсу за день для одной записи об обучении.
class Activity(models.Model):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE)
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE)
    day = models.SmallIntegerField()
    clicks = models.PositiveIntegerField()

    class Meta:
        db_table = "oulad_activity"
