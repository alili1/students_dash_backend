from math import sqrt, isfinite

from django.db.models import Sum
from django.http import JsonResponse
from django.views.decorators.http import require_safe

from .models import Activity, Enrollment


# Метод наименьших квадратов с QR-разложением и повторной ортогонализацией.
def fit_polynomial(days, values, degree):
    center = (days[0] + days[-1]) / 2
    scale = (days[-1] - days[0]) / 2
    z = [(day - center) / scale for day in days]
    columns = [[value ** power for value in z] for power in range(degree + 1)]
    q = []
    r = [[0.0] * (degree + 1) for _ in columns]
    for j, column in enumerate(columns):
        vector = column[:]
        for _ in range(2):
            for i, basis in enumerate(q):
                projection = sum(a * b for a, b in zip(basis, vector))
                r[i][j] += projection
                vector = [a - projection * b for a, b in zip(vector, basis)]
        norm = sqrt(sum(value * value for value in vector))
        if norm < 1e-12:
            raise ValueError("Not enough independent observations.")
        r[j][j] = norm
        q.append([value / norm for value in vector])
    rhs = [sum(a * b for a, b in zip(basis, values)) for basis in q]
    coefficients = [0.0] * len(columns)
    for i in range(degree, -1, -1):
        coefficients[i] = (rhs[i] - sum(r[i][j] * coefficients[j]
                                       for j in range(i + 1, degree + 1))) / r[i][i]

    def predict(day):
        x = (day - center) / scale
        result = 0.0
        for coefficient in reversed(coefficients):
            result = result * x + coefficient
        return result

    return coefficients, center, scale, predict


@require_safe
def approximations(request):
    try:
        start = int(request.GET.get("start", 0))
        end = int(request.GET.get("end", 55))
        horizon = int(request.GET.get("horizon", 7))
        if not -365 <= start < end <= 365 or end - start < 6:
            raise ValueError("Choose at least 7 training days between day -365 and day 365.")
        if not 1 <= horizon <= 14:
            raise ValueError("Forecast horizon must be between 1 and 14 days.")
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    enrollments = Enrollment.objects.all()
    for parameter, field in {
        "module": "presentation__module_code", "presentation": "presentation__presentation_code",
        "outcome": "final_result", "age": "age_band",
    }.items():
        if request.GET.get(parameter):
            enrollments = enrollments.filter(**{field: request.GET[parameter]})
    count = enrollments.count()
    if not count:
        return JsonResponse({"error": "No enrollments match these filters."}, status=400)

    # Значения после конца обучения используются только для сравнения с прогнозом.
    totals = dict(Activity.objects.filter(
        enrollment__in=enrollments, day__gte=start, day__lte=end + horizon,
    ).values("day").annotate(total=Sum("clicks")).values_list("day", "total"))
    if not any(day <= end for day in totals):
        return JsonResponse({"error": "No recorded VLE activity in the training period."}, status=400)
    days = list(range(start, end + 1))
    values = [totals.get(day, 0) for day in days]
    future = list(range(end + 1, end + horizon + 1))
    models = []
    variation = sum((value - sum(values) / len(values)) ** 2 for value in values)
    for degree in range(1, 6):
        coefficients, center, scale, predict = fit_polynomial(days, values, degree)
        fitted = [predict(day) for day in days]
        forecast = [predict(day) for day in future]
        squared_error = sum((actual - fitted_value) ** 2 for actual, fitted_value in zip(values, fitted))
        if not all(isfinite(value) for value in fitted + forecast + coefficients):
            return JsonResponse({"error": "Numerical overflow. Choose a different training period."}, status=400)
        models.append({
            "degree": degree, "coefficients": coefficients, "center": center, "scale": scale,
            "fit": fitted, "forecast": forecast, "rmse": sqrt(squared_error / len(days)),
            "r2": 1 - squared_error / variation if variation else None,
        })
    return JsonResponse({
        "count": count, "days": days, "values": values, "future_days": future,
        "actual_future": [totals.get(day) for day in future], "models": models,
    }, json_dumps_params={"allow_nan": False})

