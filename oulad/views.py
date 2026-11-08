from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q, Sum
from django.http import JsonResponse
from django.views.decorators.http import require_safe

from .models import Enrollment, Presentation


# Возвращает значения, из которых React формирует выпадающие списки.
@require_safe
def options(request):
    return JsonResponse({
        "presentations": list(Presentation.objects.order_by("module_code", "presentation_code")
                              .values("module_code", "presentation_code")),
        "outcomes": list(Enrollment.Result.values),
        "ages": list(Enrollment.objects.order_by("age_band").values_list("age_band", flat=True)
                     .distinct()),
    })


# Отдаёт сводку по выбранной группе и одну страницу записей.
@require_safe
def dashboard(request):
    enrollments = Enrollment.objects.all()
    # Сопоставляет параметры URL с полями моделей и связями Django ORM.
    filters = {
        "module": "presentation__module_code",
        "presentation": "presentation__presentation_code",
        "outcome": "final_result",
        "age": "age_band",
    }
    for parameter, field in filters.items():
        value = request.GET.get(parameter)
        if value:
            enrollments = enrollments.filter(**{field: value})

    # Считает распределение результатов и среднее число кликов по результату.
    outcomes = list(enrollments.values("final_result").annotate(
        enrollments=Count("id"), mean_clicks=Avg("total_clicks"),
    ).order_by("final_result"))
    # Подсчитывает записи и успешные результаты по возрастным группам.
    ages = list(enrollments.values("age_band").annotate(
        enrollments=Count("id"),
        passed=Count("id", filter=Q(final_result__in=[Enrollment.Result.PASS,
                                                   Enrollment.Result.DISTINCTION])),
    ).order_by("age_band"))
    # Собирает сводку по всей выборке и отдельно считает уникальных студентов.
    summary = enrollments.aggregate(
        students=Count("student", distinct=True),
        enrollments=Count("id"),
        clicks=Sum("total_clicks", default=0),
        mean_score=Avg("mean_score"),
    )

    # Выбирает поля таблицы, упорядочивает записи и делит их на страницы.
    rows = enrollments.order_by("id").values(
        "id", "student_id", "presentation__module_code", "presentation__presentation_code",
        "age_band", "region", "final_result", "total_clicks", "mean_score",
    )
    paginator = Paginator(rows, 20)
    page = paginator.get_page(request.GET.get("page"))
    return JsonResponse({
        "summary": summary,
        "outcomes": outcomes,
        "ages": ages,
        "rows": list(page.object_list),
        "page": {"number": page.number, "pages": paginator.num_pages},
    })
